"""Scoped intelligence queries shared by dashboards, analytics, NexSight AI and reports.
Every function takes an AccessScope and applies it inside the SQL query."""
from __future__ import annotations
from collections import Counter, defaultdict
from datetime import timedelta
from statistics import median
from sqlalchemy import select, func, and_, or_, true, false, case
from sqlalchemy.orm import Session, selectinload
from ..core import models as m
from ..core.access import AccessScope
from ..ai.classifier import CATEGORY_LABELS
from ..ai.text import excerpt

CONCERN_CATS = ["academic_question", "examination", "assignment", "timetable", "faculty_concern", "student_welfare",
                "infrastructure", "administrative", "communication_gap"]
OPEN_ISSUE = ["new", "awaiting_verification", "verified", "assigned", "in_progress"]


def since(days: int):
    return m.utcnow() - timedelta(days=days)


def analytic_conv_clause(scope: AccessScope):
    """Which conversations contribute to *aggregate* analytics for this user."""
    if scope.insight_scope == "institution":
        return true()
    if scope.insight_scope in ("division", "department"):
        return scope.dept_clause(m.Conversation.department_id)
    if scope.teaching_conversation_ids:
        return m.Conversation.id.in_(scope.teaching_conversation_ids)
    return false()


# ------------------------------------------------------------------ serialisation
def message_ref(scope: AccessScope, msg: m.Message, depts: dict[int, str] | None = None) -> dict:
    conv = msg.conversation
    base = {"id": msg.id, "created_at": msg.created_at.isoformat(), "conversation_id": conv.id,
            "conversation_kind": conv.kind, "department": (depts or {}).get(conv.department_id) if depts else None,
            "is_demo": msg.is_demo}
    if scope.can_read_message(conv.id) and not msg.redacted:
        ins = msg.insight
        return {**base, "visible": True, "conversation": conv.name, "sender": msg.sender_name,
                "sender_type": msg.sender_type, "text": msg.body_text, "web_url": msg.web_url,
                "category": ins.category if ins else None, "injection_flag": bool(ins and ins.injection_flag)}
    reason = ("retention policy removed the text" if msg.redacted else
              "insights-only source" if conv.policy == "insights_only" else
              "you are not authorised to read this conversation")
    return {**base, "visible": False, "conversation": f"{conv.kind.replace('_', ' ')} (restricted)",
            "reason": reason}


def dept_map(db: Session) -> dict[int, str]:
    return {d.id: d.code for d in db.scalars(select(m.Department))}


def query_row(scope: AccessScope, q: m.StudentQuery, depts: dict[int, str]) -> dict:
    visible = scope.can_read_message(q.conversation_id)
    age_h = (m.utcnow() - q.asked_at).total_seconds() / 3600
    return {"id": q.id, "message_id": q.message_id, "conversation_id": q.conversation_id, "status": q.status, "ai_state": q.ai_state,
            "subject": q.subject, "category": q.category, "category_label": CATEGORY_LABELS.get(q.category, q.category),
            "department": depts.get(q.department_id), "asked_at": q.asked_at.isoformat(), "age_hours": round(age_h, 1),
            "first_response_at": q.first_response_at.isoformat() if q.first_response_at else None,
            "assignee": q.assignee.display_name if q.assignee else None, "assignee_id": q.assignee_user_id,
            "faq_key": q.faq_key, "conversation": q.conversation.name if visible else "restricted conversation",
            "conversation_kind": q.conversation.kind, "class_label": q.conversation.class_label,
            "text": q.question_text if visible else None, "visible": visible,
            "student": q.message.sender_name if visible else None, "web_url": q.message.web_url if visible else None,
            "status_set_by_human": q.status_set_by is not None, "is_demo": q.message.is_demo}


def signal_row(s: m.Signal, depts: dict[int, str]) -> dict:
    return {"id": s.id, "title": s.title, "description": s.description, "category": s.category,
            "category_label": CATEGORY_LABELS.get(s.category, s.category), "department": depts.get(s.department_id),
            "departments": [depts.get(d) for d in s.department_ids], "occurrences": s.occurrences,
            "distinct_conversations": s.distinct_conversations, "distinct_senders": s.distinct_senders,
            "first_seen": s.first_seen.isoformat(), "last_seen": s.last_seen.isoformat(), "confidence": s.confidence,
            "impact": s.impact, "trend": s.trend, "weekly_counts": s.weekly_counts, "state": s.state,
            "suggested_action": s.suggested_action, "keywords": s.keywords, "issue_id": s.issue_id,
            "review_note": s.review_note}


def issue_row(i: m.Issue, depts: dict[int, str]) -> dict:
    return {"id": i.id, "ref": i.ref, "title": i.title, "description": i.description, "category": i.category,
            "category_label": CATEGORY_LABELS.get(i.category, i.category), "department": depts.get(i.department_id),
            "department_id": i.department_id, "priority": i.priority, "status": i.status,
            "assignee": i.assignee.display_name if i.assignee else None, "assignee_id": i.assignee_user_id,
            "source": i.source, "created_at": i.created_at.isoformat(), "updated_at": i.updated_at.isoformat(),
            "due_at": i.due_at.isoformat() if i.due_at else None, "escalation_level": i.escalation_level,
            "resolution_notes": i.resolution_notes, "is_demo": i.is_demo,
            "overdue": bool(i.due_at and i.due_at < m.utcnow() and i.status in OPEN_ISSUE)}


# ------------------------------------------------------------------ queries
def queries(db: Session, scope: AccessScope, status: list[str] | None = None, days: int | None = None,
            subject: str | None = None, mine_only: bool = False, department: str | None = None,
            limit: int = 500) -> list[m.StudentQuery]:
    q = select(m.StudentQuery).where(scope.query_clause()).options(
        selectinload(m.StudentQuery.message), selectinload(m.StudentQuery.conversation),
        selectinload(m.StudentQuery.assignee))
    if mine_only:
        q = q.where(or_(m.StudentQuery.assignee_user_id == scope.user.id,
                        m.StudentQuery.conversation_id.in_(scope.teaching_conversation_ids or [-1])))
    if status:
        q = q.where(m.StudentQuery.status.in_(status))
    if days:
        q = q.where(m.StudentQuery.asked_at >= since(days))
    if subject:
        q = q.where(m.StudentQuery.subject == subject)
    if department:
        q = q.join(m.Department, m.Department.id == m.StudentQuery.department_id).where(m.Department.code == department)
    return db.scalars(q.order_by(m.StudentQuery.asked_at).limit(limit)).all()


def query_summary(db: Session, scope: AccessScope, days: int = 30, mine_only: bool = False) -> dict:
    allq = queries(db, scope, days=days, mine_only=mine_only, limit=5000)
    pending = [q for q in allq if q.status in ("pending", "follow_up")]
    by_subject = Counter(q.subject or "Unspecified" for q in pending)
    by_cat = Counter(CATEGORY_LABELS.get(q.category, q.category) for q in pending)
    now = m.utcnow()
    ages = {"< 24h": 0, "1–3 days": 0, "3–7 days": 0, "> 7 days": 0}
    for q in pending:
        h = (now - q.asked_at).total_seconds() / 3600
        ages["< 24h" if h < 24 else "1–3 days" if h < 72 else "3–7 days" if h < 168 else "> 7 days"] += 1
    resp = [(q.first_response_at - q.asked_at).total_seconds() / 3600 for q in allq if q.first_response_at]
    weekly = []
    for w in range(7, -1, -1):
        lo, hi = now - timedelta(days=7 * (w + 1)), now - timedelta(days=7 * w)
        wk = [q for q in allq if lo <= q.asked_at < hi]
        r = [(q.first_response_at - q.asked_at).total_seconds() / 3600 for q in wk if q.first_response_at]
        weekly.append({"week": hi.strftime("%d %b"), "asked": len(wk), "responded": len(r),
                       "median_response_h": round(median(r), 1) if r else None})
    faq = Counter(q.faq_key for q in allq if q.faq_key)
    faqs = []
    for key, n in faq.most_common(6):
        rep = next(q for q in allq if q.faq_key == key)
        faqs.append({"key": key, "count": n, "subject": rep.subject,
                     "example": excerpt(rep.question_text, 140) if scope.can_read_message(rep.conversation_id) else None,
                     "open": sum(1 for q in allq if q.faq_key == key and q.status in ("pending", "follow_up"))})
    return {"total": len(allq), "pending": sum(1 for q in allq if q.status == "pending"),
            "follow_up": sum(1 for q in allq if q.status == "follow_up"),
            "answered": sum(1 for q in allq if q.status == "answered"),
            "resolved": sum(1 for q in allq if q.status == "resolved"),
            "by_subject": [{"name": k, "value": v} for k, v in by_subject.most_common()],
            "by_category": [{"name": k, "value": v} for k, v in by_cat.most_common()],
            "age_buckets": [{"name": k, "value": v} for k, v in ages.items()],
            "median_response_h": round(median(resp), 1) if resp else None, "weekly": weekly, "faqs": faqs,
            "oldest_pending_h": round(max(((now - q.asked_at).total_seconds() / 3600 for q in pending), default=0), 1)}


def daily_summary_sentence(summary: dict, mine: bool = True) -> str:
    n = summary["pending"] + summary["follow_up"]
    if n == 0:
        return "No student queries currently appear to need your attention."
    subj = summary["by_subject"][:3]
    if len(subj) == 1 and subj[0]["value"] == n:
        parts = [f"All {'of them relate' if n > 1 else 'of it relates'} to {subj[0]['name']}"]
    else:
        parts = [f"{v} relate{'s' if v == 1 else ''} to {k}" for k, v in [(x["name"], x["value"]) for x in subj]]
    s = (f"You have {n} student quer{'y' if n == 1 else 'ies'} that may require attention"
         if mine else f"{n} student queries in scope may require attention")
    s += (". " + (", ".join(parts[:-1]) + " and " + parts[-1] if len(parts) > 1 else parts[0]) + ".") if parts else "."
    s = s.replace("All of it relates", "It relates")
    if summary["follow_up"]:
        s += f" {summary['follow_up']} {'is' if summary['follow_up'] == 1 else 'are'} marked for follow-up."
    return s


# ------------------------------------------------------------------ signals / issues / incidents
def signals(db: Session, scope: AccessScope, state: list[str] | None = None, category: str | None = None,
            department: str | None = None, days: int | None = None) -> list[m.Signal]:
    q = select(m.Signal).where(scope.signal_clause())
    if state:
        q = q.where(m.Signal.state.in_(state))
    if category:
        q = q.where(m.Signal.category == category)
    if department:
        q = q.join(m.Department, m.Department.id == m.Signal.department_id).where(m.Department.code == department)
    if days:
        q = q.where(m.Signal.last_seen >= since(days))
    rank = case((m.Signal.impact == "high", 0), (m.Signal.impact == "medium", 1), else_=2)
    return db.scalars(q.order_by(rank, m.Signal.occurrences.desc())).all()


def issues(db: Session, scope: AccessScope, status: list[str] | None = None, department: str | None = None,
           category: str | None = None, assigned_to_me: bool = False, priority: str | None = None) -> list[m.Issue]:
    q = select(m.Issue).where(scope.issue_clause()).options(selectinload(m.Issue.assignee))
    if status:
        q = q.where(m.Issue.status.in_(status))
    if department:
        q = q.join(m.Department, m.Department.id == m.Issue.department_id).where(m.Department.code == department)
    if category:
        q = q.where(m.Issue.category == category)
    if priority:
        q = q.where(m.Issue.priority == priority)
    if assigned_to_me:
        q = q.where(m.Issue.assignee_user_id == scope.user.id)
    prio = case((m.Issue.priority == "critical", 0), (m.Issue.priority == "high", 1),
                (m.Issue.priority == "medium", 2), else_=3)
    return db.scalars(q.order_by(prio, m.Issue.created_at.desc())).all()


def incidents(db: Session, scope: AccessScope, status: list[str] | None = None) -> list[m.SecurityIncident]:
    q = select(m.SecurityIncident).where(scope.incident_clause())
    if status:
        q = q.where(m.SecurityIncident.status.in_(status))
    sev = case((m.SecurityIncident.severity == "high", 0), (m.SecurityIncident.severity == "medium", 1), else_=2)
    return db.scalars(q.order_by(sev, m.SecurityIncident.created_at.desc())).all()


# ------------------------------------------------------------------ aggregates
def concern_matrix(db: Session, scope: AccessScope, days: int = 30, category: str | None = None) -> list[dict]:
    q = (select(m.Department.code, m.MessageInsight.category, func.count())
         .select_from(m.MessageInsight).join(m.Message).join(m.Conversation)
         .join(m.Department, m.Department.id == m.Conversation.department_id)
         .where(analytic_conv_clause(scope), m.Message.created_at >= since(days),
                m.MessageInsight.category.in_(CONCERN_CATS), m.Message.sender_type == "student")
         .group_by(m.Department.code, m.MessageInsight.category))
    if category:
        q = q.where(m.MessageInsight.category == category)
    rows = db.execute(q).all()
    out: dict[str, dict] = defaultdict(lambda: {"total": 0})
    for code, cat, n in rows:
        out[code][cat] = n
        out[code]["total"] += n
    return [{"department": k, **v} for k, v in sorted(out.items(), key=lambda kv: -kv[1]["total"])]


def department_overview(db: Session, scope: AccessScope, days: int = 30) -> list[dict]:
    depts = db.scalars(select(m.Department).where(scope.dept_clause(m.Department.id)).order_by(m.Department.code)).all()
    if scope.insight_scope not in ("institution", "division", "department"):
        return []
    s = since(days)
    msg_counts = dict(db.execute(select(m.Conversation.department_id, func.count(m.Message.id)).join(m.Message)
                                 .where(m.Message.created_at >= s).group_by(m.Conversation.department_id)).all())
    concern = dict(db.execute(select(m.Conversation.department_id, func.count(m.Message.id)).join(m.Message)
                              .join(m.MessageInsight).where(m.Message.created_at >= s,
                                                            m.MessageInsight.category.in_(CONCERN_CATS),
                                                            m.Message.sender_type == "student")
                              .group_by(m.Conversation.department_id)).all())
    pend = dict(db.execute(select(m.StudentQuery.department_id, func.count()).where(
        m.StudentQuery.status.in_(["pending", "follow_up"])).group_by(m.StudentQuery.department_id)).all())
    stale = dict(db.execute(select(m.StudentQuery.department_id, func.count()).where(
        m.StudentQuery.status == "pending", m.StudentQuery.asked_at < m.utcnow() - timedelta(days=3))
        .group_by(m.StudentQuery.department_id)).all())
    iss = dict(db.execute(select(m.Issue.department_id, func.count()).where(m.Issue.status.in_(OPEN_ISSUE))
                          .group_by(m.Issue.department_id)).all())
    sig = defaultdict(lambda: [0, 0])
    for s_ in db.scalars(select(m.Signal).where(m.Signal.state.in_(["detected", "under_review", "verified"]))):
        for d in s_.department_ids:
            sig[d][0] += 1
            sig[d][1] += 1 if s_.impact == "high" else 0
    out = []
    for d in depts:
        prev = db.scalar(select(func.count(m.Message.id)).join(m.Conversation).join(m.MessageInsight).where(
            m.Conversation.department_id == d.id, m.Message.created_at >= since(days * 2), m.Message.created_at < s,
            m.MessageInsight.category.in_(CONCERN_CATS), m.Message.sender_type == "student")) or 0
        cur = concern.get(d.id, 0)
        out.append({"id": d.id, "code": d.code, "name": d.name, "division": d.division.name if d.division else None,
                    "messages": msg_counts.get(d.id, 0), "concerns": cur, "concerns_prev": prev,
                    # percentages on tiny bases mislead; below 5 prior records report absolute counts only
                    "concern_change": round((cur - prev) / prev * 100) if prev >= 5 else None,
                    "pending_queries": pend.get(d.id, 0), "stale_queries": stale.get(d.id, 0),
                    "open_issues": iss.get(d.id, 0), "signals": sig[d.id][0], "high_signals": sig[d.id][1]})
    return out


