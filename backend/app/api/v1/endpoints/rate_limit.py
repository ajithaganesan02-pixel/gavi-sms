"""Workspace & per-device sliding-window rate limiter policy endpoints with Plan Ceiling guard."""

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_operator
from app.core.exceptions import ForbiddenException, NotFoundException
from app.db.session import get_db
from app.models.organization import Organization
from app.models.paired_device import PairedDevice
from app.models.user import OperatorUser
from app.schemas.rate_limit import RateLimitConfigUpdate, RateLimitStatusResponse
from app.services.log_service import record_log
from app.services.rate_limiter import get_or_create_rate_limit_config, get_rate_limit_status

router = APIRouter(prefix="/rate-limit", tags=["Rate Limiter"])


def _enforce_plan_ceiling(
    db: Session,
    actor: OperatorUser,
    payload: RateLimitConfigUpdate,
) -> None:
    """Prevent non-owner customers from exceeding Product Owner's hard plan daily limit."""
    if actor.role == "SUPER_ADMIN":
        return
    org = db.query(Organization).filter(Organization.id == actor.organization_id).first()
    if not org:
        return
    ceiling = int(org.max_daily_sms)
    for field_name, val in (
        ("per_day_limit", payload.per_day_limit),
        ("per_hour_limit", payload.per_hour_limit),
        ("per_minute_limit", payload.per_minute_limit),
    ):
        if val is not None and val > ceiling:
            raise ForbiddenException(
                f"{field_name} ({val}) exceeds your workspace plan ceiling of {ceiling} SMS/day set by Product Owner"
            )


@router.get("/status", response_model=RateLimitStatusResponse)
def fetch_rate_limit_status(
    device_id: Optional[str] = Query(default=None),
    actor: OperatorUser = Depends(get_current_operator),
    db: Session = Depends(get_db),
) -> RateLimitStatusResponse:
    """Return sliding-window usage and policy limits for the workspace or a specific device."""
    status_data = get_rate_limit_status(
        db, organization_id=actor.organization_id, device_id=device_id
    )
    db.commit()
    return RateLimitStatusResponse(**status_data)


@router.put("/config", response_model=RateLimitStatusResponse)
def update_rate_limit_config(
    payload: RateLimitConfigUpdate,
    actor: OperatorUser = Depends(get_current_operator),
    db: Session = Depends(get_db),
) -> RateLimitStatusResponse:
    """Update workspace or per-device rate limits within Product Owner's plan ceiling."""
    _enforce_plan_ceiling(db, actor, payload)
    target_device_id = payload.device_id.strip() if payload.device_id else None

    if target_device_id:
        dev = (
            db.query(PairedDevice)
            .filter(
                PairedDevice.device_id == target_device_id,
                PairedDevice.organization_id == actor.organization_id,
            )
            .first()
        )
        if not dev:
            raise NotFoundException(f"Paired device '{target_device_id}' not found")
        if payload.per_minute_limit is not None:
            dev.per_minute_limit = payload.per_minute_limit
        if payload.per_hour_limit is not None:
            dev.per_hour_limit = payload.per_hour_limit
        if payload.per_day_limit is not None:
            dev.per_day_limit = payload.per_day_limit
        if payload.recipient_cooldown_seconds is not None:
            dev.recipient_cooldown_seconds = payload.recipient_cooldown_seconds

        record_log(
            db,
            organization_id=actor.organization_id,
            level="INFO",
            event_type="DEVICE_RATE_LIMIT_UPDATED",
            message=(
                f"Operator '{actor.username}' updated rate limit for device '{dev.device_name}' "
                f"({dev.device_id})"
            ),
        )
        db.commit()
        return RateLimitStatusResponse(
            **get_rate_limit_status(
                db, organization_id=actor.organization_id, device_id=target_device_id
            )
        )

    cfg = get_or_create_rate_limit_config(db, organization_id=actor.organization_id)
    if payload.enabled is not None:
        cfg.enabled = payload.enabled
    if payload.per_minute_limit is not None:
        cfg.per_minute_limit = payload.per_minute_limit
    if payload.per_hour_limit is not None:
        cfg.per_hour_limit = payload.per_hour_limit
    if payload.per_day_limit is not None:
        cfg.per_day_limit = payload.per_day_limit
    if payload.recipient_cooldown_seconds is not None:
        cfg.recipient_cooldown_seconds = payload.recipient_cooldown_seconds
    if payload.overflow_action is not None:
        cfg.overflow_action = payload.overflow_action

    cfg.updated_at = datetime.now(timezone.utc)
    record_log(
        db,
        organization_id=actor.organization_id,
        level="INFO",
        event_type="RATE_LIMIT_UPDATED",
        message=(
            f"Operator '{actor.username}' updated workspace rate limits: "
            f"{cfg.per_minute_limit}/min, {cfg.per_hour_limit}/hr, action={cfg.overflow_action}"
        ),
    )
    db.commit()
    return RateLimitStatusResponse(
        **get_rate_limit_status(db, organization_id=actor.organization_id)
    )
