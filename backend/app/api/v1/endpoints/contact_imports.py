"""Tenant-isolated 4-step Bulk Contact Import Wizard & Import Job History endpoints."""

import json
import uuid
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, File, Query, UploadFile
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.deps import AuthActor, require_scope
from app.core.exceptions import BadRequestException, NotFoundException
from app.db.session import get_db
from app.models.contact_import_job import ContactImportJob
from app.models.organization import Organization
from app.schemas.contact_import import (
    ImportExecuteRequest,
    ImportJobListResponse,
    ImportJobResponse,
    ImportParseResponse,
    ImportValidateRequest,
    ImportValidateResponse,
    OrganizationImportConfigResponse,
)
from app.services.import_profiles import (
    execute_import_job_worker,
    get_organization_import_profile,
    resolve_import_type,
    suggest_column_mapping,
    validate_mapped_rows,
)
from app.services.spreadsheet_utils import (
    build_csv_bytes,
    build_xlsx_bytes,
    parse_spreadsheet_bytes,
)

router = APIRouter(prefix="/contacts/imports", tags=["Bulk Contact Imports"])


def _get_actor_org(db: Session, organization_id: int) -> Organization:
    org = db.query(Organization).filter(Organization.id == organization_id).first()
    if not org:
        raise NotFoundException("Organization workspace not found")
    return org


def _serialize_job(job: ContactImportJob) -> ImportJobResponse:
    summary = {}
    if job.summary_json:
        try:
            summary = json.loads(job.summary_json)
        except ValueError:
            summary = {}
    total = max(0, int(job.total_rows or 0))
    processed = max(0, int(job.processed_rows or 0))
    pct = (
        100 if job.status == "COMPLETED" else (round((processed / total) * 100) if total > 0 else 0)
    )
    return ImportJobResponse(
        id=job.id,
        organization_id=job.organization_id,
        organization_name=job.organization_name,
        organization_category=job.organization_category,
        import_type=job.import_type,
        file_name=job.file_name,
        file_size_bytes=job.file_size_bytes,
        total_rows=total,
        processed_rows=processed,
        progress_pct=min(100, max(0, pct)),
        imported_count=job.imported_count,
        duplicate_count=job.duplicate_count,
        failed_count=job.failed_count,
        status=job.status,
        current_stage=job.current_stage,
        groups_affected=summary.get("groups_affected", []),
        group_counts=summary.get("group_counts", {}),
        issues_summary=summary.get("issues_summary", []),
        has_error_report=bool(job.error_report_csv),
        created_by=job.created_by,
        created_at=job.created_at,
        completed_at=job.completed_at,
    )


@router.get("/config", response_model=OrganizationImportConfigResponse)
def get_import_config(
    actor: AuthActor = Depends(require_scope("sms:read")),
    db: Session = Depends(get_db),
) -> OrganizationImportConfigResponse:
    """Return organization-aware import types, target fields, and sample templates."""
    org = _get_actor_org(db, actor.organization_id)
    profile = get_organization_import_profile(org)
    return OrganizationImportConfigResponse(**profile)


@router.get("/template")
def download_org_sample_template(
    import_type: Optional[str] = Query(default=None),
    format: str = Query(default="csv", pattern="^(csv|xlsx)$"),
    actor: AuthActor = Depends(require_scope("sms:read")),
    db: Session = Depends(get_db),
) -> Response:
    """Download an organization & import-type tailored sample template (.csv or .xlsx)."""
    org = _get_actor_org(db, actor.organization_id)
    profile = get_organization_import_profile(org)
    type_def = resolve_import_type(profile, import_type)
    headers = type_def["sample_headers"]
    rows = type_def["sample_rows"]
    slug_part = "".join(ch if ch.isalnum() else "-" for ch in type_def["key"].lower()).strip("-")

    if format == "xlsx":
        payload_bytes = build_xlsx_bytes(headers, rows)
        return Response(
            content=payload_bytes,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={
                "Content-Disposition": f'attachment; filename="gavisms-{slug_part}-template.xlsx"'
            },
        )

    payload_bytes = build_csv_bytes(headers, rows)
    return Response(
        content=payload_bytes,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="gavisms-{slug_part}-template.csv"'},
    )


@router.post("/parse", response_model=ImportParseResponse)
async def parse_import_file(
    file: UploadFile = File(...),
    import_type: Optional[str] = Query(default=None),
    actor: AuthActor = Depends(require_scope("sms:bulk")),
    db: Session = Depends(get_db),
) -> ImportParseResponse:
    """Parse uploaded CSV or XLSX file for the signed-in workspace & auto-map columns."""
    org = _get_actor_org(db, actor.organization_id)
    profile = get_organization_import_profile(org)
    type_def = resolve_import_type(profile, import_type)

    raw_bytes = await file.read()
    headers, rows = parse_spreadsheet_bytes(file.filename or "contacts.csv", raw_bytes)
    suggested_mapping = suggest_column_mapping(headers, type_def["fields"])

    sample_values: Dict[str, List[str]] = {}
    for h in headers:
        vals: List[str] = []
        for row in rows[:20]:
            v = str(row.get(h, "")).strip()
            if v and v not in vals:
                vals.append(v)
            if len(vals) >= 3:
                break
        sample_values[h] = vals

    return ImportParseResponse(
        file_name=file.filename or "contacts.csv",
        file_size_bytes=len(raw_bytes),
        headers=headers,
        total_rows=len(rows),
        sample_values=sample_values,
        suggested_mapping=suggested_mapping,
        rows=rows,
    )


