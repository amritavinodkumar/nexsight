"""NexSight intelligence pipeline.

process_pending(db) is idempotent and incremental:
  1. classify + embed messages that are new or edited since last processing      (MessageInsight, Message.embedding)
  2. re-evaluate answer state for questions in conversations that changed           (MessageInsight.answer_state)
  3. upsert student queries (teacher-set status is never overwritten)               (StudentQuery)
  4. group similar questions into FAQ clusters                                       (StudentQuery.faq_key)
  5. recurring-concern detection -> Silent Signals (detected patterns, not incidents) (Signal, SignalEvidence)
  6. conduct + scam aggregation -> potential incidents for human review            (SecurityIncident)
  7. high-impact, high-confidence signals -> "Newly Identified" issues (AI-proposed)  (Issue)
  8. notifications to the people whose scope covers each new record
"""
from __future__ import annotations
import math, re, uuid
from collections import Counter, defaultdict
from datetime import timedelta
from sqlalchemy import select, or_, func
from sqlalchemy.orm import Session, selectinload
from ..core import models as m
from .classifier import MsgContext, classify, answer_state, CATEGORY_LABELS
from .embeddings import embed_texts, cosine
from .safety import conduct_analysis, scam_analysis, detect_injection
from .text import tokens, content_bigrams, excerpt, has_problem_language
from ..core.config import get_settings

ENGINE = "local-v1"
SIGNAL_CATS = {"infrastructure", "administrative", "timetable", "examination", "assignment", "faculty_concern",
               "student_welfare", "communication_gap", "academic_question"}
QUERY_CATS = {"academic_question", "assignment", "examination", "timetable", "administrative", "communication_gap",
              "urgent", "general"}
COMPAT = {frozenset({"infrastructure", "faculty_concern"}), frozenset({"timetable", "communication_gap"}),
          frozenset({"assignment", "communication_gap"}), frozenset({"administrative", "assignment"}),
          frozenset({"examination", "communication_gap"}), frozenset({"administrative", "communication_gap"})}
SIM_THRESHOLD = 0.34
DISPLAY = {"notworking": "not working", "aircon": "AC", "wifi": "Wi-Fi", "dbms": "DBMS", "sql": "SQL",
           "url": "link", "timetable": "timetable"}
GENERIC = {"sir", "mam", "class", "anyone", "know", "please", "also", "one", "today", "week", "since", "days",
           "still", "again", "same", "time", "students", "student", "everyone", "issue", "problem", "plz", "kindly",
           "doubt", "question", "help", "notworking", "working", "feeling", "really", "honestly", "anyone",
           "sure", "need", "every", "whole"}
TITLE = {
    "infrastructure": "Recurring infrastructure reports: {kp}",
    "academic_question": "Repeated unanswered questions: {kp}",
    "assignment": "Repeated assignment confusion: {kp}",
    "examination": "Recurring examination concern: {kp}",
    "timetable": "Timetable conflict reported repeatedly: {kp}",
    "administrative": "Recurring administrative concern: {kp}",
    "communication_gap": "Communication gap: {kp}",
    "faculty_concern": "Unresolved faculty concern: {kp}",
    "student_welfare": "Possible wellbeing concern (stress/workload): {kp}",
}
ACTION = {
    "infrastructure": "Ask the department's lab/estate in-charge to physically verify the reported equipment and log a maintenance ticket; acknowledge the reports in the affected channels.",
    "academic_question": "Consider a short clarification post or revision session covering this topic; the repeated questions suggest a common gap.",
    "assignment": "Post one authoritative clarification (deadline, format, submission location) in each affected class channel.",
    "examination": "Confirm the examination details with the exam cell and publish a single consolidated announcement.",
    "timetable": "Ask the academic coordinator to verify the timetable entries involved and publish the corrected schedule.",
    "administrative": "Route to the administrative office for verification and publish the process/timeline students should follow.",
    "communication_gap": "Identify the authoritative source for this information and publish one consistent update to all affected groups.",
    "faculty_concern": "Discuss in the next department meeting; record an owner and a target date for the unresolved item.",
    "student_welfare": "Share with the student welfare officer for a sensitive, human-led review. Do not act on individuals based on this pattern alone.",
}
CAT_WEIGHT = {"student_welfare": 1.4, "infrastructure": 1.0, "examination": 1.1, "communication_gap": 1.0,
              "faculty_concern": 1.0, "timetable": 0.9, "administrative": 0.9, "assignment": 0.8,
              "academic_question": 0.7}


def now():
    return m.utcnow()


# ====================================================================== step 1
def _sender_roles(db: Session) -> dict[int, set[str]]:
    rows = db.execute(select(m.UserRole.user_id, m.Role.key).join(m.Role)).all()
    out: dict[int, set[str]] = defaultdict(set)
    for uid, key in rows:
        out[uid].add(key)
    return out


def classify_messages(db: Session, msgs: list[m.Message]) -> None:
    if not msgs:
        return
    roles = _sender_roles(db)
    inst_domains = {d.strip().lower() for d in get_settings().institution_email_domains.split(",")}
    parents = {p.id: p for p in db.scalars(select(m.Message).where(
        m.Message.id.in_({x.parent_id for x in msgs if x.parent_id})))}
    vecs = embed_texts([x.body_text or "" for x in msgs])
    for msg, vec in zip(msgs, vecs):
        conv = msg.conversation
        text = msg.body_text or ""
        cls = classify(MsgContext(text=text, sender_type=msg.sender_type, audience=conv.audience,
                                  conv_subject=conv.subject, is_reply=msg.parent_id is not None))
        parent = parents.get(msg.parent_id)
        conduct = conduct_analysis(text, bool(msg.mentions),
                                   bool(parent and parent.sender_user_id != msg.sender_user_id))
        sender = msg.sender
        external = sender is None or (sender.email.split("@")[-1].lower() not in inst_domains)
        scam = scam_analysis(text, roles.get(msg.sender_user_id or -1, set()), external)
        category = cls.category
        if scam["score"] >= 0.55:
            category = "scam"
        elif 0.35 <= scam["score"] < 0.55 and category == "general":
            category = "suspicious"
        if conduct["score"] >= 0.5:
            category = "bullying" if conduct["kind"] == "bullying" else "harassment"
        ins = msg.insight or m.MessageInsight(message_id=msg.id)
        ins.category = category
        ins.scores = cls.scores
        ins.subject = cls.subject
        ins.topic = excerpt(text, 120)
        ins.is_question = cls.is_question
        ins.requires_response = cls.requires_response and category not in ("scam", "harassment", "bullying")
        if not ins.is_question:
            ins.answer_state = "conversational" if cls.conversational else "not_question"
        elif not ins.answer_state or ins.answer_state in ("not_question", "conversational"):
            ins.answer_state = "unanswered"
        ins.urgency = cls.urgency
        ins.harassment_score = conduct["score"]
        ins.scam_score = scam["score"]
        ins.injection_flag = detect_injection(text)
        ins.escalate = cls.urgency >= 0.6 or category == "student_welfare" or conduct["score"] >= 0.6
        ins.suggested_handler = cls.suggested_handler if category == cls.category else (
            "welfare_officer" if category in ("harassment", "bullying") else "it_admin")
        ins.confidence = cls.confidence if category == cls.category else max(conduct["score"], scam["score"])
        ins.rationale = {**cls.rationale, "conduct": conduct, "scam": scam}
        ins.engine = ENGINE
        msg.insight = ins
        msg.embedding = vec
        msg.processed_at = now()
    db.flush()


# ====================================================================== step 2-4
def _responses_for(q: m.Message, conv_msgs: list[m.Message], kind: str) -> list[m.Message]:
    if kind == "channel":
        root = q.parent_id or q.id
        thread = [x for x in conv_msgs if (x.parent_id == root or x.id == root)]
        return [x for x in thread if x.created_at > q.created_at]
    horizon = q.created_at + timedelta(hours=72)
    return [x for x in conv_msgs if q.created_at < x.created_at <= horizon]


def evaluate_questions(db: Session, conversation_ids: set[int]) -> list[m.StudentQuery]:
    if not conversation_ids:
        return []
    since = now() - timedelta(days=60)
    msgs = db.scalars(select(m.Message).where(m.Message.conversation_id.in_(conversation_ids),
                                              m.Message.created_at >= since, m.Message.deleted.is_(False))
                      .options(selectinload(m.Message.insight), selectinload(m.Message.conversation))
                      .order_by(m.Message.created_at)).all()
    by_conv: dict[int, list[m.Message]] = defaultdict(list)
    for x in msgs:
        by_conv[x.conversation_id].append(x)
    teaching = db.scalars(select(m.TeachingAssignment).where(
        m.TeachingAssignment.conversation_id.in_(conversation_ids))).all()
    teacher_for: dict[int, list[m.TeachingAssignment]] = defaultdict(list)
    for t in teaching:
        teacher_for[t.conversation_id].append(t)
    members = db.execute(select(m.ConversationMember.conversation_id, m.User.id, m.User.user_type)
                         .join(m.User, m.User.id == m.ConversationMember.user_id)
                         .where(m.ConversationMember.conversation_id.in_(conversation_ids))).all()
    faculty_members: dict[int, list[int]] = defaultdict(list)
    for cid, uid, utype in members:
        if utype == "staff":
            faculty_members[cid].append(uid)
    existing = {sq.message_id: sq for sq in db.scalars(select(m.StudentQuery).where(
        m.StudentQuery.conversation_id.in_(conversation_ids)))}
    staff_ids = set(db.scalars(select(m.User.id).where(m.User.user_type == "staff")))
    touched = []
    for cid, cmsgs in by_conv.items():
        conv = cmsgs[0].conversation
        for q in cmsgs:
            ins = q.insight
            if not ins or not ins.is_question:
                continue
            resp = _responses_for(q, cmsgs, conv.kind)
            replies = [(r.body_text, r.sender_type, r.sender_user_id == q.sender_user_id) for r in resp]
            state, detail = answer_state(q.body_text, replies)
            ins.answer_state = state
            ins.rationale = {**(ins.rationale or {}), "answer": detail}
            if not (q.sender_type == "student" and ins.category in QUERY_CATS and ins.requires_response):
                continue
            first_fac = next((r.created_at for r in resp if r.sender_type in ("faculty", "staff")), None)
            # ---- routing: explicit @mention of a staff member > teaching assignment (subject match) > 1:1 chat
            assignee = next((uid for uid in (q.mentions or []) if uid in staff_ids), None)
            if not assignee and teacher_for.get(cid):
                cands = teacher_for[cid]
                match = [t for t in cands if ins.subject and t.subject.lower() == ins.subject.lower()]
                assignee = (match or cands)[0].user_id
            if not assignee and conv.kind in ("one_on_one", "group_chat") and faculty_members.get(cid):
                assignee = faculty_members[cid][0]
            sq = existing.get(q.id)
            auto_status = {"unanswered": "pending", "answered": "answered", "partially_answered": "follow_up",
                           "needs_clarification": "follow_up"}.get(state, "pending")
            if not sq:
                sq = m.StudentQuery(message_id=q.id, conversation_id=cid, asked_at=q.created_at, status=auto_status)
                db.add(sq)
                existing[q.id] = sq
            elif sq.status_set_by is None:
                sq.status = auto_status  # teacher decisions are never overwritten by the AI
            sq.department_id = conv.department_id
            sq.assignee_user_id = assignee if sq.assignee_user_id is None or sq.status_set_by is None else sq.assignee_user_id
            sq.subject = ins.subject or conv.subject
            sq.category = ins.category if ins.category != "general" else "academic_question"
            sq.question_text = q.body_text
            sq.ai_state = state
            sq.first_response_at = first_fac
            touched.append(sq)
    db.flush()
    return touched


def group_faqs(db: Session, department_ids: set[int | None]) -> None:
    rows = db.execute(select(m.StudentQuery, m.Message.embedding).join(m.Message)
                      .where(m.StudentQuery.department_id.in_([d for d in department_ids if d is not None]))
                      .order_by(m.StudentQuery.asked_at)).all()
    groups: dict[tuple, list[tuple[m.StudentQuery, list[float]]]] = defaultdict(list)
    for sq, emb in rows:
        groups[(sq.department_id, sq.subject or "-")].append((sq, emb))
    for key, items in groups.items():
        clusters: list[dict] = []
        for sq, emb in items:
            if emb is None:
                continue
            best, bsim = None, 0.0
            for c in clusters:
                s = cosine(emb, c["vec"])
                if s > bsim:
                    best, bsim = c, s
            if best and bsim >= 0.42:
                best["members"].append(sq)
            else:
                clusters.append({"vec": emb, "members": [sq], "key": f"faq-{sq.message_id}"})
        for c in clusters:
            k = c["key"] if len(c["members"]) > 1 else None
            for sq in c["members"]:
                sq.faq_key = k
    db.flush()


