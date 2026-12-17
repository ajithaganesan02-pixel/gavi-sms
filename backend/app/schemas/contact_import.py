"""Pydantic schemas for the organization-based 4-step Bulk Import wizard."""

from datetime import datetime
from typing import Dict, List, Optional

from pydantic import BaseModel, Field


class ImportSystemFieldSchema(BaseModel):
    """Target system field metadata driven by the organization profile and import type."""

    key: str
    label: str
    required: bool = False
    description: str = ""
    sample_placeholder: str = ""


class ImportTypeOptionSchema(BaseModel):
    """Organization-specific import type preset (e.g. Students, Employees, Citizens)."""

    key: str
    label: str
    default_group: str
    description: str
    fields: List[ImportSystemFieldSchema]
    sample_headers: List[str]
    sample_rows: List[List[str]]


class OrganizationImportConfigResponse(BaseModel):
    """Dynamic import capabilities tailored to the authenticated organization."""

    organization_id: int
    organization_name: str
    organization_category: str
    organization_type_label: str
    suggested_groups: List[str]
    import_types: List[ImportTypeOptionSchema]


class ImportParseResponse(BaseModel):
    """Result of parsing an uploaded CSV or XLSX file before column mapping."""

    file_name: str
    file_size_bytes: int
    headers: List[str]
    total_rows: int
    sample_values: Dict[str, List[str]]
    suggested_mapping: Dict[str, str]
    rows: List[Dict[str, str]]


class ImportValidateRequest(BaseModel):
    """Validate uploaded spreadsheet rows against mapped fields for the organization."""

    import_type: str = Field(default="Contacts", min_length=1, max_length=80)
    default_group: Optional[str] = Field(default=None, max_length=80)
    mapping: Dict[str, Optional[str]] = Field(default_factory=dict)
    rows: List[Dict[str, str]] = Field(..., min_length=1, max_length=10000)


class ImportIssueGroupSchema(BaseModel):
    """Aggregated validation issue category count and sample values."""

    code: str
    label: str
    count: int
    examples: List[str] = Field(default_factory=list)


class ImportPreviewRowSchema(BaseModel):
    """Row-level validation preview entry returned before final execution."""

    row_number: int
    full_name: str
    mobile_raw: str
    mobile_e164: Optional[str] = None
    group_name: str
    extra_fields: Dict[str, str] = Field(default_factory=dict)
    status: str  # VALID | DUPLICATE | INVALID
    errors: List[str] = Field(default_factory=list)


class ImportValidateResponse(BaseModel):
    """Complete pre-import validation summary & row-level status breakdown."""

    total_rows: int
    valid_count: int
    duplicate_count: int
    invalid_count: int
    can_import: bool
    missing_required_fields: List[str] = Field(default_factory=list)
    issues_summary: List[ImportIssueGroupSchema] = Field(default_factory=list)
    preview_rows: List[ImportPreviewRowSchema] = Field(default_factory=list)
    error_report_csv: str = ""


class ImportExecuteRequest(BaseModel):
    """Start an asynchronous organization-scoped contact import job."""

    import_type: str = Field(default="Contacts", min_length=1, max_length=80)
    file_name: str = Field(..., min_length=1, max_length=255)
    file_size_bytes: int = Field(default=0, ge=0)
    default_group: Optional[str] = Field(default=None, max_length=80)
    mapping: Dict[str, Optional[str]] = Field(default_factory=dict)
    rows: List[Dict[str, str]] = Field(..., min_length=1, max_length=10000)
    client_request_id: Optional[str] = Field(default=None, max_length=64)


class ImportJobResponse(BaseModel):
    """Serialized bulk import job progress & history record."""

    id: str
    organization_id: int
    organization_name: str
    organization_category: str
    import_type: str
    file_name: str
    file_size_bytes: int
    total_rows: int
    processed_rows: int
    progress_pct: int
    imported_count: int
    duplicate_count: int
    failed_count: int
    status: str
    current_stage: str
    groups_affected: List[str] = Field(default_factory=list)
    group_counts: Dict[str, int] = Field(default_factory=dict)
    issues_summary: List[ImportIssueGroupSchema] = Field(default_factory=list)
    has_error_report: bool = False
    created_by: str
    created_at: datetime
    completed_at: Optional[datetime] = None


class ImportJobListResponse(BaseModel):
    """Paginated/recent bulk import jobs belonging strictly to the signed-in workspace."""

    items: List[ImportJobResponse]
    total: int
