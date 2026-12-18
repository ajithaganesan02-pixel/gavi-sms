"""SMS Outbox and dispatch schemas."""

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class SmsSendRequest(BaseModel):
    """Single SMS enqueue or immediate dispatch request."""

    recipient: str = Field(..., min_length=5, max_length=40)
    message: str = Field(..., min_length=1, max_length=1600)
    sim_number: Optional[int] = Field(default=None, ge=1, le=4)
    device_id: Optional[str] = Field(default=None, max_length=64)
    priority: int = Field(default=5, ge=1, le=10)
    max_retries: int = Field(default=3, ge=0, le=10)
    scheduled_at: Optional[datetime] = None
    dispatch_immediately: bool = True
    force_sandbox: bool = False
    message_type: str = Field(default="SMS", pattern="^(SMS|MMS)$")
    media_urls: List[str] = Field(default_factory=list, max_length=5)
    is_encrypted: bool = False
    encryption_algo: Optional[str] = Field(default=None, max_length=40)
    encryption_iv: Optional[str] = Field(default=None, max_length=128)
    metadata: Optional[Dict[str, Any]] = None


class SmsMessageResponse(BaseModel):
    """Serialized SMS outbox message."""

    id: str
    recipient_raw: str
    recipient_e164: str
    recipient_masked: str
    message_text: str
    status: str
    delivery_mode: str
    provider_message_id: Optional[str] = None
    device_id: Optional[str] = None
    sim_number: int
    priority: int
    retry_count: int
    max_retries: int
    next_retry_at: Optional[datetime] = None
    scheduled_at: Optional[datetime] = None
    error_message: Optional[str] = None
    gateway_response: Optional[Dict[str, Any]] = None
    message_type: str = "SMS"
    media_urls: List[str] = Field(default_factory=list)
    is_encrypted: bool = False
    encryption_algo: Optional[str] = None
    encryption_iv: Optional[str] = None
    source: str
    api_key_id: Optional[int] = None
    batch_id: Optional[str] = None
    created_at: datetime
    sent_at: Optional[datetime] = None
    delivered_at: Optional[datetime] = None
    updated_at: datetime


class OutboxListResponse(BaseModel):
    """Paginated SMS outbox listing."""

    items: List[SmsMessageResponse]
    total: int
    limit: int
    offset: int


class SmsStatsResponse(BaseModel):
    """Aggregated telemetry for overview KPIs."""

    total_messages: int
    queued: int
    processing: int
    sent: int
    delivered: int
    failed: int
    cancelled: int
    live_gateway_count: int
    telecom_dlt_count: int = 0
    sandbox_count: int
    sent_last_24h: int
    delivery_rate_pct: float
