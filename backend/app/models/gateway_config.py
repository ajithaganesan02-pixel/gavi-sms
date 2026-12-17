"""Persistent Android SMS Gateway & Sandbox Simulator configuration model."""

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class GatewayConfig(Base):
    """Per-organization configuration for Android SMS Gateway + Sandbox Simulator fallback."""

    __tablename__ = "gateway_configs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    organization_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("organizations.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        default=1,
        index=True,
    )
    gateway_name: Mapped[str] = mapped_column(
        String(120), nullable=False, default="Android Phone SMSGate"
    )
    gateway_url: Mapped[str] = mapped_column(
        String(255), nullable=False, default="http://192.168.1.100:8080"
    )
    username: Mapped[str] = mapped_column(String(120), nullable=False, default="sms")
    password: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    sim_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    timeout_seconds: Mapped[float] = mapped_column(Float, nullable=False, default=8.0)
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    # AUTO_FALLBACK | FORCE_SANDBOX | LIVE_ONLY
    mode: Mapped[str] = mapped_column(String(32), nullable=False, default="LIVE_ONLY")

    # Sandbox simulator controls
    sandbox_latency_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=250)
    sandbox_failure_rate: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    sandbox_auto_deliver: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    # GaviSMS Own Service API Credentials (drop-in Basic Auth for /message & /3rdparty/v1/message)
    service_username: Mapped[str] = mapped_column(String(80), nullable=False, default="gavisms")
    service_password: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    cloud_api_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    auto_start_worker: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    # High-Volume Telecom / TRAI DLT Aggregator Plug-in
    # ANDROID_SIM | TELECOM_DLT | AUTO_OVERFLOW_DLT
    dispatch_channel: Mapped[str] = mapped_column(String(32), nullable=False, default="ANDROID_SIM")
    telecom_provider_name: Mapped[str] = mapped_column(
        String(80), nullable=False, default="Custom DLT HTTP"
    )
    telecom_api_url: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    telecom_api_key: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    telecom_sender_id: Mapped[str] = mapped_column(String(24), nullable=False, default="")
    telecom_dlt_entity_id: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    telecom_dlt_template_id: Mapped[str] = mapped_column(String(80), nullable=False, default="")

    # Last health check snapshot
    last_health_status: Mapped[str] = mapped_column(String(32), nullable=False, default="UNKNOWN")
    last_health_error: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    last_health_latency_ms: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    last_health_checked_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )
