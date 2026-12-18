"""Notification routing. Recipients are computed from the same AccessScope that guards the API, so a person is
only ever notified about records they are allowed to open."""
from collections import defaultdict
from datetime import timedelta
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload
from ..core import models as m
from ..core.access import build_scope, AccessScope


def _staff_scopes(db: Session) -> list[AccessScope]:
    users = db.scalars(select(m.User).where(m.User.user_type == "staff", m.User.is_active.is_(True)).options(
        selectinload(m.User.roles).selectinload(m.UserRole.role), selectinload(m.User.department_scopes),
        selectinload(m.User.division_scopes), selectinload(m.User.teaching))).all()
    return [build_scope(db, u) for u in users if u.roles]


def _prefs(user: m.User) -> dict:
    p = (user.preferences or {}).get("notifications", {})
    return {"query": p.get("query", True), "signal": p.get("signal", True), "issue": p.get("issue", True),
            "security": p.get("security", True), "escalation": p.get("escalation", True)}


def push(db: Session, user_id: int, kind: str, title: str, body: str = "", link: str | None = None,
         severity: str = "info", dedupe_key: str | None = None) -> m.Notification | None:
    if dedupe_key and db.scalar(select(m.Notification.id).where(m.Notification.user_id == user_id,
                                                                m.Notification.dedupe_key == dedupe_key)):
        return None
    n = m.Notification(user_id=user_id, kind=kind, title=title, body=body, link=link, severity=severity,
                       dedupe_key=dedupe_key)
    db.add(n)
    return n


def notify_pipeline_results(db: Session, queries, signals, incidents, issues) -> None:
    scopes = _staff_scopes(db)
    # Teachers: one digest per run for newly pending queries routed to them
    pending_by_user: dict[int, list] = defaultdict(list)
    for q in queries:
        if q.status == "pending" and q.assignee_user_id:
            pending_by_user[q.assignee_user_id].append(q)
    for uid, qs in pending_by_user.items():
        user = db.get(m.User, uid)
        if not user or not _prefs(user)["query"]:
            continue
        subj = defaultdict(int)
        for q in qs:
            subj[q.subject or "general"] += 1
        parts = ", ".join(f"{n} {s}" for s, n in sorted(subj.items(), key=lambda x: -x[1]))
        push(db, uid, "query", f"{len(qs)} student {'query needs' if len(qs) == 1 else 'queries may need'} your attention",
             f"Breakdown: {parts}.", "/queries", "attention",
             dedupe_key="q:" + ",".join(str(q.message_id) for q in sorted(qs, key=lambda x: x.message_id)[:20]))
    for sc in scopes:
        pr = _prefs(sc.user)
        if pr["signal"]:
            for s in signals:
                if s.impact != "high" or s.state != "detected":
                    continue
                if sc.insight_scope in ("institution", "division", "department") and sc.covers_department(s.department_id):
                    push(db, sc.user.id, "signal", f"Silent Signal: {s.title}",
                         f"{s.occurrences} related messages, confidence {s.confidence:.0%}. Detected pattern — not verified.",
                         f"/signals/{s.id}", "attention", dedupe_key=f"sig:{s.key}")
        if pr["security"]:
            for inc in incidents:
                cap = "view_security_conduct" if inc.domain == "conduct" else "view_security_scam"
                if sc.can(cap):
                    push(db, sc.user.id, "security", f"Potential {inc.kind.replace('_', ' ')} flagged for review",
                         "Restricted. Requires human verification before any action.", f"/security/{inc.id}",
                         "critical" if inc.severity == "high" else "attention", dedupe_key=f"inc:{inc.key}")
        if pr["issue"]:
            for iss in issues:
                if sc.can("assign_issues") and sc.insight_scope in ("institution", "division", "department") \
                        and sc.covers_department(iss.department_id):
                    push(db, sc.user.id, "issue", f"{iss.ref} proposed: awaiting verification", iss.title,
                         f"/issues/{iss.id}", "attention", dedupe_key=f"iss:{iss.ref}")


ESCALATION_HOURS = {"critical": 24, "high": 48, "medium": 120, "low": 240}


def run_escalations(db: Session) -> int:
    """Escalation reminders: open issues past their due date (or without movement beyond the SLA) remind the
    assignee, then escalate one level up (department head -> dean/principal)."""
    t = m.utcnow()
    count = 0
    issues = db.scalars(select(m.Issue).where(m.Issue.status.notin_(["resolved", "closed"]))).all()
    scopes = None
    for iss in issues:
        sla = timedelta(hours=ESCALATION_HOURS.get(iss.priority, 120))
        overdue = (iss.due_at and iss.due_at < t) or (iss.updated_at and t - iss.updated_at > sla)
        if not overdue:
            continue
        if iss.last_escalated_at and t - iss.last_escalated_at < timedelta(hours=24):
            continue
        scopes = scopes or _staff_scopes(db)
        level = iss.escalation_level + 1
        if iss.assignee_user_id:
            push(db, iss.assignee_user_id, "escalation", f"Reminder: {iss.ref} needs an update",
                 f"'{iss.title}' is past its expected response time.", f"/issues/{iss.id}", "attention",
                 dedupe_key=f"esc:{iss.id}:{level}:a")
        # escalate: level 1 -> department heads; level >= 2 -> division / institution leadership
        targets = []
        for sc in scopes:
            if not sc.can("assign_issues") or not sc.covers_department(iss.department_id):
                continue
            if level == 1 and sc.insight_scope == "department":
                targets.append(sc.user.id)
            elif level >= 2 and sc.insight_scope in ("division", "institution"):
                targets.append(sc.user.id)
        for uid in targets:
            push(db, uid, "escalation", f"Escalation: {iss.ref} unresolved ({iss.priority})", iss.title,
                 f"/issues/{iss.id}", "critical" if iss.priority in ("high", "critical") else "attention",
                 dedupe_key=f"esc:{iss.id}:{level}:{uid}")
        iss.escalation_level = level
        iss.last_escalated_at = t
        db.add(m.IssueEvent(issue_id=iss.id, kind="escalation", to_value=f"level {level}",
                            note=f"Automatic reminder/escalation (SLA {sla.days or sla.seconds // 3600}{'d' if sla.days else 'h'})."))
        count += 1
    db.commit()
    return count
