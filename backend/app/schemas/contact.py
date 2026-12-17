"""Contact & Group directory schemas."""

from datetime import datetime
from typing import Dict, List, Optional

from pydantic import BaseModel, Field


class ContactCreateRequest(BaseModel):
    """Create or update a single contact in a workspace group."""

    full_name: str = Field(..., min_length=1, max_length=120)
    phone: str = Field(..., min_length=5, max_length=40)
    group_name: str = Field(default="Contacts", min_length=1, max_length=80)
    notes: Optional[str] = Field(default=None, max_length=300)


class ContactBulkImportRequest(BaseModel):
    """Bulk import contacts via pasted lines or CSV ('name,phone,team,branch' or 'phone,name,notes')."""

    group_name: str = Field(default="Contacts", min_length=1, max_length=80)
    raw_text: str = Field(..., min_length=3, max_length=2000000)


class ContactResponse(BaseModel):
    """Serialized contact record."""

    id: int
    organization_id: int
    full_name: str
    phone_raw: str
    phone_e164: str
    phone_masked: str
    group_name: str
    notes: Optional[str] = None
    created_by: str
    created_at: datetime


class ContactGroupSummary(BaseModel):
    """Group count summary within the workspace."""

    group_name: str
    count: int


class ContactListResponse(BaseModel):
    """Tenant-isolated contact directory listing with group breakdown."""

    items: List[ContactResponse]
    total: int
    groups: List[ContactGroupSummary]
    suggested_groups: List[str]


class ContactImportResponse(BaseModel):
    """Summary of bulk contact import."""

    imported: int
    skipped_invalid: int
    skipped_duplicate: int
    group_name: str
    groups_affected: List[str] = Field(default_factory=list)
    group_counts: Dict[str, int] = Field(default_factory=dict)
