"""Per-Customer Android Phone Pairing (6-digit code) and Cloud Pull/Report endpoints."""

import asyncio
import json
import logging
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, Header, Query, WebSocket, WebSocketDisconnect
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.api.deps import get_current_operator
from app.core.exceptions import BadRequestException, NotFoundException, UnauthorizedException
from app.core.phone_utils import mask_phone_number, normalize_phone_number_e164
from app.core.security import hash_api_key
from app.db.session import SessionLocal, get_db
from app.models.incoming_message import IncomingMessage
from app.models.organization import Organization
from app.models.paired_device import PairedDevice
from app.models.sms_message import SmsMessage
from app.models.user import OperatorUser
from app.schemas.device import (
    DeviceIncomingSmsRequest,
    DevicePairExchangeRequest,
    DevicePairExchangeResponse,
    DevicePullRequest,
    DevicePullResponse,
    DeviceReportRequest,
    PairedDeviceResponse,
    PairingCodeCreateRequest,
    PairingCodeCreateResponse,
    PulledSmsJob,
)
from app.services.device_relay import (
    as_utc,
    device_push_hub,
    is_device_live_online,
    parse_device_sims,
)
from app.services.log_service import record_log
from app.services.queue_worker import _refresh_batch_status, get_or_create_gateway_config
from app.services.rate_limiter import check_send_allowed

logger = logging.getLogger("gavisms.devices")
router = APIRouter(prefix="/devices", tags=["Paired Phones (Cloud Sync)"])


def _generate_pairing_code(db: Session) -> str:
    """Generate a unique active 6-digit numeric pairing code."""
    for _ in range(10):
        code = f"{secrets.randbelow(900000) + 100000}"
        conflict = db.query(PairedDevice).filter(PairedDevice.pairing_code == code).first()
        if not conflict:
            return code
    return f"{secrets.randbelow(900000) + 100000}"


def _serialize_device(dev: PairedDevice) -> PairedDeviceResponse:
    now = datetime.now(timezone.utc)
    live_online = is_device_live_online(dev, now=now)
    computed_status = (
        "PENDING_PAIRING"
        if dev.status == "PENDING_PAIRING"
        else ("ONLINE" if live_online else "OFFLINE")
    )
    return PairedDeviceResponse(
        device_id=dev.device_id,
        organization_id=dev.organization_id,
        device_name=dev.device_name,
        connection_mode=dev.connection_mode,
        status=computed_status,
        is_live_online=live_online,
        pairing_code=dev.pairing_code,
        pairing_expires_at=dev.pairing_expires_at,
        sim_cards=parse_device_sims(dev),
        app_version=dev.app_version,
        last_seen_at=dev.last_seen_at,
        created_at=dev.created_at,
    )


def _authenticate_device(db: Session, device_token: Optional[str]) -> PairedDevice:
    if not device_token or not device_token.strip():
        raise UnauthorizedException("Missing X-Device-Token header")
    token_hash = hash_api_key(device_token.strip())
    dev = db.query(PairedDevice).filter(PairedDevice.device_token_hash == token_hash).first()
    if not dev:
        raise UnauthorizedException("Invalid or revoked paired device token")
    return dev


def get_current_paired_device(
    x_device_token: Optional[str] = Header(default=None, alias="X-Device-Token"),
    db: Session = Depends(get_db),
) -> PairedDevice:
    """FastAPI dependency validating X-Device-Token for phone relay requests."""
    return _authenticate_device(db, x_device_token)


@router.get("", response_model=List[PairedDeviceResponse])
def list_paired_devices(
    current_user: OperatorUser = Depends(get_current_operator),
    db: Session = Depends(get_db),
) -> List[PairedDeviceResponse]:
    """List paired Android phones and pending pairing codes for the caller's workspace."""
    rows = (
        db.query(PairedDevice)
        .filter(PairedDevice.organization_id == current_user.organization_id)
        .order_by(PairedDevice.created_at.desc())
        .all()
    )
    return [_serialize_device(d) for d in rows]


