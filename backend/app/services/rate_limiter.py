"""PostgreSQL-backed tenant & per-device sliding-window SMS rate limiter + Plan Quota enforcement."""

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional, Tuple

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.api_key import ApiKey
from app.models.organization import Organization
from app.models.paired_device import PairedDevice
from app.models.rate_limit import RateLimitConfig
from app.models.sms_message import SmsMessage

ACTIVE_USAGE_STATUSES = ("SENT", "DELIVERED", "PROCESSING")


def get_or_create_rate_limit_config(db: Session, organization_id: int = 1) -> RateLimitConfig:
    """Fetch per-organization rate limiter policy, creating defaults if absent."""
    cfg = (
        db.query(RateLimitConfig).filter(RateLimitConfig.organization_id == organization_id).first()
    )
    if cfg is None:
        cfg = RateLimitConfig(
            organization_id=organization_id,
            enabled=True,
            per_minute_limit=15,
            per_hour_limit=120,
            per_day_limit=500,
            recipient_cooldown_seconds=15,
            overflow_action="QUEUE_DEFER",
        )
        db.add(cfg)
        db.flush()
    return cfg


def _get_org_plan(db: Session, organization_id: int) -> Tuple[str, int, int, bool]:
    org = db.query(Organization).filter(Organization.id == organization_id).first()
    if org is None:
        return "STARTER", 500, 15000, True
    if not org.is_active:
        return org.plan_name, 0, 0, False
    return (
        org.plan_name or "STARTER",
        int(org.max_daily_sms or 0),
        int(org.max_monthly_sms or 0),
        bool(org.allow_telecom_dlt),
    )


def _resolve_effective_policy(
    db: Session,
    organization_id: int,
    device_id: Optional[str] = None,
) -> Tuple[RateLimitConfig, int, int, int, int, str, int, int]:
    """Resolve effective (per_min, per_hour, per_day, cooldown_sec) clamped by Product Owner plan."""
    cfg = get_or_create_rate_limit_config(db, organization_id=organization_id)
    plan_name, plan_daily, plan_monthly, _ = _get_org_plan(db, organization_id)

    per_min = cfg.per_minute_limit
    per_hour = cfg.per_hour_limit
    per_day = min(cfg.per_day_limit, plan_daily) if plan_daily > 0 else 0
    cooldown = cfg.recipient_cooldown_seconds

    if device_id:
        dev = (
            db.query(PairedDevice)
            .filter(
                PairedDevice.device_id == device_id,
                PairedDevice.organization_id == organization_id,
            )
            .first()
        )
        if dev is not None:
            if dev.per_minute_limit is not None:
                per_min = dev.per_minute_limit
            if dev.per_hour_limit is not None:
                per_hour = dev.per_hour_limit
            if dev.per_day_limit is not None:
                per_day = min(dev.per_day_limit, plan_daily) if plan_daily > 0 else 0
            if dev.recipient_cooldown_seconds is not None:
                cooldown = dev.recipient_cooldown_seconds

    return cfg, per_min, per_hour, per_day, cooldown, plan_name, plan_daily, plan_monthly


def _count_window_usage(
    db: Session,
    *,
    organization_id: int,
    device_id: Optional[str],
    since: datetime,
    exclude_message_id: Optional[str] = None,
) -> int:
    q = db.query(func.count(SmsMessage.id)).filter(
        SmsMessage.organization_id == organization_id,
        SmsMessage.sent_at >= since,
        SmsMessage.status.in_(ACTIVE_USAGE_STATUSES),
    )
    if device_id:
        q = q.filter(SmsMessage.device_id == device_id)
    if exclude_message_id:
        q = q.filter(SmsMessage.id != exclude_message_id)
    return int(q.scalar() or 0)


