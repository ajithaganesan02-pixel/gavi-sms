"""High-level SMS Outbox, Bulk Campaign, and Telemetry business logic."""

import csv
import io
import json
import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.exceptions import BadRequestException, NotFoundException, RateLimitExceededException
from app.core.phone_utils import mask_phone_number, normalize_phone_number_e164
from app.models.bulk_batch import BulkBatch
from app.models.sms_message import SmsMessage
from app.schemas.bulk import BulkPreviewRecipient, BulkRecipientItem
from app.services.device_relay import device_push_hub, has_online_paired_device
from app.services.log_service import record_log
from app.services.queue_worker import dispatch_sms_message, get_or_create_gateway_config
from app.services.rate_limiter import check_send_allowed, get_or_create_rate_limit_config

TEMPLATE_VAR_PATTERN = re.compile(r"\{\{\s*([a-zA-Z0-9_]+)\s*\}\}")


def serialize_sms(sms: SmsMessage) -> Dict[str, Any]:
    """Convert ORM SmsMessage to API response dictionary."""
    gw_resp = None
    if sms.gateway_response_json:
        try:
            gw_resp = json.loads(sms.gateway_response_json)
        except ValueError:
            gw_resp = {"raw": sms.gateway_response_json}

    meta: Dict[str, Any] = {}
    if sms.metadata_json:
        try:
            parsed_meta = json.loads(sms.metadata_json)
            if isinstance(parsed_meta, dict):
                meta = parsed_meta
        except ValueError:
            meta = {}

    return {
        "id": sms.id,
        "recipient_raw": sms.recipient_raw,
        "recipient_e164": sms.recipient_e164,
        "recipient_masked": mask_phone_number(sms.recipient_e164),
        "message_text": sms.message_text,
        "status": sms.status,
        "delivery_mode": sms.delivery_mode,
        "provider_message_id": sms.provider_message_id,
        "device_id": sms.device_id,
        "sim_number": sms.sim_number,
        "priority": sms.priority,
        "retry_count": sms.retry_count,
        "max_retries": sms.max_retries,
        "next_retry_at": sms.next_retry_at,
        "scheduled_at": sms.scheduled_at,
        "error_message": sms.error_message,
        "gateway_response": gw_resp,
        "message_type": str(meta.get("message_type") or "SMS"),
        "media_urls": list(meta.get("media_urls") or []),
        "is_encrypted": bool(meta.get("is_encrypted", False)),
        "encryption_algo": meta.get("encryption_algo"),
        "encryption_iv": meta.get("encryption_iv"),
        "source": sms.source,
        "api_key_id": sms.api_key_id,
        "batch_id": sms.batch_id,
        "created_at": sms.created_at,
        "sent_at": sms.sent_at,
        "delivered_at": sms.delivered_at,
        "updated_at": sms.updated_at,
    }


