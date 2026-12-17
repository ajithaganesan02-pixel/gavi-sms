"""Tenant-isolated Drop-In compatible SMS Gateway API endpoints (/message & /3rdparty/v1/message).

Allows any external SMS client or GaviTech service using HTTP Basic Auth, X-API-Key, or JWT
to send and track SMS through GaviSMS Platform scoped strictly to the caller's organization.
"""

import hmac
import uuid
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Header, Query, Security
from fastapi.security import HTTPBasic, HTTPBasicCredentials, HTTPBearer
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import AuthActor, _resolve_api_key
from app.core.exceptions import (
    BadRequestException,
    ForbiddenException,
    NotFoundException,
    UnauthorizedException,
)
from app.core.security import decode_access_token
from app.db.session import get_db
from app.models.gateway_config import GatewayConfig
from app.models.sms_message import SmsMessage
from app.models.user import OperatorUser
from app.services.queue_worker import get_or_create_gateway_config
from app.services.sms_service import enqueue_or_send_sms
from app.services.smsgate_client import fetch_device_sims

router = APIRouter(tags=["Drop-In SMS Gateway API"])

basic_scheme = HTTPBasic(auto_error=False)
bearer_scheme = HTTPBearer(auto_error=False)


class CompatTextMessage(BaseModel):
    """Compatible textMessage object matching SMS Gateway payload."""

    text: str = Field(..., min_length=1, max_length=1600)


class CompatPostMessageRequest(BaseModel):
    """Compatible POST /message request schema."""

    id: Optional[str] = Field(default=None, max_length=64)
    textMessage: Optional[CompatTextMessage] = None
    message: Optional[str] = Field(default=None, max_length=1600)
    phoneNumbers: List[str] = Field(..., min_length=1, max_length=500)
    simNumber: Optional[int] = Field(default=None, ge=1, le=4)
    priority: Optional[int] = Field(default=5, ge=1, le=10)
    withDeliveryReport: bool = True


def _map_state(status_val: str) -> str:
    mapping = {
        "QUEUED": "Pending",
        "PROCESSING": "Processed",
        "SENT": "Sent",
        "DELIVERED": "Delivered",
        "FAILED": "Failed",
        "CANCELLED": "Failed",
    }
    return mapping.get(status_val.upper(), "Pending")


def _authenticate_compat_caller(
    basic_creds: Optional[HTTPBasicCredentials] = Security(basic_scheme),
    bearer_creds=Security(bearer_scheme),
    x_api_key: Optional[str] = Header(default=None, alias="X-API-Key"),
    db: Session = Depends(get_db),
) -> AuthActor:
    """Authenticate via HTTP Basic (per-org service credentials), X-API-Key, or JWT."""
    if x_api_key and x_api_key.strip():
        key_obj = _resolve_api_key(db, x_api_key)
        return AuthActor(
            actor_type="API_KEY",
            identifier=f"key:{key_obj.name}",
            organization_id=key_obj.organization_id,
            api_key=key_obj,
        )

    if bearer_creds and bearer_creds.credentials:
        raw = bearer_creds.credentials.strip()
        if raw.startswith("gavi_sms_"):
            key_obj = _resolve_api_key(db, raw)
            return AuthActor(
                actor_type="API_KEY",
                identifier=f"key:{key_obj.name}",
                organization_id=key_obj.organization_id,
                api_key=key_obj,
            )
        payload = decode_access_token(raw)
        if payload and payload.get("sub"):
            user = (
                db.query(OperatorUser)
                .filter(OperatorUser.username == payload["sub"], OperatorUser.is_active.is_(True))
                .first()
            )
            if user:
                return AuthActor(
                    actor_type="OPERATOR",
                    identifier=user.username,
                    organization_id=user.organization_id,
                    operator=user,
                )

    if basic_creds is not None:
        uname = (basic_creds.username or "").strip()
        pwd = basic_creds.password or ""
        configs = db.query(GatewayConfig).filter(GatewayConfig.service_username == uname).all()
        for cfg in configs:
            expected_pass = cfg.service_password or ""
            if bool(expected_pass) and hmac.compare_digest(pwd, expected_pass):
                return AuthActor(
                    actor_type="SERVICE_BASIC",
                    identifier=f"basic:{uname}",
                    organization_id=cfg.organization_id,
                )
        raise UnauthorizedException("Invalid GaviSMS Gateway Basic Auth credentials")

    raise UnauthorizedException("Provide HTTP Basic Auth, X-API-Key, or Bearer token")


