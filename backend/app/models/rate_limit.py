"""Rate limiter configuration model."""

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class RateLimitConfig(Base):
    """Configurable per-organization sliding-window rate limiter policy for outbound SMS."""

    __tablename__ = "rate_limit_configs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    organization_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("organizations.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        default=1,
        index=True,
    )
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    per_minute_limit: Mapped[int] = mapped_column(Integer, nullable=False, default=15)
    per_hour_limit: Mapped[int] = mapped_column(Integer, nullable=False, default=120)
    per_day_limit: Mapped[int] = mapped_column(Integer, nullable=False, default=600)
    recipient_cooldown_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=15)
    # QUEUE_DEFER | REJECT
    overflow_action: Mapped[str] = mapped_column(String(24), nullable=False, default="QUEUE_DEFER")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )
