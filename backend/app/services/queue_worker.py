"""Async non-blocking outbox queue processor with per-tenant parallel dispatch."""

import asyncio
import json
import logging
import secrets
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.phone_utils import mask_phone_number, normalize_gateway_base_url
from app.db.session import SessionLocal
from app.models.bulk_batch import BulkBatch
from app.models.gateway_config import GatewayConfig
from app.models.sms_message import SmsMessage
from app.services.device_relay import (
    device_push_hub,
    get_any_paired_cloud_device,
    has_online_paired_device,
)
from app.services.log_service import record_log
from app.services.rate_limiter import check_plan_quota_allowed, check_send_allowed
from app.services.sandbox_simulator import dispatch_via_sandbox
from app.services.smsgate_client import send_via_android_gateway
from app.services.telecom_client import send_via_telecom_dlt

logger = logging.getLogger("gavisms.queue_worker")

_PLACEHOLDER_GATEWAY_URLS = {"", "http://192.168.1.100:8080", "https://192.168.1.100:8080"}


def is_placeholder_gateway_url(url: Optional[str]) -> bool:
    """Return True if the org has not configured a custom local LAN bridge URL."""
    return (url or "").strip().rstrip("/").lower() in _PLACEHOLDER_GATEWAY_URLS


def get_or_create_gateway_config(db: Session, organization_id: int = 1) -> GatewayConfig:
    """Return per-organization GatewayConfig row, creating isolated defaults if absent."""
    cfg = db.query(GatewayConfig).filter(GatewayConfig.organization_id == organization_id).first()
    if cfg is None:
        settings = get_settings()
        cfg = GatewayConfig(
            organization_id=organization_id,
            gateway_name="Android Phone SMSGate",
            gateway_url=normalize_gateway_base_url(settings.smsgate_local_url)
            or "http://192.168.1.100:8080",
            username=settings.smsgate_username,
            password=settings.smsgate_password if organization_id == 1 else "",
            sim_number=settings.smsgate_sim_number,
            timeout_seconds=settings.smsgate_timeout,
            is_enabled=settings.smsgate_enabled,
            mode=settings.gateway_mode,
            service_username="gavisms" if organization_id == 1 else f"gavisms_{organization_id}",
            service_password=secrets.token_urlsafe(8),
            cloud_api_enabled=True,
            auto_start_worker=True,
        )
        db.add(cfg)
        db.flush()
    return cfg


def _refresh_batch_status(db: Session, batch_id: Optional[str]) -> None:
    if not batch_id:
        return
    batch = db.query(BulkBatch).filter(BulkBatch.id == batch_id).first()
    if not batch:
        return
    statuses = [
        row[0] for row in db.query(SmsMessage.status).filter(SmsMessage.batch_id == batch_id).all()
    ]
    if not statuses:
        batch.status = "COMPLETED"
    elif any(s in ("QUEUED", "PROCESSING") for s in statuses):
        batch.status = "PROCESSING"
    elif all(s == "FAILED" for s in statuses):
        batch.status = "FAILED"
    elif any(s == "FAILED" for s in statuses):
        batch.status = "PARTIAL"
    else:
        batch.status = "COMPLETED"


async def _dispatch_via_telecom_channel(
    db: Session,
    sms: SmsMessage,
    config: GatewayConfig,
    meta: Dict[str, Any],
    *,
    reason_label: str = "Telecom DLT Channel",
) -> SmsMessage:
    """Dispatch an SMS through the configured DLT / Telecom Aggregator API plug-in."""
    org_id = sms.organization_id or 1
    dlt_tpl = meta.get("dlt_template_id")
    res = await send_via_telecom_dlt(
        config,
        sms.recipient_e164,
        sms.message_text,
        dlt_template_id=str(dlt_tpl) if dlt_tpl else None,
    )
    now = datetime.now(timezone.utc)
    sms.delivery_mode = "TELECOM_DLT"
    sms.gateway_response_json = json.dumps(res.get("response_data"), default=str)
    sms.updated_at = now

    if res["success"]:
        sms.status = "SENT"
        sms.provider_message_id = res.get("provider_message_id")
        sms.error_message = None
        sms.sent_at = now
        sms.next_retry_at = None
        record_log(
            db,
            organization_id=org_id,
            level="SUCCESS",
            event_type="SMS_SENT_TELECOM_DLT",
            message=(
                f"Sent SMS {sms.id} via {reason_label} ({config.telecom_provider_name}) "
                f"to {mask_phone_number(sms.recipient_e164)}"
            ),
            message_id=sms.id,
            batch_id=sms.batch_id,
            api_key_id=sms.api_key_id,
            details={"provider_message_id": sms.provider_message_id},
        )
    else:
        sms.retry_count += 1
        sms.error_message = res.get("error") or "Telecom DLT dispatch failed"
        if sms.retry_count <= sms.max_retries:
            backoff_sec = min(180, 5 * (2 ** (sms.retry_count - 1)))
            sms.status = "QUEUED"
            sms.next_retry_at = now + timedelta(seconds=backoff_sec)
        else:
            sms.status = "FAILED"
            sms.next_retry_at = None
        record_log(
            db,
            organization_id=org_id,
            level="ERROR",
            event_type="SMS_TELECOM_DLT_FAILED",
            message=f"Telecom DLT dispatch failed for {sms.id}: {sms.error_message}",
            message_id=sms.id,
            batch_id=sms.batch_id,
            api_key_id=sms.api_key_id,
        )

    _refresh_batch_status(db, sms.batch_id)
    db.commit()
    db.refresh(sms)
    return sms


