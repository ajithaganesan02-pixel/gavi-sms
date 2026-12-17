"""Incoming SMS message model captured from device webhooks or Sandbox simulator."""

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class IncomingMessage(Base):
    """Stores incoming SMS messages received via phone gateway webhooks or Sandbox."""

    __tablename__ = "incoming_messages"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    organization_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        default=1,
        index=True,
    )
    sender_phone: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    message_text: Mapped[str] = mapped_column(Text, nullable=False)
    sim_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    source: Mapped[str] = mapped_column(String(24), nullable=False, default="LIVE_GATEWAY")
    provider_message_id: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    raw_payload_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_pinned: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    is_read: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    pinned_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        index=True,
    )
