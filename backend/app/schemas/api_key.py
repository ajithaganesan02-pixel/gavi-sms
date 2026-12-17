"""API Key management schemas."""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field


class ApiKeyCreateRequest(BaseModel):
    """Create a new external API key."""

    name: str = Field(..., min_length=2, max_length=120)
    description: Optional[str] = Field(default=None, max_length=300)
    scopes: List[str] = Field(default_factory=lambda: ["sms:send", "sms:bulk", "sms:read"])
    rate_limit_per_min: Optional[int] = Field(default=None, ge=1, le=1000)


class ApiKeyResponse(BaseModel):
    """Public metadata for an API key (never exposes hash)."""

    id: int
    name: str
    description: Optional[str] = None
    key_prefix: str
    scopes: List[str]
    rate_limit_per_min: Optional[int] = None
    is_active: bool
    usage_count: int
    last_used_at: Optional[datetime] = None
    created_by: str
    created_at: datetime


class ApiKeyCreateResponse(ApiKeyResponse):
    """Returned once upon creation with the raw API key secret."""

    raw_key: str
