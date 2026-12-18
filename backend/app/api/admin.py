from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, func, or_, delete
from sqlalchemy.orm import selectinload
from ..core.security import require, Ctx
from ..core import models as m
from ..core.audit import audit
from ..core.capabilities import CAPABILITIES
from ..core.config import get_settings
from ..services.retention import get_policy, purge_expired

router = APIRouter(prefix="/api/admin", tags=["admin"])
ident = require("admin_identity")
sources = require("admin_sources")


# ---------------------------------------------------------------- reference data
@router.get("/meta")
def meta(ctx: Ctx = Depends(require("admin_identity", "admin_sources", "view_audit", any_of=True))):
    return {"roles": [{"id": r.id, "key": r.key, "name": r.name, "scope_level": r.scope_level, "rank": r.rank,
                       "capabilities": r.capabilities, "entra_app_role": r.entra_app_role, "description": r.description,
                       "is_system": r.is_system} for r in ctx.db.scalars(select(m.Role).order_by(m.Role.rank))],
            "capabilities": CAPABILITIES,
            "departments": [{"id": d.id, "code": d.code, "name": d.name, "division_id": d.division_id}
                            for d in ctx.db.scalars(select(m.Department).order_by(m.Department.code))],
            "divisions": [{"id": d.id, "code": d.code, "name": d.name} for d in ctx.db.scalars(select(m.Division))],
            "microsoft_configured": get_settings().ms_configured,
            "can": {k: ctx.scope.can(k) for k in ("admin_identity", "admin_sources", "view_audit", "manage_retention")}}


# ---------------------------------------------------------------- users & mappings
@router.get("/users")
def users(q: str | None = None, unverified: bool = False, ctx: Ctx = Depends(ident)):
    stmt = select(m.User).where(m.User.user_type == "staff").options(
        selectinload(m.User.roles).selectinload(m.UserRole.role),
        selectinload(m.User.department_scopes).selectinload(m.UserDepartmentScope.department),
        selectinload(m.User.division_scopes).selectinload(m.UserDivisionScope.division))
    if q:
        stmt = stmt.where(or_(m.User.display_name.ilike(f"%{q}%"), m.User.email.ilike(f"%{q}%")))
    if unverified:
        stmt = stmt.where(or_(m.User.mapping_verified.is_(False), ~m.User.roles.any()))
    return [{"id": u.id, "name": u.display_name, "email": u.email, "title": u.job_title, "is_demo": u.is_demo,
             "is_active": u.is_active, "mapping_verified": u.mapping_verified,
             "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None,
             "entra_groups": len(u.entra_groups or []),
             "roles": [{"id": r.role.id, "key": r.role.key, "name": r.role.name, "source": r.source} for r in u.roles],
             "departments": [{"id": d.department_id, "code": d.department.code, "relation": d.relation,
                              "source": d.source} for d in u.department_scopes],
             "divisions": [{"id": d.division_id, "name": d.division.name, "source": d.source} for d in u.division_scopes]}
            for u in ctx.db.scalars(stmt.order_by(m.User.display_name)).unique()]


class Assignment(BaseModel):
    role_ids: list[int] = []
    departments: list[dict] = []  # [{department_id, relation}]
    division_ids: list[int] = []
    verified: bool | None = None
    is_active: bool | None = None