@router.post("/pairing-code", response_model=PairingCodeCreateResponse)
def create_pairing_code(
    payload: PairingCodeCreateRequest,
    current_user: OperatorUser = Depends(get_current_operator),
    db: Session = Depends(get_db),
) -> PairingCodeCreateResponse:
    """Generate a 6-digit pairing code so the customer can link their Android phone in 1 step."""
    org = db.query(Organization).filter(Organization.id == current_user.organization_id).first()
    org_name = org.name if org else "GaviSMS Workspace"

    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(minutes=15)
    code = _generate_pairing_code(db)
    device_id = f"DEV-{uuid.uuid4().hex[:10].upper()}"

    dev = PairedDevice(
        organization_id=current_user.organization_id,
        device_id=device_id,
        device_name=payload.device_name.strip(),
        pairing_code=code,
        pairing_expires_at=expires_at,
        connection_mode="CLOUD_PULL",
        status="PENDING_PAIRING",
    )
    db.add(dev)
    record_log(
        db,
        organization_id=current_user.organization_id,
        level="INFO",
        event_type="DEVICE_PAIRING_CODE_CREATED",
        message=f"Generated 6-digit phone pairing code for '{dev.device_name}' ({device_id})",
    )
    db.commit()
    db.refresh(dev)

    return PairingCodeCreateResponse(
        device_id=dev.device_id,
        device_name=dev.device_name,
        pairing_code=code,
        organization_id=current_user.organization_id,
        organization_name=org_name,
        expires_at=expires_at,
    )


@router.delete("/{device_id}")
def unpair_device(
    device_id: str,
    current_user: OperatorUser = Depends(get_current_operator),
    db: Session = Depends(get_db),
) -> dict:
    """Revoke and remove a paired Android phone belonging to this workspace."""
    dev = (
        db.query(PairedDevice)
        .filter(
            PairedDevice.device_id == device_id,
            PairedDevice.organization_id == current_user.organization_id,
        )
        .first()
    )
    if not dev:
        raise NotFoundException(f"Paired device '{device_id}' not found")
    name = dev.device_name
    db.delete(dev)
    record_log(
        db,
        organization_id=current_user.organization_id,
        level="WARN",
        event_type="DEVICE_UNPAIRED",
        message=f"Unpaired phone '{name}' ({device_id}) by {current_user.username}",
    )
    db.commit()
    return {"deleted": True, "device_id": device_id}


@router.post("/pair", response_model=DevicePairExchangeResponse)
def pair_phone_with_code(
    payload: DevicePairExchangeRequest,
    db: Session = Depends(get_db),
) -> DevicePairExchangeResponse:
    """Exchange a 6-digit pairing code from the Android app for a workspace-bound device token."""
    clean_code = payload.pairing_code.strip().replace(" ", "").replace("-", "")
    dev = db.query(PairedDevice).filter(PairedDevice.pairing_code == clean_code).first()
    if not dev:
        raise BadRequestException("Invalid or unknown pairing code")

    now = datetime.now(timezone.utc)
    exp = as_utc(dev.pairing_expires_at)
    if exp is not None and exp < now:
        raise BadRequestException(
            "Pairing code has expired; generate a new 6-digit code in web dashboard"
        )

    raw_token = f"gavi_dev_{secrets.token_urlsafe(28)}"
    dev.device_token_hash = hash_api_key(raw_token)
    dev.pairing_code = None
    dev.pairing_expires_at = None
    if payload.device_name and payload.device_name.strip():
        dev.device_name = payload.device_name.strip()[:120]
    if payload.sim_cards:
        dev.sim_cards_json = json.dumps(payload.sim_cards)
    dev.app_version = payload.app_version or "1.0.0"
    dev.status = "ONLINE"
    dev.last_seen_at = now

    org = db.query(Organization).filter(Organization.id == dev.organization_id).first()
    org_name = org.name if org else "GaviSMS Workspace"
    org_cat = org.category if org else "GENERAL"

    record_log(
        db,
        organization_id=dev.organization_id,
        level="SUCCESS",
        event_type="DEVICE_PAIRED",
        message=f"Android phone '{dev.device_name}' ({dev.device_id}) paired to '{org_name}'",
    )
    db.commit()
    db.refresh(dev)

    return DevicePairExchangeResponse(
        device_id=dev.device_id,
        device_token=raw_token,
        organization_id=dev.organization_id,
        organization_name=org_name,
        organization_category=org_cat,
        device_name=dev.device_name,
    )


