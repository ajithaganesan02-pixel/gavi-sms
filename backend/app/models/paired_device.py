"""Paired Android gateway device model for per-tenant Cloud Pull & WebSocket SMS dispatch."""

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class PairedDevice(Base):
    """Represents a customer's Android phone paired to their isolated GaviSMS workspace."""

    __tablename__ = "paired_devices"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    organization_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        default=1,
        index=True,
    )
    device_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    device_name: Mapped[str] = mapped_column(String(120), nullable=False, default="Android Phone")
    pairing_code: Mapped[Optional[str]] = mapped_column(String(16), nullable=True, index=True)
    pairing_expires_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    device_token_hash: Mapped[Optional[str]] = mapped_column(
        String(128), unique=True, nullable=True, index=True
    )
    # CLOUD_PULL | LOCAL_PUSH
    connection_mode: Mapped[str] = mapped_column(String(24), nullable=False, default="CLOUD_PULL")
    # PENDING_PAIRING | ONLINE | OFFLINE
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="PENDING_PAIRING")
    sim_cards_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    per_minute_limit: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    per_hour_limit: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    per_day_limit: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    recipient_cooldown_seconds: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    app_version: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    last_seen_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
