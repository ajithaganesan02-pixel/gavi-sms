"""Tenant-isolated SMS send, outbox queue management, retry, cancel, audit proof, and KPI stats."""

import csv
import io
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.api.deps import AuthActor, get_current_operator, require_scope
from app.core.exceptions import BadRequestException, NotFoundException
from app.db.session import get_db
from app.models.sms_message import SmsMessage
from app.models.user import OperatorUser
from app.schemas.sms import OutboxListResponse, SmsMessageResponse, SmsSendRequest, SmsStatsResponse
from app.services.log_service import record_log
from app.services.queue_worker import (
    _refresh_batch_status,
    dispatch_sms_message,
    get_or_create_gateway_config,
    process_outbox_once,
)
from app.services.sms_service import (
    cancel_sms_message,
    enqueue_or_send_sms,
    get_sms_stats,
    serialize_sms,
)
from app.services.smsgate_client import fetch_device_message_status

router = APIRouter(prefix="/sms", tags=["SMS Outbox & Dispatch"])


@router.post("/send", response_model=SmsMessageResponse)
async def send_sms(
    payload: SmsSendRequest,
    actor: AuthActor = Depends(require_scope("sms:send")),
    db: Session = Depends(get_db),
) -> SmsMessageResponse:
    """Enqueue and optionally immediately dispatch a single SMS within caller's workspace."""
    sms = await enqueue_or_send_sms(
        db,
        recipient=payload.recipient,
        message=payload.message,
        organization_id=actor.organization_id,
        device_id=payload.device_id,
        sim_number=payload.sim_number,
        priority=payload.priority,
        max_retries=payload.max_retries,
        scheduled_at=payload.scheduled_at,
        dispatch_immediately=payload.dispatch_immediately,
        force_sandbox=payload.force_sandbox,
        message_type=payload.message_type,
        media_urls=payload.media_urls,
        is_encrypted=payload.is_encrypted,
        encryption_algo=payload.encryption_algo,
        encryption_iv=payload.encryption_iv,
        metadata=payload.metadata,
        source=actor.identifier,
        api_key_id=actor.api_key.id if actor.api_key else None,
    )
    return SmsMessageResponse(**serialize_sms(sms))


@router.get("/stats", response_model=SmsStatsResponse)
def fetch_sms_stats(
    current_user: OperatorUser = Depends(get_current_operator),
    db: Session = Depends(get_db),
) -> SmsStatsResponse:
    """Fetch aggregate outbox delivery and channel counters for the signed-in workspace."""
    return SmsStatsResponse(**get_sms_stats(db, organization_id=current_user.organization_id))