@router.post("/pull", response_model=DevicePullResponse)
def pull_queued_sms(
    payload: DevicePullRequest,
    device: PairedDevice = Depends(get_current_paired_device),
    db: Session = Depends(get_db),
) -> DevicePullResponse:
    """Android phone heartbeat + pull claim for due QUEUED SMS in its paired workspace."""
    now = datetime.now(timezone.utc)
    device.status = "ONLINE"
    device.last_seen_at = now
    if payload.sim_cards:
        device.sim_cards_json = json.dumps(payload.sim_cards)
    if payload.app_version:
        device.app_version = payload.app_version

    gw_cfg = get_or_create_gateway_config(db, organization_id=device.organization_id)
    if not gw_cfg.is_enabled:
        # Emergency PAUSED switch holds outgoing SMS in queue while keeping heartbeat online
        db.commit()
        return DevicePullResponse(
            device_id=device.device_id,
            organization_id=device.organization_id,
            jobs=[],
        )

    dialect_name = db.bind.dialect.name if db.bind is not None else "sqlite"
    q = (
        db.query(SmsMessage)
        .filter(
            SmsMessage.organization_id == device.organization_id,
            SmsMessage.status == "QUEUED",
            or_(SmsMessage.device_id.is_(None), SmsMessage.device_id == device.device_id),
            or_(SmsMessage.scheduled_at.is_(None), SmsMessage.scheduled_at <= now),
            or_(SmsMessage.next_retry_at.is_(None), SmsMessage.next_retry_at <= now),
        )
        .order_by(SmsMessage.priority.asc(), SmsMessage.created_at.asc())
        .limit(payload.limit)
    )
    if dialect_name == "postgresql":
        q = q.with_for_update(skip_locked=True)

    candidates = q.all()
    claimed_jobs: List[PulledSmsJob] = []

    for sms in candidates:
        meta = {}
        if sms.metadata_json:
            try:
                meta = json.loads(sms.metadata_json)
            except ValueError:
                meta = {}
        if meta.get("force_sandbox"):
            continue

        allowed, limit_reason, retry_after = check_send_allowed(
            db,
            sms.recipient_e164,
            organization_id=device.organization_id,
            device_id=device.device_id,
            api_key_id=sms.api_key_id,
            exclude_message_id=sms.id,
        )
        if not allowed:
            sms.next_retry_at = now + timedelta(seconds=max(1, retry_after))
            sms.error_message = limit_reason
            sms.updated_at = now
            continue

        sms.status = "PROCESSING"
        sms.delivery_mode = "LIVE_GATEWAY"
        sms.device_id = device.device_id
        sms.error_message = None
        sms.sent_at = sms.sent_at or now
        sms.updated_at = now
        db.flush()
        claimed_jobs.append(
            PulledSmsJob(
                id=sms.id,
                recipient_e164=sms.recipient_e164,
                message_text=sms.message_text,
                sim_number=sms.sim_number or 1,
            )
        )

    db.commit()
    return DevicePullResponse(
        device_id=device.device_id,
        organization_id=device.organization_id,
        jobs=claimed_jobs,
    )


