import logging
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from .core.config import get_settings
from .core.db import init_db, engine
from .api import auth, me, dashboard, workflows, insights, admin, graph_webhook

settings = get_settings()
logging.basicConfig(level=logging.INFO)
app = FastAPI(title="NexSight API", version="1.0.0",
              docs_url="/api/docs" if not settings.is_production else None, openapi_url="/api/openapi.json")
app.add_middleware(CORSMiddleware, allow_origins=[settings.frontend_url], allow_credentials=True,
                   allow_methods=["*"], allow_headers=["content-type", "x-csrf-token"])


@app.middleware("http")
async def security_headers(request: Request, call_next):
    resp = await call_next(request)
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("X-Frame-Options", "DENY")
    resp.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    resp.headers.setdefault("Cache-Control", "no-store")
    if settings.cookie_secure:
        resp.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return resp


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    logging.exception("unhandled error on %s", request.url.path)
    return JSONResponse({"detail": "Internal error"}, status_code=500)


for r in (auth, me, dashboard, workflows, insights, admin, graph_webhook):
    app.include_router(r.router)


@app.on_event("startup")
def startup():
    init_db()
    from .seed.demo import ensure_reference_data
    from .core.db import SessionLocal
    with SessionLocal() as db:
        ensure_reference_data(db)
        db.commit()


@app.get("/api/health")
def health():
    with engine.connect() as c:
        c.exec_driver_sql("SELECT 1")
    return {"status": "ok", "demo_mode": settings.demo_mode, "microsoft_configured": settings.ms_configured,
            "llm_provider": settings.llm_provider, "task_backend": settings.task_backend}
