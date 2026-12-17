"""Tenant-isolated Android SMS Gateway webhooks, subscriptions CRUD, and Sandbox callbacks."""

import json
import uuid
from datetime import datetime, timezone
from typing import List, Optional

import httpx
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_operator
from app.core.exceptions import NotFoundException
from app.core.phone_utils import mask_phone_number, normalize_phone_number_e164
from app.db.session import get_db
from app.models.incoming_message import IncomingMessage
from app.models.sms_message import SmsMessage
from app.models.user import OperatorUser
from app.models.webhook_config import WebhookSubscription
from app.schemas.log import SandboxWebhookSimulateRequest, WebhookEventRequest
from app.schemas.sms import SmsMessageResponse
from app.services.log_service import record_log
from app.services.queue_worker import _refresh_batch_status, get_or_create_gateway_config
from app.services.sms_service import serialize_sms
from app.services.smsgate_client import delete_webhook_on_device, sync_webhook_to_device

router = APIRouter(prefix="/webhooks", tags=["Webhooks"])


class WebhookCreateRequest(BaseModel):
    """Register a new webhook endpoint for SMS events."""

    name: str = Field(..., min_length=2, max_length=120)
    url: str = Field(..., min_length=8, max_length=500)
    event_type: str = Field(default="sms:received", max_length=64)
    sync_to_device: bool = True


class WebhookResponse(BaseModel):
    """Serialized webhook subscription."""

    id: str
    name: str
    url: str
    event_type: str
    is_active: bool
    synced_to_device: bool
    last_status: Optional[str] = None
    delivery_count: int
    last_triggered_at: Optional[datetime] = None
    created_at: datetime


def _serialize_webhook(item: WebhookSubscription) -> WebhookResponse:
    return WebhookResponse(
        id=item.id,
        name=item.name,
        url=item.url,
        event_type=item.event_type,
        is_active=item.is_active,
        synced_to_device=item.synced_to_device,
        last_status=item.last_status,
        delivery_count=item.delivery_count,
        last_triggered_at=item.last_triggered_at,
        created_at=item.created_at,
    )


def _apply_status_event(
    db: Session,
    sms: SmsMessage,
    event_name: str,
    error_reason: str | None = None,
) -> None:
    now = datetime.now(timezone.utc)
    if event_name == "sms:sent":
        sms.status = "SENT"
        sms.sent_at = sms.sent_at or now
    elif event_name == "sms:delivered":
        sms.status = "DELIVERED"
        sms.sent_at = sms.sent_at or now
        sms.delivered_at = now
        sms.error_message = None
    elif event_name == "sms:failed":
        sms.status = "FAILED"
        sms.error_message = error_reason or "Reported failed via webhook"
    sms.updated_at = now
    _refresh_batch_status(db, sms.batch_id)


@router.get("/subscriptions", response_model=List[WebhookResponse])
def list_webhook_subscriptions(
    actor: OperatorUser = Depends(get_current_operator),
    db: Session = Depends(get_db),
) -> List[WebhookResponse]:
    """List workspace-scoped outbound webhook subscriptions."""
    rows = (
        db.query(WebhookSubscription)
        .filter(WebhookSubscription.organization_id == actor.organization_id)
        .order_by(WebhookSubscription.created_at.desc())
        .all()
    )
    return [_serialize_webhook(r) for r in rows]


@router.post("/subscriptions", response_model=WebhookResponse)
async def create_webhook_subscription(
    payload: WebhookCreateRequest,
    actor: OperatorUser = Depends(get_current_operator),
    db: Session = Depends(get_db),
) -> WebhookResponse:
    """Register a workspace webhook subscription and optionally sync it to the Android phone."""
    wh_id = f"WH-{uuid.uuid4().hex[:10].upper()}"
    synced = False
    if payload.sync_to_device:
        cfg = get_or_create_gateway_config(db, organization_id=actor.organization_id)
        synced = await sync_webhook_to_device(cfg, wh_id, payload.url.strip(), payload.event_type)

    item = WebhookSubscription(
        id=wh_id,
        organization_id=actor.organization_id,
        name=payload.name.strip(),
        url=payload.url.strip(),
        event_type=payload.event_type,
        is_active=True,
        synced_to_device=synced,
        last_status="REGISTERED",
    )
    db.add(item)
    record_log(
        db,
        organization_id=actor.organization_id,
        level="INFO",
        event_type="WEBHOOK_REGISTERED",
        message=f"Webhook '{item.name}' ({item.event_type}) registered by {actor.username}",
        details={"id": wh_id, "synced_to_device": synced},
    )
    db.commit()
    db.refresh(item)
    return _serialize_webhook(item)


@router.post("/subscriptions/{webhook_id}/test", response_model=WebhookResponse)
async def test_webhook_subscription(
    webhook_id: str,
    actor: OperatorUser = Depends(get_current_operator),
    db: Session = Depends(get_db),
) -> WebhookResponse:
    """Send a test ping payload to a registered workspace webhook URL."""
    item = (
        db.query(WebhookSubscription)
        .filter(
            WebhookSubscription.id == webhook_id,
            WebhookSubscription.organization_id == actor.organization_id,
        )
        .first()
    )
    if not item:
        raise NotFoundException(f"Webhook '{webhook_id}' not found")

    now = datetime.now(timezone.utc)
    test_payload = {
        "event": item.event_type,
        "source": "GaviSMS Platform",
        "webhookId": item.id,
        "payload": {
            "messageId": f"TEST-{uuid.uuid4().hex[:8].upper()}",
            "phoneNumber": "+919876543210",
            "message": "GaviSMS webhook connectivity verification",
            "simNumber": 1,
            "timestamp": now.isoformat(),
        },
    }
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.post(item.url, json=test_payload)
        item.last_status = f"HTTP {resp.status_code}"
        item.delivery_count += 1
    except Exception as exc:
        item.last_status = f"ERR: {str(exc)[:45]}"

    item.last_triggered_at = now
    record_log(
        db,
        organization_id=actor.organization_id,
        level="INFO",
        event_type="WEBHOOK_TESTED",
        message=f"Tested webhook '{item.name}' -> {item.last_status}",
    )
    db.commit()
    db.refresh(item)
    return _serialize_webhook(item)


