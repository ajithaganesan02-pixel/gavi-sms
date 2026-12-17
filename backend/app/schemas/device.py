"""Schemas for Per-Customer Device Pairing and Cloud Pull/Report sync."""

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field


class PairingCodeCreateRequest(BaseModel):
    """Operator request to generate a 6-digit phone pairing code."""

    device_name: str = Field(default="My Office Phone", min_length=1, max_length=120)


class PairingCodeCreateResponse(BaseModel):
    """Short-lived 6-digit pairing code and metadata returned to dashboard."""

    device_id: str
    device_name: str
    pairing_code: str
    organization_id: int
    organization_name: str
    expires_at: datetime


class PairedDeviceResponse(BaseModel):
    """Serialized paired device state shown in customer/developer UI."""

    device_id: str
    organization_id: int
    device_name: str
    connection_mode: str
    status: str
    is_live_online: bool
    pairing_code: Optional[str] = None
    pairing_expires_at: Optional[datetime] = None
    sim_cards: List[Dict[str, Any]] = Field(default_factory=list)
    app_version: Optional[str] = None
    last_seen_at: Optional[datetime] = None
    created_at: datetime


class DevicePairExchangeRequest(BaseModel):
    """Phone app payload submitting the 6-digit pairing code to link to a workspace."""

    pairing_code: str = Field(..., min_length=4, max_length=16)
    device_name: Optional[str] = Field(default=None, max_length=120)
    sim_cards: List[Dict[str, Any]] = Field(default_factory=list)
    app_version: Optional[str] = Field(default="1.0.0", max_length=40)


class DevicePairExchangeResponse(BaseModel):
    """Long-lived workspace-bound credentials issued to the paired Android phone."""

    device_id: str
    device_token: str
    organization_id: int
    organization_name: str
    organization_category: str
    device_name: str


class DevicePullRequest(BaseModel):
    """Phone heartbeat + pull request for queued outbound SMS jobs."""

    sim_cards: List[Dict[str, Any]] = Field(default_factory=list)
    app_version: Optional[str] = Field(default=None, max_length=40)
    limit: int = Field(default=5, ge=1, le=20)


class PulledSmsJob(BaseModel):
    """Single queued SMS job claimed by the phone for immediate SIM dispatch."""

    id: str
    recipient_e164: str
    message_text: str
    sim_number: int


class DevicePullResponse(BaseModel):
    """List of claimed SMS jobs ready to send on the paired phone's SIM."""

    device_id: str
    organization_id: int
    jobs: List[PulledSmsJob] = Field(default_factory=list)


class DeviceReportRequest(BaseModel):
    """Delivery outcome reported back by the Android phone after SIM send."""

    message_id: str = Field(..., min_length=3, max_length=64)
    status: Literal["SENT", "DELIVERED", "FAILED"]
    sim_number: Optional[int] = Field(default=None, ge=1, le=4)
    provider_message_id: Optional[str] = Field(default=None, max_length=120)
    error_message: Optional[str] = Field(default=None, max_length=500)


class DeviceIncomingSmsRequest(BaseModel):
    """Inbound SMS forwarded by a paired Android phone over mobile data or Wi-Fi."""

    sender_phone: str = Field(..., min_length=2, max_length=40)
    message_text: str = Field(..., min_length=1, max_length=2000)
    sim_number: int = Field(default=1, ge=1, le=4)
    provider_message_id: Optional[str] = Field(default=None, max_length=120)
