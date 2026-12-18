"""Background jobs. With NEXSIGHT_TASK_BACKEND=celery they run on Celery workers (Redis broker) and Celery beat
schedules them; with "inline" (development/demo) they run in a background thread of the API process."""
import threading
from datetime import timedelta
from celery import Celery
from sqlalchemy import select
from .core.config import get_settings
from .core.db import SessionLocal
from .core import models as m

settings = get_settings()
celery_app = Celery("nexsight", broker=settings.redis_url, backend=settings.redis_url)
celery_app.conf.update(
    task_acks_late=True, worker_prefetch_multiplier=1, timezone="UTC",
    beat_schedule={
        "scheduled-sync": {"task": "nexsight.sync_all", "schedule": timedelta(minutes=settings.sync_interval_minutes)},
        "escalations": {"task": "nexsight.escalations", "schedule": timedelta(hours=1)},
        "subscriptions": {"task": "nexsight.renew_subscriptions", "schedule": timedelta(minutes=20)},
        "retention": {"task": "nexsight.retention", "schedule": timedelta(hours=24)},
    })


@celery_app.task(name="nexsight.sync_source", autoretry_for=(ConnectionError,), retry_backoff=True, max_retries=3)
def sync_source(source_id: int, trigger: str = "scheduled", conversation_id: int | None = None):
    from .graph.sync import run_source
    with SessionLocal() as db:
        # simple distributed lock: skip if a run for this source is already in progress
        src = db.get(m.DataSource, source_id)
        if src and src.status == "running" and trigger != "manual":
            return {"skipped": "already running"}
        return run_source(db, source_id, trigger)


@celery_app.task(name="nexsight.sync_all")
def sync_all():
    with SessionLocal() as db:
        ids = db.scalars(select(m.DataSource.id).where(m.DataSource.enabled.is_(True),
                                                       m.DataSource.is_demo.is_(False))).all()
    for i in ids:
        dispatch("sync_source", i, "scheduled")
    return {"queued": len(ids)}


@celery_app.task(name="nexsight.process")
def process():
    from .ai.pipeline import process_pending
    with SessionLocal() as db:
        return process_pending(db)


@celery_app.task(name="nexsight.escalations")
def escalations():
    from .services.notify import run_escalations
    with SessionLocal() as db:
        return run_escalations(db)


@celery_app.task(name="nexsight.renew_subscriptions")
def renew_subscriptions():
    from .graph.sync import client_for
    from .graph.subscriptions import ensure_subscriptions
    out = {}
    with SessionLocal() as db:
        for src in db.scalars(select(m.DataSource).where(m.DataSource.enabled.is_(True), m.DataSource.is_demo.is_(False),
                                                         m.DataSource.kind == "teams_channels")):
            try:
                out[src.id] = ensure_subscriptions(db, src, client_for(db, src))
            except Exception as e:  # noqa: BLE001 - report per source, keep going
                out[src.id] = {"error": str(e)}
    return out


@celery_app.task(name="nexsight.retention")
def retention():
    from .services.retention import purge_expired
    with SessionLocal() as db:
        return purge_expired(db)


TASKS = {"sync_source": sync_source, "sync_all": sync_all, "process": process, "escalations": escalations,
         "renew_subscriptions": renew_subscriptions, "retention": retention}


def dispatch(name: str, *args):
    task = TASKS[name]
    if settings.task_backend == "celery":
        return task.delay(*args).id
    threading.Thread(target=task.run, args=args, daemon=True).start()
    return "inline"