@router.put("/users/{uid}")
def set_assignment(uid: int, body: Assignment, ctx: Ctx = Depends(ident)):
    """Set administrator-managed assignments. Entra-derived roles (app roles/group mappings) are left intact."""
    u = ctx.db.get(m.User, uid)
    if not u or u.user_type != "staff":
        raise HTTPException(404, "User not found")
    if u.id == ctx.user.id and body.is_active is False:
        raise HTTPException(422, "You cannot deactivate yourself")
    before = {"roles": [r.role.key for r in u.roles], "verified": u.mapping_verified}
    ctx.db.execute(delete(m.UserRole).where(m.UserRole.user_id == uid, m.UserRole.source == "admin"))
    ctx.db.execute(delete(m.UserDepartmentScope).where(m.UserDepartmentScope.user_id == uid,
                                                       m.UserDepartmentScope.source == "admin"))
    ctx.db.execute(delete(m.UserDivisionScope).where(m.UserDivisionScope.user_id == uid,
                                                     m.UserDivisionScope.source == "admin"))
    ctx.db.flush()
    have = {r.role_id for r in ctx.db.scalars(select(m.UserRole).where(m.UserRole.user_id == uid))}
    for rid in set(body.role_ids) - have:
        if not ctx.db.get(m.Role, rid):
            raise HTTPException(422, f"Unknown role {rid}")
        ctx.db.add(m.UserRole(user_id=uid, role_id=rid, source="admin", assigned_by=ctx.user.id))
    hd = {(d.department_id, d.relation) for d in ctx.db.scalars(select(m.UserDepartmentScope).where(
        m.UserDepartmentScope.user_id == uid))}
    for d in body.departments:
        key = (int(d["department_id"]), d.get("relation", "member"))
        if key[1] not in ("head", "member", "coordinator", "welfare"):
            raise HTTPException(422, "Invalid relation")
        if key not in hd:
            ctx.db.add(m.UserDepartmentScope(user_id=uid, department_id=key[0], relation=key[1], source="admin"))
            hd.add(key)
    hv = {d.division_id for d in ctx.db.scalars(select(m.UserDivisionScope).where(m.UserDivisionScope.user_id == uid))}
    for v in set(body.division_ids) - hv:
        ctx.db.add(m.UserDivisionScope(user_id=uid, division_id=v, source="admin"))
    if body.verified is not None:
        u.mapping_verified = body.verified
    if body.is_active is not None:
        u.is_active = body.is_active
    audit(ctx.db, ctx.user.id, "admin.user_assignment", "user", uid, ctx.ip, before=before,
          after=body.model_dump())
    ctx.db.commit()
    return {"ok": True}


@router.get("/group-mappings")
def group_mappings(ctx: Ctx = Depends(ident)):
    return [{"id": g.id, "entra_group_id": g.entra_group_id, "group_name": g.group_name, "role": g.role.key,
             "role_id": g.role_id, "department": g.department.code if g.department else None,
             "department_id": g.department_id, "division": g.division.name if g.division else None,
             "division_id": g.division_id, "relation": g.relation}
            for g in ctx.db.scalars(select(m.GroupRoleMapping).order_by(m.GroupRoleMapping.group_name))]


class GroupMapping(BaseModel):
    entra_group_id: str = Field(pattern=r"^[0-9a-fA-F-]{36}$")
    group_name: str = Field(min_length=1, max_length=200)
    role_id: int
    department_id: int | None = None
    division_id: int | None = None
    relation: str = Field("member", pattern="^(head|member|coordinator|welfare)$")


@router.post("/group-mappings")
def add_group_mapping(body: GroupMapping, ctx: Ctx = Depends(ident)):
    g = m.GroupRoleMapping(**body.model_dump())
    ctx.db.add(g)
    audit(ctx.db, ctx.user.id, "admin.group_mapping.add", "group", body.entra_group_id, ctx.ip, **body.model_dump())
    ctx.db.commit()
    return {"id": g.id}


@router.delete("/group-mappings/{gid}")
def del_group_mapping(gid: int, ctx: Ctx = Depends(ident)):
    g = ctx.db.get(m.GroupRoleMapping, gid)
    if not g:
        raise HTTPException(404, "Not found")
    ctx.db.delete(g)
    audit(ctx.db, ctx.user.id, "admin.group_mapping.delete", "group", g.entra_group_id, ctx.ip)
    ctx.db.commit()
    return {"ok": True}


class RoleUpdate(BaseModel):
    capabilities: list[str]
    scope_level: str = Field(pattern="^(institution|division|department|self)$")
    entra_app_role: str | None = None


@router.put("/roles/{rid}")
def update_role(rid: int, body: RoleUpdate, ctx: Ctx = Depends(ident)):
    r = ctx.db.get(m.Role, rid)
    if not r:
        raise HTTPException(404, "Role not found")
    bad = [c for c in body.capabilities if c not in CAPABILITIES]
    if bad:
        raise HTTPException(422, f"Unknown capabilities: {bad}")
    if r.key == "it_admin" and "admin_identity" not in body.capabilities:
        raise HTTPException(422, "The IT Administrator role must keep admin_identity (prevents lock-out)")
    before = {"capabilities": r.capabilities, "scope_level": r.scope_level}
    r.capabilities, r.scope_level, r.entra_app_role = sorted(set(body.capabilities)), body.scope_level, body.entra_app_role
    audit(ctx.db, ctx.user.id, "admin.role.update", "role", r.key, ctx.ip, before=before, after=body.model_dump())
    ctx.db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- data sources & sync
def _src(d: m.DataSource, db) -> dict:
    last = db.scalar(select(m.SyncRun).where(m.SyncRun.data_source_id == d.id).order_by(m.SyncRun.started_at.desc()).limit(1))
    return {"id": d.id, "name": d.name, "kind": d.kind, "mode": d.mode, "enabled": d.enabled, "status": d.status,
            "status_detail": d.status_detail, "is_demo": d.is_demo, "config": d.config,
            "owner": db.get(m.User, d.owner_user_id).display_name if d.owner_user_id else None,
            "last_synced_at": d.last_synced_at.isoformat() if d.last_synced_at else None,
            "conversations": db.scalar(select(func.count(m.Conversation.id)).where(m.Conversation.data_source_id == d.id)),
            "last_run": {"status": last.status, "started_at": last.started_at.isoformat(),
                         "messages_new": last.messages_new} if last else None}


@router.get("/sources")
def list_sources(ctx: Ctx = Depends(sources)):
    return [_src(d, ctx.db) for d in ctx.db.scalars(select(m.DataSource).order_by(m.DataSource.id))]


class SourceIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    kind: str = Field(pattern="^(teams_channels|chats|meeting_transcripts)$")
    mode: str = Field(pattern="^(delegated|application)$")
    config: dict = {}


@router.post("/sources")
def create_source(body: SourceIn, ctx: Ctx = Depends(sources)):
    if not get_settings().ms_configured:
        raise HTTPException(409, "Configure Microsoft Entra ID first (see docs/MICROSOFT_INTEGRATION.md)")
    if body.kind == "chats" and body.mode != "delegated":
        raise HTTPException(422, "Chats are only synchronised with delegated access (the signed-in owner's own chats)")
    d = m.DataSource(name=body.name, kind=body.kind, mode=body.mode, config=body.config,
                     owner_user_id=ctx.user.id if body.mode == "delegated" else None)
    ctx.db.add(d)
    audit(ctx.db, ctx.user.id, "admin.source.create", "data_source", body.name, ctx.ip, **body.model_dump())
    ctx.db.commit()
    return _src(d, ctx.db)


class SourcePatch(BaseModel):
    enabled: bool | None = None
    config: dict | None = None


@router.patch("/sources/{sid}")
def patch_source(sid: int, body: SourcePatch, ctx: Ctx = Depends(sources)):
    d = ctx.db.get(m.DataSource, sid)
    if not d:
        raise HTTPException(404, "Not found")
    if body.enabled is not None:
        d.enabled = body.enabled
    if body.config is not None:
        d.config = body.config
    audit(ctx.db, ctx.user.id, "admin.source.update", "data_source", sid, ctx.ip, **body.model_dump(exclude_none=True))
    ctx.db.commit()
    return _src(d, ctx.db)


@router.post("/sources/{sid}/sync")
def sync_now(sid: int, ctx: Ctx = Depends(sources)):
    d = ctx.db.get(m.DataSource, sid)
    if not d:
        raise HTTPException(404, "Not found")
    from ..tasks import dispatch
    audit(ctx.db, ctx.user.id, "admin.source.sync", "data_source", sid, ctx.ip)
    ctx.db.commit()
    return {"queued": dispatch("sync_source", sid, "manual")}


@router.get("/sources/discover")
def discover(mode: str = Query("delegated", pattern="^(delegated|application)$"), ctx: Ctx = Depends(sources)):
    """List Teams available to connect (delegated: the admin's joined Teams; application: all Teams)."""
    from ..graph.client import GraphClient, GraphError
    from ..services import tokens
    try:
        if mode == "application":
            g = GraphClient(tokens.app_token)
            items = list(g.paged("/groups", **{"$filter": "resourceProvisioningOptions/Any(x:x eq 'Team')",
                                                "$select": "id,displayName"}))
        else:
            g = GraphClient(lambda: tokens.delegated_token(ctx.db, ctx.user.id,
                                                           ["https://graph.microsoft.com/Team.ReadBasic.All"]))
            items = list(g.paged("/me/joinedTeams"))
    except (GraphError, PermissionError, tokens.MicrosoftNotConfigured) as e:
        raise HTTPException(409, str(e))
    return [{"id": t["id"], "name": t.get("displayName")} for t in items]


