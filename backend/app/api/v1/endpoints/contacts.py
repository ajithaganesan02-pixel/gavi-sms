"""Tenant-isolated Contacts & Recipient Groups endpoints."""

import csv
import io
import re
from typing import Dict, Optional

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.api.deps import AuthActor, require_scope
from app.core.exceptions import BadRequestException, NotFoundException
from app.core.phone_utils import mask_phone_number, normalize_phone_number_e164
from app.db.session import get_db
from app.models.contact import Contact
from app.models.organization import CATEGORY_SUGGESTED_GROUPS, Organization
from app.schemas.contact import (
    ContactBulkImportRequest,
    ContactCreateRequest,
    ContactGroupSummary,
    ContactImportResponse,
    ContactListResponse,
    ContactResponse,
)
from app.services.log_service import record_log

router = APIRouter(prefix="/contacts", tags=["Contacts & Groups"])


def _serialize_contact(c: Contact) -> ContactResponse:
    return ContactResponse(
        id=c.id,
        organization_id=c.organization_id,
        full_name=c.full_name,
        phone_raw=c.phone_raw,
        phone_e164=c.phone_e164,
        phone_masked=mask_phone_number(c.phone_e164),
        group_name=c.group_name,
        notes=c.notes,
        created_by=c.created_by,
        created_at=c.created_at,
    )


@router.get("", response_model=ContactListResponse)
def list_contacts(
    group_name: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    limit: int = Query(default=200, ge=1, le=2000),
    actor: AuthActor = Depends(require_scope("sms:read")),
    db: Session = Depends(get_db),
) -> ContactListResponse:
    """List workspace-scoped contacts and group counts."""
    org_id = actor.organization_id
    q = db.query(Contact).filter(Contact.organization_id == org_id)

    if group_name and group_name.strip() and group_name.strip().upper() != "ALL":
        q = q.filter(Contact.group_name == group_name.strip())

    if search and search.strip():
        pattern = f"%{search.strip()}%"
        q = q.filter(
            or_(
                Contact.full_name.ilike(pattern),
                Contact.phone_e164.ilike(pattern),
                Contact.group_name.ilike(pattern),
                Contact.notes.ilike(pattern),
            )
        )

    total = q.count()
    items = q.order_by(Contact.group_name.asc(), Contact.full_name.asc()).limit(limit).all()

    group_rows = (
        db.query(Contact.group_name, func.count(Contact.id))
        .filter(Contact.organization_id == org_id)
        .group_by(Contact.group_name)
        .order_by(Contact.group_name.asc())
        .all()
    )
    org = db.query(Organization).filter(Organization.id == org_id).first()
    category = org.category if org else "GENERAL"
    suggested = CATEGORY_SUGGESTED_GROUPS.get(category, CATEGORY_SUGGESTED_GROUPS["GENERAL"])

    return ContactListResponse(
        items=[_serialize_contact(c) for c in items],
        total=total,
        groups=[ContactGroupSummary(group_name=g, count=int(cnt)) for g, cnt in group_rows],
        suggested_groups=suggested,
    )


@router.post("", response_model=ContactResponse)
def create_or_update_contact(
    payload: ContactCreateRequest,
    actor: AuthActor = Depends(require_scope("sms:send")),
    db: Session = Depends(get_db),
) -> ContactResponse:
    """Add or update a contact inside the signed-in workspace."""
    e164 = normalize_phone_number_e164(payload.phone)
    if not e164:
        raise BadRequestException(f"Invalid phone number: '{payload.phone}'")

    clean_group = payload.group_name.strip() or "Contacts"
    existing = (
        db.query(Contact)
        .filter(
            Contact.organization_id == actor.organization_id,
            Contact.phone_e164 == e164,
            Contact.group_name == clean_group,
        )
        .first()
    )
    if existing:
        existing.full_name = payload.full_name.strip()
        existing.phone_raw = payload.phone.strip()
        existing.notes = payload.notes.strip() if payload.notes else None
        contact = existing
    else:
        contact = Contact(
            organization_id=actor.organization_id,
            full_name=payload.full_name.strip(),
            phone_raw=payload.phone.strip(),
            phone_e164=e164,
            group_name=clean_group,
            notes=payload.notes.strip() if payload.notes else None,
            created_by=actor.identifier,
        )
        db.add(contact)

    db.flush()
    record_log(
        db,
        organization_id=actor.organization_id,
        level="INFO",
        event_type="CONTACT_SAVED",
        message=f"Saved contact '{contact.full_name}' ({mask_phone_number(e164)}) in group '{clean_group}'",
    )
    db.commit()
    db.refresh(contact)
    return _serialize_contact(contact)


CSV_TEMPLATE_BODY = (
    "name,phone,team,branch\r\n"
    "Karthik,9876543210,Sales,Branch-1\r\n"
    "Priya,9876543211,Marketing,Branch-1\r\n"
    "Arun,9876543212,Product,Branch-2\r\n"
)


@router.get("/template")
def download_contacts_csv_template(
    _: AuthActor = Depends(require_scope("sms:read")),
) -> Response:
    """Download a simple Excel-friendly CSV contact template with team & branch columns."""
    return Response(
        content=CSV_TEMPLATE_BODY,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="gavisms-contacts-template.csv"'},
    )


@router.post("/import", response_model=ContactImportResponse)
def bulk_import_contacts(
    payload: ContactBulkImportRequest,
    actor: AuthActor = Depends(require_scope("sms:bulk")),
    db: Session = Depends(get_db),
) -> ContactImportResponse:
    """Bulk import contacts into one or more workspace groups via CSV or pasted lines."""
    default_group = payload.group_name.strip() or "Contacts"
    stripped = payload.raw_text.strip()
    lines = [ln.strip() for ln in stripped.splitlines() if ln.strip()]

    # (phone_raw, full_name, target_group, notes)
    parsed_rows: list[tuple[str, str, str, Optional[str]]] = []
    if (
        lines
        and ("," in lines[0])
        and any(h in lines[0].lower() for h in ("phone", "mobile", "number"))
    ):
        reader = csv.DictReader(io.StringIO(stripped))
        for row in reader:
            norm = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
            phone_val = (
                norm.get("phone")
                or norm.get("mobile")
                or norm.get("number")
                or norm.get("phone_number")
                or ""
            )
            name_val = norm.get("name") or norm.get("full_name") or phone_val
            row_group = (
                norm.get("team")
                or norm.get("group")
                or norm.get("group_name")
                or norm.get("department")
                or default_group
            )
            branch_val = norm.get("branch") or ""
            notes_raw = norm.get("notes") or norm.get("role") or ""
            if branch_val and notes_raw and branch_val.lower() != notes_raw.lower():
                notes_val: Optional[str] = f"{branch_val} · {notes_raw}"
            else:
                notes_val = branch_val or notes_raw or None
            if phone_val:
                parsed_rows.append(
                    (phone_val, name_val, (row_group.strip() or default_group)[:80], notes_val)
                )
    else:
        for line in lines:
            parts = [p.strip() for p in re.split(r"[,;]+", line) if p.strip()]
            if not parts:
                continue
            phone_val = parts[0]
            name_val = parts[1] if len(parts) > 1 else phone_val
            notes_val = parts[2] if len(parts) > 2 else None
            parsed_rows.append((phone_val, name_val, default_group, notes_val))

    if not parsed_rows:
        raise BadRequestException("No valid contact entries found in input")

    target_groups = {r[2] for r in parsed_rows}
    existing_pairs = {
        (row[0], row[1])
        for row in db.query(Contact.phone_e164, Contact.group_name)
        .filter(
            Contact.organization_id == actor.organization_id,
            Contact.group_name.in_(target_groups),
        )
        .all()
    }

    imported = 0
    skipped_invalid = 0
    skipped_duplicate = 0
    group_counts: Dict[str, int] = {}

    for phone_raw, full_name, target_group, notes in parsed_rows:
        e164 = normalize_phone_number_e164(phone_raw)
        if not e164:
            skipped_invalid += 1
            continue
        if (e164, target_group) in existing_pairs:
            skipped_duplicate += 1
            continue
        existing_pairs.add((e164, target_group))
        db.add(
            Contact(
                organization_id=actor.organization_id,
                full_name=(full_name or e164)[:120],
                phone_raw=phone_raw[:40],
                phone_e164=e164,
                group_name=target_group,
                notes=notes[:300] if notes else None,
                created_by=actor.identifier,
            )
        )
        imported += 1
        group_counts[target_group] = group_counts.get(target_group, 0) + 1

    affected = sorted(group_counts.keys())
    summary_group = (
        affected[0]
        if len(affected) == 1
        else ("Multiple Teams" if len(affected) > 1 else default_group)
    )

    record_log(
        db,
        organization_id=actor.organization_id,
        level="INFO",
        event_type="CONTACTS_IMPORTED",
        message=(
            f"Imported {imported} contacts into '{summary_group}' "
            f"({skipped_duplicate} duplicates, {skipped_invalid} invalid)"
        ),
    )
    db.commit()

    return ContactImportResponse(
        imported=imported,
        skipped_invalid=skipped_invalid,
        skipped_duplicate=skipped_duplicate,
        group_name=summary_group,
        groups_affected=affected,
        group_counts=group_counts,
    )


@router.delete("/groups/{group_name}")
def delete_contact_group(
    group_name: str,
    actor: AuthActor = Depends(require_scope("sms:send")),
    db: Session = Depends(get_db),
) -> dict:
    """Delete an entire saved contact group belonging to the signed-in workspace."""
    clean_group = group_name.strip()
    if not clean_group:
        raise BadRequestException("Group name is required")
    deleted_count = (
        db.query(Contact)
        .filter(
            Contact.organization_id == actor.organization_id,
            Contact.group_name == clean_group,
        )
        .delete(synchronize_session=False)
    )
    if not deleted_count:
        raise NotFoundException(f"No contacts found in group '{clean_group}'")

    record_log(
        db,
        organization_id=actor.organization_id,
        level="INFO",
        event_type="CONTACTS_GROUP_DELETED",
        message=f"Deleted {deleted_count} contacts from group '{clean_group}'",
    )
    db.commit()
    return {"deleted": True, "group_name": clean_group, "deleted_count": int(deleted_count)}


@router.delete("/{contact_id}")
def delete_contact(
    contact_id: int,
    actor: AuthActor = Depends(require_scope("sms:send")),
    db: Session = Depends(get_db),
) -> dict:
    """Delete a contact belonging strictly to the signed-in workspace."""
    contact = (
        db.query(Contact)
        .filter(Contact.id == contact_id, Contact.organization_id == actor.organization_id)
        .first()
    )
    if not contact:
        raise NotFoundException(f"Contact #{contact_id} not found")
    db.delete(contact)
    db.commit()
    return {"deleted": True, "id": contact_id}