@router.post("/validate", response_model=ImportValidateResponse)
def validate_import_rows(
    payload: ImportValidateRequest,
    actor: AuthActor = Depends(require_scope("sms:bulk")),
    db: Session = Depends(get_db),
) -> ImportValidateResponse:
    """Validate mapped spreadsheet rows against tenant data before running import."""
    org = _get_actor_org(db, actor.organization_id)
    result = validate_mapped_rows(
        db,
        org=org,
        import_type=payload.import_type,
        default_group=payload.default_group,
        mapping=payload.mapping,
        rows=payload.rows,
    )
    return ImportValidateResponse(
        total_rows=result["total_rows"],
        valid_count=result["valid_count"],
        duplicate_count=result["duplicate_count"],
        invalid_count=result["invalid_count"],
        can_import=result["can_import"],
        missing_required_fields=result["missing_required_fields"],
        issues_summary=result["issues_summary"],
        preview_rows=result["preview_rows"],
        error_report_csv=result["error_report_csv"],
    )


@router.post("/execute", response_model=ImportJobResponse)
def execute_bulk_import(
    payload: ImportExecuteRequest,
    background_tasks: BackgroundTasks,
    actor: AuthActor = Depends(require_scope("sms:bulk")),
    db: Session = Depends(get_db),
) -> ImportJobResponse:
    """Create a tenant-isolated import job and process valid contacts asynchronously."""
    org = _get_actor_org(db, actor.organization_id)
    profile = get_organization_import_profile(org)
    type_def = resolve_import_type(profile, payload.import_type)

    # Prevent accidental duplicate submissions within 10 seconds
    cutoff = datetime.now(timezone.utc) - timedelta(seconds=10)
    in_flight = (
        db.query(ContactImportJob)
        .filter(
            ContactImportJob.organization_id == org.id,
            ContactImportJob.status == "PROCESSING",
            ContactImportJob.file_name == payload.file_name,
            ContactImportJob.created_at >= cutoff,
        )
        .first()
    )
    if in_flight:
        return _serialize_job(in_flight)

    # Quick pre-check: ensure at least required mappings exist & >= 1 valid row before queuing job
    precheck = validate_mapped_rows(
        db,
        org=org,
        import_type=payload.import_type,
        default_group=payload.default_group,
        mapping=payload.mapping,
        rows=payload.rows,
    )
    if not precheck["can_import"]:
        if precheck["missing_required_fields"]:
            raise BadRequestException(
                f"Required column mapping missing: {', '.join(precheck['missing_required_fields'])}"
            )
        raise BadRequestException("No valid importable contacts found after validation")

    job = ContactImportJob(
        id=f"IMP-{uuid.uuid4().hex[:10].upper()}",
        organization_id=org.id,
        organization_name=org.name,
        organization_category=org.category,
        import_type=type_def["label"],
        file_name=payload.file_name[:255],
        file_size_bytes=payload.file_size_bytes,
        total_rows=len(payload.rows),
        processed_rows=0,
        imported_count=0,
        duplicate_count=0,
        failed_count=0,
        status="PROCESSING",
        current_stage="Saving valid contacts...",
        mapping_json=json.dumps(payload.mapping),
        created_by=actor.identifier,
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    bind_engine = db.get_bind()
    background_tasks.add_task(
        execute_import_job_worker,
        bind_engine,
        job_id=job.id,
        organization_id=org.id,
        import_type=payload.import_type,
        default_group=payload.default_group,
        mapping=payload.mapping,
        rows=payload.rows,
        actor_identifier=actor.identifier,
    )
    return _serialize_job(job)


@router.get("/jobs", response_model=ImportJobListResponse)
def list_import_jobs(
    limit: int = Query(default=25, ge=1, le=100),
    actor: AuthActor = Depends(require_scope("sms:read")),
    db: Session = Depends(get_db),
) -> ImportJobListResponse:
    """List recent bulk contact import jobs strictly for the signed-in organization."""
    q = db.query(ContactImportJob).filter(ContactImportJob.organization_id == actor.organization_id)
    total = q.count()
    items = q.order_by(ContactImportJob.created_at.desc()).limit(limit).all()
    return ImportJobListResponse(
        items=[_serialize_job(j) for j in items],
        total=total,
    )


@router.get("/jobs/{job_id}", response_model=ImportJobResponse)
def get_import_job(
    job_id: str,
    actor: AuthActor = Depends(require_scope("sms:read")),
    db: Session = Depends(get_db),
) -> ImportJobResponse:
    """Retrieve live progress & summary for an organization's import job."""
    job = (
        db.query(ContactImportJob)
        .filter(
            ContactImportJob.id == job_id,
            ContactImportJob.organization_id == actor.organization_id,
        )
        .first()
    )
    if not job:
        raise NotFoundException(f"Import job '{job_id}' not found")
    return _serialize_job(job)


@router.get("/jobs/{job_id}/error-report")
def download_job_error_report(
    job_id: str,
    actor: AuthActor = Depends(require_scope("sms:read")),
    db: Session = Depends(get_db),
) -> Response:
    """Download duplicate & validation error CSV report for an import job."""
    job = (
        db.query(ContactImportJob)
        .filter(
            ContactImportJob.id == job_id,
            ContactImportJob.organization_id == actor.organization_id,
        )
        .first()
    )
    if not job:
        raise NotFoundException(f"Import job '{job_id}' not found")
    content = job.error_report_csv or "Row #,Contact Name,Mobile Raw,Group,Status,Error Details\r\n"
    return Response(
        content=content.encode("utf-8-sig"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="gavisms-errors-{job.id}.csv"'},
    )
