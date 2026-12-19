"""Personal workspace: a signed-in person's own Microsoft Teams data, analysed in the light of their profile.

Access model: only conversations Microsoft says the person is a member of (their chats; channels of teams they
belong to) are synchronised into their workspace, and only members of a conversation can read it in NexSight.
The profile (position, responsibilities, subjects) is self-described context. It tunes what the analysis
highlights and what the assistant is told, and it never widens access.
"""
from __future__ import annotations
import re
from collections import Counter, defaultdict
from datetime import timedelta
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session, selectinload
from ..core import models as m
from ..core.config import get_settings

# Responsibility keys offered in onboarding -> message categories they make more relevant
RESPONSIBILITIES = {
    "teaching": ("Teaching classes", ["academic_question", "assignment"]),
    "student_queries": ("Answering student questions", ["academic_question", "assignment", "examination"]),
    "exams": ("Exams & assessment", ["examination"]),
    "timetable": ("Timetable & scheduling", ["timetable"]),
    "department_admin": ("Department administration", ["administrative", "faculty_concern", "communication_gap"]),
    "faculty_coordination": ("Coordinating faculty", ["faculty_concern", "communication_gap"]),
    "student_welfare": ("Student welfare & counselling", ["student_welfare"]),
    "admissions": ("Admissions", ["administrative"]),
    "infrastructure": ("Labs, facilities & infrastructure", ["infrastructure"]),
    "it_systems": ("IT & digital systems", ["infrastructure"]),
    "leadership": ("Institution leadership", ["faculty_concern", "student_welfare", "infrastructure", "administrative"]),
    "research": ("Research & project supervision", ["academic_question"]),
    "placements": ("Placements & internships", ["administrative"]),
}
AUDIENCES = {"students": "Students", "faculty": "Faculty & staff", "parents": "Parents",
             "administration": "Administration", "external": "External partners"}
INSTITUTION_TYPES = {"school": "School", "college": "College", "university": "University",
                     "institute": "Institute / polytechnic", "coaching": "Coaching / training centre", "other": "Other"}
CHAT_TYPES = ("oneOnOne", "group", "meeting")
CHANNEL_SCOPE = "ChannelMessage.Read.All"


# ---------------------------------------------------------------- profile
def profile_of(db: Session, user_id: int) -> m.UserProfile | None:
    return db.get(m.UserProfile, user_id)


def profile_dict(p: m.UserProfile | None) -> dict | None:
    if not p:
        return None
    return {"preferred_name": p.preferred_name, "institution_name": p.institution_name,
            "institution_type": p.institution_type, "position": p.position, "department": p.department,
            "responsibilities": p.responsibilities or [], "audiences": p.audiences or [],
            "subjects": p.subjects or [], "notes": p.notes,
            "completed": p.completed_at is not None,
            "updated_at": p.updated_at.isoformat() if p.updated_at else None}


def profile_summary(p: m.UserProfile | None) -> str:
    """Plain-language description used as assistant/narrative context. Built only from what the person entered."""
    if not p or not p.completed_at:
        return ""
    bits = []
    who = p.position or "Staff member"
    if p.department:
        who += f", {p.department}"
    if p.institution_name:
        who += f" at {p.institution_name}"
    bits.append(who + " (self-described)")
    if p.responsibilities:
        bits.append("Handles: " + ", ".join(RESPONSIBILITIES[r][0] for r in p.responsibilities if r in RESPONSIBILITIES))
    if p.subjects:
        bits.append("Subjects/classes: " + "; ".join(
            f"{s.get('subject')}" + (f" ({s['class']})" if s.get("class") else "") for s in p.subjects if s.get("subject")))
    if p.audiences:
        bits.append("Usually hears from: " + ", ".join(AUDIENCES.get(a, a) for a in p.audiences))
    if p.notes:
        bits.append("Notes: " + p.notes[:400])
    return ". ".join(bits)


def conv_label(conv: m.Conversation, user: m.User) -> str:
    """An untitled chat is named after its members; from the viewer's side, leave their own name out."""
    if conv.kind in ("one_on_one", "group_chat") and ", " in (conv.name or ""):
        others = [n for n in conv.name.split(", ") if n != user.display_name]
        return ", ".join(others) or conv.name
    return conv.name


# ---------------------------------------------------------------- connection
def normalise_scopes(raw) -> list[str]:
    items = raw.split() if isinstance(raw, str) else list(raw or [])
    return sorted({x.replace("https://graph.microsoft.com/", "") for x in items if x})


def granted_scopes(db: Session, user_id: int) -> set[str]:
    row = db.get(m.TokenCache, user_id)
    return set(normalise_scopes(row.granted_scopes)) if row else set()


def personal_source(db: Session, user_id: int) -> m.DataSource | None:
    return db.scalar(select(m.DataSource).where(m.DataSource.kind == "personal",
                                                m.DataSource.owner_user_id == user_id))


def has_personal_source(db: Session, user_id: int) -> bool:
    return bool(db.scalar(select(func.count(m.DataSource.id)).where(
        m.DataSource.kind == "personal", m.DataSource.owner_user_id == user_id, m.DataSource.enabled.is_(True))))


def ensure_personal_source(db: Session, user: m.User) -> m.DataSource:
    src = personal_source(db, user.id)
    if not src:
        src = m.DataSource(name=f"{user.display_name} · Microsoft Teams", kind="personal", mode="delegated",
                           owner_user_id=user.id, config={"chat_types": list(CHAT_TYPES), "include_channels": True})
        db.add(src)
    src.enabled = True
    db.flush()
    return src


def connection_status(db: Session, user: m.User) -> dict:
    s = get_settings()
    src = personal_source(db, user.id)
    scopes = granted_scopes(db, user.id)
    out = {"microsoft_configured": s.ms_configured, "connected": bool(src and src.enabled and db.get(m.TokenCache, user.id)),
           "granted_scopes": sorted(scopes), "chats_enabled": "Chat.Read" in scopes,
           "channels_enabled": CHANNEL_SCOPE in scopes, "signed_in_with_microsoft": user.entra_oid is not None,
           "source": None, "counts": {"chats": 0, "channels": 0, "messages": 0}, "runs": []}
    if src:
        cfg = src.config or {}
        out["source"] = {"id": src.id, "status": src.status, "status_detail": src.status_detail,
                         "enabled": src.enabled, "chat_types": cfg.get("chat_types", list(CHAT_TYPES)),
                         "include_channels": cfg.get("include_channels", True),
                         "last_synced_at": src.last_synced_at.isoformat() if src.last_synced_at else None}
        mine = select(m.ConversationMember.conversation_id).where(m.ConversationMember.user_id == user.id)
        rows = db.execute(select(m.Conversation.kind, func.count(m.Conversation.id))
                          .where(m.Conversation.id.in_(mine), m.Conversation.is_demo.is_(False))
                          .group_by(m.Conversation.kind)).all()
        kinds = dict(rows)
        out["counts"] = {"chats": sum(v for k, v in kinds.items() if k != "channel"), "channels": kinds.get("channel", 0),
                         "messages": db.scalar(select(func.count(m.Message.id)).where(
                             m.Message.conversation_id.in_(mine), m.Message.is_demo.is_(False))) or 0}
        runs = db.scalars(select(m.SyncRun).where(m.SyncRun.data_source_id == src.id)
                          .order_by(m.SyncRun.started_at.desc()).limit(5)).all()
        out["runs"] = [{"id": r.id, "status": r.status, "trigger": r.trigger, "started_at": r.started_at.isoformat(),
                        "finished_at": r.finished_at.isoformat() if r.finished_at else None,
                        "messages_new": r.messages_new, "conversations": r.conversations_scanned, "error": r.error,
                        "log": [x for x in (r.log or []) if x.get("level") in ("warn", "error")][-6:]} for r in runs]
    return out


def disconnect(db: Session, user: m.User, delete_data: bool) -> dict:
    """Forget the person's Microsoft tokens and stop syncing. Optionally delete what their connection brought in."""
    src = personal_source(db, user.id)
    db.execute(delete(m.TokenCache).where(m.TokenCache.user_id == user.id))
    removed = 0
    if src:
        src.enabled = False
        src.status, src.status_detail = "idle", "Disconnected by the user"
        if delete_data:
            convs = select(m.Conversation.id).where(m.Conversation.data_source_id == src.id)
            msgs = select(m.Message.id).where(m.Message.conversation_id.in_(convs))
            removed = db.scalar(select(func.count()).select_from(msgs.subquery())) or 0
            db.execute(delete(m.SignalEvidence).where(m.SignalEvidence.message_id.in_(msgs)))
            db.execute(delete(m.IssueEvidence).where(m.IssueEvidence.message_id.in_(msgs)))
            db.execute(delete(m.SecurityIncident).where(m.SecurityIncident.conversation_id.in_(convs)))
            db.execute(delete(m.StudentQuery).where(m.StudentQuery.conversation_id.in_(convs)))
            db.execute(update(m.TeachingAssignment).where(m.TeachingAssignment.conversation_id.in_(convs))
                       .values(conversation_id=None))
            db.execute(update(m.Message).where(m.Message.conversation_id.in_(convs)).values(parent_id=None))
            db.execute(delete(m.Message).where(m.Message.conversation_id.in_(convs)))
            db.execute(delete(m.ConversationMember).where(m.ConversationMember.conversation_id.in_(convs)))
            db.execute(delete(m.Conversation).where(m.Conversation.data_source_id == src.id))
            db.execute(delete(m.Team).where(m.Team.data_source_id == src.id))
    db.flush()
    return {"ok": True, "messages_deleted": removed}


# ---------------------------------------------------------------- analysis
def _subject_terms(p: m.UserProfile | None) -> dict[str, re.Pattern]:
    out = {}
    for s in (p.subjects if p else []) or []:
        name = (s.get("subject") or "").strip()
        if len(name) >= 2:
            out[name] = re.compile(r"\b" + re.escape(name) + r"\b", re.I)
    return out


def waiting_for_me(db: Session, scope, user: m.User, days: int = 30, limit: int = 50) -> list[dict]:
    """Questions from other people, in the person's own conversations, with no reply from them afterwards.
    'May need your reply' is an inference from the conversation, never a judgement; the person decides."""
    since = m.utcnow() - timedelta(days=days)
    conv_ids = scope.raw_conversation_ids
    if not conv_ids:
        return []
    qs = db.scalars(select(m.Message).join(m.MessageInsight, m.MessageInsight.message_id == m.Message.id)
                    .where(m.Message.conversation_id.in_(conv_ids), m.Message.created_at >= since,
                           m.Message.deleted.is_(False), m.Message.is_demo.is_(False),
                           m.MessageInsight.is_question.is_(True),
                           (m.Message.sender_user_id != user.id) | m.Message.sender_user_id.is_(None))
                    .options(selectinload(m.Message.insight), selectinload(m.Message.conversation))
                    .order_by(m.Message.created_at)).all()
    if not qs:
        return []
    states = dict(db.execute(select(m.PersonalItemState.message_id, m.PersonalItemState.state).where(
        m.PersonalItemState.user_id == user.id, m.PersonalItemState.message_id.in_([q.id for q in qs]))).all())
    mine = db.execute(select(m.Message.conversation_id, m.Message.parent_id, m.Message.id, m.Message.created_at)
                      .where(m.Message.conversation_id.in_({q.conversation_id for q in qs}),
                             m.Message.sender_user_id == user.id, m.Message.created_at >= since)).all()
    replies: dict[int, list] = defaultdict(list)
    for cid, parent, mid, at in mine:
        replies[cid].append((parent, mid, at))
    p = profile_of(db, user.id)
    terms = _subject_terms(p)
    out = []
    for q in qs:
        if states.get(q.id):
            continue
        conv = q.conversation
        if conv.kind == "channel":  # a reply in the same thread counts
            root = q.parent_id or q.id
            replied = any(at > q.created_at and (par == root or mid == root) for par, mid, at in replies[q.conversation_id])
            # channel questions only count when the person is @mentioned or it is their thread
            if not replied and user.id not in (q.mentions or []) and not any(mid == root for _, mid, _ in replies[q.conversation_id]):
                continue
        else:
            replied = any(at > q.created_at for _, _, at in replies[q.conversation_id])
        if replied:
            continue
        ins = q.insight
        subject = next((n for n, rx in terms.items() if rx.search(q.body_text or "")), None) or ins.subject
        out.append({"message_id": q.id, "conversation_id": q.conversation_id, "conversation": conv_label(conv, user),
                    "conversation_kind": conv.kind, "sender": q.sender_name, "text": (q.body_text or "")[:400],
                    "asked_at": q.created_at.isoformat(), "category": ins.category, "subject": subject,
                    "matches_profile": bool(subject and subject in terms), "urgency": ins.urgency or 0,
                    "web_url": q.web_url, "mentioned": user.id in (q.mentions or [])})
    out.sort(key=lambda x: (not x["mentioned"], not x["matches_profile"], x["asked_at"]))
    return out[:limit]


def set_item_state(db: Session, scope, user: m.User, message_id: int, state: str | None) -> None:
    msg = db.get(m.Message, message_id)
    if not msg or msg.conversation_id not in scope.raw_conversation_ids:
        raise PermissionError("Not one of your conversations")
    row = db.scalar(select(m.PersonalItemState).where(m.PersonalItemState.user_id == user.id,
                                                      m.PersonalItemState.message_id == message_id))
    if state is None:
        if row:
            db.delete(row)
    elif row:
        row.state, row.at = state, m.utcnow()
    else:
        db.add(m.PersonalItemState(user_id=user.id, message_id=message_id, state=state))
    db.flush()


def personal_overview(db: Session, scope, user: m.User, days: int) -> dict:
    from ..ai.classifier import CATEGORY_LABELS
    since = m.utcnow() - timedelta(days=days)
    p = profile_of(db, user.id)
    conv_ids = scope.raw_conversation_ids
    out: dict = {"profile": profile_dict(p), "connection": connection_status(db, user)}
    if not conv_ids:
        out.update(stats={"conversations": 0, "messages": 0, "waiting": 0, "people": 0}, waiting=[], categories=[],
                   subjects=[], conversations=[], activity=[], scam_warnings=[], focus=[])
        return out
    rows = db.execute(select(m.Message.id, m.Message.conversation_id, m.Message.sender_user_id, m.Message.created_at,
                             m.Message.body_text, m.MessageInsight.category, m.MessageInsight.is_question)
                      .outerjoin(m.MessageInsight, m.MessageInsight.message_id == m.Message.id)
                      .where(m.Message.conversation_id.in_(conv_ids), m.Message.created_at >= since,
                             m.Message.deleted.is_(False), m.Message.is_demo.is_(False))).all()
    convs = {c.id: c for c in db.scalars(select(m.Conversation).where(m.Conversation.id.in_(conv_ids)))}
    waiting = waiting_for_me(db, scope, user, days=max(days, 30))
    cat = Counter(r.category for r in rows if r.category and r.category not in
                  ("general", "not_question", "conversational", "harassment", "bullying", "suspicious", "scam"))
    focus_cats: set[str] = set()
    for key in (p.responsibilities if p else []) or []:
        focus_cats.update(RESPONSIBILITIES.get(key, ("", []))[1])
    categories = [{"category": k, "label": CATEGORY_LABELS.get(k, k.replace("_", " ").title()), "value": v,
                   "in_focus": k in focus_cats} for k, v in cat.most_common()]
    terms = _subject_terms(p)
    subjects = []
    for name, rx in terms.items():
        hits = [r for r in rows if rx.search(r.body_text or "")]
        if hits:
            subjects.append({"subject": name, "mentions": len(hits), "questions": sum(1 for r in hits if r.is_question),
                             "waiting": sum(1 for w in waiting if w["subject"] == name)})
    per_conv = Counter(r.conversation_id for r in rows)
    wait_conv = Counter(w["conversation_id"] for w in waiting)
    conversations = [{"id": cid, "name": conv_label(convs[cid], user), "kind": convs[cid].kind, "messages": n,
                      "waiting": wait_conv.get(cid, 0), "web_url": convs[cid].web_url}
                     for cid, n in per_conv.most_common(8) if cid in convs]
    end = m.utcnow()
    activity = []
    for i in range(7, -1, -1):
        a, b = end - timedelta(days=7 * (i + 1)), end - timedelta(days=7 * i)
        wk = [r for r in rows if a <= r.created_at < b]
        activity.append({"week": b.date().isoformat(), "messages": len(wk),
                         "questions": sum(1 for r in wk if r.is_question and r.sender_user_id != user.id),
                         "mine": sum(1 for r in wk if r.sender_user_id == user.id)})
    scam = [{"message_id": r.id, "conversation": conv_label(convs[r.conversation_id], user) if r.conversation_id in convs else "",
             "at": r.created_at.isoformat(), "text": (r.body_text or "")[:160]}
            for r in rows if r.category == "scam" and r.sender_user_id != user.id][:5]
    out.update(
        stats={"conversations": len(per_conv), "messages": len(rows), "waiting": len(waiting),
               "people": len({r.sender_user_id for r in rows if r.sender_user_id and r.sender_user_id != user.id})},
        waiting=waiting[:12], categories=categories, subjects=subjects, conversations=conversations,
        activity=activity, scam_warnings=scam,
        focus=[{"key": k, "label": RESPONSIBILITIES[k][0]} for k in (p.responsibilities if p else []) or []
               if k in RESPONSIBILITIES],
    )
    return out


