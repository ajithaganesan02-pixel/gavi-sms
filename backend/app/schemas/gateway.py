"""Android SMS Gateway and Sandbox Simulator schemas."""

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field

GatewayMode = Literal["AUTO_FALLBACK", "FORCE_SANDBOX", "LIVE_ONLY"]
DispatchChannel = Literal["ANDROID_SIM", "TELECOM_DLT", "AUTO_OVERFLOW_DLT"]


class GatewayConfigResponse(BaseModel):
    """Gateway configuration returned to UI (masks stored secrets)."""

    gateway_name: str
    gateway_url: str
    message_endpoint: str
    username: str
    has_password: bool
    sim_number: int
    timeout_seconds: float
    is_enabled: bool
    mode: GatewayMode
    sandbox_latency_ms: int
    sandbox_failure_rate: float
    sandbox_auto_deliver: bool
    service_username: str
    service_password: str
    cloud_api_enabled: bool
    auto_start_worker: bool
    dispatch_channel: DispatchChannel = "ANDROID_SIM"
    telecom_provider_name: str = "Custom DLT HTTP"
    telecom_api_url: str = ""
    has_telecom_api_key: bool = False
    telecom_sender_id: str = ""
    telecom_dlt_entity_id: str = ""
    telecom_dlt_template_id: str = ""
    last_health_status: str
    last_health_error: Optional[str] = None
    last_health_latency_ms: Optional[float] = None
    last_health_checked_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class GatewayConfigUpdate(BaseModel):
    """Partial update for Android SMS Gateway and Sandbox fallback settings."""

    gateway_name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    gateway_url: Optional[str] = Field(default=None, min_length=1, max_length=255)
    username: Optional[str] = Field(default=None, max_length=120)
    password: Optional[str] = Field(default=None, max_length=255)
    sim_number: Optional[int] = Field(default=None, ge=1, le=4)
    timeout_seconds: Optional[float] = Field(default=None, ge=1.0, le=60.0)
    is_enabled: Optional[bool] = None
    mode: Optional[GatewayMode] = None
    sandbox_latency_ms: Optional[int] = Field(default=None, ge=0, le=5000)
    sandbox_failure_rate: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    sandbox_auto_deliver: Optional[bool] = None
    service_username: Optional[str] = Field(default=None, min_length=2, max_length=80)
    service_password: Optional[str] = Field(default=None, min_length=4, max_length=120)
    cloud_api_enabled: Optional[bool] = None
    auto_start_worker: Optional[bool] = None
    dispatch_channel: Optional[DispatchChannel] = None
    telecom_provider_name: Optional[str] = Field(default=None, max_length=80)
    telecom_api_url: Optional[str] = Field(default=None, max_length=500)
    telecom_api_key: Optional[str] = Field(default=None, max_length=255)
    telecom_sender_id: Optional[str] = Field(default=None, max_length=24)
    telecom_dlt_entity_id: Optional[str] = Field(default=None, max_length=80)
    telecom_dlt_template_id: Optional[str] = Field(default=None, max_length=80)


class GatewayHealthResponse(BaseModel):
    """Live health check probe response for Android phone SMS Gateway."""

    available: bool
    status: str
    gateway_url: str
    message_endpoint: str
    status_code: Optional[int] = None
    latency_ms: Optional[float] = None
    error: Optional[str] = None
    active_mode: str
    fallback_ready: bool
    checked_at: datetime
