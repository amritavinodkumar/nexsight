from datetime import timedelta
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, func, or_
from sqlalchemy.orm import selectinload
from ..core.security import get_ctx, require, Ctx
from ..core import models as m
from ..core.audit import audit
from ..services import intel
from ..services.notify import push
from ..ai.pipeline import next_issue_ref
from ..ai.classifier import CATEGORY_LABELS

router = APIRouter(prefix="/api", tags=["workflows"])


def _csv(v: str | None) -> list[str] | None:
    return [x for x in v.split(",") if x] if v else None


# ====================================================================== student queries
@router.get("/queries")
def list_queries(status: str | None = None, days: int | None = None, subject: str | None = None,
                 department: str | None = None, mine: bool = False, faq: str | None = None,
                 ctx: Ctx = Depends(require("view_own_queries", "view_department_queries", any_of=True))):
    depts = intel.dept_map(ctx.db)
    mine = mine or ctx.scope.insight_scope not in ("institution", "division", "department")
    rows = intel.queries(ctx.db, ctx.scope, status=_csv(status), days=days, subject=subject, mine_only=mine,
                         department=department)
    if faq:
        rows = [q for q in rows if q.faq_key == faq]
    summary = intel.query_summary(ctx.db, ctx.scope, days=days or 60, mine_only=mine)
    return {"items": [intel.query_row(ctx.scope, q, depts) for q in reversed(rows)], "summary": summary,
            "daily_summary": intel.daily_summary_sentence(summary, mine=mine)}


class QueryStatus(BaseModel):
    status: str = Field(pattern="^(pending|answered|follow_up|resolved)$")


@router.patch("/queries/{qid}")
def update_query(qid: int, body: QueryStatus, ctx: Ctx = Depends(get_ctx)):
    q = ctx.db.scalar(select(m.StudentQuery).where(m.StudentQuery.id == qid, ctx.scope.query_clause()))
    if not q:
        raise HTTPException(404, "Query not found")
    # Only the responsible teacher (or a teacher of that conversation) records the status of a query.
    if not (q.assignee_user_id == ctx.user.id or q.conversation_id in ctx.scope.teaching_conversation_ids
            or (ctx.scope.can("view_department_queries") and ctx.scope.can("assign_issues"))):
        raise HTTPException(403, "Only the responsible teacher can update this query")
    old = q.status
    q.status, q.status_set_by, q.status_set_at = body.status, ctx.user.id, m.utcnow()
    audit(ctx.db, ctx.user.id, "query.status", "student_query", q.id, ctx.ip, before=old, after=body.status)
    ctx.db.commit()
    return intel.query_row(ctx.scope, q, intel.dept_map(ctx.db))


# ====================================================================== silent signals
@router.get("/signals")
def list_signals(state: str | None = None, category: str | None = None, department: str | None = None,
                 days: int | None = None, ctx: Ctx = Depends(get_ctx)):
    depts = intel.dept_map(ctx.db)
    rows = intel.signals(ctx.db, ctx.scope, _csv(state), category, department, days)
    return {"items": [intel.signal_row(s, depts) for s in rows],
            "can_review": ctx.scope.can("verify_signals")}


@router.get("/signals/{sid}")
def get_signal(sid: int, ctx: Ctx = Depends(get_ctx)):
    s = ctx.db.scalar(select(m.Signal).where(m.Signal.id == sid, ctx.scope.signal_clause()))
    if not s:
        raise HTTPException(404, "Signal not found")
    depts = intel.dept_map(ctx.db)
    ev = ctx.db.scalars(select(m.SignalEvidence).where(m.SignalEvidence.signal_id == s.id).options(
        selectinload(m.SignalEvidence.message).selectinload(m.Message.conversation),
        selectinload(m.SignalEvidence.message).selectinload(m.Message.insight))).all()
    evidence = sorted([{**intel.message_ref(ctx.scope, e.message, depts), "similarity": e.similarity} for e in ev],
                      key=lambda x: x["created_at"])
    by_kind: dict[str, int] = {}
    for e in evidence:
        by_kind[e["conversation_kind"]] = by_kind.get(e["conversation_kind"], 0) + 1
    return {**intel.signal_row(s, depts), "evidence": evidence,
            "evidence_visible": sum(1 for e in evidence if e["visible"]),
            "evidence_by_kind": by_kind, "can_review": ctx.scope.can("verify_signals"),
            "can_promote": ctx.scope.can("manage_issues") and not s.issue_id,
            "reviewed_by": ctx.db.get(m.User, s.reviewed_by).display_name if s.reviewed_by else None,
            "uncertainty": _uncertainty(s)}


def _uncertainty(s: m.Signal) -> list[str]:
    notes = ["Detected automatically from message similarity; wording varies, so related reports may be missing "
             "and unrelated ones may be included."]
    if s.distinct_senders < 4:
        notes.append(f"Only {s.distinct_senders} distinct people — could reflect a small group's experience.")
    if s.distinct_conversations == 1:
        notes.append("All occurrences come from a single conversation.")
    if s.confidence < 0.7:
        notes.append("Moderate confidence: verify before acting.")
    if s.state != "verified":
        notes.append("Not verified by a person. Treat as a potential concern, not an established fact.")
    return notes


class SignalReview(BaseModel):
    state: str = Field(pattern="^(under_review|verified|dismissed|detected)$")
    note: str | None = Field(None, max_length=2000)


@router.post("/signals/{sid}/review")
def review_signal(sid: int, body: SignalReview, ctx: Ctx = Depends(require("verify_signals"))):
    s = ctx.db.scalar(select(m.Signal).where(m.Signal.id == sid, ctx.scope.signal_clause()))
    if not s:
        raise HTTPException(404, "Signal not found")
    old = s.state
    s.state, s.review_note, s.reviewed_by, s.updated_at = body.state, body.note, ctx.user.id, m.utcnow()
    audit(ctx.db, ctx.user.id, "signal.review", "signal", s.id, ctx.ip, before=old, after=body.state)
    ctx.db.commit()
    return intel.signal_row(s, intel.dept_map(ctx.db))


@router.post("/signals/{sid}/promote")
def promote_signal(sid: int, ctx: Ctx = Depends(require("manage_issues"))):
    s = ctx.db.scalar(select(m.Signal).where(m.Signal.id == sid, ctx.scope.signal_clause()))
    if not s:
        raise HTTPException(404, "Signal not found")
    if s.issue_id:
        return {"issue_id": s.issue_id}
    iss = m.Issue(ref=next_issue_ref(ctx.db), title=s.title, description=s.description + "\n\nSuggested next step: "
                  + s.suggested_action, category=s.category, department_id=s.department_id,
                  priority="high" if s.impact == "high" else "medium",
                  status="verified" if s.state == "verified" else "awaiting_verification", source="signal",
                  created_by=ctx.user.id, due_at=m.utcnow() + timedelta(days=5))
    ctx.db.add(iss)
    ctx.db.flush()
    iss.evidence = [m.IssueEvidence(message_id=e.message_id) for e in s.evidence[:20]]
    iss.events = [m.IssueEvent(kind="created", to_value=iss.status, actor_user_id=ctx.user.id,
                               note=f"Created from Silent Signal #{s.id}")]
    s.issue_id = iss.id
    if s.state == "detected":
        s.state = "promoted"
    audit(ctx.db, ctx.user.id, "signal.promote", "signal", s.id, ctx.ip, issue=iss.ref)
    ctx.db.commit()
    return {"issue_id": iss.id, "ref": iss.ref}


# ====================================================================== issues
@router.get("/issues")
def list_issues(status: str | None = None, department: str | None = None, category: str | None = None,
                priority: str | None = None, mine: bool = False, ctx: Ctx = Depends(require("view_issues"))):
    depts = intel.dept_map(ctx.db)
    rows = intel.issues(ctx.db, ctx.scope, _csv(status), department, category, mine, priority)
    return {"items": [intel.issue_row(i, depts) for i in rows], "statuses": m.ISSUE_STATUSES,
            "can_create": ctx.scope.can("manage_issues"), "can_assign": ctx.scope.can("assign_issues")}


def _load_issue(ctx: Ctx, iid: int) -> m.Issue:
    i = ctx.db.scalar(select(m.Issue).where(m.Issue.id == iid, ctx.scope.issue_clause()))
    if not i:
        raise HTTPException(404, "Issue not found")
    return i


def _assignable(ctx: Ctx, issue: m.Issue | None = None):
    """People an issue can be assigned to: staff whose responsibilities include the issue's department."""
    q = select(m.User).where(m.User.user_type == "staff", m.User.is_active.is_(True))
    users = ctx.db.scalars(q.options(selectinload(m.User.roles).selectinload(m.UserRole.role),
                                     selectinload(m.User.department_scopes))).all()
    out = []
    for u in users:
        if not u.roles:
            continue
        keys = {r.role.key for r in u.roles}
        depts = {d.department_id for d in u.department_scopes}
        institution = any(r.role.scope_level == "institution" for r in u.roles)
        if issue and issue.department_id and not (issue.department_id in depts or institution or "dean" in keys):
            continue
        out.append({"id": u.id, "name": u.display_name, "title": u.job_title})
    return sorted(out, key=lambda x: x["name"])


@router.get("/issues/{iid}")
def get_issue(iid: int, ctx: Ctx = Depends(require("view_issues"))):
    i = _load_issue(ctx, iid)
    depts = intel.dept_map(ctx.db)
    ev = [intel.message_ref(ctx.scope, e.message, depts) for e in i.evidence]
    sig = ctx.db.scalar(select(m.Signal).where(m.Signal.issue_id == i.id))
    can_edit = ctx.scope.can("manage_issues") and (
        ctx.scope.covers_department(i.department_id) or i.assignee_user_id == ctx.user.id
        or i.created_by == ctx.user.id)
    return {**intel.issue_row(i, depts),
            "events": [{"id": e.id, "at": e.at.isoformat(), "kind": e.kind, "from": e.from_value, "to": e.to_value,
                        "note": e.note, "actor": e.actor.display_name if e.actor else "NexSight"} for e in i.events],
            "evidence": sorted(ev, key=lambda x: x["created_at"]), "signal_id": sig.id if sig else None,
            "can_edit": can_edit, "can_assign": can_edit and ctx.scope.can("assign_issues"),
            "assignable": _assignable(ctx, i) if can_edit and ctx.scope.can("assign_issues") else [],
            "created_by": ctx.db.get(m.User, i.created_by).display_name if i.created_by else "NexSight (AI-proposed)"}


class IssueCreate(BaseModel):
    title: str = Field(min_length=4, max_length=255)
    description: str = Field("", max_length=8000)
    category: str
    department_id: int | None = None
    priority: str = Field("medium", pattern="^(low|medium|high|critical)$")
    message_ids: list[int] = []


@router.post("/issues")
def create_issue(body: IssueCreate, ctx: Ctx = Depends(require("manage_issues"))):
    if body.category not in CATEGORY_LABELS:
        raise HTTPException(422, "Unknown category")
    if body.department_id and not ctx.scope.covers_department(body.department_id) and \
            body.department_id not in ctx.scope.teaching_department_ids:
        raise HTTPException(403, "Department outside your scope")
    i = m.Issue(ref=next_issue_ref(ctx.db), title=body.title, description=body.description, category=body.category,
                department_id=body.department_id, priority=body.priority, status="new", source="manual",
                created_by=ctx.user.id, due_at=m.utcnow() + timedelta(days=7))
    ctx.db.add(i)
    ctx.db.flush()
    # only evidence the creator can actually read may be attached
    for mid in body.message_ids[:50]:
        msg = ctx.db.get(m.Message, mid)
        if msg and ctx.scope.can_read_message(msg.conversation_id):
            ctx.db.add(m.IssueEvidence(issue_id=i.id, message_id=mid))
    ctx.db.add(m.IssueEvent(issue_id=i.id, kind="created", to_value="new", actor_user_id=ctx.user.id))
    audit(ctx.db, ctx.user.id, "issue.create", "issue", i.ref, ctx.ip)
    ctx.db.commit()
    return {"id": i.id, "ref": i.ref}


class IssueUpdate(BaseModel):
    status: str | None = None
    assignee_user_id: int | None = None
    priority: str | None = Field(None, pattern="^(low|medium|high|critical)$")
    comment: str | None = Field(None, max_length=4000)
    resolution_notes: str | None = Field(None, max_length=4000)


@router.patch("/issues/{iid}")
def update_issue(iid: int, body: IssueUpdate, ctx: Ctx = Depends(require("manage_issues"))):
    i = _load_issue(ctx, iid)
    s = ctx.scope
    if not (s.covers_department(i.department_id) or i.assignee_user_id == ctx.user.id or i.created_by == ctx.user.id):
        raise HTTPException(403, "You cannot modify this issue")
    ev = []
    if body.status and body.status != i.status:
        if body.status not in m.ISSUE_STATUSES:
            raise HTTPException(422, "Invalid status")
        if body.status in ("resolved", "closed") and not (body.resolution_notes or i.resolution_notes):
            raise HTTPException(422, "Resolution notes are required to resolve or close an issue")
        if body.status == "verified" and i.status in ("new", "awaiting_verification") and not s.can("assign_issues"):
            raise HTTPException(403, "Verification requires an authority who can assign issues")
        ev.append(m.IssueEvent(kind="status", from_value=i.status, to_value=body.status, actor_user_id=ctx.user.id,
                               note=body.resolution_notes if body.status in ("resolved", "closed") else None))
        i.status = body.status
        if body.status in ("resolved", "closed"):
            i.resolved_at = i.resolved_at or m.utcnow()
        else:
            i.resolved_at = None
        if i.created_by and i.created_by != ctx.user.id:
            push(ctx.db, i.created_by, "issue", f"{i.ref} is now {body.status.replace('_', ' ')}", i.title,
                 f"/issues/{i.id}")
    if body.assignee_user_id is not None and body.assignee_user_id != i.assignee_user_id:
        if not s.can("assign_issues"):
            raise HTTPException(403, "Requires capability: assign_issues")
        allowed = {u["id"] for u in _assignable(ctx, i)}
        if body.assignee_user_id not in allowed:
            raise HTTPException(422, "That person's responsibilities do not cover this issue's department")
        who = ctx.db.get(m.User, body.assignee_user_id)
        ev.append(m.IssueEvent(kind="assign", from_value=i.assignee.display_name if i.assignee else None,
                               to_value=who.display_name, actor_user_id=ctx.user.id))
        i.assignee_user_id = who.id
        if i.status in ("new", "awaiting_verification", "verified"):
            ev.append(m.IssueEvent(kind="status", from_value=i.status, to_value="assigned", actor_user_id=ctx.user.id))
            i.status = "assigned"
        push(ctx.db, who.id, "issue", f"{i.ref} assigned to you", i.title, f"/issues/{i.id}", "attention")
    if body.priority and body.priority != i.priority:
        ev.append(m.IssueEvent(kind="priority", from_value=i.priority, to_value=body.priority, actor_user_id=ctx.user.id))
        i.priority = body.priority
    if body.resolution_notes:
        i.resolution_notes = body.resolution_notes
    if body.comment:
        ev.append(m.IssueEvent(kind="comment", note=body.comment, actor_user_id=ctx.user.id))
    for e in ev:
        e.issue_id = i.id
        ctx.db.add(e)
    if ev:
        i.updated_at = m.utcnow()
    audit(ctx.db, ctx.user.id, "issue.update", "issue", i.ref, ctx.ip, **body.model_dump(exclude_none=True))
    ctx.db.commit()
    return get_issue(iid, ctx)


