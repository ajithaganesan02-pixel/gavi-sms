"""Tenant-isolated Incoming SMS Inbox endpoints."""

import json
import uuid
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.api.deps import AuthActor, get_current_operator, require_scope
from app.core.exceptions import BadRequestException, NotFoundException
from app.core.phone_utils import mask_phone_number, normalize_phone_number_e164
from app.db.session import get_db
from app.models.contact import Contact
from app.models.incoming_message import IncomingMessage
from app.models.user import OperatorUser
from app.services.log_service import record_log
from app.services.queue_worker import get_or_create_gateway_config
from app.services.smsgate_client import fetch_device_inbox

router = APIRouter(prefix="/inbox", tags=["Incoming SMS Inbox"])


class IncomingSmsResponse(BaseModel):
    """Serialized incoming SMS item."""

    id: str
    sender_phone: str
    sender_masked: str
    sender_name: Optional[str] = None
    sender_group: Optional[str] = None
    message_text: str
    sim_number: int
    source: str
    provider_message_id: Optional[str] = None
    is_pinned: bool = False
    is_read: bool = False
    pinned_at: Optional[datetime] = None
    received_at: datetime


class InboxSummaryResponse(BaseModel):
    """Workspace-level incoming message KPI counts."""

    total_messages: int = 0
    recent_7d: int = 0
    unique_senders: int = 0
    unread_count: int = 0


class IncomingSmsListResponse(BaseModel):
    """Paginated inbox response with workspace summary metrics."""

    items: List[IncomingSmsResponse]
    total: int
    summary: InboxSummaryResponse = Field(default_factory=InboxSummaryResponse)


class SimulateIncomingSmsRequest(BaseModel):
    """Simulate an incoming SMS message in Sandbox mode."""

    sender_phone: str = Field(..., min_length=5, max_length=32)
    message_text: str = Field(..., min_length=1, max_length=1600)
    sim_number: int = Field(default=1, ge=1, le=4)


class IncomingMessageUpdateRequest(BaseModel):
    """Update pin or read status of an incoming message."""

    is_pinned: Optional[bool] = None
    is_read: Optional[bool] = None


class IncomingBulkActionRequest(BaseModel):
    """Perform a bulk action on selected incoming messages in the organization."""

    ids: List[str] = Field(..., min_length=1, max_length=200)
    action: Literal["mark_read", "mark_unread", "delete"]


def _resolve_contact_map(db: Session, org_id: int, phones: List[str]) -> Dict[str, Contact]:
    if not phones:
        return {}
    rows = (
        db.query(Contact)
        .filter(Contact.organization_id == org_id, Contact.phone_e164.in_(phones))
        .all()
    )
    return {c.phone_e164: c for c in rows}


def _serialize_incoming(
    msg: IncomingMessage, contact_map: Optional[Dict[str, Contact]] = None
) -> IncomingSmsResponse:
    contact = (contact_map or {}).get(msg.sender_phone)
    return IncomingSmsResponse(
        id=msg.id,
        sender_phone=msg.sender_phone,
        sender_masked=mask_phone_number(msg.sender_phone),
        sender_name=contact.full_name if contact else None,
        sender_group=contact.group_name if contact else None,
        message_text=msg.message_text,
        sim_number=msg.sim_number,
        source=msg.source,
        provider_message_id=msg.provider_message_id,
        is_pinned=bool(msg.is_pinned),
        is_read=bool(msg.is_read),
        pinned_at=msg.pinned_at,
        received_at=msg.received_at,
    )


