"""SMS Outbox Queue message model."""

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class SmsMessage(Base):
    """Persistent SMS Outbox item supporting queueing, retries, rate-limiting, and sandbox."""

    __tablename__ = "sms_messages"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    organization_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        default=1,
        index=True,
    )
    recipient_raw: Mapped[str] = mapped_column(String(40), nullable=False)
    recipient_e164: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    message_text: Mapped[str] = mapped_column(Text, nullable=False)

    # QUEUED | PROCESSING | SENT | DELIVERED | FAILED | CANCELLED
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="QUEUED", index=True)
    # PENDING | LIVE_GATEWAY | SANDBOX
    delivery_mode: Mapped[str] = mapped_column(
        String(24), nullable=False, default="PENDING", index=True
    )
    provider_message_id: Mapped[Optional[str]] = mapped_column(
        String(120), nullable=True, index=True
    )
    device_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    sim_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=5)

    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_retries: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    next_retry_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )
    scheduled_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )

    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    gateway_response_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    metadata_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    source: Mapped[str] = mapped_column(String(64), nullable=False, default="DASHBOARD")
    api_key_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("api_keys.id", ondelete="SET NULL"), nullable=True, index=True
    )
    batch_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("bulk_batches.id", ondelete="SET NULL"), nullable=True, index=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        index=True,
    )
    sent_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )
    delivered_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )
