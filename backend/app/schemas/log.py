"""Live logs and webhook payload schemas."""

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class SmsLogResponse(BaseModel):
    """Structured log entry."""

    id: int
    level: str
    event_type: str
    message: str
    message_id: Optional[str] = None
    batch_id: Optional[str] = None
    api_key_id: Optional[int] = None
    details: Optional[Dict[str, Any]] = None
    created_at: datetime


class SmsLogListResponse(BaseModel):
    """Log query response."""

    items: List[SmsLogResponse]
    total: int


class WebhookEventRequest(BaseModel):
    """Android SMS Gateway webhook callback schema."""

    event: str = Field(..., min_length=1, max_length=64)
    payload: Dict[str, Any] = Field(default_factory=dict)


class SandboxWebhookSimulateRequest(BaseModel):
    """Simulate a delivery/failure callback for a sandbox SMS message."""

    message_id: str = Field(..., min_length=1, max_length=64)
    event: str = Field(default="sms:delivered", pattern="^(sms:sent|sms:delivered|sms:failed)$")
    error_reason: Optional[str] = None
