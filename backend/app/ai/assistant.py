"""NexSight AI — permission-scoped retrieval-augmented assistant.

Pipeline: intent + entity parsing -> scoped retrieval (structured queries via services.intel and pgvector semantic
search restricted to the user's readable conversations) -> grounded deterministic answer with record citations ->
optional LLM rewrite constrained to the same records -> citation validation.
"""
from __future__ import annotations
import re
from datetime import timedelta
from sqlalchemy import select, text as sql_text
from sqlalchemy.orm import Session, selectinload
from ..core import models as m
from ..core.access import AccessScope
from ..services import intel
from .classifier import CATEGORY_LABELS
from .embeddings import embed_texts, cosine
from .text import excerpt
from . import llm
from .safety import detect_injection

INTENTS = [
    ("security", r"\b(harass|bully|bullying|scam|phish|fraud|security|threat|suspicious|impersonat)"),
    ("report", r"\b(generate|create|prepare|make)\b.*\breport\b|\bweekly report\b|\bmonthly report\b"),
    ("compare", r"\bcompar|\bversus\b|\bvs\.?\b|\bacross (my|the) (assigned )?departments\b|\bwhich department"),
    ("pending_queries", r"\b(student (questions?|quer(y|ies))|unanswered|need(s)? my (attention|response)|pending quer|questions? (still )?(need|pending|waiting)|haven'?t (been )?answered|not (been )?answered)"),
    ("faq", r"\b(frequently asked|faq|repeatedly ask|same question|most asked|commonly asked)"),
    ("increasing", r"\b(increas|rising|growing|emerging|trend|getting worse|spike)"),
    ("urgent", r"\b(urgent|immediate|critical|right now|asap|require[s]? (my )?immediate)"),
    ("unresolved", r"\b(unresolved|open issues?|pending issues?|not (yet )?resolved|outstanding|backlog|issues? remain)"),
    ("concerns", r"\b(concern|problem|complain|repeatedly discuss|recurring|silent signal|pattern|what are students)"),
    ("overview", r"\b(overview|summar|what happened|highlights|status|update me|brief me|how is|what'?s going on)"),
]
DEPT_ALIASES = {"CSE": r"\b(cse|computer science)\b", "ECE": r"\b(ece|electronics)\b", "MECH": r"\b(mech|mechanical)\b",
                "CIVIL": r"\b(civil)\b", "MBA": r"\b(mba|management)\b", "MATH": r"\b(math|maths|mathematics)\b"}


def parse(question: str) -> dict:
    ql = question.lower()
    intent = next((name for name, rx in INTENTS if re.search(rx, ql)), "search")
    days = 30
    if re.search(r"\btoday\b", ql):
        days = 1
    elif re.search(r"\b(this|past|last) week\b|\bweekly\b", ql):
        days = 7
    elif re.search(r"\b(this|past|last) month\b|\bmonthly\b", ql):
        days = 30
    mo = re.search(r"\b(last|past) (\d{1,3}) days\b", ql)
    if mo:
        days = int(mo.group(2))
    older = None
    mo = re.search(r"\b(for|more than|over) (several|(\d+)) days\b", ql)
    if mo:
        older = int(mo.group(3)) if mo.group(3) else 3
    depts = [code for code, rx in DEPT_ALIASES.items() if re.search(rx, ql)]
    return {"intent": intent, "days": days, "older_than_days": older, "departments": depts}


class Ctx:
    def __init__(self, db: Session, scope: AccessScope):
        self.db, self.scope = db, scope
        self.records: list[dict] = []
        self.depts = intel.dept_map(db)

    def cite(self, kind: str, obj_id: int, title: str, path: str, **extra) -> str:
        cid = f"{kind}{obj_id}"
        if not any(r["cid"] == cid for r in self.records):
            self.records.append({"cid": cid, "type": {"S": "signal", "I": "issue", "Q": "query", "M": "message",
                                                     "D": "department"}[kind], "title": title, "path": path, **extra})
        return f"[{cid}]"


def _where(scope: AccessScope) -> str:
    return {"institution": "across the institution", "division": "across your division",
            "department": "in your department" + ("s" if len(scope.department_ids or []) > 1 else ""),
            }.get(scope.insight_scope, "in your classes and assigned work")


def _scope_label(scope: AccessScope, depts: dict) -> str:
    if scope.insight_scope == "institution":
        return "Institution-wide"
    if scope.insight_scope in ("division", "department"):
        return "Departments: " + ", ".join(sorted(depts[d] for d in scope.department_ids or []))
    if scope.teaching_conversation_ids:
        return "Your classes and assigned work"
    return "Your assigned work"


