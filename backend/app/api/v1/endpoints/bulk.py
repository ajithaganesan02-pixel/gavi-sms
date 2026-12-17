"""Tenant-isolated Bulk SMS validation preview and campaign batch endpoints."""

import json
import uuid
from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import AuthActor, require_scope
from app.core.exceptions import BadRequestException, NotFoundException
from app.core.phone_utils import normalize_phone_number_e164
from app.db.session import get_db
from app.models.bulk_batch import BulkBatch
from app.models.contact import Contact
from app.models.sms_message import SmsMessage
from app.schemas.bulk import (
    BulkBatchResponse,
    BulkPreviewRequest,
    BulkPreviewResponse,
    BulkRecipientItem,
    BulkSendRequest,
)
from app.services.device_relay import device_push_hub, has_online_paired_device
from app.services.load_balancer import select_balanced_targets
from app.services.log_service import record_log
from app.services.queue_worker import get_or_create_gateway_config, process_outbox_once
from app.services.sms_service import (
    parse_bulk_recipients,
    preview_bulk_campaign,
    render_template,
    serialize_bulk_batch,
)

router = APIRouter(prefix="/bulk", tags=["Bulk SMS"])


def _load_group_recipients(
    db: Session,
    organization_id: int,
    group_name: Optional[str],
    group_names: List[str],
) -> List[BulkRecipientItem]:
    """Load recipients from one or more workspace Contact Groups, preserving selection order."""
    requested: List[str] = []
    for raw in [group_name, *(group_names or [])]:
        clean = (raw or "").strip()
        if clean and clean not in requested:
            requested.append(clean)

    if not requested:
        return []

    contacts = (
        db.query(Contact)
        .filter(
            Contact.organization_id == organization_id,
            Contact.group_name.in_(requested),
        )
        .order_by(Contact.group_name.asc(), Contact.full_name.asc())
        .all()
    )
    return [
        BulkRecipientItem(
            phone=c.phone_e164,
            name=c.full_name,
            variables={
                "name": c.full_name,
                "group": c.group_name,
                "team": c.group_name,
                "branch": c.notes or "",
            },
        )
        for c in contacts
    ]


@router.post("/preview", response_model=BulkPreviewResponse)
def preview_bulk(
    payload: BulkPreviewRequest,
    actor: AuthActor = Depends(require_scope("sms:bulk")),
    db: Session = Depends(get_db),
) -> BulkPreviewResponse:
    """Validate, normalize to E.164, deduplicate, and preview rendered templates."""
    merged_recipients = list(payload.recipients) + _load_group_recipients(
        db, actor.organization_id, payload.group_name, payload.group_names
    )
    result = preview_bulk_campaign(
        message_template=payload.message_template,
        recipients=merged_recipients,
        raw_text=payload.raw_text,
        deduplicate=payload.deduplicate,
    )
    return BulkPreviewResponse(**result)


