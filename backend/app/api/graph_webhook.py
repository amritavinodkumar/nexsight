import secrets
from fastapi import APIRouter, Request, Depends
from fastapi.responses import PlainTextResponse, Response
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..core.config import get_settings
from ..core.db import get_db
from ..core import models as m

router = APIRouter(prefix="/api/graph", tags=["graph"])


@router.post("/notifications")
async def notifications(request: Request, db: Session = Depends(get_db)):
    token = request.query_params.get("validationToken")
    if token:  # subscription validation handshake: echo within 10 seconds as text/plain
        return PlainTextResponse(token)
    body = await request.json()
    from ..tasks import dispatch
    expected = get_settings().graph_webhook_client_state
    queued = set()
    for n in body.get("value", []):
        if not secrets.compare_digest(str(n.get("clientState", "")), expected):
            continue  # not from our subscription
        sub = db.scalar(select(m.GraphSubscription).where(
            m.GraphSubscription.graph_subscription_id == n.get("subscriptionId")))
        if sub and sub.data_source_id not in queued:
            queued.add(sub.data_source_id)
            dispatch("sync_source", sub.data_source_id, "webhook")
    return Response(status_code=202)


@router.post("/lifecycle")
async def lifecycle(request: Request):
    token = request.query_params.get("validationToken")
    if token:
        return PlainTextResponse(token)
    from ..tasks import dispatch
    dispatch("renew_subscriptions")
    return Response(status_code=202)