def personal_narrative(d: dict, user: m.User) -> list[str]:
    """Sentences built only from the computed figures (no invented facts)."""
    st = d.get("stats", {})
    conn = d.get("connection", {})
    if not conn.get("connected"):
        return ["Your Microsoft Teams account is not connected yet. Connect it to analyse your chats and teams."]
    if not st.get("conversations"):
        last = (conn.get("source") or {}).get("last_synced_at")
        return ["Your Teams account is connected. " + ("No messages were found in the selected period."
                                                       if last else "The first synchronisation is still running.")]
    lines = [f"{st['messages']} messages across {st['conversations']} of your conversations in this period."]
    if st.get("waiting"):
        w = d["waiting"]
        mentioned = sum(1 for x in w if x["mentioned"])
        lines.append(f"{st['waiting']} question{'s' if st['waiting'] != 1 else ''} from others may still need your reply"
                     + (f", {mentioned} of them mentioning you directly." if mentioned else "."))
    else:
        lines.append("No questions from others appear to be waiting for your reply.")
    focus = [c for c in d.get("categories", []) if c["in_focus"]]
    if focus:
        top = focus[0]
        lines.append(f"In your areas of responsibility, the most discussed topic is {top['label'].lower()} ({top['value']} messages).")
    subj = sorted(d.get("subjects", []), key=lambda s: -s["waiting"])
    if subj and subj[0]["waiting"]:
        lines.append(f"{subj[0]['subject']}: {subj[0]['waiting']} unanswered question{'s' if subj[0]['waiting'] != 1 else ''}.")
    if d.get("scam_warnings"):
        lines.append(f"{len(d['scam_warnings'])} message{'s' if len(d['scam_warnings']) != 1 else ''} in your chats look like possible phishing or scams. Don't click links or share details until you've checked.")
    return lines