@router.delete("/subscriptions/{webhook_id}")
async def delete_webhook_subscription(
    webhook_id: str,
    actor: OperatorUser = Depends(get_current_operator),
    db: Session = Depends(get_db),
) -> dict:
    """Delete a workspace webhook subscription from PostgreSQL and phone if synced."""
    item = (
        db.query(WebhookSubscription)
        .filter(
            WebhookSubscription.id == webhook_id,
            WebhookSubscription.organization_id == actor.organization_id,
        )
        .first()
    )
    if not item:
        raise NotFoundException(f"Webhook '{webhook_id}' not found")

    if item.synced_to_device:
        cfg = get_or_create_gateway_config(db, organization_id=actor.organization_id)
        await delete_webhook_on_device(cfg, item.id)

    db.delete(item)
    record_log(
        db,
        organization_id=actor.organization_id,
        level="WARN",
        event_type="WEBHOOK_DELETED",
        message=f"Deleted webhook subscription '{item.name}' ({webhook_id})",
    )
    db.commit()
    return {"deleted": True, "id": webhook_id}


@router.post("/smsgate")
def receive_smsgate_webhook(
    payload: WebhookEventRequest,
    organization_id: Optional[int] = Query(default=None),
    db: Session = Depends(get_db),
) -> dict:
    """Receive delivery/inbound webhooks from Android SMS Gateway."""
    event_name = payload.event
    body = payload.payload or {}
    provider_msg_id = body.get("messageId") or body.get("id")

    matched_sms = None
    if provider_msg_id:
        q = db.query(SmsMessage).filter(SmsMessage.provider_message_id == str(provider_msg_id))
        if organization_id is not None:
            q = q.filter(SmsMessage.organization_id == organization_id)
        matched_sms = q.first()

    target_org_id = matched_sms.organization_id if matched_sms else (organization_id or 1)

    if matched_sms and event_name in ("sms:sent", "sms:delivered", "sms:failed"):
        _apply_status_event(db, matched_sms, event_name, body.get("reason"))

    incoming_id = None
    if event_name == "sms:received":
        raw_phone = str(body.get("phoneNumber") or body.get("sender") or "")
        e164 = normalize_phone_number_e164(raw_phone) or raw_phone or "UNKNOWN"
        incoming = IncomingMessage(
            id=f"IN-{uuid.uuid4().hex[:12].upper()}",
            organization_id=target_org_id,
            sender_phone=e164,
            message_text=str(body.get("message") or ""),
            sim_number=int(body.get("simNumber") or 1),
            source="LIVE_GATEWAY",
            provider_message_id=str(provider_msg_id) if provider_msg_id else None,
            raw_payload_json=json.dumps(body, default=str),
            received_at=datetime.now(timezone.utc),
        )
        db.add(incoming)
        incoming_id = incoming.id

    record_log(
        db,
        organization_id=target_org_id,
        level="INFO" if event_name != "sms:failed" else "ERROR",
        event_type="WEBHOOK_RECEIVED",
        message=f"Received gateway webhook '{event_name}'"
        + (f" for {matched_sms.id}" if matched_sms else "")
        + (f" from {mask_phone_number(str(body.get('phoneNumber') or ''))}" if incoming_id else ""),
        message_id=matched_sms.id if matched_sms else incoming_id,
        details={"event": event_name, "payload": body},
    )
    db.commit()
    return {
        "accepted": True,
        "event": event_name,
        "matched_message_id": matched_sms.id if matched_sms else None,
        "incoming_message_id": incoming_id,
    }


@router.post("/sandbox-simulate", response_model=SmsMessageResponse)
def simulate_sandbox_callback(
    payload: SandboxWebhookSimulateRequest,
    actor: OperatorUser = Depends(get_current_operator),
    db: Session = Depends(get_db),
) -> SmsMessageResponse:
    """Manually trigger a delivery/failure webhook transition for a workspace sandbox message."""
    sms = (
        db.query(SmsMessage)
        .filter(
            SmsMessage.id == payload.message_id,
            SmsMessage.organization_id == actor.organization_id,
        )
        .first()
    )
    if not sms:
        raise NotFoundException(f"SMS message '{payload.message_id}' not found")

    _apply_status_event(db, sms, payload.event, payload.error_reason)
    record_log(
        db,
        organization_id=actor.organization_id,
        level="SUCCESS" if payload.event == "sms:delivered" else "WARN",
        event_type="SANDBOX_WEBHOOK_SIMULATED",
        message=f"Simulated '{payload.event}' callback for {sms.id}",
        message_id=sms.id,
        batch_id=sms.batch_id,
    )
    db.commit()
    db.refresh(sms)
    return SmsMessageResponse(**serialize_sms(sms))