def check_plan_quota_allowed(
    db: Session,
    organization_id: int,
    *,
    exclude_message_id: Optional[str] = None,
) -> Tuple[bool, Optional[str], int]:
    """Verify hard Product Owner Plan limits (active workspace + max daily + max monthly)."""
    org = db.query(Organization).filter(Organization.id == organization_id).first()
    if org and not org.is_active:
        return (
            False,
            f"Workspace '{org.name}' is currently suspended by Product Owner",
            3600,
        )

    plan_name, plan_daily, plan_monthly, _ = _get_org_plan(db, organization_id)
    now = datetime.now(timezone.utc)

    org_used_day = _count_window_usage(
        db,
        organization_id=organization_id,
        device_id=None,
        since=now - timedelta(days=1),
        exclude_message_id=exclude_message_id,
    )
    if org_used_day >= plan_daily:
        return (
            False,
            f"Plan daily limit reached ({org_used_day}/{plan_daily} on {plan_name} plan); contact Product Owner to increase quota",
            300,
        )

    org_used_month = _count_window_usage(
        db,
        organization_id=organization_id,
        device_id=None,
        since=now - timedelta(days=30),
        exclude_message_id=exclude_message_id,
    )
    if org_used_month >= plan_monthly:
        return (
            False,
            f"Plan monthly limit reached ({org_used_month}/{plan_monthly} on {plan_name} plan); contact Product Owner to upgrade",
            3600,
        )

    return True, None, 0


def get_rate_limit_status(
    db: Session,
    organization_id: int = 1,
    device_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Compute live usage counts across windows plus Product Owner plan ceilings."""
    cfg, per_min, per_hour, per_day, cooldown, plan_name, plan_daily, plan_monthly = (
        _resolve_effective_policy(db, organization_id, device_id=device_id)
    )
    now = datetime.now(timezone.utc)

    used_min = _count_window_usage(
        db, organization_id=organization_id, device_id=device_id, since=now - timedelta(minutes=1)
    )
    used_hour = _count_window_usage(
        db, organization_id=organization_id, device_id=device_id, since=now - timedelta(hours=1)
    )
    used_day = _count_window_usage(
        db, organization_id=organization_id, device_id=device_id, since=now - timedelta(days=1)
    )

    org_used_day = (
        used_day
        if device_id is None
        else _count_window_usage(
            db, organization_id=organization_id, device_id=None, since=now - timedelta(days=1)
        )
    )
    org_used_month = _count_window_usage(
        db, organization_id=organization_id, device_id=None, since=now - timedelta(days=30)
    )

    remaining_min = max(0, per_min - used_min)
    remaining_hour = max(0, per_hour - used_hour)
    remaining_day = max(0, per_day - used_day)
    remaining_plan_daily = max(0, plan_daily - org_used_day)
    remaining_plan_monthly = max(0, plan_monthly - org_used_month)

    plan_throttled = org_used_day >= plan_daily or org_used_month >= plan_monthly
    rate_throttled = cfg.enabled and (
        used_min >= per_min or used_hour >= per_hour or used_day >= per_day
    )
    is_throttled = plan_throttled or rate_throttled

    retry_after = 0
    if is_throttled:
        if org_used_month >= plan_monthly:
            retry_after = 3600
        elif org_used_day >= plan_daily or used_day >= per_day:
            retry_after = 300
        elif used_min >= per_min:
            retry_after = 60
        else:
            retry_after = 300

    return {
        "device_id": device_id,
        "enabled": cfg.enabled,
        "per_minute_limit": per_min,
        "per_hour_limit": per_hour,
        "per_day_limit": per_day,
        "plan_name": plan_name,
        "plan_max_daily_sms": plan_daily,
        "plan_max_monthly_sms": plan_monthly,
        "used_last_month": org_used_month,
        "remaining_plan_daily": remaining_plan_daily,
        "remaining_plan_monthly": remaining_plan_monthly,
        "recipient_cooldown_seconds": cooldown,
        "overflow_action": cfg.overflow_action,
        "used_last_minute": used_min,
        "used_last_hour": used_hour,
        "used_last_day": used_day,
        "remaining_minute": remaining_min,
        "remaining_hour": remaining_hour,
        "remaining_day": remaining_day,
        "is_throttled": is_throttled,
        "retry_after_seconds": retry_after,
        "updated_at": cfg.updated_at,
    }


def check_send_allowed(
    db: Session,
    recipient_e164: str,
    *,
    organization_id: int = 1,
    device_id: Optional[str] = None,
    api_key_id: Optional[int] = None,
    exclude_message_id: Optional[str] = None,
) -> Tuple[bool, Optional[str], int]:
    """Enforce Product Owner Hard Plan Cap first, then Customer/Device Speed Throttles."""
    plan_ok, plan_reason, plan_retry = check_plan_quota_allowed(
        db, organization_id, exclude_message_id=exclude_message_id
    )
    if not plan_ok:
        return False, plan_reason, plan_retry

    cfg, per_min, per_hour, per_day, cooldown, _, _, _ = _resolve_effective_policy(
        db, organization_id, device_id=device_id
    )
    if not cfg.enabled:
        return True, None, 0

    now = datetime.now(timezone.utc)
    scope_label = f"Device '{device_id}'" if device_id else "Workspace"

    used_min = _count_window_usage(
        db,
        organization_id=organization_id,
        device_id=device_id,
        since=now - timedelta(minutes=1),
        exclude_message_id=exclude_message_id,
    )
    if used_min >= per_min:
        return (
            False,
            f"{scope_label} per-minute limit reached ({used_min}/{per_min})",
            15,
        )

    used_hour = _count_window_usage(
        db,
        organization_id=organization_id,
        device_id=device_id,
        since=now - timedelta(hours=1),
        exclude_message_id=exclude_message_id,
    )
    if used_hour >= per_hour:
        return (
            False,
            f"{scope_label} per-hour limit reached ({used_hour}/{per_hour})",
            60,
        )

    used_day = _count_window_usage(
        db,
        organization_id=organization_id,
        device_id=device_id,
        since=now - timedelta(days=1),
        exclude_message_id=exclude_message_id,
    )
    if used_day >= per_day:
        return (
            False,
            f"{scope_label} per-day limit reached ({used_day}/{per_day})",
            300,
        )

    if api_key_id is not None:
        key_obj = (
            db.query(ApiKey)
            .filter(ApiKey.id == api_key_id, ApiKey.organization_id == organization_id)
            .first()
        )
        if key_obj and key_obj.rate_limit_per_min:
            minute_ago = now - timedelta(minutes=1)
            key_used = (
                db.query(func.count(SmsMessage.id))
                .filter(
                    SmsMessage.organization_id == organization_id,
                    SmsMessage.api_key_id == api_key_id,
                    SmsMessage.sent_at >= minute_ago,
                    SmsMessage.status.in_(ACTIVE_USAGE_STATUSES),
                )
                .scalar()
                or 0
            )
            if key_used >= key_obj.rate_limit_per_min:
                return (
                    False,
                    f"API Key '{key_obj.name}' per-minute limit reached ({key_used}/{key_obj.rate_limit_per_min})",
                    20,
                )

    if cooldown > 0:
        cooldown_cutoff = now - timedelta(seconds=cooldown)
        q = db.query(SmsMessage).filter(
            SmsMessage.organization_id == organization_id,
            SmsMessage.recipient_e164 == recipient_e164,
            SmsMessage.sent_at >= cooldown_cutoff,
            SmsMessage.status.in_(ACTIVE_USAGE_STATUSES),
        )
        if device_id:
            q = q.filter(SmsMessage.device_id == device_id)
        if exclude_message_id:
            q = q.filter(SmsMessage.id != exclude_message_id)
        recent_msg = q.order_by(SmsMessage.sent_at.desc()).first()
        if recent_msg and recent_msg.sent_at:
            sent_ts = recent_msg.sent_at
            if sent_ts.tzinfo is None:
                sent_ts = sent_ts.replace(tzinfo=timezone.utc)
            elapsed = (now - sent_ts).total_seconds()
            wait_sec = max(1, int(cooldown - elapsed) + 1)
            return (
                False,
                f"Recipient cooldown active ({cooldown}s); wait {wait_sec}s",
                wait_sec,
            )

    return True, None, 0