@router.get("/sync-runs")
def sync_runs(source_id: int | None = None, ctx: Ctx = Depends(sources)):
    q = select(m.SyncRun).order_by(m.SyncRun.started_at.desc()).limit(50)
    if source_id:
        q = q.where(m.SyncRun.data_source_id == source_id)
    return [{"id": r.id, "source_id": r.data_source_id, "trigger": r.trigger, "status": r.status,
             "started_at": r.started_at.isoformat(), "finished_at": r.finished_at.isoformat() if r.finished_at else None,
             "conversations": r.conversations_scanned, "new": r.messages_new, "updated": r.messages_updated,
             "skipped": r.messages_skipped, "error": r.error, "log": r.log[-20:]} for r in ctx.db.scalars(q)]


@router.get("/conversations")
def admin_conversations(ctx: Ctx = Depends(sources)):
    depts = {d.id: d.code for d in ctx.db.scalars(select(m.Department))}
    return [{"id": c.id, "name": c.name, "kind": c.kind, "department": depts.get(c.department_id),
             "department_id": c.department_id, "policy": c.policy, "audience": c.audience,
             "membership_type": c.membership_type, "sync_enabled": c.sync_enabled, "is_demo": c.is_demo,
             "members": ctx.db.scalar(select(func.count()).where(m.ConversationMember.conversation_id == c.id)),
             "last_synced_at": c.last_synced_at.isoformat() if c.last_synced_at else None}
            for c in ctx.db.scalars(select(m.Conversation).order_by(m.Conversation.name))]


class ConvPatch(BaseModel):
    department_id: int | None = None
    policy: str | None = Field(None, pattern="^(members|members_and_scope|insights_only)$")
    audience: str | None = Field(None, pattern="^(student_class|faculty|leadership|mixed)$")
    sync_enabled: bool | None = None


@router.patch("/conversations/{cid}")
def patch_conversation(cid: int, body: ConvPatch, ctx: Ctx = Depends(sources)):
    c = ctx.db.get(m.Conversation, cid)
    if not c:
        raise HTTPException(404, "Not found")
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(c, k, v)
    audit(ctx.db, ctx.user.id, "admin.conversation.policy", "conversation", cid, ctx.ip, **body.model_dump(exclude_none=True))
    ctx.db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- audit & retention
@router.get("/audit")
def audit_log(action: str | None = None, limit: int = Query(200, le=1000), ctx: Ctx = Depends(require("view_audit"))):
    q = select(m.AuditLog).options(selectinload(m.AuditLog.user)).order_by(m.AuditLog.at.desc()).limit(limit)
    if action:
        q = q.where(m.AuditLog.action.ilike(f"{action}%"))
    return [{"id": a.id, "at": a.at.isoformat(), "user": a.user.display_name if a.user else "system",
             "action": a.action, "target": f"{a.target_type or ''}:{a.target_id or ''}".strip(":"), "detail": a.detail,
             "ip": a.ip} for a in ctx.db.scalars(q)]


@router.get("/retention")
def retention(ctx: Ctx = Depends(require("manage_retention"))):
    oldest = ctx.db.scalar(select(func.min(m.Message.created_at)).where(m.Message.redacted.is_(False)))
    return {**get_policy(ctx.db), "oldest_message": oldest.isoformat() if oldest else None,
            "redacted": ctx.db.scalar(select(func.count(m.Message.id)).where(m.Message.redacted.is_(True)))}


class RetentionIn(BaseModel):
    message_days: int = Field(ge=30, le=3650)


@router.put("/retention")
def set_retention(body: RetentionIn, ctx: Ctx = Depends(require("manage_retention"))):
    row = ctx.db.get(m.AppSetting, "retention") or m.AppSetting(key="retention", value={})
    row.value = {**(row.value or {}), "message_days": body.message_days}
    ctx.db.merge(row)
    audit(ctx.db, ctx.user.id, "admin.retention.update", "setting", "retention", ctx.ip, days=body.message_days)
    ctx.db.commit()
    return get_policy(ctx.db)


@router.post("/retention/purge")
def purge(ctx: Ctx = Depends(require("manage_retention"))):
    return purge_expired(ctx.db)


@router.post("/demo/reset")
def reset_demo(ctx: Ctx = Depends(require("admin_sources"))):
    if not get_settings().demo_mode:
        raise HTTPException(404, "Demonstration mode is disabled")
    from ..seed.demo import seed_demo
    stats = seed_demo(ctx.db)
    return stats