@router.post("/send", response_model=BulkBatchResponse)
async def send_bulk_campaign(
    payload: BulkSendRequest,
    actor: AuthActor = Depends(require_scope("sms:bulk")),
    db: Session = Depends(get_db),
) -> BulkBatchResponse:
    """Create a workspace-scoped bulk SMS batch from CSV/raw input or saved contact groups."""
    parsed = parse_bulk_recipients(payload.recipients, payload.raw_text)
    parsed.extend(
        _load_group_recipients(db, actor.organization_id, payload.group_name, payload.group_names)
    )

    if not parsed:
        raise BadRequestException("Provide recipients or select at least one saved Contact Group")

    gw_cfg = get_or_create_gateway_config(db, organization_id=actor.organization_id)
    batch_id = f"BATCH-{uuid.uuid4().hex[:10].upper()}"
    seen: set[str] = set()
    valid_items = []
    invalid_count = 0

    for item in parsed:
        e164 = normalize_phone_number_e164(item.phone)
        if not e164 or (payload.deduplicate and e164 in seen):
            invalid_count += 1
            continue
        seen.add(e164)
        valid_items.append((item, e164))

    if not valid_items:
        raise BadRequestException("No valid unique recipient phone numbers found in input")

    assignments = select_balanced_targets(
        db,
        actor.organization_id,
        len(valid_items),
        explicit_device_id=payload.device_id,
        explicit_sim=payload.sim_number,
        default_sim=gw_cfg.sim_number or 1,
        balance_devices=payload.load_balance_devices,
        balance_sims=payload.load_balance_sims,
    )

    valid_messages: List[SmsMessage] = []
    for idx, (item, e164) in enumerate(valid_items):
        assigned_device_id, assigned_sim = assignments[idx]
        rendered_text = render_template(payload.message_template, item)
        valid_messages.append(
            SmsMessage(
                id=f"MSG-{uuid.uuid4().hex[:12].upper()}",
                organization_id=actor.organization_id,
                recipient_raw=item.phone.strip(),
                recipient_e164=e164,
                message_text=rendered_text,
                status="QUEUED",
                delivery_mode="PENDING",
                device_id=assigned_device_id,
                sim_number=assigned_sim,
                priority=payload.priority,
                max_retries=3,
                metadata_json=json.dumps({"batch_name": payload.batch_name}),
                source=actor.identifier,
                api_key_id=actor.api_key.id if actor.api_key else None,
                batch_id=batch_id,
            )
        )

    batch = BulkBatch(
        id=batch_id,
        organization_id=actor.organization_id,
        name=payload.batch_name.strip(),
        message_template=payload.message_template,
        total_count=len(valid_messages),
        invalid_count=invalid_count,
        status="QUEUED",
        created_by=actor.identifier,
        api_key_id=actor.api_key.id if actor.api_key else None,
    )
    db.add(batch)
    db.flush()
    db.add_all(valid_messages)

    record_log(
        db,
        organization_id=actor.organization_id,
        level="INFO",
        event_type="BULK_BATCH_CREATED",
        message=f"Bulk campaign '{batch.name}' ({batch_id}) queued {len(valid_messages)} SMS ({invalid_count} skipped)",
        batch_id=batch_id,
        api_key_id=actor.api_key.id if actor.api_key else None,
    )
    db.commit()

    if payload.process_immediately:
        if (
            gw_cfg.mode != "FORCE_SANDBOX"
            and gw_cfg.dispatch_channel != "TELECOM_DLT"
            and has_online_paired_device(db, actor.organization_id)
        ):
            device_push_hub.notify_org(actor.organization_id, "SMS_QUEUED")
        else:
            await process_outbox_once(
                limit=min(25, len(valid_messages)),
                organization_id=actor.organization_id,
            )

    db.refresh(batch)
    return BulkBatchResponse(**serialize_bulk_batch(db, batch))


@router.get("/batches", response_model=List[BulkBatchResponse])
def list_bulk_batches(
    limit: int = Query(default=25, ge=1, le=100),
    actor: AuthActor = Depends(require_scope("sms:read")),
    db: Session = Depends(get_db),
) -> List[BulkBatchResponse]:
    """List recent workspace-scoped bulk SMS campaigns with live progress stats."""
    batches = (
        db.query(BulkBatch)
        .filter(BulkBatch.organization_id == actor.organization_id)
        .order_by(BulkBatch.created_at.desc())
        .limit(limit)
        .all()
    )
    return [BulkBatchResponse(**serialize_bulk_batch(db, b)) for b in batches]


@router.get("/batches/{batch_id}", response_model=BulkBatchResponse)
def get_bulk_batch(
    batch_id: str,
    actor: AuthActor = Depends(require_scope("sms:read")),
    db: Session = Depends(get_db),
) -> BulkBatchResponse:
    """Get details and progress counters for a specific workspace-scoped bulk batch."""
    batch = (
        db.query(BulkBatch)
        .filter(
            BulkBatch.id == batch_id,
            BulkBatch.organization_id == actor.organization_id,
        )
        .first()
    )
    if not batch:
        raise NotFoundException(f"Bulk batch '{batch_id}' not found")
    return BulkBatchResponse(**serialize_bulk_batch(db, batch))