# ====================================================================== step 5
def _keyphrase(texts: list[str], category: str = "") -> tuple[str, list[str]]:
    uni, bi, docfreq = Counter(), Counter(), Counter()
    for t in texts:
        toks = [x for x in tokens(t) if not x.isdigit()]
        uni.update(toks)
        bis = [b for b in content_bigrams(toks) if not any(w in GENERIC for w in b.split())]
        bi.update(bis)
        docfreq.update(set(toks) | set(bis))
    keywords = [w for w, _ in uni.most_common(12) if w not in GENERIC][:6]
    good_bi = [b for b, c in bi.most_common(8) if docfreq[b] >= max(2, len(texts) // 4)]
    disp = lambda w: " ".join(DISPLAY.get(x, x) for x in w.split())  # noqa: E731
    if good_bi:
        kp = disp(good_bi[0])
        extra = next((w for w in keywords if w not in good_bi[0].split()), None)
        if category == "infrastructure" and "notworking" in uni and "not working" not in kp:
            kp += " not working"
        elif extra and len(kp.split()) < 3 and category != "academic_question":
            kp = f"{kp} ({disp(extra)})"
    else:
        kp = " / ".join(disp(w) for w in keywords[:2]) or "unspecified topic"
    return kp, [disp(k) for k in keywords]


OBJECTS = [("oscilloscope", "Oscilloscopes"), ("wifi", "Wi-Fi"), ("projector", "Projector"), ("water", "Water cooler"),
           ("computer", "Lab computers"), ("aircon", "Air conditioning"), ("fan", "Fans"), ("washroom", "Washrooms"),
           ("scholarship", "Scholarship"), ("internship", "Internship report"), ("timetable", "Timetable"),
           ("syllabus", "Syllabus"), ("canteen", "Canteen"), ("library", "Library")]
LOCATION_RE = re.compile(r"\b(lab \d+|room \d{3}|block [a-z]|electronics lab|systems lab|mech block)\b", re.I)


def _title(cat: str, texts: list[str], kp: str, subject: str | None) -> str:
    toks = [set(tokens(t)) for t in texts]
    obj = next((label for key, label in OBJECTS if sum(1 for ts in toks if key in ts) >= max(2, len(texts) // 2)), None)
    locs = Counter(mo.group(0).title() for t in texts for mo in LOCATION_RE.finditer(t))
    loc = locs.most_common(1)[0][0] if locs and locs.most_common(1)[0][1] >= 2 else None
    if cat == "student_welfare":
        dl = sum(1 for ts in toks if ts & {"deadline", "assignment", "submit", "exam", "midterm"})
        return "Possible wellbeing concern: students reporting stress" + (" around deadlines" if dl >= 2 else "")
    if cat == "infrastructure" and obj:
        return f"Recurring infrastructure reports: {obj}{' in ' + loc if loc else ''} not working"
    if cat == "academic_question" and subject:
        return TITLE[cat].format(kp=f"{subject} — {kp}")
    if obj and cat in ("administrative", "communication_gap", "examination") and obj.lower() not in kp.lower():
        return TITLE[cat].format(kp=f"{obj} — {kp}")
    return TITLE[cat].format(kp=kp)


def detect_signals(db: Session) -> list[m.Signal]:
    since = now() - timedelta(days=60)
    rows = db.execute(
        select(m.Message, m.MessageInsight, m.Conversation.department_id)
        .join(m.MessageInsight, m.MessageInsight.message_id == m.Message.id)
        .join(m.Conversation, m.Conversation.id == m.Message.conversation_id)
        .where(m.Message.created_at >= since, m.Message.deleted.is_(False), m.Message.redacted.is_(False),
               m.MessageInsight.category.in_(SIGNAL_CATS))
        .order_by(m.Message.created_at)).all()
    items = []
    for msg, ins, dept in rows:
        if msg.embedding is None:
            continue
        if ins.is_question and ins.answer_state not in ("unanswered", "partially_answered"):
            continue  # an answered question is not a lingering concern
        if msg.sender_type in ("faculty", "staff") and msg.conversation.audience not in ("faculty", "leadership"):
            continue  # staff answers/announcements in student-facing spaces are not concerns
        if not ins.is_question and ins.category != "student_welfare" and not has_problem_language(msg.body_text):
            continue  # informational statements ("library open till 9pm") are not concerns
        items.append((msg, ins, dept))

    clusters: list[dict] = []
    for msg, ins, dept in items:
        best, bsim = None, 0.0
        for c in clusters:
            same = c["cat"] == ins.category
            if not same and frozenset({c["cat"], ins.category}) not in COMPAT:
                continue
            if c["cat"] == "academic_question" and c["subject"] != ins.subject:
                continue
            s = cosine(msg.embedding, c["vec"])
            need = SIM_THRESHOLD if same else SIM_THRESHOLD + 0.12
            if s >= need and s > bsim:
                best, bsim = c, s
        if best:
            best["items"].append((msg, ins, dept, bsim))
            n = len(best["items"])
            v = [(a * (n - 1) + b) / n for a, b in zip(best["vec"], msg.embedding)]
            norm = math.sqrt(sum(x * x for x in v)) or 1
            best["vec"] = [x / norm for x in v]
            best["cats"][ins.category] += 1
        else:
            clusters.append({"cat": ins.category, "subject": ins.subject, "vec": list(msg.embedding),
                             "items": [(msg, ins, dept, 1.0)], "cats": Counter({ins.category: 1})})

    existing = db.scalars(select(m.Signal).options(selectinload(m.Signal.evidence))).all()
    matched_ids: set[int] = set()
    out = []
    t = now()
    for c in clusters:
        msgs = [i[0] for i in c["items"]]
        senders = {x.sender_user_id or x.sender_name for x in msgs}
        convs = {x.conversation_id for x in msgs}
        if len(msgs) < 3 or len(senders) < 2:
            continue
        cat = c["cats"].most_common(1)[0][0]
        # recompute similarities against the final centroid
        sims = [cosine(x.embedding, c["vec"]) for x in msgs]
        cohesion = sum(sims) / len(sims)
        depts = Counter(i[2] for i in c["items"] if i[2])
        first, last = msgs[0].created_at, msgs[-1].created_at
        recent = sum(1 for x in msgs if x.created_at >= t - timedelta(days=14))
        prev = sum(1 for x in msgs if t - timedelta(days=28) <= x.created_at < t - timedelta(days=14))
        if first >= t - timedelta(days=10):
            trend = "new"
        elif recent >= max(2, prev * 1.5):
            trend = "rising"
        elif recent <= prev * 0.5:
            trend = "falling"
        else:
            trend = "steady"
        weekly = [sum(1 for x in msgs if t - timedelta(days=7 * (w + 1)) <= x.created_at < t - timedelta(days=7 * w))
                  for w in range(7, -1, -1)]
        avg_conf = sum(i[1].confidence for i in c["items"]) / len(msgs)
        confidence = round(min(0.95, 0.25 + 0.3 * cohesion + 0.15 * min(1, len(senders) / 6)
                               + 0.12 * min(1, len(convs) / 3) + 0.13 * avg_conf), 2)
        avg_urg = sum(i[1].urgency for i in c["items"]) / len(msgs)
        impact_score = (CAT_WEIGHT.get(cat, 0.8) + math.log(len(msgs)) * 0.6 + 0.4 * (len(depts) > 1)
                        + 0.4 * (trend in ("rising", "new")) + avg_urg)
        impact = "high" if impact_score >= 2.6 else "medium" if impact_score >= 1.9 else "low"
        kp, keywords = _keyphrase([x.body_text for x in msgs], cat)
        subject = c["subject"] if cat == "academic_question" and c["subject"] else None
        title = _title(cat, [x.body_text for x in msgs], kp, subject)
        dept_names = {d.id: d.code for d in db.scalars(select(m.Department).where(m.Department.id.in_(list(depts))))}
        desc = (f"{len(msgs)} messages from {len(senders)} different people across {len(convs)} conversation"
                f"{'s' if len(convs) != 1 else ''}{' in ' + ', '.join(dept_names[d] for d in depts) if depts else ''} "
                f"raise a similar {CATEGORY_LABELS[cat].lower()} (first {first:%d %b}, latest {last:%d %b}). "
                f"Key terms: {', '.join(keywords[:5])}. This is a pattern detected by NexSight, not a verified incident.")
        # ---- match to an existing signal so human review state persists across runs
        ids = {x.id for x in msgs}
        sig = None
        for s in existing:
            if s.id in matched_ids or s.category not in (cat, c["cat"]):
                continue
            ev = {e.message_id for e in s.evidence}
            overlap = len(ev & ids) / max(1, min(len(ev), len(ids)))
            if overlap >= 0.5 or (s.centroid is not None and cosine(s.centroid, c["vec"]) >= 0.8):
                sig = s
                break
        if sig is None:
            sig = m.Signal(key=f"sig-{uuid.uuid4().hex[:12]}", state="detected", created_at=t)
            db.add(sig)
        matched_ids.add(sig.id) if sig.id else None
        sig.title, sig.description, sig.category = title[:255], desc, cat
        sig.department_id = depts.most_common(1)[0][0] if depts else None
        sig.department_ids = sorted(depts)
        sig.occurrences, sig.distinct_conversations, sig.distinct_senders = len(msgs), len(convs), len(senders)
        sig.first_seen, sig.last_seen, sig.confidence, sig.impact, sig.trend = first, last, confidence, impact, trend
        sig.weekly_counts, sig.suggested_action, sig.keywords = weekly, ACTION[cat], keywords
        sig.centroid, sig.updated_at = c["vec"], t
        # reconcile in place: replacing the collection would INSERT before the orphan DELETE and hit the unique key
        want = {x.id: round(sv, 3) for x, sv in zip(msgs, sims)}
        have = {e.message_id: e for e in sig.evidence}
        for mid_, e in have.items():
            if mid_ in want:
                e.similarity = want[mid_]
            else:
                sig.evidence.remove(e)
        sig.evidence.extend(m.SignalEvidence(message_id=k, similarity=v) for k, v in want.items() if k not in have)
        db.flush()
        matched_ids.add(sig.id)
        out.append(sig)
    for s in existing:  # patterns that no longer hold and were never reviewed disappear
        if s.id not in matched_ids and s.state == "detected" and not s.issue_id:
            db.delete(s)
    db.flush()
    return out


# ====================================================================== step 6
def detect_incidents(db: Session, since_days: int = 30) -> list[m.SecurityIncident]:
    since = now() - timedelta(days=since_days)
    rows = db.execute(
        select(m.Message, m.MessageInsight).join(m.MessageInsight)
        .where(m.Message.created_at >= since, m.Message.deleted.is_(False),
               or_(m.MessageInsight.harassment_score >= 0.4, m.MessageInsight.scam_score >= 0.5))
        .order_by(m.Message.created_at)).all()
    existing = {i.key: i for i in db.scalars(select(m.SecurityIncident))}
    created = []

    def upsert(key, **kw):
        inc = existing.get(key)
        if inc is None:
            inc = m.SecurityIncident(key=key, status="flagged")
            db.add(inc)
            existing[key] = inc
            created.append(inc)
        for k, v in kw.items():
            setattr(inc, k, v)
        inc.updated_at = now()

    conduct_groups: dict[tuple, list] = defaultdict(list)
    for msg, ins in rows:
        conv = msg.conversation
        if ins.scam_score >= 0.5:
            sc = ins.rationale.get("scam", {})
            kind = sc.get("kind") or "suspicious_url"
            upsert(f"scam:{msg.id}", domain="scam", kind=kind,
                   severity="high" if ins.scam_score >= 0.75 else "medium", confidence=ins.scam_score,
                   conversation_id=conv.id, department_id=conv.department_id, subject_user_id=msg.sender_user_id,
                   target_user_id=None, message_ids=[msg.id],
                   summary=f"Potential {kind.replace('_', ' ')} in '{conv.name}': " + "; ".join(sc.get("reasons", [])),
                   rationale={"reasons": sc.get("reasons", []), "urls": sc.get("urls", [])})
        if ins.harassment_score >= 0.4:
            target = None
            if msg.mentions:
                target = msg.mentions[0]
            elif msg.parent_id:
                parent = db.get(m.Message, msg.parent_id)
                target = parent.sender_user_id if parent and parent.sender_user_id != msg.sender_user_id else None
            if target is None:
                prev = db.scalar(select(m.Message).where(
                    m.Message.conversation_id == conv.id, m.Message.created_at < msg.created_at,
                    m.Message.created_at >= msg.created_at - timedelta(minutes=30),
                    m.Message.sender_user_id != msg.sender_user_id).order_by(m.Message.created_at.desc()).limit(1))
                target = prev.sender_user_id if prev else None
            conduct_groups[(conv.id, msg.sender_user_id, target)].append((msg, ins))

    for (cid, sender, target), items in conduct_groups.items():
        conv = items[0][0].conversation
        kinds = Counter(i[1].rationale.get("conduct", {}).get("kind") or "harassment" for i in items)
        max_score = max(i[1].harassment_score for i in items)
        repeated = len(items) >= 2 and (items[-1][0].created_at - items[0][0].created_at) <= timedelta(days=14)
        if not repeated and max_score < 0.55:
            continue
        kind = "threat" if "threat" in kinds else "discriminatory" if "discriminatory" in kinds else (
            "bullying" if "bullying" in kinds else "targeted_harassment" if repeated else kinds.most_common(1)[0][0])
        severity = "high" if kind in ("threat", "discriminatory") or (repeated and len(items) >= 3) else (
            "medium" if repeated or max_score >= 0.6 else "low")
        conf = round(min(0.95, max_score + (0.1 if repeated else 0)), 2)
        hits = sorted({h for i in items for v in i[1].rationale.get("conduct", {}).get("hits", {}).values() for h in v})
        mitig = sorted({x for i in items for x in i[1].rationale.get("conduct", {}).get("mitigations", [])})
        upsert(f"conduct:{cid}:{sender}:{target}", domain="conduct", kind=kind, severity=severity, confidence=conf,
               conversation_id=cid, department_id=conv.department_id, subject_user_id=sender, target_user_id=target,
               message_ids=[i[0].id for i in items],
               summary=(f"{len(items)} message{'s' if len(items) > 1 else ''} in '{conv.name}' "
                        f"{'directed at the same person ' if target else ''}contain language consistent with "
                        f"{kind.replace('_', ' ')}. Requires human review; context may change the interpretation."),
               rationale={"matched_language": hits, "repeated": repeated, "mitigating_context": mitig,
                          "max_score": max_score})
    db.flush()
    return created


# ====================================================================== step 7
def next_issue_ref(db: Session) -> str:
    refs = db.scalars(select(m.Issue.ref)).all()
    n = max((int(r.split("-")[1]) for r in refs if r.startswith("NX-")), default=1000)
    return f"NX-{n + 1}"


def propose_issues(db: Session, signals: list[m.Signal]) -> list[m.Issue]:
    out = []
    for s in signals:
        if s.issue_id or s.state in ("dismissed",) or not (s.impact == "high" and s.confidence >= 0.7):
            continue
        prio = "high" if s.trend in ("rising", "new") or s.category == "student_welfare" else "medium"
        iss = m.Issue(ref=next_issue_ref(db), title=s.title, description=s.description + "\n\nSuggested next step: "
                      + s.suggested_action, category=s.category, department_id=s.department_id, priority=prio,
                      status="new", source="ai", is_demo=any(e.message.is_demo for e in s.evidence[:1]),
                      due_at=now() + timedelta(days=3 if prio == "high" else 7))
        db.add(iss)
        db.flush()
        iss.evidence = [m.IssueEvidence(message_id=e.message_id) for e in s.evidence[:12]]
        iss.events = [m.IssueEvent(kind="created", to_value="new",
                                   note=f"Proposed by NexSight from Silent Signal (confidence {s.confidence:.0%}). "
                                        "Awaiting human verification.")]
        s.issue_id = iss.id
        out.append(iss)
    db.flush()
    return out


# ====================================================================== orchestration
def process_pending(db: Session, notify: bool = True, full: bool = False) -> dict:
    q = select(m.Message).options(selectinload(m.Message.conversation), selectinload(m.Message.insight),
                                  selectinload(m.Message.sender))
    if not full:
        q = q.where(or_(m.Message.processed_at.is_(None), m.Message.edited_at > m.Message.processed_at))
    q = q.where(m.Message.deleted.is_(False), m.Message.redacted.is_(False))
    msgs = db.scalars(q).all()
    stats = {"classified": 0, "queries": 0, "signals": 0, "incidents_new": 0, "issues_proposed": 0}
    if not msgs:
        return stats
    for i in range(0, len(msgs), 500):
        classify_messages(db, msgs[i:i + 500])
    stats["classified"] = len(msgs)
    convs = {x.conversation_id for x in msgs}
    queries = evaluate_questions(db, convs)
    stats["queries"] = len(queries)
    group_faqs(db, {x.conversation.department_id for x in msgs})
    signals = detect_signals(db)
    stats["signals"] = len(signals)
    incidents = detect_incidents(db)
    stats["incidents_new"] = len(incidents)
    issues = propose_issues(db, signals)
    stats["issues_proposed"] = len(issues)
    if notify:
        from ..services.notify import notify_pipeline_results
        notify_pipeline_results(db, queries, signals, incidents, issues)
    db.commit()
    return stats
