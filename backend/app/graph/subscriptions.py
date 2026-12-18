"""Graph change notifications for channel messages (no resource data: a notification triggers a delta sync of the
conversation, which keeps message text out of webhook payloads and reuses the dedup/upsert path)."""
from __future__ import annotations
from datetime import timedelta
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..core import models as m
from ..core.config import get_settings
from .client import GraphClient, GraphError


def ensure_subscriptions(db: Session, source: m.DataSource, client: GraphClient) -> dict:
    s = get_settings()
    if not s.public_api_url.startswith("https://"):
        return {"skipped": "public_api_url must be HTTPS and reachable by Microsoft Graph"}
    created = renewed = 0
    exp = m.utcnow() + timedelta(minutes=s.graph_subscription_minutes)
    convs = db.scalars(select(m.Conversation).where(m.Conversation.data_source_id == source.id,
                                                    m.Conversation.kind == "channel",
                                                    m.Conversation.sync_enabled.is_(True))).all()
    for c in convs:
        resource = "/" + c.graph_id + "/messages"
        sub = db.scalar(select(m.GraphSubscription).where(m.GraphSubscription.resource == resource))
        try:
            if sub and sub.expires_at > m.utcnow() + timedelta(minutes=10):
                continue
            if sub:
                client.patch(f"/subscriptions/{sub.graph_subscription_id}",
                             {"expirationDateTime": exp.strftime("%Y-%m-%dT%H:%M:%S.0000000Z")})
                sub.expires_at = exp
                renewed += 1
            else:
                r = client.post("/subscriptions", {
                    "changeType": "created,updated,deleted", "resource": resource,
                    "notificationUrl": s.public_api_url.rstrip("/") + "/api/graph/notifications",
                    "expirationDateTime": exp.strftime("%Y-%m-%dT%H:%M:%S.0000000Z"),
                    "clientState": s.graph_webhook_client_state, "includeResourceData": False})
                db.add(m.GraphSubscription(graph_subscription_id=r["id"], resource=resource, data_source_id=source.id,
                                           conversation_id=c.id, expires_at=exp))
                created += 1
        except GraphError as e:
            if sub and e.status == 404:
                db.delete(sub)
    db.commit()
    return {"created": created, "renewed": renewed}
