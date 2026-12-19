"""Central configuration. All secrets come from environment variables (or a .env file)."""
from functools import lru_cache
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="NEXSIGHT_", extra="ignore")

    env: str = "development"  # development | production | test
    app_name: str = "NexSight"
    frontend_url: str = "http://localhost:5173"
    public_api_url: str = "http://localhost:8000"  # externally reachable URL (Graph webhooks, OAuth redirect)

    database_url: str = "postgresql+psycopg://nexsight:nexsight@localhost:5432/nexsight"
    redis_url: str = "redis://localhost:6379/0"
    # "celery" dispatches jobs to Celery workers; "inline" runs them in-process (dev/test without a worker)
    task_backend: str = "inline"

    # Session / crypto
    secret_key: str = Field("dev-insecure-change-me-0123456789abcdef", min_length=16)
    # Fernet key (urlsafe base64, 32 bytes) used to encrypt Microsoft token caches at rest.
    token_encryption_key: str | None = None
    session_ttl_hours: int = 10
    cookie_secure: bool = False

    # Demo mode: enables synthetic data and demonstration identities. Off by default: NexSight shows only
    # real data synchronised from Microsoft Teams. Must be false in production.
    demo_mode: bool = False
    # Comma-separated emails that receive the IT administrator role when they sign in with Microsoft
    # (bootstraps a fresh installation; remove once roles are managed in Administration).
    bootstrap_admin_emails: str = ""

    # Microsoft Entra ID / Graph
    ms_tenant_id: str | None = None  # a GUID, or "organizations" for multi-tenant
    ms_client_id: str | None = None
    ms_client_secret: str | None = None
    ms_allowed_tenant_ids: str = ""  # comma-separated; empty = only ms_tenant_id
    ms_graph_base: str = "https://graph.microsoft.com/v1.0"
    # Delegated scopes. Sign-in asks only for the user's basic profile. "Connect Teams" adds scopes an ordinary
    # user can consent to (their own chats, the teams and channels they belong to). Channel *messages* need
    # tenant administrator consent and are requested separately. Add GroupMember.Read.All to ms_login_scopes only
    # if an administrator has consented to it (needed for group-based role mapping when the token has no groups claim).
    ms_login_scopes: str = "User.Read"
    ms_connect_scopes: str = "User.Read Chat.Read Team.ReadBasic.All Channel.ReadBasic.All"
    ms_channel_scopes: str = "ChannelMessage.Read.All TeamMember.Read.All"
    # Used by administrator-managed delegated sources (Administration -> Data sources)
    ms_sync_scopes: str = "ChannelMessage.Read.All Chat.Read OnlineMeetingTranscript.Read.All"
    graph_webhook_client_state: str = "change-me-client-state"
    graph_subscription_minutes: int = 55
    sync_interval_minutes: int = 15

    # AI
    llm_provider: str = "local"  # local | anthropic | openai | azure_openai
    llm_model: str = "claude-sonnet-5-5"
    llm_api_key: str | None = None
    llm_base_url: str | None = None  # azure endpoint or openai-compatible base
    embedding_provider: str = "local"  # local | openai
    embedding_model: str = "text-embedding-3-small"
    embedding_dim: int = 384

    # Privacy
    message_retention_days: int = 180
    institution_email_domains: str = ""
    # Identifies student accounts among synchronised Teams members (matched against UPN/email)
    student_upn_regex: str = r"(^\d{4,}|\.stu@|@students?\.)"
    initial_sync_days: int = 60
    reply_refresh_days: int = 14

    @property
    def is_production(self) -> bool:
        return self.env == "production"

    @property
    def ms_configured(self) -> bool:
        return bool(self.ms_tenant_id and self.ms_client_id and self.ms_client_secret)

    @property
    def bootstrap_admins(self) -> set[str]:
        return {e.strip().lower() for e in self.bootstrap_admin_emails.split(",") if e.strip()}

    @property
    def allowed_tenants(self) -> set[str]:
        ids = {t.strip() for t in self.ms_allowed_tenant_ids.split(",") if t.strip()}
        if self.ms_tenant_id and self.ms_tenant_id not in ("organizations", "common"):
            ids.add(self.ms_tenant_id)
        return ids


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    if s.is_production:
        if s.demo_mode:
            raise RuntimeError("NEXSIGHT_DEMO_MODE must be false in production")
        if s.secret_key.startswith("dev-insecure"):
            raise RuntimeError("Set NEXSIGHT_SECRET_KEY in production")
        if not s.token_encryption_key:
            raise RuntimeError("Set NEXSIGHT_TOKEN_ENCRYPTION_KEY in production")
        if not s.cookie_secure:
            raise RuntimeError("NEXSIGHT_COOKIE_SECURE must be true in production (HTTPS only)")
        if s.ms_configured and s.graph_webhook_client_state.startswith("change-me"):
            raise RuntimeError("Set NEXSIGHT_GRAPH_WEBHOOK_CLIENT_STATE to a random value in production")
    return s