async def dispatch_sms_message(
    db: Session,
    sms: SmsMessage,
    *,
    force_sandbox: bool = False,
) -> SmsMessage:
    """Attempt to dispatch a single SMS with rate-limit, DLT plug-in, paired/local gateway, or sandbox."""
    now = datetime.now(timezone.utc)
    org_id = sms.organization_id or 1
    config = get_or_create_gateway_config(db, organization_id=org_id)

    meta: Dict[str, Any] = {}
    if sms.metadata_json:
        try:
            meta = json.loads(sms.metadata_json)
        except ValueError:
            meta = {}
    use_sandbox_directly = (
        force_sandbox or bool(meta.get("force_sandbox")) or config.mode == "FORCE_SANDBOX"
    )

    # High-Volume explicit Telecom DLT channel bypasses physical SIM quotas, but STILL obeys Product Owner Plan Cap
    if (not use_sandbox_directly) and config.dispatch_channel == "TELECOM_DLT":
        plan_ok, plan_reason, plan_retry = check_plan_quota_allowed(
            db, org_id, exclude_message_id=sms.id
        )
        if not plan_ok:
            sms.status = "QUEUED"
            sms.next_retry_at = now + timedelta(seconds=max(1, plan_retry))
            sms.error_message = plan_reason
            sms.updated_at = now
            record_log(
                db,
                organization_id=org_id,
                level="WARN",
                event_type="PLAN_QUOTA_DEFERRED",
                message=f"Deferred SMS {sms.id}: {plan_reason}",
                message_id=sms.id,
                batch_id=sms.batch_id,
            )
            db.commit()
            db.refresh(sms)
            return sms
        sms.status = "PROCESSING"
        sms.updated_at = now
        db.commit()
        db.refresh(sms)
        return await _dispatch_via_telecom_channel(
            db, sms, config, meta, reason_label="Telecom DLT Plug-in"
        )

    allowed, limit_reason, retry_after = check_send_allowed(
        db,
        sms.recipient_e164,
        organization_id=org_id,
        device_id=sms.device_id,
        api_key_id=sms.api_key_id,
        exclude_message_id=sms.id,
    )
    if not allowed:
        plan_ok, _, _ = check_plan_quota_allowed(db, org_id, exclude_message_id=sms.id)
        if (
            plan_ok
            and (not use_sandbox_directly)
            and config.dispatch_channel == "AUTO_OVERFLOW_DLT"
            and bool((config.telecom_api_url or "").strip())
        ):
            sms.status = "PROCESSING"
            sms.updated_at = now
            db.commit()
            db.refresh(sms)
            return await _dispatch_via_telecom_channel(
                db, sms, config, meta, reason_label="SIM Quota Overflow -> DLT"
            )
        sms.status = "QUEUED"
        sms.next_retry_at = now + timedelta(seconds=max(1, retry_after))
        sms.error_message = limit_reason
        sms.updated_at = now
        record_log(
            db,
            organization_id=org_id,
            level="WARN",
            event_type="RATE_LIMIT_DEFERRED",
            message=f"Deferred SMS {sms.id} ({mask_phone_number(sms.recipient_e164)}): {limit_reason}",
            message_id=sms.id,
            batch_id=sms.batch_id,
            api_key_id=sms.api_key_id,
            details={"retry_after_seconds": retry_after},
        )
        db.commit()
        db.refresh(sms)
        return sms

    sms.status = "PROCESSING"
    sms.updated_at = now
    db.commit()
    db.refresh(sms)

    if (not use_sandbox_directly) and has_online_paired_device(db, org_id):
        # Workspace phone is actively connected via Cloud-Pull relay; leave QUEUED for phone claim.
        sms.status = "QUEUED"
        sms.error_message = None
        sms.updated_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(sms)
        device_push_hub.notify_org(org_id, "SMS_QUEUED")
        return sms

    offline_cloud_phone = (
        None
        if use_sandbox_directly or not is_placeholder_gateway_url(config.gateway_url)
        else get_any_paired_cloud_device(db, org_id)
    )

    fallback_reason: Optional[str] = None
    if not use_sandbox_directly:
        if offline_cloud_phone is not None:
            fallback_reason = (
                f"Paired phone '{offline_cloud_phone.device_name}' is offline — "
                "open GaviSMS app on your phone to send."
            )
            config.last_health_status = "OFFLINE"
            config.last_health_error = fallback_reason
            config.last_health_checked_at = datetime.now(timezone.utc)
            if config.mode == "LIVE_ONLY":
                sms.status = "QUEUED"
                sms.next_retry_at = None
                sms.error_message = fallback_reason
                sms.updated_at = datetime.now(timezone.utc)
                _refresh_batch_status(db, sms.batch_id)
                db.commit()
                db.refresh(sms)
                return sms
        else:
            live_res = await send_via_android_gateway(
                config,
                sms.recipient_e164,
                sms.message_text,
                sim_number=sms.sim_number,
            )
            if live_res["success"]:
                sent_ts = datetime.now(timezone.utc)
                sms.status = "SENT"
                sms.delivery_mode = "LIVE_GATEWAY"
                sms.provider_message_id = live_res.get("provider_message_id")
                sms.error_message = None
                sms.gateway_response_json = json.dumps(live_res.get("response_data"), default=str)
                sms.sent_at = sent_ts
                sms.next_retry_at = None
                sms.updated_at = sent_ts

                config.last_health_status = "ONLINE"
                config.last_health_error = None
                config.last_health_checked_at = sent_ts

                record_log(
                    db,
                    organization_id=org_id,
                    level="SUCCESS",
                    event_type="SMS_SENT_LIVE",
                    message=(
                        f"Sent SMS {sms.id} via Android Phone Gateway to "
                        f"{mask_phone_number(sms.recipient_e164)} (SIM {sms.sim_number})"
                    ),
                    message_id=sms.id,
                    batch_id=sms.batch_id,
                    api_key_id=sms.api_key_id,
                    details={"provider_message_id": sms.provider_message_id},
                )
                _refresh_batch_status(db, sms.batch_id)
                db.commit()
                db.refresh(sms)
                return sms

            fallback_reason = live_res.get("error") or "Android SMS Gateway unavailable"
            config.last_health_status = "OFFLINE" if live_res.get("unreachable") else "DEGRADED"
            config.last_health_error = fallback_reason[:490]
            config.last_health_checked_at = datetime.now(timezone.utc)

            if config.mode == "LIVE_ONLY":
                sms.retry_count += 1
                sms.error_message = fallback_reason
                sms.gateway_response_json = json.dumps(live_res.get("response_data"), default=str)
                if sms.retry_count <= sms.max_retries:
                    backoff_sec = min(300, 5 * (2 ** (sms.retry_count - 1)))
                    sms.status = "QUEUED"
                    sms.next_retry_at = datetime.now(timezone.utc) + timedelta(seconds=backoff_sec)
                    record_log(
                        db,
                        organization_id=org_id,
                        level="WARN",
                        event_type="SMS_RETRY_SCHEDULED",
                        message=(
                            f"Live gateway failed for {sms.id}; retry {sms.retry_count}/{sms.max_retries} "
                            f"in {backoff_sec}s"
                        ),
                        message_id=sms.id,
                        batch_id=sms.batch_id,
                        details={"error": fallback_reason},
                    )
                else:
                    sms.status = "FAILED"
                    sms.next_retry_at = None
                    record_log(
                        db,
                        organization_id=org_id,
                        level="ERROR",
                        event_type="SMS_FAILED",
                        message=f"SMS {sms.id} permanently failed in LIVE_ONLY mode: {fallback_reason}",
                        message_id=sms.id,
                        batch_id=sms.batch_id,
                        details={"error": fallback_reason},
                    )
                _refresh_batch_status(db, sms.batch_id)
                db.commit()
                db.refresh(sms)
                return sms

        record_log(
            db,
            organization_id=org_id,
            level="WARN",
            event_type="SANDBOX_FALLBACK_TRIGGERED",
            message=f"Android phone unreachable for {sms.id}; falling back to Sandbox Simulator",
            message_id=sms.id,
            batch_id=sms.batch_id,
            details={"reason": fallback_reason},
        )
    else:
        fallback_reason = (
            "Forced via request"
            if force_sandbox or meta.get("force_sandbox")
            else "Gateway mode FORCE_SANDBOX"
        )

    sb_res = await dispatch_via_sandbox(
        config,
        sms.recipient_e164,
        sms.message_text,
        sim_number=sms.sim_number,
        fallback_reason=fallback_reason,
    )
    done_ts = datetime.now(timezone.utc)
    sms.delivery_mode = "SANDBOX"
    sms.gateway_response_json = json.dumps(sb_res.get("response_data"), default=str)
    sms.updated_at = done_ts

    if sb_res["success"]:
        sms.status = sb_res["status"]
        sms.provider_message_id = sb_res.get("provider_message_id")
        sms.error_message = None
        sms.sent_at = done_ts
        if sms.status == "DELIVERED":
            sms.delivered_at = done_ts
        sms.next_retry_at = None
        record_log(
            db,
            organization_id=org_id,
            level="INFO",
            event_type="SMS_SENT_SANDBOX",
            message=(
                f"Simulated SMS {sms.id} ({sms.status}) to {mask_phone_number(sms.recipient_e164)} "
                f"via Sandbox [{sms.provider_message_id}]"
            ),
            message_id=sms.id,
            batch_id=sms.batch_id,
            api_key_id=sms.api_key_id,
            details={
                "fallback_reason": fallback_reason,
                "provider_message_id": sms.provider_message_id,
            },
        )
    else:
        sms.retry_count += 1
        sms.error_message = sb_res.get("error")
        if sms.retry_count <= sms.max_retries:
            backoff_sec = min(120, 4 * (2 ** (sms.retry_count - 1)))
            sms.status = "QUEUED"
            sms.next_retry_at = done_ts + timedelta(seconds=backoff_sec)
        else:
            sms.status = "FAILED"
            sms.next_retry_at = None
        record_log(
            db,
            organization_id=org_id,
            level="ERROR",
            event_type="SMS_SANDBOX_FAILED",
            message=f"Sandbox simulation failed for {sms.id}: {sms.error_message}",
            message_id=sms.id,
            batch_id=sms.batch_id,
        )

    _refresh_batch_status(db, sms.batch_id)
    db.commit()
    db.refresh(sms)
    return sms