@router.get("/outbox", response_model=OutboxListResponse)
def list_outbox(
    status: Optional[str] = Query(default=None),
    delivery_mode: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    batch_id: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    actor: AuthActor = Depends(require_scope("sms:read")),
    db: Session = Depends(get_db),
) -> OutboxListResponse:
    """List workspace-isolated SMS outbox queue items with filtering and search."""
    q = db.query(SmsMessage).filter(SmsMessage.organization_id == actor.organization_id)
    if status and status != "ALL":
        q = q.filter(SmsMessage.status == status.upper())
    if delivery_mode and delivery_mode != "ALL":
        q = q.filter(SmsMessage.delivery_mode == delivery_mode.upper())
    if batch_id:
        q = q.filter(SmsMessage.batch_id == batch_id)
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        q = q.filter(
            or_(
                SmsMessage.id.ilike(pattern),
                SmsMessage.recipient_e164.ilike(pattern),
                SmsMessage.message_text.ilike(pattern),
                SmsMessage.provider_message_id.ilike(pattern),
            )
        )

    total = q.count()
    items = q.order_by(SmsMessage.created_at.desc()).offset(offset).limit(limit).all()
    return OutboxListResponse(
        items=[SmsMessageResponse(**serialize_sms(item)) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/outbox/{message_id}", response_model=SmsMessageResponse)
def get_outbox_message(
    message_id: str,
    actor: AuthActor = Depends(require_scope("sms:read")),
    db: Session = Depends(get_db),
) -> SmsMessageResponse:
    """Retrieve a single workspace-scoped outbox message status."""
    sms = (
        db.query(SmsMessage)
        .filter(
            SmsMessage.id == message_id,
            SmsMessage.organization_id == actor.organization_id,
        )
        .first()
    )
    if not sms:
        raise NotFoundException(f"SMS message '{message_id}' not found")
    return SmsMessageResponse(**serialize_sms(sms))


@router.post("/outbox/{message_id}/retry", response_model=SmsMessageResponse)
async def retry_outbox_message(
    message_id: str,
    force_sandbox: bool = Query(default=False),
    current_user: OperatorUser = Depends(get_current_operator),
    db: Session = Depends(get_db),
) -> SmsMessageResponse:
    """Retry dispatching a failed or queued SMS belonging to the signed-in workspace."""
    sms = (
        db.query(SmsMessage)
        .filter(
            SmsMessage.id == message_id,
            SmsMessage.organization_id == current_user.organization_id,
        )
        .first()
    )
    if not sms:
        raise NotFoundException(f"SMS message '{message_id}' not found")
    if sms.status in ("SENT", "DELIVERED"):
        raise BadRequestException(f"Message '{message_id}' is already {sms.status}")

    sms.status = "QUEUED"
    sms.next_retry_at = None
    sms.updated_at = datetime.now(timezone.utc)
    record_log(
        db,
        organization_id=current_user.organization_id,
        level="INFO",
        event_type="SMS_MANUAL_RETRY",
        message=f"Manual retry triggered for SMS {sms.id}",
        message_id=sms.id,
        commit=True,
    )
    updated = await dispatch_sms_message(db, sms, force_sandbox=force_sandbox)
    return SmsMessageResponse(**serialize_sms(updated))


@router.post("/outbox/{message_id}/cancel", response_model=SmsMessageResponse)
def cancel_outbox_message(
    message_id: str,
    current_user: OperatorUser = Depends(get_current_operator),
    db: Session = Depends(get_db),
) -> SmsMessageResponse:
    """Cancel a queued or failed outbox message belonging to the signed-in workspace."""
    sms = cancel_sms_message(db, message_id, organization_id=current_user.organization_id)
    return SmsMessageResponse(**serialize_sms(sms))


@router.post("/outbox/process-now")
async def flush_outbox_queue(
    limit: int = Query(default=25, ge=1, le=100),
    current_user: OperatorUser = Depends(get_current_operator),
) -> dict:
    """Trigger immediate processing of due outbox queue items for the signed-in workspace."""
    processed = await process_outbox_once(limit=limit, organization_id=current_user.organization_id)
    return {"processed": processed}


@router.post("/outbox/sync-phone-status")
async def sync_outbox_status_from_phone(
    limit: int = Query(default=25, ge=1, le=100),
    current_user: OperatorUser = Depends(get_current_operator),
    db: Session = Depends(get_db),
) -> dict:
    """Poll real delivery status from the workspace's Android phone for live gateway messages."""
    cfg = get_or_create_gateway_config(db, organization_id=current_user.organization_id)
    live_msgs = (
        db.query(SmsMessage)
        .filter(
            SmsMessage.organization_id == current_user.organization_id,
            SmsMessage.delivery_mode == "LIVE_GATEWAY",
            SmsMessage.status.in_(("SENT", "PROCESSING", "QUEUED")),
            SmsMessage.provider_message_id.isnot(None),
        )
        .order_by(SmsMessage.created_at.desc())
        .limit(limit)
        .all()
    )
    updated_count = 0
    for sms in live_msgs:
        res = await fetch_device_message_status(cfg, sms.provider_message_id or "")
        if not res["success"] or not isinstance(res["data"], dict):
            continue
        remote_state = str(res["data"].get("state") or "").upper()
        now = datetime.now(timezone.utc)
        if remote_state == "DELIVERED" and sms.status != "DELIVERED":
            sms.status = "DELIVERED"
            sms.delivered_at = now
            sms.updated_at = now
            _refresh_batch_status(db, sms.batch_id)
            updated_count += 1
        elif remote_state == "FAILED" and sms.status != "FAILED":
            sms.status = "FAILED"
            sms.error_message = "Phone reported delivery failure"
            sms.updated_at = now
            _refresh_batch_status(db, sms.batch_id)
            updated_count += 1
    db.commit()
    return {"checked": len(live_msgs), "updated": updated_count}


@router.get("/audit-report")
def export_delivery_audit_report(
    format: str = Query(default="json", pattern="^(json|csv)$"),
    status: Optional[str] = Query(default=None),
    batch_id: Optional[str] = Query(default=None),
    limit: int = Query(default=500, ge=1, le=5000),
    actor: AuthActor = Depends(require_scope("sms:read")),
    db: Session = Depends(get_db),
):
    """Export official Delivery Audit Proof report (JSON or CSV) for this workspace."""
    q = db.query(SmsMessage).filter(SmsMessage.organization_id == actor.organization_id)
    if status and status.upper() != "ALL":
        q = q.filter(SmsMessage.status == status.upper())
    if batch_id:
        q = q.filter(SmsMessage.batch_id == batch_id)

    rows = q.order_by(SmsMessage.created_at.desc()).limit(limit).all()

    if format == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(
            [
                "Message ID",
                "Recipient",
                "Message Content",
                "Status",
                "Delivery Mode",
                "Priority",
                "Device ID",
                "SIM Slot",
                "Batch ID",
                "Source Operator",
                "Provider Proof ID",
                "Created At (UTC)",
                "Sent At (UTC)",
                "Delivered At (UTC)",
                "Error",
            ]
        )
        for m in rows:
            writer.writerow(
                [
                    m.id,
                    m.recipient_e164,
                    m.message_text,
                    m.status,
                    m.delivery_mode,
                    m.priority,
                    m.device_id or "",
                    m.sim_number,
                    m.batch_id or "",
                    m.source,
                    m.provider_message_id or "",
                    m.created_at.isoformat() if m.created_at else "",
                    m.sent_at.isoformat() if m.sent_at else "",
                    m.delivered_at.isoformat() if m.delivered_at else "",
                    m.error_message or "",
                ]
            )
        buf.seek(0)
        return StreamingResponse(
            iter([buf.getvalue()]),
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": 'attachment; filename="gavisms-delivery-audit-report.csv"'
            },
        )

    sent_or_delivered = sum(1 for m in rows if m.status in ("SENT", "DELIVERED"))
    failed_count = sum(1 for m in rows if m.status == "FAILED")
    return {
        "organization_id": actor.organization_id,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "total_records": len(rows),
        "delivered_or_sent_count": sent_or_delivered,
        "failed_count": failed_count,
        "items": [
            {
                "id": m.id,
                "recipient_e164": m.recipient_e164,
                "message_text": m.message_text,
                "status": m.status,
                "delivery_mode": m.delivery_mode,
                "priority": m.priority,
                "device_id": m.device_id,
                "sim_number": m.sim_number,
                "batch_id": m.batch_id,
                "source": m.source,
                "provider_message_id": m.provider_message_id,
                "created_at": m.created_at.isoformat() if m.created_at else None,
                "sent_at": m.sent_at.isoformat() if m.sent_at else None,
                "delivered_at": m.delivered_at.isoformat() if m.delivered_at else None,
                "error_message": m.error_message,
            }
            for m in rows
        ],
    }
