"""Tenant-scoped Contact & Recipient Group directory model."""

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Contact(Base):
    """Workspace-isolated phone directory grouped by role (Employees, Parents, Govt Staffs, etc.)."""

    __tablename__ = "contacts"
    __table_args__ = (
        UniqueConstraint("organization_id", "phone_e164", "group_name", name="uq_org_phone_group"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    organization_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        default=1,
        index=True,
    )
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    phone_raw: Mapped[str] = mapped_column(String(40), nullable=False)
    phone_e164: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    group_name: Mapped[str] = mapped_column(
        String(80), nullable=False, default="Contacts", index=True
    )
    notes: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    created_by: Mapped[str] = mapped_column(String(80), nullable=False, default="admin")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )
