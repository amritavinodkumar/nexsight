from sqlalchemy.orm import Session
from . import models as m


def audit(db: Session, user_id: int | None, action: str, target_type: str | None = None,
          target_id: str | int | None = None, ip: str | None = None, **detail) -> None:
    db.add(m.AuditLog(user_id=user_id, action=action, target_type=target_type,
                      target_id=str(target_id) if target_id is not None else None, detail=detail, ip=ip))
