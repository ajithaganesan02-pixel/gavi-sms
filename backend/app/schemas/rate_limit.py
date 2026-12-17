"""Rate limiter configuration and live quota telemetry schemas."""

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field

OverflowAction = Literal["QUEUE_DEFER", "REJECT"]


class RateLimitConfigUpdate(BaseModel):
    """Update workspace or per-device rate limiter rules."""

    device_id: Optional[str] = Field(default=None, max_length=64)
    enabled: Optional[bool] = None
    per_minute_limit: Optional[int] = Field(default=None, ge=1, le=5000)
    per_hour_limit: Optional[int] = Field(default=None, ge=1, le=50000)
    per_day_limit: Optional[int] = Field(default=None, ge=1, le=200000)
    recipient_cooldown_seconds: Optional[int] = Field(default=None, ge=0, le=86400)
    overflow_action: Optional[OverflowAction] = None


class RateLimitStatusResponse(BaseModel):
    """Live sliding-window rate limiter & Product Owner plan quota telemetry."""

    device_id: Optional[str] = None
    enabled: bool
    per_minute_limit: int
    per_hour_limit: int
    per_day_limit: int
    plan_name: str = "STARTER"
    plan_max_daily_sms: int = 500
    plan_max_monthly_sms: int = 15000
    used_last_month: int = 0
    remaining_plan_daily: int = 500
    remaining_plan_monthly: int = 15000
    recipient_cooldown_seconds: int
    overflow_action: OverflowAction
    used_last_minute: int
    used_last_hour: int
    used_last_day: int
    remaining_minute: int
    remaining_hour: int
    remaining_day: int
    is_throttled: bool
    retry_after_seconds: int
    updated_at: Optional[datetime] = None
