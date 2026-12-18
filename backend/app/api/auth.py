import json
from urllib.parse import urlencode
import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..core.config import get_settings
from ..core.db import get_db
from ..core import models as m
from ..core.audit import audit
from ..core.crypto import encrypt, decrypt
from ..core.security import create_session, destroy_session, get_ctx, Ctx
from ..services.identity import resolve_identity
from ..services import tokens

router = APIRouter(prefix="/api/auth", tags=["auth"])
FLOW_COOKIE = "nexsight_oauth_flow"


@router.get("/config")
def auth_config():
    s = get_settings()
    return {"demo_mode": s.demo_mode, "microsoft_configured": s.ms_configured,
            "tenant": s.ms_tenant_id if s.ms_configured else None, "app_name": s.app_name}


def _redirect_uri() -> str:
    return get_settings().public_api_url.rstrip("/") + "/api/auth/callback"


@router.get("/login")
def login(request: Request, intent: str = "signin"):
    s = get_settings()
    if not s.ms_configured:
        raise HTTPException(503, "Microsoft sign-in is not configured on this server")
    scopes = s.ms_login_scopes.split()
    if intent == "sync":  # incremental consent for message access (some scopes need admin consent)
        scopes += s.ms_sync_scopes.split()
    flow = tokens.msal_app().initiate_auth_code_flow(scopes, redirect_uri=_redirect_uri(),
                                                      prompt="select_account" if intent == "signin" else None)
    resp = RedirectResponse(flow["auth_uri"])
    resp.set_cookie(FLOW_COOKIE, encrypt(json.dumps({**flow, "intent": intent})), max_age=600, httponly=True,
                    secure=s.cookie_secure, samesite="lax", path="/api/auth")
    return resp


@router.get("/admin-consent-url")
def admin_consent_url():
    """Tenant-wide admin consent link (a Global Administrator / Privileged Role Administrator must open it)."""
    s = get_settings()
    if not s.ms_configured:
        raise HTTPException(503, "Microsoft is not configured")
    q = urlencode({"client_id": s.ms_client_id, "scope": "https://graph.microsoft.com/.default",
                   "redirect_uri": get_settings().frontend_url.rstrip("/") + "/admin/sources"})
    return {"url": f"https://login.microsoftonline.com/{s.ms_tenant_id}/v2.0/adminconsent?{q}"}


def _graph_get(token: str, path: str) -> dict:
    r = httpx.get(get_settings().ms_graph_base + path, headers={"Authorization": f"Bearer {token}"}, timeout=20)
    r.raise_for_status()
    return r.json()


