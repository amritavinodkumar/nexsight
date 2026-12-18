"""Data retention: message bodies older than the configured window are purged (text redacted, embedding removed).
Derived, non-identifying aggregates remain so historical analytics stay consistent."""
from datetime import timedelta
from sqlalchemy import select, update
from sqlalchemy.orm import Session
from ..core import models as m


def get_policy(db: Session) -> dict:
    row = db.get(m.AppSetting, "retention")
    return row.value if row else {"message_days": 180}


def purge_expired(db: Session) -> dict:
    days = int(get_policy(db).get("message_days", 180))
    cutoff = m.utcnow() - timedelta(days=days)
    res = db.execute(update(m.Message).where(m.Message.created_at < cutoff, m.Message.redacted.is_(False))
                     .values(body_text="", redacted=True, embedding=None))
    ids = select(m.Message.id).where(m.Message.redacted.is_(True))
    db.execute(update(m.StudentQuery).where(m.StudentQuery.message_id.in_(ids)).values(question_text="[removed by retention policy]"))
    db.execute(update(m.MessageInsight).where(m.MessageInsight.message_id.in_(ids)).values(topic="", rationale={}))
    db.add(m.AuditLog(action="retention.purge", detail={"cutoff": cutoff.isoformat(), "messages": res.rowcount}))
    db.commit()
    return {"cutoff": cutoff.isoformat(), "redacted": res.rowcount}