async def enqueue_or_send_sms(
    db: Session,
    *,
    recipient: str,
    message: str,
    organization_id: int = 1,
    device_id: Optional[str] = None,
    sim_number: Optional[int] = None,
    priority: int = 5,
    max_retries: int = 3,
    scheduled_at: Optional[datetime] = None,
    dispatch_immediately: bool = True,
    force_sandbox: bool = False,
    message_type: str = "SMS",
    media_urls: Optional[List[str]] = None,
    is_encrypted: bool = False,
    encryption_algo: Optional[str] = None,
    encryption_iv: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None,
    source: str = "DASHBOARD",
    api_key_id: Optional[int] = None,
    batch_id: Optional[str] = None,
) -> SmsMessage:
    """Validate, rate-check, enqueue to PostgreSQL outbox, and optionally dispatch immediately."""
    e164 = normalize_phone_number_e164(recipient)
    if not e164:
        raise BadRequestException(f"Invalid recipient phone number: '{recipient}'")

    rl_cfg = get_or_create_rate_limit_config(db, organization_id=organization_id)
    if rl_cfg.enabled and rl_cfg.overflow_action == "REJECT":
        allowed, reason, retry_after = check_send_allowed(
            db,
            e164,
            organization_id=organization_id,
            device_id=device_id,
            api_key_id=api_key_id,
        )
        if not allowed:
            record_log(
                db,
                organization_id=organization_id,
                level="WARN",
                event_type="RATE_LIMIT_REJECTED",
                message=f"Rejected SMS to {mask_phone_number(e164)}: {reason}",
                api_key_id=api_key_id,
                commit=True,
            )
            raise RateLimitExceededException(
                detail=reason or "Rate limit exceeded", retry_after_seconds=retry_after
            )

    gw_cfg = get_or_create_gateway_config(db, organization_id=organization_id)
    msg_meta = dict(metadata or {})
    if force_sandbox:
        msg_meta["force_sandbox"] = True
    clean_media = [u.strip() for u in (media_urls or []) if u and u.strip()]
    resolved_type = "MMS" if (message_type == "MMS" or clean_media) else "SMS"
    if resolved_type != "SMS":
        msg_meta["message_type"] = resolved_type
    if clean_media:
        msg_meta["media_urls"] = clean_media
    if is_encrypted:
        msg_meta["is_encrypted"] = True
        msg_meta["encryption_algo"] = encryption_algo or "AES-256-GCM"
        if encryption_iv:
            msg_meta["encryption_iv"] = encryption_iv

    now = datetime.now(timezone.utc)
    is_due_now = (
        scheduled_at is None
        or (
            scheduled_at.replace(tzinfo=timezone.utc)
            if scheduled_at.tzinfo is None
            else scheduled_at
        )
        <= now
    )
    paired_cloud_active = (
        (not force_sandbox)
        and (gw_cfg.mode != "FORCE_SANDBOX")
        and (gw_cfg.dispatch_channel != "TELECOM_DLT")
        and has_online_paired_device(db, organization_id)
    )
    sending_paused = (
        (not gw_cfg.is_enabled) and (not force_sandbox) and (gw_cfg.mode != "FORCE_SANDBOX")
    )
    will_dispatch_now = (
        dispatch_immediately and is_due_now and (not paired_cloud_active) and (not sending_paused)
    )

    msg_id = f"MSG-{uuid.uuid4().hex[:12].upper()}"
    sms = SmsMessage(
        id=msg_id,
        organization_id=organization_id,
        recipient_raw=recipient.strip(),
        recipient_e164=e164,
        message_text=message,
        status="PROCESSING" if will_dispatch_now else "QUEUED",
        delivery_mode="PENDING",
        device_id=device_id,
        sim_number=sim_number or gw_cfg.sim_number or 1,
        priority=priority,
        max_retries=max_retries,
        scheduled_at=scheduled_at,
        metadata_json=json.dumps(msg_meta) if msg_meta else None,
        source=source,
        api_key_id=api_key_id,
        batch_id=batch_id,
    )
    db.add(sms)
    record_log(
        db,
        organization_id=organization_id,
        level="INFO",
        event_type="SMS_QUEUED",
        message=f"Queued SMS {msg_id} for {mask_phone_number(e164)} (source={source})",
        message_id=msg_id,
        batch_id=batch_id,
        api_key_id=api_key_id,
    )
    db.commit()
    db.refresh(sms)

    if paired_cloud_active and (not sending_paused):
        device_push_hub.notify_org(organization_id, "SMS_QUEUED")
    elif will_dispatch_now:
        sms = await dispatch_sms_message(db, sms, force_sandbox=force_sandbox)

    return sms


