from fastapi import APIRouter, Depends
from pydantic import BaseModel
from ..core.security import get_ctx, Ctx
from ..core.config import get_settings

router = APIRouter(prefix="/api/me", tags=["me"])

NAV = [  # (key, label, path, predicate)
    ("overview", "Overview", "/", lambda s: bool(s.roles)),
    ("pulse", "Institutional Pulse", "/pulse", lambda s: s.insight_scope in ("institution", "division", "department")),
    ("queries", "Student Queries", "/queries", lambda s: s.can("view_own_queries") or s.can("view_department_queries")),
    ("signals", "Silent Signals", "/signals", lambda s: s.insight_scope in ("institution", "division", "department")
     or s.can("view_welfare_signals") or bool(s.teaching_conversation_ids)),
    ("issues", "Issues", "/issues", lambda s: s.can("view_issues")),
    ("conversations", "Conversations", "/conversations", lambda s: s.can("view_conversations") and bool(s.raw_conversation_ids)),
    ("departments", "Departments", "/departments", lambda s: s.insight_scope in ("institution", "division")
     or (s.insight_scope == "department" and len(s.department_ids or []) > 1)),
    ("security", "Security Intelligence", "/security", lambda s: s.can("view_security_conduct") or s.can("view_security_scam")),
    ("assistant", "NexSight AI", "/assistant", lambda s: s.can("use_assistant")),
    ("reports", "Reports", "/reports", lambda s: s.can("generate_reports")),
    ("notifications", "Notifications", "/notifications", lambda s: True),
    ("admin", "Administration", "/admin", lambda s: s.can("admin_identity") or s.can("admin_sources") or s.can("view_audit")),
    ("settings", "Settings", "/settings", lambda s: True),
]


def experience(scope) -> str:
    if not scope.roles:
        return "unverified"
    if scope.insight_scope in ("institution", "division", "department"):
        return scope.insight_scope
    keys = {r.key for r in scope.roles}
    if "teacher" in keys:
        return "teacher"
    if scope.can("view_welfare_signals"):
        return "welfare"
    if scope.can("admin_sources"):
        return "it"
    if scope.insight_scope == "operations":
        return "operations"
    return "teacher"


@router.get("")
def me(ctx: Ctx = Depends(get_ctx)):
    u, s = ctx.user, ctx.scope
    return {
        "user": {"id": u.id, "name": u.display_name, "email": u.email, "title": u.job_title,
                 "is_demo": u.is_demo, "mapping_verified": u.mapping_verified},
        "auth_method": ctx.session.auth_method,
        "csrf_token": ctx.session.csrf_token,
        "roles": [{"key": ur.role.key, "name": ur.role.name, "source": ur.source, "scope_level": ur.role.scope_level}
                  for ur in sorted(u.roles, key=lambda x: x.role.rank)],
        "primary_role": s.primary_role.name if s.primary_role else None,
        "departments": [{"id": d.department_id, "code": d.department.code, "name": d.department.name,
                         "relation": d.relation, "source": d.source} for d in u.department_scopes],
        "divisions": [{"id": d.division_id, "name": d.division.name} for d in u.division_scopes],
        "teaching": [{"subject": t.subject, "class": t.class_label, "conversation_id": t.conversation_id}
                     for t in u.teaching],
        "experience": experience(s),
        "scope": s.summary(),
        "nav": [{"key": k, "label": label, "path": p} for k, label, p, pred in NAV if pred(s)],
        "demo_mode": get_settings().demo_mode,
        "preferences": u.preferences.get("ui", {}) if u.preferences else {},
        "notification_prefs": (u.preferences or {}).get("notifications", {}),
    }


class Prefs(BaseModel):
    ui: dict | None = None
    notifications: dict | None = None


@router.put("/preferences")
def set_prefs(body: Prefs, ctx: Ctx = Depends(get_ctx)):
    p = dict(ctx.user.preferences or {})
    if body.ui is not None:
        p["ui"] = {**p.get("ui", {}), **body.ui}
    if body.notifications is not None:
        allowed = {"query", "signal", "issue", "security", "escalation", "digest"}
        p["notifications"] = {k: bool(v) for k, v in body.notifications.items() if k in allowed}
    ctx.user.preferences = p
    ctx.db.commit()
    return {"ok": True}