@router.get("", response_model=IncomingSmsListResponse)
def list_incoming_messages(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    date_range: str = Query(default="all", pattern="^(7d|30d|today|all)$"),
    search: Optional[str] = Query(default=None),
    actor: AuthActor = Depends(require_scope("sms:read")),
    db: Session = Depends(get_db),
) -> IncomingSmsListResponse:
    """List received incoming SMS messages belonging to the signed-in workspace."""
    org_id = actor.organization_id
    base_q = db.query(IncomingMessage).filter(IncomingMessage.organization_id == org_id)

    now = datetime.now(timezone.utc)
    seven_days_ago = now - timedelta(days=7)
    total_messages = base_q.count()
    recent_7d = base_q.filter(IncomingMessage.received_at >= seven_days_ago).count()
    unique_senders = (
        db.query(func.count(func.distinct(IncomingMessage.sender_phone)))
        .filter(IncomingMessage.organization_id == org_id)
        .scalar()
        or 0
    )
    unread_count = base_q.filter(IncomingMessage.is_read.is_(False)).count()

    filtered_q = base_q
    if date_range == "today":
        start_today = now.replace(hour=0, minute=0, second=0, microsecond=0)
        filtered_q = filtered_q.filter(IncomingMessage.received_at >= start_today)
    elif date_range == "7d":
        filtered_q = filtered_q.filter(IncomingMessage.received_at >= seven_days_ago)
    elif date_range == "30d":
        filtered_q = filtered_q.filter(IncomingMessage.received_at >= now - timedelta(days=30))

    if search and search.strip():
        clean_search = search.strip()
        pattern = f"%{clean_search}%"
        matched_phones = [
            row[0]
            for row in db.query(Contact.phone_e164)
            .filter(Contact.organization_id == org_id, Contact.full_name.ilike(pattern))
            .all()
        ]
        conditions = [
            IncomingMessage.sender_phone.ilike(pattern),
            IncomingMessage.message_text.ilike(pattern),
        ]
        if matched_phones:
            conditions.append(IncomingMessage.sender_phone.in_(matched_phones))
        filtered_q = filtered_q.filter(or_(*conditions))

    total = filtered_q.count()
    items = (
        filtered_q.order_by(IncomingMessage.is_pinned.desc(), IncomingMessage.received_at.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    contact_map = _resolve_contact_map(db, org_id, [m.sender_phone for m in items])

    return IncomingSmsListResponse(
        items=[_serialize_incoming(item, contact_map) for item in items],
        total=total,
        summary=InboxSummaryResponse(
            total_messages=total_messages,
            recent_7d=recent_7d,
            unique_senders=int(unique_senders),
            unread_count=unread_count,
        ),
    )


@router.patch("/{message_id}", response_model=IncomingSmsResponse)
def update_incoming_message_state(
    message_id: str,
    payload: IncomingMessageUpdateRequest,
    actor: AuthActor = Depends(require_scope("sms:read")),
    db: Session = Depends(get_db),
) -> IncomingSmsResponse:
    """Update pin or read status for a single workspace incoming SMS."""
    msg = (
        db.query(IncomingMessage)
        .filter(
            IncomingMessage.id == message_id,
            IncomingMessage.organization_id == actor.organization_id,
        )
        .first()
    )
    if not msg:
        raise NotFoundException(f"Incoming message '{message_id}' not found")

    if payload.is_pinned is not None:
        msg.is_pinned = payload.is_pinned
        msg.pinned_at = datetime.now(timezone.utc) if payload.is_pinned else None
    if payload.is_read is not None:
        msg.is_read = payload.is_read

    db.commit()
    db.refresh(msg)
    contact_map = _resolve_contact_map(db, actor.organization_id, [msg.sender_phone])
    return _serialize_incoming(msg, contact_map)


@router.post("/bulk-action")
def bulk_action_incoming_messages(
    payload: IncomingBulkActionRequest,
    actor: AuthActor = Depends(require_scope("sms:send")),
    db: Session = Depends(get_db),
) -> dict:
    """Apply mark_read, mark_unread, or delete to selected incoming messages in this workspace."""
    q = db.query(IncomingMessage).filter(
        IncomingMessage.organization_id == actor.organization_id,
        IncomingMessage.id.in_(payload.ids),
    )
    if payload.action == "delete":
        affected = q.delete(synchronize_session=False)
        record_log(
            db,
            organization_id=actor.organization_id,
            level="INFO",
            event_type="INBOX_BULK_DELETED",
            message=f"Deleted {affected} incoming SMS message(s)",
        )
    elif payload.action == "mark_read":
        affected = q.update({IncomingMessage.is_read: True}, synchronize_session=False)
    else:
        affected = q.update({IncomingMessage.is_read: False}, synchronize_session=False)

    db.commit()
    return {"action": payload.action, "affected": int(affected)}


@router.delete("/{message_id}")
def delete_incoming_message(
    message_id: str,
    actor: AuthActor = Depends(require_scope("sms:send")),
    db: Session = Depends(get_db),
) -> dict:
    """Delete a single incoming SMS belonging strictly to the signed-in organization."""
    msg = (
        db.query(IncomingMessage)
        .filter(
            IncomingMessage.id == message_id,
            IncomingMessage.organization_id == actor.organization_id,
        )
        .first()
    )
    if not msg:
        raise NotFoundException(f"Incoming message '{message_id}' not found")
    db.delete(msg)
    record_log(
        db,
        organization_id=actor.organization_id,
        level="INFO",
        event_type="INBOX_MESSAGE_DELETED",
        message=f"Deleted incoming SMS {message_id}",
    )
    db.commit()
    return {"deleted": True, "id": message_id}


@router.post("/simulate", response_model=IncomingSmsResponse)
def simulate_incoming_sms(
    payload: SimulateIncomingSmsRequest,
    actor: OperatorUser = Depends(get_current_operator),
    db: Session = Depends(get_db),
) -> IncomingSmsResponse:
    """Simulate receiving an inbound SMS on SIM 1/2 in Sandbox mode for this workspace."""
    e164 = normalize_phone_number_e164(payload.sender_phone)
    if not e164:
        raise BadRequestException(f"Invalid sender phone number: '{payload.sender_phone}'")

    msg = IncomingMessage(
        id=f"IN-{uuid.uuid4().hex[:12].upper()}",
        organization_id=actor.organization_id,
        sender_phone=e164,
        message_text=payload.message_text.strip(),
        sim_number=payload.sim_number,
        source="SANDBOX",
        provider_message_id=f"SB-IN-{uuid.uuid4().hex[:8].upper()}",
        raw_payload_json=json.dumps(
            {
                "simulated_by": actor.username,
                "simNumber": payload.sim_number,
                "phoneNumber": e164,
            }
        ),
        received_at=datetime.now(timezone.utc),
    )
    db.add(msg)
    record_log(
        db,
        organization_id=actor.organization_id,
        level="INFO",
        event_type="SMS_RECEIVED_SANDBOX",
        message=f"Simulated incoming SMS {msg.id} from {mask_phone_number(e164)} on SIM {msg.sim_number}",
        message_id=msg.id,
    )
    db.commit()
    db.refresh(msg)
    return _serialize_incoming(msg)


@router.post("/sync")
async def sync_incoming_from_phone(
    limit: int = Query(default=50, ge=1, le=200),
    actor: OperatorUser = Depends(get_current_operator),
    db: Session = Depends(get_db),
) -> dict:
    """Pull real incoming SMS directly from this workspace's connected Android phone (/inbox)."""
    cfg = get_or_create_gateway_config(db, organization_id=actor.organization_id)
    res = await fetch_device_inbox(cfg, limit=limit)
    if not res["success"]:
        raise BadRequestException(res["error"] or "Could not reach phone /inbox")

    imported = 0
    for raw in res["messages"]:
        if not isinstance(raw, dict):
            continue
        prov_id = str(raw.get("id") or raw.get("messageId") or "")
        if (
            prov_id
            and db.query(IncomingMessage)
            .filter(
                IncomingMessage.organization_id == actor.organization_id,
                IncomingMessage.provider_message_id == prov_id,
            )
            .first()
        ):
            continue
        phone_raw = str(raw.get("phoneNumber") or raw.get("sender") or "")
        e164 = normalize_phone_number_e164(phone_raw) or phone_raw or "UNKNOWN"
        text = str(raw.get("message") or raw.get("text") or raw.get("body") or "")
        if not text:
            continue
        db.add(
            IncomingMessage(
                id=f"IN-{uuid.uuid4().hex[:12].upper()}",
                organization_id=actor.organization_id,
                sender_phone=e164,
                message_text=text,
                sim_number=int(raw.get("simNumber") or 1),
                source="LIVE_GATEWAY",
                provider_message_id=prov_id or None,
                raw_payload_json=json.dumps(raw, default=str),
                received_at=datetime.now(timezone.utc),
            )
        )
        imported += 1

    record_log(
        db,
        organization_id=actor.organization_id,
        level="INFO",
        event_type="INBOX_SYNCED_FROM_PHONE",
        message=f"Synced {imported} incoming SMS from Android phone",
    )
    db.commit()
    return {"imported": imported, "fetched": len(res["messages"])}
