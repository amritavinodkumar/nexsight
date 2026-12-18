"""Opaque server-side sessions (HttpOnly cookie) + CSRF header check + scope dependency."""
import secrets
from dataclasses import dataclass
from datetime import timedelta
from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session, selectinload
from sqlalchemy import select, delete
from .config import get_settings
from .db import get_db
from . import models as m
from .crypto import sha256
from .access import AccessScope, build_scope

COOKIE = "nexsight_session"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def create_session(db: Session, response: Response, user: m.User, method: str, claims: dict | None = None) -> str:
    s = get_settings()
    token = secrets.token_urlsafe(32)
    csrf = secrets.token_urlsafe(24)
    db.execute(delete(m.AuthSession).where(m.AuthSession.expires_at < m.utcnow()))
    db.add(m.AuthSession(id=sha256(token), user_id=user.id, auth_method=method, csrf_token=csrf,
                         claims=claims or {}, expires_at=m.utcnow() + timedelta(hours=s.session_ttl_hours)))
    response.set_cookie(COOKIE, token, httponly=True, secure=s.cookie_secure, samesite="lax",
                        max_age=s.session_ttl_hours * 3600, path="/")
    return csrf


def destroy_session(db: Session, request: Request, response: Response) -> None:
    token = request.cookies.get(COOKIE)
    if token:
        db.execute(delete(m.AuthSession).where(m.AuthSession.id == sha256(token)))
    response.delete_cookie(COOKIE, path="/")


@dataclass
class Ctx:
    db: Session
    user: m.User
    session: m.AuthSession
    scope: AccessScope
    ip: str | None


def _load_session(request: Request, db: Session) -> m.AuthSession:
    token = request.cookies.get(COOKIE)
    if not token:
        raise HTTPException(401, "Not authenticated")
    sess = db.get(m.AuthSession, sha256(token))
    if not sess or sess.expires_at < m.utcnow():
        raise HTTPException(401, "Session expired")
    if not sess.user.is_active:
        raise HTTPException(403, "Account disabled")
    if sess.auth_method == "demo" and not get_settings().demo_mode:
        raise HTTPException(401, "Demonstration sessions are disabled")
    if request.method not in SAFE_METHODS:
        if not secrets.compare_digest(request.headers.get("x-csrf-token", ""), sess.csrf_token):
            raise HTTPException(403, "CSRF token missing or invalid")
    return sess


def get_ctx(request: Request, db: Session = Depends(get_db)) -> Ctx:
    sess = _load_session(request, db)
    user = db.scalars(select(m.User).where(m.User.id == sess.user_id).options(
        selectinload(m.User.roles).selectinload(m.UserRole.role), selectinload(m.User.department_scopes),
        selectinload(m.User.division_scopes), selectinload(m.User.teaching))).one()
    return Ctx(db=db, user=user, session=sess, scope=build_scope(db, user),
               ip=request.client.host if request.client else None)


def require(*caps: str, any_of: bool = False):
    def dep(ctx: Ctx = Depends(get_ctx)) -> Ctx:
        have = [c in ctx.scope.capabilities for c in caps]
        if (any_of and not any(have)) or (not any_of and not all(have)):
            raise HTTPException(403, f"Requires capability: {' or '.join(caps) if any_of else ', '.join(caps)}")
        return ctx
    return dep