@router.post("/report")
def report_device_sms_outcome(
    payload: DeviceReportRequest,
    device: PairedDevice = Depends(get_current_paired_device),
    db: Session = Depends(get_db),
) -> dict:
    """Receive real SIM dispatch result (SENT / DELIVERED / FAILED) from the paired phone."""
    sms = (
        db.query(SmsMessage)
        .filter(
            SmsMessage.id == payload.message_id,
            SmsMessage.organization_id == device.organization_id,
        )
        .first()
    )
    if not sms:
        raise NotFoundException(f"SMS '{payload.message_id}' not found in workspace")

    now = datetime.now(timezone.utc)
    device.status = "ONLINE"
    device.last_seen_at = now

    sms.delivery_mode = "LIVE_GATEWAY"
    if payload.sim_number is not None:
        sms.sim_number = payload.sim_number
    if payload.provider_message_id:
        sms.provider_message_id = payload.provider_message_id
    sms.gateway_response_json = json.dumps(
        {
            "paired_device_id": device.device_id,
            "paired_device_name": device.device_name,
            "reported_status": payload.status,
            "error": payload.error_message,
        }
    )

    if payload.status in ("SENT", "DELIVERED"):
        sms.status = payload.status
        sms.sent_at = sms.sent_at or now
        if payload.status == "DELIVERED":
            sms.delivered_at = now
        sms.error_message = None
        sms.next_retry_at = None
        record_log(
            db,
            organization_id=device.organization_id,
            level="SUCCESS",
            event_type="SMS_SENT_PAIRED_PHONE",
            message=(
                f"Sent SMS {sms.id} via paired phone '{device.device_name}' "
                f"to {mask_phone_number(sms.recipient_e164)} (SIM {sms.sim_number})"
            ),
            message_id=sms.id,
            batch_id=sms.batch_id,
            api_key_id=sms.api_key_id,
        )
    else:
        sms.retry_count += 1
        sms.error_message = payload.error_message or "Phone SIM send failed"
        sms.status = "FAILED"
        sms.next_retry_at = None
        record_log(
            db,
            organization_id=device.organization_id,
            level="ERROR",
            event_type="SMS_PAIRED_PHONE_FAILED",
            message=f"Paired phone '{device.device_name}' failed SMS {sms.id}: {sms.error_message}",
            message_id=sms.id,
            batch_id=sms.batch_id,
            api_key_id=sms.api_key_id,
        )

    sms.updated_at = now
    _refresh_batch_status(db, sms.batch_id)
    db.commit()
    return {"accepted": True, "message_id": sms.id, "status": sms.status}


@router.post("/incoming")
def receive_paired_device_incoming_sms(
    payload: DeviceIncomingSmsRequest,
    device: PairedDevice = Depends(get_current_paired_device),
    db: Session = Depends(get_db),
) -> dict:
    """Capture an inbound SMS from a customer's paired phone directly into their Inbox."""
    now = datetime.now(timezone.utc)
    device.status = "ONLINE"
    device.last_seen_at = now

    e164 = normalize_phone_number_e164(payload.sender_phone) or payload.sender_phone.strip()
    in_id = f"IN-{uuid.uuid4().hex[:12].upper()}"
    msg = IncomingMessage(
        id=in_id,
        organization_id=device.organization_id,
        sender_phone=e164,
        message_text=payload.message_text.strip(),
        sim_number=payload.sim_number,
        source="LIVE_GATEWAY",
        provider_message_id=payload.provider_message_id,
        raw_payload_json=json.dumps(
            {
                "paired_device_id": device.device_id,
                "paired_device_name": device.device_name,
                "sender_phone": e164,
                "sim_number": payload.sim_number,
            }
        ),
        received_at=now,
    )
    db.add(msg)
    record_log(
        db,
        organization_id=device.organization_id,
        level="INFO",
        event_type="SMS_RECEIVED_PAIRED_PHONE",
        message=(
            f"Incoming SMS {in_id} from {mask_phone_number(e164)} "
            f"on paired phone '{device.device_name}'"
        ),
        message_id=in_id,
    )
    db.commit()
    return {"accepted": True, "id": in_id, "organization_id": device.organization_id}


@router.websocket("/ws")
async def paired_device_websocket(
    websocket: WebSocket,
    token: Optional[str] = Query(default=None),
) -> None:
    """Real-time WebSocket push channel notifying the paired phone when SMS jobs arrive."""
    db = SessionLocal()
    org_id: Optional[int] = None
    try:
        dev = _authenticate_device(db, token)
        org_id = dev.organization_id
        dev.status = "ONLINE"
        dev.last_seen_at = datetime.now(timezone.utc)
        db.commit()
    except Exception:
        db.close()
        await websocket.close(code=1008)
        return
    finally:
        db.close()

    await websocket.accept()
    queue = device_push_hub.subscribe(org_id)
    try:
        await websocket.send_json({"event": "CONNECTED", "organization_id": org_id})
        while True:
            try:
                msg = await asyncio.wait_for(queue.get(), timeout=20.0)
                await websocket.send_json(msg)
            except asyncio.TimeoutError:
                await websocket.send_json({"event": "PING", "organization_id": org_id})
    except WebSocketDisconnect as exc:
        logger.debug("WebSocket disconnected for org %s: %s", org_id, exc)
    finally:
        device_push_hub.unsubscribe(org_id, queue)