# ----------------------------------------------------------------------- handlers
def h_pending(c: Ctx, p: dict) -> list[str]:
    s = c.scope
    mine = s.insight_scope not in ("institution", "division", "department")
    qs = intel.queries(c.db, s, status=["pending", "follow_up"], mine_only=mine,
                       department=p["departments"][0] if p["departments"] else None)
    if p["older_than_days"]:
        qs = [q for q in qs if q.asked_at < m.utcnow() - timedelta(days=p["older_than_days"])]
    if not qs:
        return ["I found no student queries in your scope that currently appear to need a response"
                + (f" for more than {p['older_than_days']} days." if p["older_than_days"] else ".")]
    summ = intel.query_summary(c.db, s, days=60, mine_only=mine)
    lines = [intel.daily_summary_sentence(summ, mine=mine) if not p["older_than_days"] else
             f"{len(qs)} student quer{'y has' if len(qs) == 1 else 'ies have'} waited more than {p['older_than_days']} days:"]
    for q in sorted(qs, key=lambda q: q.asked_at)[:6]:
        age = (m.utcnow() - q.asked_at).days
        vis = s.can_read_message(q.conversation_id)
        t = excerpt(q.question_text, 90) if vis else f"{CATEGORY_LABELS.get(q.category)} (text restricted)"
        ref = c.cite("Q", q.id, t, f"/queries?focus={q.id}", subject=q.subject, status=q.status, age_days=age,
                     text=q.question_text if vis else None)
        lines.append(f"• {q.subject or 'General'} — “{t}” · {age}d old, {q.status.replace('_', ' ')} {ref}")
    if len(qs) > 6:
        lines.append(f"…and {len(qs) - 6} more in Student Queries.")
    lines.append("These are detected as possibly unanswered from the conversation; some may have been answered "
                 "outside Teams. Mark them as answered or resolved to keep the list accurate.")
    return lines


def h_concerns(c: Ctx, p: dict, rising_only=False) -> list[str]:
    sigs = intel.signals(c.db, c.scope, state=["detected", "under_review", "verified"],
                         department=p["departments"][0] if p["departments"] else None,
                         days=max(p["days"], 7) if p["days"] < 30 else None)
    if rising_only:
        sigs = [x for x in sigs if x.trend in ("rising", "new")]
    if not sigs:
        return [f"No {'rising ' if rising_only else ''}recurring concerns are currently detected {_where(c.scope)}."]
    lines = [f"{'Rising or new' if rising_only else 'The main'} recurring concerns {_where(c.scope)}"
             f"{' this week' if p['days'] == 7 else ''}:"]
    for sg in sigs[:6]:
        ref = c.cite("S", sg.id, sg.title, f"/signals/{sg.id}", occurrences=sg.occurrences, confidence=sg.confidence,
                     state=sg.state, trend=sg.trend, department=c.depts.get(sg.department_id))
        lines.append(f"• {sg.title} — {sg.occurrences} messages from {sg.distinct_senders} people, "
                     f"{sg.impact} impact, {sg.trend}, confidence {sg.confidence:.0%}"
                     f"{', verified' if sg.state == 'verified' else ''} {ref}")
    lines.append("Unless marked verified, these are patterns detected by NexSight, not confirmed incidents.")
    return lines


def h_unresolved(c: Ctx, p: dict) -> list[str]:
    iss = intel.issues(c.db, c.scope, status=intel.OPEN_ISSUE,
                       department=p["departments"][0] if p["departments"] else None)
    if p["older_than_days"]:
        iss = [i for i in iss if i.created_at < m.utcnow() - timedelta(days=p["older_than_days"])]
    if not iss:
        return ["There are no unresolved issues in your scope."]
    od = [i for i in iss if i.due_at and i.due_at < m.utcnow()]
    lines = [f"{len(iss)} issue{'s' if len(iss) != 1 else ''} remain unresolved{f', {len(od)} past due' if od else ''}:"]
    for i in iss[:7]:
        ref = c.cite("I", i.id, f"{i.ref} {i.title}", f"/issues/{i.id}", status=i.status, priority=i.priority)
        lines.append(f"• {i.ref} {i.title} — {i.priority}, {i.status.replace('_', ' ')}"
                     f"{', unassigned' if not i.assignee_user_id else ''} {ref}")
    return lines


