from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from ..core.security import get_ctx, Ctx
from ..core.config import get_settings
from ..core import models as m
from ..core.audit import audit
from ..services import personal

router = APIRouter(prefix="/api/me", tags=["me"])

NAV = [  # (key, label, path, predicate)
    ("overview", "Overview", "/", lambda s: True),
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
    ("teams", "My Microsoft Teams", "/my-teams", lambda s: True),
    ("notifications", "Notifications", "/notifications", lambda s: True),
    ("admin", "Administration", "/admin", lambda s: s.can("admin_identity") or s.can("admin_sources") or s.can("view_audit")),
    ("settings", "Settings", "/settings", lambda s: True),
]


def experience(scope) -> str:
    if not scope.roles:
        return "personal"  # own conversations only, until an administrator verifies an institutional role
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
    prof = personal.profile_of(ctx.db, u.id)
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
        "profile": personal.profile_dict(prof),
        "onboarding": _onboarding(ctx, prof),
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


# ---------------------------------------------------------------- onboarding / profile
def _onboarding(ctx: Ctx, prof) -> dict:
    st = get_settings()
    connected = personal.has_personal_source(ctx.db, ctx.user.id)
    scopes = personal.granted_scopes(ctx.db, ctx.user.id) if connected else set()
    complete = bool(prof and prof.completed_at)
    return {"profile_complete": complete, "teams_connected": connected,
            "channels_enabled": personal.CHANNEL_SCOPE in scopes,
            "microsoft_configured": st.ms_configured,
            "needs_onboarding": ctx.session.auth_method == "entra" and not complete}


def _clean(v: str | None, n: int) -> str | None:
    v = (v or "").strip()
    return v[:n] or None


class SubjectIn(BaseModel):
    subject: str = Field(max_length=80)
    class_: str | None = Field(default=None, alias="class", max_length=60)


class ProfileIn(BaseModel):
    preferred_name: str | None = Field(default=None, max_length=80)
    institution_name: str = Field(min_length=2, max_length=160)
    institution_type: str | None = None
    position: str = Field(min_length=2, max_length=120)
    department: str | None = Field(default=None, max_length=120)
    responsibilities: list[str] = Field(default_factory=list, max_length=20)
    audiences: list[str] = Field(default_factory=list, max_length=10)
    subjects: list[SubjectIn] = Field(default_factory=list, max_length=20)
    notes: str | None = Field(default=None, max_length=1500)

    @field_validator("institution_type")
    @classmethod
    def _itype(cls, v):
        return v if v in personal.INSTITUTION_TYPES else None

    @field_validator("responsibilities")
    @classmethod
    def _resp(cls, v):
        return [x for x in dict.fromkeys(v) if x in personal.RESPONSIBILITIES]

    @field_validator("audiences")
    @classmethod
    def _aud(cls, v):
        return [x for x in dict.fromkeys(v) if x in personal.AUDIENCES]


@router.get("/profile")
def get_profile(ctx: Ctx = Depends(get_ctx)):
    return {"profile": personal.profile_dict(personal.profile_of(ctx.db, ctx.user.id)),
            "options": {"responsibilities": {k: v[0] for k, v in personal.RESPONSIBILITIES.items()},
                        "audiences": personal.AUDIENCES, "institution_types": personal.INSTITUTION_TYPES}}


@router.put("/profile")
def put_profile(body: ProfileIn, ctx: Ctx = Depends(get_ctx)):
    p = personal.profile_of(ctx.db, ctx.user.id)
    if not p:
        p = m.UserProfile(user_id=ctx.user.id)
        ctx.db.add(p)
    p.preferred_name = _clean(body.preferred_name, 80)
    p.institution_name = _clean(body.institution_name, 160)
    p.institution_type = body.institution_type
    p.position = _clean(body.position, 120)
    p.department = _clean(body.department, 120)
    p.responsibilities = body.responsibilities
    p.audiences = body.audiences
    p.subjects = [{"subject": x.subject.strip(), "class": (x.class_ or "").strip() or None}
                  for x in body.subjects if x.subject.strip()]
    p.notes = _clean(body.notes, 1500)
    p.completed_at = p.completed_at or datetime.now(timezone.utc)
    p.updated_at = datetime.now(timezone.utc)
    audit(ctx.db, ctx.user.id, "profile.update", "user", ctx.user.id)
    ctx.db.commit()
    return {"profile": personal.profile_dict(p)}


# ---------------------------------------------------------------- personal Microsoft Teams connection
@router.get("/teams")
def teams_status(ctx: Ctx = Depends(get_ctx)):
    return personal.connection_status(ctx.db, ctx.user)


@router.post("/teams/sync")
def teams_sync(ctx: Ctx = Depends(get_ctx)):
    src = personal.personal_source(ctx.db, ctx.user.id)
    if not src or not src.enabled:
        raise HTTPException(409, "Connect Microsoft Teams first")
    if src.status == "running":
        return {"queued": False, "detail": "A sync is already running"}
    from ..tasks import dispatch
    audit(ctx.db, ctx.user.id, "teams.sync", "source", src.id)
    ctx.db.commit()
    dispatch("sync_source", src.id, "manual")
    return {"queued": True}


class TeamsSettings(BaseModel):
    chat_types: list[str] | None = None
    include_channels: bool | None = None


@router.put("/teams/settings")
def teams_settings(body: TeamsSettings, ctx: Ctx = Depends(get_ctx)):
    src = personal.personal_source(ctx.db, ctx.user.id)
    if not src:
        raise HTTPException(409, "Connect Microsoft Teams first")
    cfg = dict(src.config or {})
    if body.chat_types is not None:
        cfg["chat_types"] = [t for t in personal.CHAT_TYPES if t in body.chat_types]
    if body.include_channels is not None:
        cfg["include_channels"] = body.include_channels
    src.config = cfg
    audit(ctx.db, ctx.user.id, "teams.settings", "source", src.id, **cfg)
    ctx.db.commit()
    return {"config": cfg}


@router.delete("/teams")
def teams_disconnect(delete_data: bool = False, ctx: Ctx = Depends(get_ctx)):
    out = personal.disconnect(ctx.db, ctx.user, delete_data)
    audit(ctx.db, ctx.user.id, "teams.disconnect", "user", ctx.user.id, delete_data=delete_data)
    ctx.db.commit()
    return out


# ---------------------------------------------------------------- waiting for me
@router.get("/waiting")
def waiting(days: int = Query(30, ge=1, le=180), ctx: Ctx = Depends(get_ctx)):
    return {"items": personal.waiting_for_me(ctx.db, ctx.scope, ctx.user, days)}


class ItemState(BaseModel):
    state: str | None = None


@router.put("/waiting/{message_id}")
def set_waiting(message_id: int, body: ItemState, ctx: Ctx = Depends(get_ctx)):
    if body.state not in (None, "handled", "not_for_me"):
        raise HTTPException(400, "Unknown state")
    try:
        personal.set_item_state(ctx.db, ctx.scope, ctx.user, message_id, body.state)
    except PermissionError:
        raise HTTPException(404, "Not found")
    ctx.db.commit()
    return {"ok": True}
