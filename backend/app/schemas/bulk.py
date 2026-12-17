"""Bulk SMS schemas."""

from datetime import datetime
from typing import Dict, List, Optional

from pydantic import BaseModel, Field


class BulkRecipientItem(BaseModel):
    """Individual recipient row with optional template variables."""

    phone: str = Field(..., min_length=3, max_length=40)
    name: Optional[str] = None
    variables: Dict[str, str] = Field(default_factory=dict)


class BulkPreviewRequest(BaseModel):
    """Validate and preview bulk SMS recipients and rendered templates."""

    message_template: str = Field(..., min_length=1, max_length=1600)
    recipients: List[BulkRecipientItem] = Field(default_factory=list)
    raw_text: Optional[str] = None
    group_name: Optional[str] = Field(default=None, max_length=80)
    group_names: List[str] = Field(default_factory=list)
    deduplicate: bool = True


class BulkPreviewRecipient(BaseModel):
    """Preview item showing normalization and rendered SMS text."""

    phone_raw: str
    phone_e164: Optional[str] = None
    valid: bool
    duplicate: bool = False
    reason: Optional[str] = None
    rendered_message: Optional[str] = None


class BulkPreviewResponse(BaseModel):
    """Summary of validated vs invalid recipients prior to dispatch."""

    total_input: int
    valid_count: int
    invalid_count: int
    duplicate_count: int
    items: List[BulkPreviewRecipient]


class BulkSendRequest(BaseModel):
    """Enqueue a bulk SMS campaign."""

    batch_name: str = Field(..., min_length=1, max_length=160)
    message_template: str = Field(..., min_length=1, max_length=1600)
    recipients: List[BulkRecipientItem] = Field(default_factory=list)
    raw_text: Optional[str] = None
    group_name: Optional[str] = Field(default=None, max_length=80)
    group_names: List[str] = Field(default_factory=list)
    deduplicate: bool = True
    sim_number: Optional[int] = Field(default=None, ge=1, le=4)
    device_id: Optional[str] = Field(default=None, max_length=64)
    load_balance_devices: bool = True
    load_balance_sims: bool = False
    priority: int = Field(default=8, ge=1, le=10)
    process_immediately: bool = True


class BulkBatchResponse(BaseModel):
    """Bulk campaign summary with live outbox status breakdown."""

    id: str
    name: str
    message_template: str
    total_count: int
    invalid_count: int
    queued_count: int
    sent_count: int
    delivered_count: int
    failed_count: int
    sandbox_count: int
    live_count: int
    telecom_dlt_count: int = 0
    status: str
    created_by: str
    created_at: datetime