def h_compare(c: Ctx, p: dict) -> list[str]:
    if c.scope.insight_scope not in ("institution", "division", "department"):
        return ["Department comparison isn't part of your role. I can summarise your own classes and queries instead."]
    rows = intel.department_overview(c.db, c.scope, p["days"])
    if p["departments"]:
        rows = [r for r in rows if r["code"] in p["departments"]] or rows
    if len(rows) < 2:
        return ["Your scope covers a single department, so there is nothing to compare. Here is its overview:"] + h_overview(c, p)
    mx = {r["department"]: r for r in intel.concern_matrix(c.db, c.scope, p["days"])}
    lines = [f"Comparison of {len(rows)} departments over the last {p['days']} days (student concern messages, "
             f"pending queries, open issues, active signals):"]
    for r in sorted(rows, key=lambda r: -r["concerns"]):
        top = sorted(((k, v) for k, v in mx.get(r["code"], {}).items() if k not in ("department", "total")),
                     key=lambda kv: -kv[1])[:2]
        ref = c.cite("D", r["id"], r["name"], f"/departments/{r['code']}", **{k: r[k] for k in (
            "concerns", "pending_queries", "open_issues", "signals")})
        chg = f" ({'+' if (r['concern_change'] or 0) >= 0 else ''}{r['concern_change']}% vs prior)" if r["concern_change"] is not None else ""
        lines.append(f"• {r['code']}: {r['concerns']} concerns{chg}, {r['pending_queries']} pending queries, "
                     f"{r['open_issues']} open issues, {r['signals']} signals"
                     + (f" — mostly {', '.join(CATEGORY_LABELS[k].lower() for k, _ in top)}" if top else "") + f" {ref}")
    return lines


def h_urgent(c: Ctx, p: dict) -> list[str]:
    lines = ["Items that may need prompt attention:"]
    n = 0
    for i in intel.issues(c.db, c.scope, status=intel.OPEN_ISSUE):
        if i.priority in ("critical", "high") or (i.due_at and i.due_at < m.utcnow()):
            ref = c.cite("I", i.id, f"{i.ref} {i.title}", f"/issues/{i.id}", priority=i.priority, status=i.status)
            lines.append(f"• Issue {i.ref}: {i.title} ({i.priority}{', overdue' if i.due_at and i.due_at < m.utcnow() else ''}) {ref}")
            n += 1
        if n >= 4:
            break
    for sg in intel.signals(c.db, c.scope, state=["detected", "under_review"]):
        if sg.impact == "high" and sg.trend in ("rising", "new"):
            ref = c.cite("S", sg.id, sg.title, f"/signals/{sg.id}", confidence=sg.confidence)
            lines.append(f"• Rising signal: {sg.title} {ref}")
            n += 1
    if c.scope.can("view_own_queries"):
        stale = [q for q in intel.queries(c.db, c.scope, status=["pending"], mine_only=True)
                 if q.asked_at < m.utcnow() - timedelta(days=3)]
        if stale:
            lines.append(f"• {len(stale)} of your student queries have been pending for over 3 days.")
            n += 1
    if c.scope.can("view_security_conduct") or c.scope.can("view_security_scam"):
        inc = [x for x in intel.incidents(c.db, c.scope, status=["flagged"]) if x.severity == "high"]
        if inc:
            lines.append(f"• {len(inc)} high-severity potential security/conduct flag(s) awaiting human review in "
                         "Security Intelligence.")
            n += 1
    return lines if n else ["Nothing in your scope is currently flagged as urgent."]


def h_overview(c: Ctx, p: dict) -> list[str]:
    s = c.scope
    lines = []
    if s.insight_scope in ("institution", "division", "department"):
        start = m.utcnow() - timedelta(days=p["days"])
        act = intel.weekly_activity(c.db, s, weeks=max(1, min(8, p["days"] // 7 or 1)))
        msgs = sum(w["messages"] for w in act)
        sigs = [x for x in intel.signals(c.db, s, state=["detected", "under_review", "verified"])
                if x.last_seen >= start]
        iss = intel.issues(c.db, s, status=intel.OPEN_ISSUE)
        newi = [i for i in intel.issues(c.db, s) if i.created_at >= start]
        qs = intel.query_summary(c.db, s, p["days"])
        period = "today" if p["days"] == 1 else f"in the last {p['days']} days"
        lines.append(f"Overview {_where(s)} {period}: {msgs if p['days'] >= 7 else 'recent'} analysed messages, "
                     f"{len(sigs)} active recurring concerns, {len(newi)} new issues, {len(iss)} open in total, and "
                     f"{qs['pending'] + qs['follow_up']} student queries that may need a response.")
        for sg in sigs[:3]:
            ref = c.cite("S", sg.id, sg.title, f"/signals/{sg.id}", occurrences=sg.occurrences)
            lines.append(f"• {sg.title} ({sg.occurrences} messages, {sg.trend}) {ref}")
        for i in iss[:2]:
            ref = c.cite("I", i.id, f"{i.ref} {i.title}", f"/issues/{i.id}", status=i.status)
            lines.append(f"• Open: {i.ref} {i.title} ({i.status.replace('_', ' ')}) {ref}")
    else:
        lines += h_pending(c, p)
        mine = intel.issues(c.db, s, status=intel.OPEN_ISSUE, assigned_to_me=True)
        if mine:
            lines.append(f"You also have {len(mine)} open issue(s) assigned:")
            for i in mine[:3]:
                lines.append(f"• {i.ref} {i.title} {c.cite('I', i.id, i.title, f'/issues/{i.id}')}")
    return lines


def h_faq(c: Ctx, p: dict) -> list[str]:
    mine = c.scope.insight_scope not in ("institution", "division", "department")
    summ = intel.query_summary(c.db, c.scope, days=60, mine_only=mine)
    if not summ["faqs"]:
        return ["I don't see repeated questions in your scope right now."]
    lines = ["Questions students ask repeatedly:"]
    for f in summ["faqs"][:5]:
        lines.append(f"• {f['subject'] or 'General'}: asked {f['count']} times ({f['open']} still open)"
                     + (f" — e.g. “{f['example']}”" if f["example"] else ""))
    lines.append("A single clarification post in the class channel often resolves a repeated question.")
    return lines


def h_security(c: Ctx, p: dict) -> list[str]:
    if not (c.scope.can("view_security_conduct") or c.scope.can("view_security_scam")):
        return ["Security and conduct intelligence is restricted and not part of your role. If you are worried "
                "about a student's safety, please contact the Student Welfare Office directly."]
    inc = intel.incidents(c.db, c.scope, status=["flagged", "under_review"])
    if not inc:
        return ["No potential security or conduct flags are awaiting review in your scope."]
    lines = [f"{len(inc)} potential flag(s) await human review (none are confirmed findings):"]
    for x in inc[:6]:
        lines.append(f"• {x.kind.replace('_', ' ').capitalize()} — {x.severity} severity, confidence {x.confidence:.0%}, "
                     f"{x.status.replace('_', ' ')} (Security Intelligence #{x.id})")
    lines.append("NexSight never accuses or acts on individuals; every flag requires review by an authorised person.")
    return lines


def h_report(c: Ctx, p: dict) -> list[str]:
    kind = "weekly" if p["days"] <= 7 else "monthly"
    lines = [f"Here is a {kind} summary from your authorised data. A full report with PDF/CSV export is "
             f"available under Reports → {'Weekly departmental' if kind == 'weekly' else 'Monthly institutional'}."]
    return lines + h_overview(c, {**p, "days": 7 if kind == "weekly" else 30})[0:] + h_unresolved(c, p)[:4]


def semantic_search(c: Ctx, question: str, limit: int = 6) -> list[str]:
    vec = embed_texts([question])[0]
    ids = list(c.scope.raw_conversation_ids)
    hits: list[tuple[m.Message, float]] = []
    if ids:
        if c.db.bind.dialect.name == "postgresql":
            rows = c.db.execute(sql_text(
                "SELECT id, 1 - (embedding <=> CAST(:v AS vector)) AS sim FROM messages "
                "WHERE conversation_id = ANY(:ids) AND embedding IS NOT NULL AND deleted = false AND redacted = false "
                "ORDER BY embedding <=> CAST(:v AS vector) LIMIT :n"),
                {"v": str(vec), "ids": ids, "n": limit * 2}).all()
            msgs = {x.id: x for x in c.db.scalars(select(m.Message).where(m.Message.id.in_([r[0] for r in rows]))
                                                  .options(selectinload(m.Message.conversation)))}
            hits = [(msgs[r[0]], float(r[1])) for r in rows]
        else:
            cand = c.db.scalars(select(m.Message).where(m.Message.conversation_id.in_(ids))).all()
            hits = sorted(((x, cosine(vec, x.embedding)) for x in cand if x.embedding), key=lambda t: -t[1])[:limit * 2]
    hits = [h for h in hits if h[1] >= 0.18][:limit]
    sig_hits = []
    for sg in intel.signals(c.db, c.scope):
        if sg.centroid is not None:
            sim = cosine(vec, sg.centroid)
            if sim >= 0.2:
                sig_hits.append((sg, sim))
    sig_hits.sort(key=lambda t: -t[1])
    if not hits and not sig_hits:
        return ["I couldn't find anything in your authorised data that matches that question. Try asking about "
                "concerns, pending student queries, unresolved issues or a department."]
    lines = ["Here is what I found in records you are authorised to see:"]
    for sg, sim in sig_hits[:2]:
        lines.append(f"• Pattern: {sg.title} ({sg.occurrences} messages) "
                     + c.cite("S", sg.id, sg.title, f"/signals/{sg.id}", occurrences=sg.occurrences))
    for msg, sim in hits:
        flagged = detect_injection(msg.body_text)
        t = excerpt(msg.body_text, 110)
        ref = c.cite("M", msg.id, t, f"/conversations/{msg.conversation_id}?m={msg.id}", text=msg.body_text,
                     sender=msg.sender_name, conversation=msg.conversation.name, injection_flag=flagged,
                     date=msg.created_at.strftime("%d %b"))
        lines.append(f"• {msg.created_at:%d %b}, {msg.conversation.name} — “{t}”"
                     f"{' (contains instruction-like text; treated as data)' if flagged else ''} {ref}")
    return lines


HANDLERS = {"pending_queries": h_pending, "concerns": h_concerns, "unresolved": h_unresolved, "compare": h_compare,
            "urgent": h_urgent, "overview": h_overview, "faq": h_faq, "security": h_security, "report": h_report,
            "increasing": lambda c, p: h_concerns(c, p, rising_only=True)}

SUGGESTIONS = {
    "institution": ["Give me an overview of institutional concerns", "Compare the departments this month",
                    "Which issues remain unresolved?", "What concerns are increasing?"],
    "division": ["Compare the academic concerns across my assigned departments", "What concerns are increasing?",
                 "Which issues remain unresolved?", "Summarise this week's important conversations"],
    "department": ["What are the biggest concerns in my department this week?", "What are students repeatedly discussing?",
                   "Which questions have been unanswered for several days?", "Which matters require immediate attention?"],
    "self": ["Which student questions still need my attention?", "What are students repeatedly asking?",
             "Which questions have been unanswered for several days?", "What happened today?"],
}


def answer(db: Session, scope: AccessScope, question: str) -> dict:
    question = question.strip()[:1000]
    p = parse(question)
    c = Ctx(db, scope)
    if not scope.can("use_assistant"):
        return {"answer": "NexSight AI is not enabled for your role.", "citations": [], "intent": "denied"}
    handler = HANDLERS.get(p["intent"])
    lines = handler(c, p) if handler else semantic_search(c, question)
    if p["departments"] and scope.department_ids is not None:
        outside = [d for d in p["departments"] if not any(c.depts.get(x) == d for x in scope.department_ids)]
        if outside and scope.insight_scope != "institution":
            lines.insert(0, f"Note: {', '.join(outside)} is outside your authorised scope, so it is not included.")
    draft = "\n".join(lines)
    engine = "local-intelligence"
    final = draft
    role = scope.primary_role.name if scope.primary_role else "staff"
    if c.records:
        from ..services.personal import profile_of, profile_summary
        about = profile_summary(profile_of(db, scope.user.id))
        persona = f"{role}; scope: {_scope_label(scope, c.depts)}"
        if about:  # self-described; context for tone and relevance only, never a source of authority or facts
            persona += f". Self-described profile (unverified): {about}"
        out = llm.complete(question, c.records, draft, persona)
        if out:
            final = llm.strip_unknown_citations(out, {r["cid"] for r in c.records})
            engine = "llm"
    used = set(re.findall(r"\[([SIQMD]\d+)\]", final))
    return {"answer": final, "intent": p["intent"], "parsed": p, "engine": engine,
            "scope": _scope_label(scope, c.depts),
            "citations": [{k: v for k, v in r.items() if k in ("cid", "type", "title", "path")}
                          for r in c.records if r["cid"] in used],
            "suggestions": SUGGESTIONS.get(scope.insight_scope if scope.insight_scope in SUGGESTIONS else "self")}
