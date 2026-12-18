"""Microsoft token handling (MSAL). Token caches are encrypted at rest (Fernet) and never sent to the browser."""
from __future__ import annotations
import msal
from sqlalchemy.orm import Session
from ..core.config import get_settings
from ..core import models as m
from ..core.crypto import encrypt, decrypt

GRAPH_DEFAULT = "https://graph.microsoft.com/.default"


class MicrosoftNotConfigured(RuntimeError):
    pass


def authority() -> str:
    s = get_settings()
    return f"https://login.microsoftonline.com/{s.ms_tenant_id}"


def msal_app(cache: msal.SerializableTokenCache | None = None) -> msal.ConfidentialClientApplication:
    s = get_settings()
    if not s.ms_configured:
        raise MicrosoftNotConfigured("Microsoft Entra ID is not configured (NEXSIGHT_MS_TENANT_ID / CLIENT_ID / CLIENT_SECRET)")
    return msal.ConfidentialClientApplication(s.ms_client_id, authority=authority(),
                                              client_credential=s.ms_client_secret, token_cache=cache)


def load_cache(db: Session, user_id: int) -> msal.SerializableTokenCache:
    cache = msal.SerializableTokenCache()
    row = db.get(m.TokenCache, user_id)
    if row:
        cache.deserialize(decrypt(row.encrypted))
    return cache


def save_cache(db: Session, user_id: int, cache: msal.SerializableTokenCache, scopes: list[str] | None = None) -> None:
    if not cache.has_state_changed:
        return
    row = db.get(m.TokenCache, user_id)
    blob = encrypt(cache.serialize())
    if row:
        row.encrypted, row.updated_at = blob, m.utcnow()
        if scopes:
            row.granted_scopes = sorted(set(row.granted_scopes or []) | set(scopes))
    else:
        db.add(m.TokenCache(user_id=user_id, encrypted=blob, granted_scopes=sorted(scopes or [])))


def delegated_token(db: Session, user_id: int, scopes: list[str]) -> str:
    cache = load_cache(db, user_id)
    app = msal_app(cache)
    accounts = app.get_accounts()
    if not accounts:
        raise PermissionError("No Microsoft session stored for this user; they must sign in again.")
    result = app.acquire_token_silent(scopes, account=accounts[0])
    save_cache(db, user_id, cache)
    if not result or "access_token" not in result:
        raise PermissionError((result or {}).get("error_description", "Consent required for: " + " ".join(scopes)))
    return result["access_token"]


def app_token() -> str:
    result = msal_app().acquire_token_for_client([GRAPH_DEFAULT])
    if "access_token" not in result:
        raise PermissionError(result.get("error_description", "Application token request failed"))
    return result["access_token"]