def weekly_activity(db: Session, scope: AccessScope, weeks: int = 8, department: str | None = None) -> list[dict]:
    now = m.utcnow()
    start = now - timedelta(days=7 * weeks)
    q = (select(m.Message.created_at, m.MessageInsight.category, m.Message.sender_type)
         .join(m.Conversation).outerjoin(m.MessageInsight)
         .where(analytic_conv_clause(scope), m.Message.created_at >= start))
    if department:
        q = q.join(m.Department, m.Department.id == m.Conversation.department_id).where(m.Department.code == department)
    rows = db.execute(q).all()
    buckets = [{"week": (now - timedelta(days=7 * w)).strftime("%d %b"), "messages": 0, "concerns": 0,
                "questions": 0} for w in range(weeks - 1, -1, -1)]
    qs = select(m.StudentQuery.asked_at).join(m.Conversation, m.Conversation.id == m.StudentQuery.conversation_id).where(
        analytic_conv_clause(scope), m.StudentQuery.asked_at >= start)
    for (t,) in db.execute(qs).all():
        idx = weeks - 1 - int((now - t).days // 7)
        if 0 <= idx < weeks:
            buckets[idx]["questions"] += 1
    for t, cat, stype in rows:
        idx = weeks - 1 - int((now - t).days // 7)
        if 0 <= idx < weeks:
            buckets[idx]["messages"] += 1
            if cat in CONCERN_CATS and stype == "student":
                buckets[idx]["concerns"] += 1
    return buckets


def issue_flow(db: Session, scope: AccessScope, weeks: int = 8) -> list[dict]:
    now = m.utcnow()
    allis = issues(db, scope)
    out = []
    for w in range(weeks - 1, -1, -1):
        end = now - timedelta(days=7 * w)
        out.append({"week": end.strftime("%d %b"),
                    "opened": sum(1 for i in allis if end - timedelta(days=7) <= i.created_at < end),
                    "resolved": sum(1 for i in allis if i.resolved_at and end - timedelta(days=7) <= i.resolved_at < end),
                    "open_at_end": sum(1 for i in allis if i.created_at < end and (not i.resolved_at or i.resolved_at >= end))})
    return out


def class_breakdown(db: Session, scope: AccessScope, days: int = 30) -> list[dict]:
    rows = db.execute(select(m.Conversation.class_label, m.MessageInsight.category, func.count())
                      .select_from(m.MessageInsight).join(m.Message).join(m.Conversation)
                      .where(analytic_conv_clause(scope), m.Conversation.class_label.isnot(None),
                             m.Message.created_at >= since(days), m.Message.sender_type == "student",
                             m.MessageInsight.category.in_(CONCERN_CATS))
                      .group_by(m.Conversation.class_label, m.MessageInsight.category)).all()
    out: dict[str, dict] = defaultdict(lambda: {"total": 0})
    for label, cat, n in rows:
        out[label][cat] = n
        out[label]["total"] += n
    pend = db.execute(select(m.Conversation.class_label, func.count()).select_from(m.StudentQuery)
                      .join(m.Conversation, m.Conversation.id == m.StudentQuery.conversation_id)
                      .where(scope.query_clause(), m.StudentQuery.status.in_(["pending", "follow_up"]))
                      .group_by(m.Conversation.class_label)).all()
    for label, n in pend:
        if label:
            out[label]["pending_queries"] = n
    return [{"class": k, **v} for k, v in sorted(out.items(), key=lambda kv: -kv[1]["total"])]


def faculty_response_patterns(db: Session, scope: AccessScope, days: int = 30) -> list[dict]:
    """Descriptive only. Response time depends on many factors (timetables, leave, channel choice); NexSight never
    interprets a delay as negligence."""
    qs = queries(db, scope, days=days, limit=5000)
    by: dict[str, list] = defaultdict(list)
    for q in qs:
        if q.assignee:
            by[q.assignee.display_name].append(q)
    out = []
    for name, lst in by.items():
        r = [(q.first_response_at - q.asked_at).total_seconds() / 3600 for q in lst if q.first_response_at]
        out.append({"name": name, "queries": len(lst), "responded": len(r),
                    "open": sum(1 for q in lst if q.status in ("pending", "follow_up")),
                    "median_response_h": round(median(r), 1) if r else None})
    return sorted(out, key=lambda x: -x["open"])


def category_distribution(db: Session, scope: AccessScope, days: int = 30, department: str | None = None) -> list[dict]:
    q = (select(m.MessageInsight.category, func.count()).select_from(m.MessageInsight).join(m.Message)
         .join(m.Conversation).where(analytic_conv_clause(scope), m.Message.created_at >= since(days),
                                     m.MessageInsight.category.in_(CONCERN_CATS), m.Message.sender_type == "student")
         .group_by(m.MessageInsight.category))
    if department:
        q = q.join(m.Department, m.Department.id == m.Conversation.department_id).where(m.Department.code == department)
    return [{"category": c, "label": CATEGORY_LABELS[c], "value": n}
            for c, n in sorted(db.execute(q).all(), key=lambda r: -r[1])]