@router.get("/callback")
def callback(request: Request, db: Session = Depends(get_db)):
    s = get_settings()
    raw = request.cookies.get(FLOW_COOKIE)
    if not raw:
        raise HTTPException(400, "Sign-in session expired; please start again")
    flow = json.loads(decrypt(raw))
    intent = flow.pop("intent", "signin")
    import msal
    cache = msal.SerializableTokenCache()
    app = tokens.msal_app(cache)
    result = app.acquire_token_by_auth_code_flow(flow, dict(request.query_params))
    if "error" in result:
        audit(db, None, "auth.failed", detail=result.get("error_description", result["error"])[:300])
        db.commit()
        return RedirectResponse(f"{s.frontend_url}/login?error={result['error']}")
    claims = result.get("id_token_claims", {})
    tid, oid = claims.get("tid"), claims.get("oid")
    if s.allowed_tenants and tid not in s.allowed_tenants:
        audit(db, None, "auth.tenant_rejected", detail={"tid": tid})
        db.commit()
        return RedirectResponse(f"{s.frontend_url}/login?error=tenant_not_allowed")
    token = result["access_token"]
    profile = _graph_get(token, "/me?$select=id,displayName,mail,userPrincipalName,jobTitle,department")
    groups = claims.get("groups")
    if groups is None:  # not emitted, or group overage (_claim_names) -> ask Graph (GroupMember.Read.All)
        try:
            groups, url = [], "/me/transitiveMemberOf/microsoft.graph.group?$select=id&$top=999"
            while url:
                page = _graph_get(token, url)
                groups += [g["id"] for g in page.get("value", [])]
                nxt = page.get("@odata.nextLink")
                url = nxt.replace(s.ms_graph_base, "") if nxt else None
        except httpx.HTTPError:
            groups = []
    user = db.scalar(select(m.User).where(m.User.entra_oid == oid))
    email = (profile.get("mail") or profile.get("userPrincipalName") or claims.get("preferred_username")).lower()
    if not user:
        user = db.scalar(select(m.User).where(m.User.email == email, m.User.entra_oid.is_(None)))
    if not user:
        user = m.User(entra_oid=oid, email=email, display_name=profile.get("displayName") or email, user_type="staff")
        db.add(user)
    user.entra_oid, user.tenant_id = oid, tid
    user.display_name = profile.get("displayName") or user.display_name
    user.job_title = profile.get("jobTitle")
    user.entra_groups = groups
    user.last_login_at = m.utcnow()
    db.flush()
    report = resolve_identity(db, user, claims.get("roles", []), groups)
    tokens.save_cache(db, user.id, cache, result.get("scope", "").split() if isinstance(result.get("scope"), str)
                      else result.get("scope"))
    resp = RedirectResponse(f"{s.frontend_url}/{'admin/sources' if intent == 'sync' else ''}")
    create_session(db, resp, user, "entra", {"tid": tid, "oid": oid, "roles": claims.get("roles", []),
                                             "groups_count": len(groups), "resolution": report})
    resp.delete_cookie(FLOW_COOKIE, path="/api/auth")
    audit(db, user.id, "auth.login", "user", user.id, request.client.host if request.client else None,
          method="entra", resolution=report)
    db.commit()
    return resp


# ------------------------------------------------------------------ demonstration identities
@router.get("/demo/personas")
def demo_personas(db: Session = Depends(get_db)):
    if not get_settings().demo_mode:
        raise HTTPException(404, "Demonstration mode is disabled")
    users = db.scalars(select(m.User).where(m.User.is_demo.is_(True), m.User.user_type == "staff")).all()
    out = []
    for u in users:
        if not (u.preferences or {}).get("demo_persona"):
            continue
        c = u.preferences.get("demo_claims", {})
        out.append({"id": u.id, "name": u.display_name, "title": u.job_title, "email": u.email,
                    "claims": {"app_roles": c.get("roles", []), "group_count": len(c.get("groups", []))}})
    order = ["Principal", "Dean", "Head, CSE", "Head, ECE", "Assistant Professor, CSE", "Associate Professor, ECE",
             "Coordinator", "Welfare", "Administrative", "IT", "Visiting"]
    out.sort(key=lambda p: next((i for i, k in enumerate(order) if k in (p["title"] or "")), 99))
    return out


class DemoLogin(BaseModel):
    user_id: int


@router.post("/demo/login")
def demo_login(body: DemoLogin, request: Request, response: Response, db: Session = Depends(get_db)):
    if not get_settings().demo_mode:
        raise HTTPException(404, "Demonstration mode is disabled")
    user = db.get(m.User, body.user_id)
    if not user or not user.is_demo or not (user.preferences or {}).get("demo_persona"):
        raise HTTPException(404, "Unknown demonstration identity")
    c = user.preferences.get("demo_claims", {})
    # The same resolver used for Entra ID tokens runs against the persona's simulated claims.
    report = resolve_identity(db, user, c.get("roles", []), c.get("groups", []), source_tag="demo")
    user.last_login_at = m.utcnow()
    csrf = create_session(db, response, user, "demo", {"simulated_claims": c, "resolution": report})
    audit(db, user.id, "auth.login", "user", user.id, request.client.host if request.client else None, method="demo")
    db.commit()
    return {"ok": True, "csrf_token": csrf}


@router.post("/logout")
def logout(request: Request, response: Response, ctx: Ctx = Depends(get_ctx)):
    audit(ctx.db, ctx.user.id, "auth.logout", "user", ctx.user.id, ctx.ip)
    destroy_session(ctx.db, request, response)
    ctx.db.commit()
    return {"ok": True}