async def _handle_compat_send(
    payload: CompatPostMessageRequest,
    actor: AuthActor,
    db: Session,
    *,
    is_cloud_route: bool = False,
) -> Dict[str, Any]:
    cfg = get_or_create_gateway_config(db, organization_id=actor.organization_id)
    if is_cloud_route and not cfg.cloud_api_enabled:
        raise ForbiddenException("GaviSMS Cloud/Public API endpoint is currently disabled")

    text = payload.textMessage.text if payload.textMessage else (payload.message or "")
    if not text.strip():
        raise BadRequestException("Provide textMessage.text or message")

    request_group_id = payload.id or f"GMSG-{uuid.uuid4().hex[:10].upper()}"
    recipients_out = []
    states: List[str] = []

    for phone in payload.phoneNumbers:
        sms = await enqueue_or_send_sms(
            db,
            recipient=phone,
            message=text,
            organization_id=actor.organization_id,
            sim_number=payload.simNumber,
            priority=payload.priority or 5,
            dispatch_immediately=True,
            metadata={"compat_request_id": request_group_id, "cloud_route": is_cloud_route},
            source=actor.identifier,
            api_key_id=actor.api_key.id if actor.api_key else None,
        )
        mapped = _map_state(sms.status)
        states.append(mapped)
        recipients_out.append(
            {
                "phoneNumber": sms.recipient_e164,
                "state": mapped,
                "messageId": sms.id,
                "deliveryMode": sms.delivery_mode,
                "error": sms.error_message,
            }
        )

    overall_state = (
        "Delivered"
        if all(s == "Delivered" for s in states)
        else "Sent"
        if all(s in ("Sent", "Delivered") for s in states)
        else "Failed"
        if all(s == "Failed" for s in states)
        else "Pending"
    )
    return {
        "id": recipients_out[0]["messageId"] if len(recipients_out) == 1 else request_group_id,
        "state": overall_state,
        "isEncrypted": False,
        "recipients": recipients_out,
    }


@router.post("/message")
@router.post("/messages")
async def compat_post_local_message(
    payload: CompatPostMessageRequest,
    actor: AuthActor = Depends(_authenticate_compat_caller),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Drop-in local-server compatible POST /message endpoint."""
    return await _handle_compat_send(payload, actor, db, is_cloud_route=False)


@router.post("/3rdparty/v1/message")
@router.post("/3rdparty/v1/messages")
async def compat_post_cloud_message(
    payload: CompatPostMessageRequest,
    actor: AuthActor = Depends(_authenticate_compat_caller),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Drop-in cloud-server compatible POST /3rdparty/v1/message endpoint."""
    return await _handle_compat_send(payload, actor, db, is_cloud_route=True)


@router.get("/message/{message_id}")
@router.get("/messages/{message_id}")
@router.get("/3rdparty/v1/message/{message_id}")
@router.get("/3rdparty/v1/messages/{message_id}")
def compat_get_message_status(
    message_id: str,
    actor: AuthActor = Depends(_authenticate_compat_caller),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Compatible workspace-scoped message status lookup by ID."""
    sms = (
        db.query(SmsMessage)
        .filter(
            SmsMessage.id == message_id,
            SmsMessage.organization_id == actor.organization_id,
        )
        .first()
    )
    if not sms:
        raise NotFoundException(f"Message '{message_id}' not found")
    mapped = _map_state(sms.status)
    return {
        "id": sms.id,
        "state": mapped,
        "isEncrypted": False,
        "recipients": [
            {
                "phoneNumber": sms.recipient_e164,
                "state": mapped,
                "deliveryMode": sms.delivery_mode,
                "error": sms.error_message,
            }
        ],
    }


@router.get("/message")
@router.get("/messages")
@router.get("/3rdparty/v1/message")
@router.get("/3rdparty/v1/messages")
def compat_list_messages(
    limit: int = Query(default=25, ge=1, le=200),
    actor: AuthActor = Depends(_authenticate_compat_caller),
    db: Session = Depends(get_db),
) -> List[Dict[str, Any]]:
    """Compatible workspace-scoped message history list endpoint."""
    rows = (
        db.query(SmsMessage)
        .filter(SmsMessage.organization_id == actor.organization_id)
        .order_by(SmsMessage.created_at.desc())
        .limit(limit)
        .all()
    )
    return [
        {
            "id": sms.id,
            "state": _map_state(sms.status),
            "deliveryMode": sms.delivery_mode,
            "recipients": [{"phoneNumber": sms.recipient_e164, "state": _map_state(sms.status)}],
            "createdAt": sms.created_at.isoformat(),
        }
        for sms in rows
    ]


@router.get("/device")
@router.get("/3rdparty/v1/device")
async def compat_get_device(
    actor: AuthActor = Depends(_authenticate_compat_caller),
    db: Session = Depends(get_db),
) -> List[Dict[str, Any]]:
    """Compatible workspace-scoped device and SIM cards endpoint."""
    cfg = get_or_create_gateway_config(db, organization_id=actor.organization_id)
    sim_info = await fetch_device_sims(cfg)
    return [
        {
            "id": f"gavisms-gateway-org-{actor.organization_id}",
            "name": cfg.gateway_name,
            "simCards": sim_info.get("sims", []),
            "mode": cfg.mode,
            "lastHealthStatus": cfg.last_health_status,
        }
    ]