def parse_bulk_recipients(
    recipients: List[BulkRecipientItem],
    raw_text: Optional[str],
) -> List[BulkRecipientItem]:
    """Combine structured recipients with CSV/newline/comma raw text inputs."""
    combined = list(recipients)
    if raw_text and raw_text.strip():
        stripped = raw_text.strip()
        lines = [ln.strip() for ln in stripped.splitlines() if ln.strip()]
        # Detect CSV header with phone column
        if (
            lines
            and ("," in lines[0])
            and any(h in lines[0].lower() for h in ("phone", "mobile", "number"))
        ):
            reader = csv.DictReader(io.StringIO(stripped))
            for row in reader:
                norm_row = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
                phone_val = (
                    norm_row.get("phone")
                    or norm_row.get("mobile")
                    or norm_row.get("number")
                    or norm_row.get("phone_number")
                    or ""
                )
                if not phone_val:
                    continue
                name_val = norm_row.get("name") or norm_row.get("recipient")
                vars_dict = {
                    k: v
                    for k, v in norm_row.items()
                    if k not in ("phone", "mobile", "number", "phone_number")
                }
                combined.append(
                    BulkRecipientItem(phone=phone_val, name=name_val, variables=vars_dict)
                )
        else:
            tokens = re.split(r"[\n,;]+", stripped)
            for token in tokens:
                tok = token.strip()
                if tok:
                    combined.append(BulkRecipientItem(phone=tok))
    return combined


def render_template(template: str, item: BulkRecipientItem) -> str:
    """Safely render {{variable}} placeholders without eval or format-string injection."""
    context: Dict[str, str] = dict(item.variables or {})
    if item.name and "name" not in context:
        context["name"] = item.name
    context.setdefault("phone", item.phone)

    def _replace(match: re.Match) -> str:
        key = match.group(1)
        return str(context.get(key, match.group(0)))

    return TEMPLATE_VAR_PATTERN.sub(_replace, template)


def preview_bulk_campaign(
    message_template: str,
    recipients: List[BulkRecipientItem],
    raw_text: Optional[str] = None,
    deduplicate: bool = True,
) -> Dict[str, Any]:
    """Validate, normalize, deduplicate, and render a bulk SMS list."""
    parsed = parse_bulk_recipients(recipients, raw_text)
    seen: set[str] = set()
    preview_items: List[BulkPreviewRecipient] = []
    valid_count = 0
    invalid_count = 0
    duplicate_count = 0

    for item in parsed:
        e164 = normalize_phone_number_e164(item.phone)
        if not e164:
            invalid_count += 1
            preview_items.append(
                BulkPreviewRecipient(
                    phone_raw=item.phone,
                    phone_e164=None,
                    valid=False,
                    duplicate=False,
                    reason="Invalid phone format",
                )
            )
            continue

        if deduplicate and e164 in seen:
            duplicate_count += 1
            preview_items.append(
                BulkPreviewRecipient(
                    phone_raw=item.phone,
                    phone_e164=e164,
                    valid=False,
                    duplicate=True,
                    reason="Duplicate recipient",
                )
            )
            continue

        seen.add(e164)
        valid_count += 1
        preview_items.append(
            BulkPreviewRecipient(
                phone_raw=item.phone,
                phone_e164=e164,
                valid=True,
                duplicate=False,
                rendered_message=render_template(message_template, item),
            )
        )

    return {
        "total_input": len(parsed),
        "valid_count": valid_count,
        "invalid_count": invalid_count,
        "duplicate_count": duplicate_count,
        "items": preview_items,
    }


def serialize_bulk_batch(db: Session, batch: BulkBatch) -> Dict[str, Any]:
    """Return bulk batch record enriched with real-time outbox status counters."""
    rows = (
        db.query(SmsMessage.status, SmsMessage.delivery_mode, func.count(SmsMessage.id))
        .filter(SmsMessage.batch_id == batch.id)
        .group_by(SmsMessage.status, SmsMessage.delivery_mode)
        .all()
    )

    queued_count = 0
    sent_count = 0
    delivered_count = 0
    failed_count = 0
    sandbox_count = 0
    live_count = 0
    telecom_dlt_count = 0

    for status_val, mode_val, cnt in rows:
        if status_val in ("QUEUED", "PROCESSING"):
            queued_count += cnt
        elif status_val == "SENT":
            sent_count += cnt
        elif status_val == "DELIVERED":
            delivered_count += cnt
        elif status_val == "FAILED":
            failed_count += cnt
        if mode_val == "SANDBOX":
            sandbox_count += cnt
        elif mode_val == "LIVE_GATEWAY":
            live_count += cnt
        elif mode_val == "TELECOM_DLT":
            telecom_dlt_count += cnt

    return {
        "id": batch.id,
        "name": batch.name,
        "message_template": batch.message_template,
        "total_count": batch.total_count,
        "invalid_count": batch.invalid_count,
        "queued_count": queued_count,
        "sent_count": sent_count,
        "delivered_count": delivered_count,
        "failed_count": failed_count,
        "sandbox_count": sandbox_count,
        "live_count": live_count,
        "telecom_dlt_count": telecom_dlt_count,
        "status": batch.status,
        "created_by": batch.created_by,
        "created_at": batch.created_at,
    }


