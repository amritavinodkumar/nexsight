"""Role-adaptive overview. The *composition* differs by experience, not just the data."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy import select, func
from ..core.security import get_ctx, Ctx
from ..core import models as m
from ..services import intel, personal
from ..services.narrative import overview_narrative
from .me import experience

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("")
def dashboard(days: int = Query(30, ge=1, le=365), ctx: Ctx = Depends(get_ctx)):
    db, s = ctx.db, ctx.scope
    exp = experience(s)
    depts = intel.dept_map(db)
    out: dict = {"experience": exp, "days": days, "generated_at": m.utcnow().isoformat(),
                 "data_mode": _data_mode(db)}
    if exp == "personal":  # the person's own conversations, analysed in light of their self-described profile
        out.update(personal.personal_overview(db, s, ctx.user, days))
        out["narrative"] = personal.personal_narrative(out, ctx.user)
        return out
    if personal.has_personal_source(db, ctx.user.id):  # role holders who connected their own Teams
        out["waiting"] = personal.waiting_for_me(db, s, ctx.user, days, limit=8)
    if exp in ("institution", "division", "department"):
        sigs = intel.signals(db, s, state=["detected", "under_review", "verified"])
        iss = intel.issues(db, s, status=intel.OPEN_ISSUE)
        qsum = intel.query_summary(db, s, days)
        overview = intel.department_overview(db, s, days)
        out.update(
            departments=overview,
            matrix=intel.concern_matrix(db, s, days),
            categories=intel.category_distribution(db, s, days),
            activity=intel.weekly_activity(db, s),
            issue_flow=intel.issue_flow(db, s),
            signals=[intel.signal_row(x, depts) for x in sigs[:8]],
            signal_counts={"total": len(sigs), "high": sum(1 for x in sigs if x.impact == "high"),
                           "rising": sum(1 for x in sigs if x.trend in ("rising", "new"))},
            issues=[intel.issue_row(x, depts) for x in iss[:8]],
            issue_counts={"open": len(iss), "critical_high": sum(1 for x in iss if x.priority in ("critical", "high")),
                          "overdue": sum(1 for x in iss if x.due_at and x.due_at < m.utcnow()),
                          "awaiting_verification": sum(1 for x in iss if x.status in ("new", "awaiting_verification"))},
            queries=qsum,
        )
        if exp == "department":
            out["classes"] = intel.class_breakdown(db, s, days)
            out["faculty_response"] = intel.faculty_response_patterns(db, s, days)
            out["pending_queries"] = [intel.query_row(s, q, depts) for q in
                                      intel.queries(db, s, status=["pending", "follow_up"])[:10]]
        if s.can("view_security_conduct") or s.can("view_security_scam"):
            inc = intel.incidents(db, s, status=["flagged", "under_review"])
            out["security"] = {"open": len(inc), "high": sum(1 for x in inc if x.severity == "high"),
                               "conduct": sum(1 for x in inc if x.domain == "conduct"),
                               "scam": sum(1 for x in inc if x.domain == "scam")}
    elif exp == "teacher":
        qsum = intel.query_summary(db, s, days=60, mine_only=True)
        pend = intel.queries(db, s, status=["pending", "follow_up"], mine_only=True)
        out.update(
            queries=qsum,
            daily_summary=intel.daily_summary_sentence(qsum),
            pending_queries=[intel.query_row(s, q, depts) for q in sorted(pend, key=lambda q: q.asked_at)],
            issues=[intel.issue_row(x, depts) for x in intel.issues(db, s, status=intel.OPEN_ISSUE, assigned_to_me=True)],
            signals=[intel.signal_row(x, depts) for x in intel.signals(db, s, state=["detected", "under_review", "verified"])],
            activity=intel.weekly_activity(db, s),
            teaching=[{"subject": t.subject, "class": t.class_label, "conversation_id": t.conversation_id,
                       "pending": sum(1 for q in pend if q.conversation_id == t.conversation_id)}
                      for t in ctx.user.teaching],
        )
    elif exp == "welfare":
        inc = intel.incidents(db, s)
        out.update(
            signals=[intel.signal_row(x, depts) for x in intel.signals(db, s)],
            incidents=[_inc_row(x, depts) for x in inc],
            issues=[intel.issue_row(x, depts) for x in intel.issues(db, s, status=intel.OPEN_ISSUE)],
        )
    elif exp == "operations":
        iss = intel.issues(db, s)
        out.update(issues=[intel.issue_row(x, depts) for x in iss if x.status in intel.OPEN_ISSUE],
                   issue_flow=intel.issue_flow(db, s),
                   by_status=[{"status": st, "value": sum(1 for x in iss if x.status == st)} for st in m.ISSUE_STATUSES])
    elif exp == "it":
        runs = db.scalars(select(m.SyncRun).order_by(m.SyncRun.started_at.desc()).limit(8)).all()
        out.update(
            sources=[{"id": d.id, "name": d.name, "kind": d.kind, "mode": d.mode, "status": d.status,
                      "last_synced_at": d.last_synced_at.isoformat() if d.last_synced_at else None, "is_demo": d.is_demo}
                     for d in db.scalars(select(m.DataSource))],
            runs=[{"id": r.id, "status": r.status, "trigger": r.trigger, "started_at": r.started_at.isoformat(),
                   "messages_new": r.messages_new} for r in runs],
            incidents=[_inc_row(x, depts) for x in intel.incidents(db, s)],
            unverified_users=db.scalar(select(func.count(m.User.id)).where(m.User.user_type == "staff",
                                                                        m.User.mapping_verified.is_(False))),
            audit_24h=db.scalar(select(func.count(m.AuditLog.id)).where(
                m.AuditLog.at >= m.utcnow() - intel.timedelta(hours=24))),
        )
    out["narrative"] = overview_narrative(exp, out, ctx.user)
    return out


def _inc_row(x: m.SecurityIncident, depts):
    return {"id": x.id, "domain": x.domain, "kind": x.kind, "severity": x.severity, "confidence": x.confidence,
            "status": x.status, "department": depts.get(x.department_id), "created_at": x.created_at.isoformat(),
            "summary": x.summary}


def _data_mode(db) -> dict:
    demo = db.scalar(select(func.count(m.Message.id)).where(m.Message.is_demo.is_(True))) or 0
    live = db.scalar(select(func.count(m.Message.id)).where(m.Message.is_demo.is_(False))) or 0
    return {"demo_messages": demo, "live_messages": live,
            "label": "demonstration" if demo and not live else "live" if live and not demo else "mixed" if live else "empty"}
