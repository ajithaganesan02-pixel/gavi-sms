"""Tenant-isolated bulk contact import job history & progress tracking model."""

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class ContactImportJob(Base):
    """Tracks multi-step bulk contact import jobs & downloadable error reports per organization."""

    __tablename__ = "contact_import_jobs"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    organization_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        default=1,
        index=True,
    )
    organization_name: Mapped[str] = mapped_column(String(160), nullable=False, default="Workspace")
    organization_category: Mapped[str] = mapped_column(
        String(32), nullable=False, default="GENERAL"
    )
    import_type: Mapped[str] = mapped_column(String(80), nullable=False, default="Contacts")
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    total_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    processed_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    imported_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duplicate_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="PROCESSING", index=True
    )  # PROCESSING | COMPLETED | FAILED
    current_stage: Mapped[str] = mapped_column(
        String(160), nullable=False, default="Initializing import..."
    )
    mapping_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    summary_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    error_report_csv: Mapped[str] = mapped_column(Text, nullable=False, default="")

    created_by: Mapped[str] = mapped_column(String(80), nullable=False, default="admin")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        index=True,
    )
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