# ====================================================================== conversations
@router.get("/conversations")
def list_conversations(ctx: Ctx = Depends(require("view_conversations"))):
    depts = intel.dept_map(ctx.db)
    convs = ctx.db.scalars(select(m.Conversation).where(ctx.scope.conversation_clause())
                           .order_by(m.Conversation.department_id, m.Conversation.name)).all()
    counts = dict(ctx.db.execute(select(m.Message.conversation_id, func.count()).where(
        m.Message.conversation_id.in_([c.id for c in convs] or [-1])).group_by(m.Message.conversation_id)).all())
    last = dict(ctx.db.execute(select(m.Message.conversation_id, func.max(m.Message.created_at)).where(
        m.Message.conversation_id.in_([c.id for c in convs] or [-1])).group_by(m.Message.conversation_id)).all())
    return [{"id": c.id, "name": c.name, "kind": c.kind, "department": depts.get(c.department_id),
             "subject": c.subject, "class_label": c.class_label, "policy": c.policy, "is_demo": c.is_demo,
             "access": "member" if c.id in ctx.scope.member_conversation_ids else "institutional (role scope)",
             "messages": counts.get(c.id, 0), "last_activity": last[c.id].isoformat() if c.id in last else None,
             "web_url": c.web_url} for c in convs]


@router.get("/conversations/{cid}/messages")
def conversation_messages(cid: int, category: str | None = None, q: str | None = None,
                          limit: int = Query(200, le=500), ctx: Ctx = Depends(require("view_conversations"))):
    if not ctx.scope.can_read_message(cid):
        raise HTTPException(403, "You are not authorised to read this conversation")
    stmt = (select(m.Message).where(m.Message.conversation_id == cid, m.Message.deleted.is_(False))
            .options(selectinload(m.Message.insight)).order_by(m.Message.created_at.desc()).limit(limit))
    if q:
        stmt = stmt.where(m.Message.body_text.ilike(f"%{q}%"))
    if category:
        stmt = stmt.join(m.MessageInsight).where(m.MessageInsight.category == category)
    rows = ctx.db.scalars(stmt).all()
    audit(ctx.db, ctx.user.id, "conversation.read", "conversation", cid, ctx.ip, count=len(rows))
    ctx.db.commit()
    return [{"id": x.id, "parent_id": x.parent_id, "sender": x.sender_name, "sender_type": x.sender_type,
             "text": x.body_text if not x.redacted else None, "redacted": x.redacted,
             "created_at": x.created_at.isoformat(), "web_url": x.web_url,
             "insight": {"category": x.insight.category, "label": CATEGORY_LABELS.get(x.insight.category),
                         "is_question": x.insight.is_question, "answer_state": x.insight.answer_state,
                         "urgency": x.insight.urgency, "confidence": x.insight.confidence,
                         "injection_flag": x.insight.injection_flag, "subject": x.insight.subject,
                         "evidence": x.insight.rationale.get("evidence", {})} if x.insight else None}
            for x in reversed(rows)]


# ====================================================================== departments
@router.get("/departments")
def departments(days: int = 30, ctx: Ctx = Depends(get_ctx)):
    if ctx.scope.insight_scope not in ("institution", "division", "department"):
        raise HTTPException(403, "Department intelligence is not part of your role")
    return intel.department_overview(ctx.db, ctx.scope, days)


@router.get("/departments/{code}")
def department_detail(code: str, days: int = 30, ctx: Ctx = Depends(get_ctx)):
    d = ctx.db.scalar(select(m.Department).where(m.Department.code == code))
    if not d or ctx.scope.insight_scope not in ("institution", "division", "department") \
            or not ctx.scope.covers_department(d.id):
        raise HTTPException(404, "Department not found in your scope")
    depts = intel.dept_map(ctx.db)
    s = ctx.scope
    return {"department": {"id": d.id, "code": d.code, "name": d.name, "division": d.division.name if d.division else None},
            "overview": next((x for x in intel.department_overview(ctx.db, s, days) if x["id"] == d.id), None),
            "categories": intel.category_distribution(ctx.db, s, days, department=code),
            "activity": intel.weekly_activity(ctx.db, s, department=code),
            "signals": [intel.signal_row(x, depts) for x in intel.signals(ctx.db, s, department=code)],
            "issues": [intel.issue_row(x, depts) for x in intel.issues(ctx.db, s, department=code, status=intel.OPEN_ISSUE)],
            "classes": [c for c in intel.class_breakdown(ctx.db, s, days)
                        if c["class"] and c["class"].startswith(d.code)],
            "faculty_response": [f for f in intel.faculty_response_patterns(ctx.db, s, days)]
            if s.covers_department(d.id) else [],
            "queries": intel.query_summary(ctx.db, s, days)}


# ====================================================================== security
def _inc_detail(ctx: Ctx, x: m.SecurityIncident, depts, full: bool) -> dict:
    out = {"id": x.id, "domain": x.domain, "kind": x.kind, "severity": x.severity, "confidence": x.confidence,
           "status": x.status, "department": depts.get(x.department_id), "conversation_kind": x.conversation.kind,
           "created_at": x.created_at.isoformat(), "updated_at": x.updated_at.isoformat(), "summary": x.summary,
           "review_notes": x.review_notes, "message_count": len(x.message_ids)}
    if full:
        msgs = ctx.db.scalars(select(m.Message).where(m.Message.id.in_(x.message_ids)).options(
            selectinload(m.Message.conversation)).order_by(m.Message.created_at)).all()
        # Restricted reviewers see the flagged messages themselves (need-to-know), even from insights-only
        # sources: that is the purpose of the restricted review capability. Access is audited.
        out["messages"] = [{"id": mm.id, "sender": mm.sender_name, "text": mm.body_text,
                            "created_at": mm.created_at.isoformat(), "conversation": mm.conversation.name}
                           for mm in msgs]
        subj = ctx.db.get(m.User, x.subject_user_id) if x.subject_user_id else None
        tgt = ctx.db.get(m.User, x.target_user_id) if x.target_user_id else None
        out.update(rationale=x.rationale, subject=subj.display_name if subj else None,
                   target=tgt.display_name if tgt else None,
                   reviewer=ctx.db.get(m.User, x.reviewer_id).display_name if x.reviewer_id else None,
                   can_review=ctx.scope.can("review_security"))
    return out


@router.get("/security/incidents")
def security_incidents(status: str | None = None,
                       ctx: Ctx = Depends(require("view_security_conduct", "view_security_scam", any_of=True))):
    depts = intel.dept_map(ctx.db)
    rows = intel.incidents(ctx.db, ctx.scope, _csv(status))
    return {"items": [_inc_detail(ctx, x, depts, False) for x in rows],
            "domains": [d for d, c in (("conduct", "view_security_conduct"), ("scam", "view_security_scam"))
                        if ctx.scope.can(c)]}


@router.get("/security/incidents/{iid}")
def security_incident(iid: int, ctx: Ctx = Depends(require("view_security_conduct", "view_security_scam", any_of=True))):
    x = ctx.db.scalar(select(m.SecurityIncident).where(m.SecurityIncident.id == iid, ctx.scope.incident_clause()))
    if not x:
        raise HTTPException(404, "Incident not found")
    audit(ctx.db, ctx.user.id, "security.view", "incident", x.id, ctx.ip, domain=x.domain)
    ctx.db.commit()
    return _inc_detail(ctx, x, intel.dept_map(ctx.db), True)


class IncidentReview(BaseModel):
    status: str = Field(pattern="^(under_review|confirmed|false_positive|referred|flagged)$")
    notes: str = Field(min_length=3, max_length=4000)


@router.post("/security/incidents/{iid}/review")
def review_incident(iid: int, body: IncidentReview, ctx: Ctx = Depends(require("review_security"))):
    x = ctx.db.scalar(select(m.SecurityIncident).where(m.SecurityIncident.id == iid, ctx.scope.incident_clause()))
    if not x:
        raise HTTPException(404, "Incident not found")
    old = x.status
    x.status, x.review_notes, x.reviewer_id, x.updated_at = body.status, body.notes, ctx.user.id, m.utcnow()
    audit(ctx.db, ctx.user.id, "security.review", "incident", x.id, ctx.ip, before=old, after=body.status)
    ctx.db.commit()
    return _inc_detail(ctx, x, intel.dept_map(ctx.db), True)


# ====================================================================== notifications
@router.get("/notifications")
def notifications(unread: bool = False, ctx: Ctx = Depends(get_ctx)):
    q = select(m.Notification).where(m.Notification.user_id == ctx.user.id)
    if unread:
        q = q.where(m.Notification.read_at.is_(None))
    rows = ctx.db.scalars(q.order_by(m.Notification.created_at.desc()).limit(200)).all()
    unread_n = ctx.db.scalar(select(func.count()).where(m.Notification.user_id == ctx.user.id,
                                                       m.Notification.read_at.is_(None)))
    return {"unread": unread_n, "items": [{"id": n.id, "kind": n.kind, "title": n.title, "body": n.body,
                                           "link": n.link, "severity": n.severity, "created_at": n.created_at.isoformat(),
                                           "read": n.read_at is not None} for n in rows]}


class MarkRead(BaseModel):
    ids: list[int] | None = None


@router.post("/notifications/read")
def mark_read(body: MarkRead, ctx: Ctx = Depends(get_ctx)):
    q = select(m.Notification).where(m.Notification.user_id == ctx.user.id, m.Notification.read_at.is_(None))
    if body.ids:
        q = q.where(m.Notification.id.in_(body.ids))
    for n in ctx.db.scalars(q):
        n.read_at = m.utcnow()
    ctx.db.commit()
    return {"ok": True}


# ====================================================================== global search
@router.get("/search")
def search(q: str = Query(min_length=2, max_length=100), ctx: Ctx = Depends(get_ctx)):
    s = ctx.scope
    like = f"%{q}%"
    depts = intel.dept_map(ctx.db)
    out = []
    for sig in ctx.db.scalars(select(m.Signal).where(s.signal_clause(), m.Signal.title.ilike(like)).limit(5)):
        out.append({"type": "signal", "id": sig.id, "title": sig.title, "path": f"/signals/{sig.id}"})
    if s.can("view_issues"):
        for i in ctx.db.scalars(select(m.Issue).where(s.issue_clause(), or_(m.Issue.title.ilike(like),
                                                                           m.Issue.ref.ilike(like))).limit(5)):
            out.append({"type": "issue", "id": i.id, "title": f"{i.ref} · {i.title}", "path": f"/issues/{i.id}"})
    if s.can("view_conversations") and s.raw_conversation_ids:
        for msg in ctx.db.scalars(select(m.Message).where(m.Message.conversation_id.in_(s.raw_conversation_ids),
                                                          m.Message.body_text.ilike(like), m.Message.redacted.is_(False))
                                  .order_by(m.Message.created_at.desc()).limit(6)):
            out.append({"type": "message", "id": msg.id, "title": msg.body_text[:110],
                        "subtitle": msg.sender_name, "path": f"/conversations/{msg.conversation_id}?m={msg.id}"})
    if s.insight_scope in ("institution", "division", "department"):
        for d in ctx.db.scalars(select(m.Department).where(s.dept_clause(m.Department.id), or_(
                m.Department.name.ilike(like), m.Department.code.ilike(like)))):
            out.append({"type": "department", "id": d.id, "title": d.name, "path": f"/departments/{d.code}"})
    return out