async def _dispatch_org_batch(msg_ids: List[str]) -> int:
    """Dispatch a single organization's queued messages in its own isolated DB session."""
    db = SessionLocal()
    count = 0
    try:
        for msg_id in msg_ids:
            sms = db.query(SmsMessage).filter(SmsMessage.id == msg_id).first()
            if not sms or sms.status not in ("QUEUED", "PROCESSING"):
                continue
            await dispatch_sms_message(db, sms)
            count += 1
    except Exception as exc:
        logger.exception("Error dispatching tenant batch: %s", exc)
        db.rollback()
    finally:
        db.close()
    return count


def _should_skip_background_dispatch(db: Session, org_id: int, cfg: GatewayConfig) -> bool:
    """Skip background LAN dispatch when org relies on Cloud-Pull or sending is paused."""
    if not cfg.is_enabled and cfg.mode != "FORCE_SANDBOX":
        return True
    if cfg.mode == "FORCE_SANDBOX" or cfg.dispatch_channel == "TELECOM_DLT":
        return False
    if has_online_paired_device(db, org_id):
        device_push_hub.notify_org(org_id, "SMS_QUEUED")
        return True
    if (
        cfg.mode == "LIVE_ONLY"
        and is_placeholder_gateway_url(cfg.gateway_url)
        and get_any_paired_cloud_device(db, org_id) is not None
    ):
        return True
    return False


async def process_outbox_once(limit: int = 20, organization_id: Optional[int] = None) -> int:
    """Process due QUEUED messages with fair per-tenant slicing, priority lane, and SKIP LOCKED."""
    db = SessionLocal()
    processed = 0
    try:
        now = datetime.now(timezone.utc)
        dialect_name = db.bind.dialect.name if db.bind is not None else "sqlite"

        base_filter = (
            SmsMessage.status == "QUEUED",
            or_(SmsMessage.scheduled_at.is_(None), SmsMessage.scheduled_at <= now),
            or_(SmsMessage.next_retry_at.is_(None), SmsMessage.next_retry_at <= now),
        )

        due_messages: List[SmsMessage] = []
        if organization_id is not None:
            q = (
                db.query(SmsMessage)
                .filter(*base_filter, SmsMessage.organization_id == organization_id)
                .order_by(SmsMessage.priority.asc(), SmsMessage.created_at.asc())
                .limit(limit)
            )
            if dialect_name == "postgresql":
                q = q.with_for_update(skip_locked=True)
            due_messages = q.all()
        else:
            # Discover active tenants so bulk traffic in Tenant A never starves Tenant B or C
            org_rows = db.query(SmsMessage.organization_id).filter(*base_filter).distinct().all()
            org_ids = [int(r[0] or 1) for r in org_rows]
            if not org_ids:
                return 0
            per_org_cap = max(1, (limit + len(org_ids) - 1) // len(org_ids))
            for oid in org_ids:
                cfg = get_or_create_gateway_config(db, organization_id=oid)
                if _should_skip_background_dispatch(db, oid, cfg):
                    continue
                q = (
                    db.query(SmsMessage)
                    .filter(*base_filter, SmsMessage.organization_id == oid)
                    .order_by(SmsMessage.priority.asc(), SmsMessage.created_at.asc())
                    .limit(per_org_cap)
                )
                if dialect_name == "postgresql":
                    q = q.with_for_update(skip_locked=True)
                due_messages.extend(q.all())
                if len(due_messages) >= limit:
                    due_messages = due_messages[:limit]
                    break

            # Fill any spare batch capacity fairly if smaller tenants had fewer than per_org_cap
            if len(due_messages) < limit:
                already_ids = {m.id for m in due_messages}
                for oid in org_ids:
                    if len(due_messages) >= limit:
                        break
                    cfg = get_or_create_gateway_config(db, organization_id=oid)
                    if _should_skip_background_dispatch(db, oid, cfg):
                        continue
                    extra_q = db.query(SmsMessage).filter(
                        *base_filter,
                        SmsMessage.organization_id == oid,
                    )
                    if already_ids:
                        extra_q = extra_q.filter(SmsMessage.id.notin_(already_ids))
                    extra_q = extra_q.order_by(
                        SmsMessage.priority.asc(), SmsMessage.created_at.asc()
                    ).limit(limit - len(due_messages))
                    if dialect_name == "postgresql":
                        extra_q = extra_q.with_for_update(skip_locked=True)
                    extras = extra_q.all()
                    for m in extras:
                        already_ids.add(m.id)
                    due_messages.extend(extras)

        if not due_messages:
            return 0

        if dialect_name == "sqlite":
            for sms in due_messages:
                await dispatch_sms_message(db, sms)
                processed += 1
            return processed

        # Mark selected rows PROCESSING inside claim transaction & fan out concurrently per tenant
        grouped_ids: Dict[int, List[str]] = defaultdict(list)
        for sms in due_messages:
            sms.status = "PROCESSING"
            sms.updated_at = now
            grouped_ids[sms.organization_id or 1].append(sms.id)
        db.commit()
    except Exception as exc:
        logger.exception("Error inside outbox queue cycle: %s", exc)
        db.rollback()
        return 0
    finally:
        db.close()

    results = await asyncio.gather(
        *(_dispatch_org_batch(ids) for ids in grouped_ids.values()),
        return_exceptions=True,
    )
    for res in results:
        if isinstance(res, int):
            processed += res
    return processed


class OutboxWorkerManager:
    """Manages lifecycle of the background asyncio outbox worker."""

    def __init__(self) -> None:
        self._task: Optional[asyncio.Task] = None
        self._stop_event: Optional[asyncio.Event] = None

    async def _run_loop(self) -> None:
        settings = get_settings()
        interval = max(0.5, settings.queue_poll_interval_seconds)
        logger.info("Outbox background worker started (interval=%.1fs)", interval)
        while self._stop_event is not None and not self._stop_event.is_set():
            await process_outbox_once(limit=30)
            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=interval)
            except asyncio.TimeoutError:
                continue
        logger.info("Outbox background worker stopped")

    def start(self) -> None:
        if self._task is None or self._task.done():
            self._stop_event = asyncio.Event()
            self._task = asyncio.create_task(self._run_loop())

    async def stop(self) -> None:
        if self._task is not None and not self._task.done():
            if self._stop_event is not None:
                self._stop_event.set()
            try:
                await asyncio.wait_for(self._task, timeout=5.0)
            except asyncio.TimeoutError:
                self._task.cancel()


worker_manager = OutboxWorkerManager()
