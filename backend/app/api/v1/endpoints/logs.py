"""Tenant-isolated Live Logs query and Server-Sent Events (SSE) streaming endpoints."""

import asyncio
import json
from typing import Optional

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.api.deps import get_current_operator
from app.db.session import get_db
from app.models.sms_log import SmsLog
from app.models.user import OperatorUser
from app.schemas.log import SmsLogListResponse, SmsLogResponse
from app.services.log_service import log_broadcaster, record_log

router = APIRouter(prefix="/logs", tags=["Live Logs"])


def _serialize_log(entry: SmsLog) -> SmsLogResponse:
    details = None
    if entry.details_json:
        try:
            details = json.loads(entry.details_json)
        except ValueError:
            details = {"raw": entry.details_json}
    return SmsLogResponse(
        id=entry.id,
        level=entry.level,
        event_type=entry.event_type,
        message=entry.message,
        message_id=entry.message_id,
        batch_id=entry.batch_id,
        api_key_id=entry.api_key_id,
        details=details,
        created_at=entry.created_at,
    )


@router.get("", response_model=SmsLogListResponse)
def list_logs(
    level: Optional[str] = Query(default=None),
    event_type: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    actor: OperatorUser = Depends(get_current_operator),
    db: Session = Depends(get_db),
) -> SmsLogListResponse:
    """Query historical structured logs belonging to the signed-in workspace."""
    q = db.query(SmsLog).filter(SmsLog.organization_id == actor.organization_id)
    if level and level != "ALL":
        q = q.filter(SmsLog.level == level.upper())
    if event_type and event_type != "ALL":
        q = q.filter(SmsLog.event_type == event_type)
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        q = q.filter(
            or_(
                SmsLog.message.ilike(pattern),
                SmsLog.event_type.ilike(pattern),
                SmsLog.message_id.ilike(pattern),
                SmsLog.batch_id.ilike(pattern),
            )
        )

    total = q.count()
    entries = q.order_by(SmsLog.id.desc()).limit(limit).all()
    return SmsLogListResponse(
        items=[_serialize_log(e) for e in entries],
        total=total,
    )


@router.get("/stream")
async def stream_live_logs(
    actor: OperatorUser = Depends(get_current_operator),
) -> StreamingResponse:
    """Server-Sent Events stream pushing new log events ONLY for this workspace."""
    org_id = actor.organization_id
    queue = log_broadcaster.subscribe()

    async def event_generator():
        try:
            yield 'event: connected\ndata: {"status": "streaming"}\n\n'
            while True:
                try:
                    item = await asyncio.wait_for(queue.get(), timeout=15.0)
                    if item.get("organization_id", 1) != org_id:
                        continue
                    yield f"event: log\ndata: {json.dumps(item, default=str)}\n\n"
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            log_broadcaster.unsubscribe(queue)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.delete("")
def clear_logs(
    actor: OperatorUser = Depends(get_current_operator),
    db: Session = Depends(get_db),
) -> dict:
    """Clear older log entries belonging to this workspace and record audit marker."""
    deleted = db.query(SmsLog).filter(SmsLog.organization_id == actor.organization_id).delete()
    record_log(
        db,
        organization_id=actor.organization_id,
        level="INFO",
        event_type="LOGS_CLEARED",
        message=f"Cleared {deleted} log entries by operator '{actor.username}'",
    )
    db.commit()
    return {"cleared": deleted}