def get_sms_stats(db: Session, organization_id: int = 1) -> Dict[str, Any]:
    """Compute workspace-scoped SMS outbox KPI metrics."""
    status_rows = (
        db.query(SmsMessage.status, func.count(SmsMessage.id))
        .filter(SmsMessage.organization_id == organization_id)
        .group_by(SmsMessage.status)
        .all()
    )
    status_map = {st: int(cnt) for st, cnt in status_rows}

    mode_rows = (
        db.query(SmsMessage.delivery_mode, func.count(SmsMessage.id))
        .filter(SmsMessage.organization_id == organization_id)
        .group_by(SmsMessage.delivery_mode)
        .all()
    )
    mode_map = {md: int(cnt) for md, cnt in mode_rows}

    day_ago = datetime.now(timezone.utc) - timedelta(days=1)
    sent_24h = (
        db.query(func.count(SmsMessage.id))
        .filter(
            SmsMessage.organization_id == organization_id,
            SmsMessage.sent_at >= day_ago,
            SmsMessage.status.in_(("SENT", "DELIVERED")),
        )
        .scalar()
        or 0
    )

    queued = status_map.get("QUEUED", 0)
    processing = status_map.get("PROCESSING", 0)
    sent = status_map.get("SENT", 0)
    delivered = status_map.get("DELIVERED", 0)
    failed = status_map.get("FAILED", 0)
    cancelled = status_map.get("CANCELLED", 0)
    total = sum(status_map.values())

    completed = sent + delivered + failed
    delivery_rate = round(((sent + delivered) / completed) * 100.0, 1) if completed > 0 else 100.0

    return {
        "total_messages": total,
        "queued": queued,
        "processing": processing,
        "sent": sent,
        "delivered": delivered,
        "failed": failed,
        "cancelled": cancelled,
        "live_gateway_count": mode_map.get("LIVE_GATEWAY", 0),
        "telecom_dlt_count": mode_map.get("TELECOM_DLT", 0),
        "sandbox_count": mode_map.get("SANDBOX", 0),
        "sent_last_24h": int(sent_24h),
        "delivery_rate_pct": delivery_rate,
    }


def cancel_sms_message(db: Session, message_id: str, organization_id: int = 1) -> SmsMessage:
    """Cancel a QUEUED SMS message belonging to the workspace before dispatch."""
    sms = (
        db.query(SmsMessage)
        .filter(SmsMessage.id == message_id, SmsMessage.organization_id == organization_id)
        .first()
    )
    if not sms:
        raise NotFoundException(f"SMS message '{message_id}' not found")
    if sms.status not in ("QUEUED", "FAILED"):
        raise BadRequestException(f"Cannot cancel message in status '{sms.status}'")
    sms.status = "CANCELLED"
    sms.next_retry_at = None
    sms.updated_at = datetime.now(timezone.utc)
    record_log(
        db,
        organization_id=organization_id,
        level="INFO",
        event_type="SMS_CANCELLED",
        message=f"Cancelled SMS {sms.id}",
        message_id=sms.id,
        batch_id=sms.batch_id,
    )
    db.commit()
    db.refresh(sms)
    return sms
