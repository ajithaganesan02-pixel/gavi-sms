"""Multi-Tenant Workspace inspection, category packs, and reusable SMS template endpoints."""

from datetime import datetime, timedelta, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import get_current_operator, get_super_admin_operator
from app.core.exceptions import NotFoundException
from app.db.session import get_db
from app.models.contact import Contact
from app.models.organization import (
    CATEGORY_STARTER_TEMPLATES,
    CATEGORY_SUGGESTED_GROUPS,
    Organization,
)
from app.models.paired_device import PairedDevice
from app.models.sms_message import SmsMessage
from app.models.sms_template import SmsTemplate
from app.models.user import OperatorUser
from app.schemas.auth import OrganizationResponse, WorkspaceUpdateRequest
from app.services.log_service import record_log
from app.services.rate_limiter import ACTIVE_USAGE_STATUSES

router = APIRouter(prefix="/workspaces", tags=["Workspaces"])


class AdminTenantPlanUpdateRequest(BaseModel):
    """Product Owner update to allocate or cap a customer workspace's daily/monthly SMS quota."""

    plan_name: Optional[str] = Field(default=None, min_length=2, max_length=40)
    max_daily_sms: Optional[int] = Field(default=None, ge=0, le=1000000)
    max_monthly_sms: Optional[int] = Field(default=None, ge=0, le=30000000)
    allow_telecom_dlt: Optional[bool] = None
    is_active: Optional[bool] = None


class AdminTenantOverviewItem(BaseModel):
    """Telemetry row for Product Owner's Master Control Console."""

    id: int
    slug: str
    name: str
    category: str
    plan_name: str
    max_daily_sms: int
    max_monthly_sms: int
    allow_telecom_dlt: bool
    is_active: bool
    used_today: int
    used_month: int
    total_messages: int
    paired_devices_count: int
    contacts_count: int
    created_at: datetime


class SmsTemplateCreateRequest(BaseModel):
    """Create a custom reusable SMS template inside the signed-in workspace."""

    title: str = Field(..., min_length=2, max_length=120)
    body: str = Field(..., min_length=1, max_length=1600)
    recommended_group: str = Field(default="Contacts", min_length=1, max_length=80)
    default_priority: int = Field(default=5, ge=1, le=10)


class SmsTemplateItemResponse(BaseModel):
    """Unified starter or custom workspace SMS template."""

    id: Optional[int] = None
    key: Optional[str] = None
    title: str
    body: str
    recommended_group: str
    default_priority: int
    is_custom: bool = False


class WorkspaceTemplatesResponse(BaseModel):
    """Category starter pack + saved custom templates for this organization."""

    organization_id: int
    organization_name: str
    category: str
    suggested_groups: List[str]
    starter_templates: List[SmsTemplateItemResponse]
    custom_templates: List[SmsTemplateItemResponse]


def _serialize_org(org: Organization) -> OrganizationResponse:
    return OrganizationResponse(
        id=org.id,
        slug=org.slug,
        name=org.name,
        category=org.category,
        plan_name=org.plan_name,
        max_daily_sms=org.max_daily_sms,
        max_monthly_sms=org.max_monthly_sms,
        allow_telecom_dlt=org.allow_telecom_dlt,
        is_active=org.is_active,
        suggested_groups=CATEGORY_SUGGESTED_GROUPS.get(
            org.category, CATEGORY_SUGGESTED_GROUPS["GENERAL"]
        ),
        created_at=org.created_at,
    )


@router.get("/current", response_model=OrganizationResponse)
def get_current_workspace(
    current_user: OperatorUser = Depends(get_current_operator),
    db: Session = Depends(get_db),
) -> OrganizationResponse:
    """Return the signed-in operator's isolated workspace metadata."""
    org = db.query(Organization).filter(Organization.id == current_user.organization_id).first()
    if not org:
        raise NotFoundException("Workspace organization not found")
    return _serialize_org(org)


@router.put("/current", response_model=OrganizationResponse)
def update_current_workspace(
    payload: WorkspaceUpdateRequest,
    current_user: OperatorUser = Depends(get_current_operator),
    db: Session = Depends(get_db),
) -> OrganizationResponse:
    """Update workspace display name or category."""
    org = db.query(Organization).filter(Organization.id == current_user.organization_id).first()
    if not org:
        raise NotFoundException("Workspace organization not found")

    if payload.name is not None:
        org.name = payload.name.strip()
    if payload.category is not None:
        org.category = payload.category

    record_log(
        db,
        organization_id=org.id,
        level="INFO",
        event_type="WORKSPACE_UPDATED",
        message=f"Operator '{current_user.username}' updated workspace '{org.name}' ({org.category})",
    )
    db.commit()
    db.refresh(org)
    return _serialize_org(org)


@router.get("/templates", response_model=WorkspaceTemplatesResponse)
def get_workspace_templates(
    current_user: OperatorUser = Depends(get_current_operator),
    db: Session = Depends(get_db),
) -> WorkspaceTemplatesResponse:
    """Return category-tailored starter SMS templates plus workspace custom templates."""
    org = db.query(Organization).filter(Organization.id == current_user.organization_id).first()
    cat = org.category if org else "GENERAL"
    org_name = org.name if org else "GaviSMS Workspace"

    starters = [
        SmsTemplateItemResponse(
            key=item["key"],
            title=item["title"],
            body=item["body"],
            recommended_group=item["recommended_group"],
            default_priority=item["default_priority"],
            is_custom=False,
        )
        for item in CATEGORY_STARTER_TEMPLATES.get(cat, CATEGORY_STARTER_TEMPLATES["GENERAL"])
    ]

    custom_rows = (
        db.query(SmsTemplate)
        .filter(SmsTemplate.organization_id == current_user.organization_id)
        .order_by(SmsTemplate.created_at.desc())
        .all()
    )
    customs = [
        SmsTemplateItemResponse(
            id=row.id,
            title=row.title,
            body=row.body,
            recommended_group=row.recommended_group,
            default_priority=row.default_priority,
            is_custom=True,
        )
        for row in custom_rows
    ]

    return WorkspaceTemplatesResponse(
        organization_id=current_user.organization_id,
        organization_name=org_name,
        category=cat,
        suggested_groups=CATEGORY_SUGGESTED_GROUPS.get(cat, CATEGORY_SUGGESTED_GROUPS["GENERAL"]),
        starter_templates=starters,
        custom_templates=customs,
    )


@router.post("/templates", response_model=SmsTemplateItemResponse)
def create_custom_template(
    payload: SmsTemplateCreateRequest,
    current_user: OperatorUser = Depends(get_current_operator),
    db: Session = Depends(get_db),
) -> SmsTemplateItemResponse:
    """Save a custom reusable SMS template scoped strictly to this workspace."""
    item = SmsTemplate(
        organization_id=current_user.organization_id,
        title=payload.title.strip(),
        body=payload.body.strip(),
        recommended_group=payload.recommended_group.strip() or "Contacts",
        default_priority=payload.default_priority,
        created_by=current_user.username,
    )
    db.add(item)
    record_log(
        db,
        organization_id=current_user.organization_id,
        level="INFO",
        event_type="TEMPLATE_CREATED",
        message=f"Saved custom SMS template '{item.title}' by '{current_user.username}'",
    )
    db.commit()
    db.refresh(item)
    return SmsTemplateItemResponse(
        id=item.id,
        title=item.title,
        body=item.body,
        recommended_group=item.recommended_group,
        default_priority=item.default_priority,
        is_custom=True,
    )


@router.delete("/templates/{template_id}")
def delete_custom_template(
    template_id: int,
    current_user: OperatorUser = Depends(get_current_operator),
    db: Session = Depends(get_db),
) -> dict:
    """Delete a custom SMS template owned by this workspace."""
    item = (
        db.query(SmsTemplate)
        .filter(
            SmsTemplate.id == template_id,
            SmsTemplate.organization_id == current_user.organization_id,
        )
        .first()
    )
    if not item:
        raise NotFoundException(f"Template #{template_id} not found")
    db.delete(item)
    db.commit()
    return {"deleted": True, "id": template_id}


def _build_admin_tenant_row(
    db: Session, org: Organization, now: datetime
) -> AdminTenantOverviewItem:
    day_ago = now - timedelta(days=1)
    month_ago = now - timedelta(days=30)

    used_today = (
        db.query(func.count(SmsMessage.id))
        .filter(
            SmsMessage.organization_id == org.id,
            SmsMessage.sent_at >= day_ago,
            SmsMessage.status.in_(ACTIVE_USAGE_STATUSES),
        )
        .scalar()
        or 0
    )
    used_month = (
        db.query(func.count(SmsMessage.id))
        .filter(
            SmsMessage.organization_id == org.id,
            SmsMessage.sent_at >= month_ago,
            SmsMessage.status.in_(ACTIVE_USAGE_STATUSES),
        )
        .scalar()
        or 0
    )
    total_messages = (
        db.query(func.count(SmsMessage.id)).filter(SmsMessage.organization_id == org.id).scalar()
        or 0
    )
    paired_devices_count = (
        db.query(func.count(PairedDevice.id))
        .filter(
            PairedDevice.organization_id == org.id,
            PairedDevice.device_token_hash.isnot(None),
        )
        .scalar()
        or 0
    )
    contacts_count = (
        db.query(func.count(Contact.id)).filter(Contact.organization_id == org.id).scalar() or 0
    )
    return AdminTenantOverviewItem(
        id=org.id,
        slug=org.slug,
        name=org.name,
        category=org.category,
        plan_name=org.plan_name,
        max_daily_sms=org.max_daily_sms,
        max_monthly_sms=org.max_monthly_sms,
        allow_telecom_dlt=org.allow_telecom_dlt,
        is_active=org.is_active,
        used_today=int(used_today),
        used_month=int(used_month),
        total_messages=int(total_messages),
        paired_devices_count=int(paired_devices_count),
        contacts_count=int(contacts_count),
        created_at=org.created_at,
    )


@router.get("/admin/overview", response_model=List[AdminTenantOverviewItem])
def admin_list_all_workspaces(
    _: OperatorUser = Depends(get_super_admin_operator),
    db: Session = Depends(get_db),
) -> List[AdminTenantOverviewItem]:
    """Product Owner Master Console: inspect every customer workspace and its SMS usage."""
    now = datetime.now(timezone.utc)
    orgs = db.query(Organization).order_by(Organization.id.asc()).all()
    return [_build_admin_tenant_row(db, o, now) for o in orgs]


@router.put("/admin/{org_id}/plan", response_model=AdminTenantOverviewItem)
def admin_update_workspace_plan(
    org_id: int,
    payload: AdminTenantPlanUpdateRequest,
    owner: OperatorUser = Depends(get_super_admin_operator),
    db: Session = Depends(get_db),
) -> AdminTenantOverviewItem:
    """Product Owner Master Control: set hard daily/monthly quota, DLT permission, or suspend."""
    org = db.query(Organization).filter(Organization.id == org_id).first()
    if not org:
        raise NotFoundException(f"Workspace #{org_id} not found")

    if payload.plan_name is not None:
        org.plan_name = payload.plan_name.strip().upper()
    if payload.max_daily_sms is not None:
        org.max_daily_sms = payload.max_daily_sms
    if payload.max_monthly_sms is not None:
        org.max_monthly_sms = payload.max_monthly_sms
    if payload.allow_telecom_dlt is not None:
        org.allow_telecom_dlt = payload.allow_telecom_dlt
    if payload.is_active is not None:
        org.is_active = payload.is_active

    record_log(
        db,
        organization_id=org.id,
        level="INFO",
        event_type="OWNER_PLAN_UPDATED",
        message=(
            f"Product Owner '{owner.username}' set '{org.name}' plan={org.plan_name}, "
            f"daily_cap={org.max_daily_sms}, monthly_cap={org.max_monthly_sms}, "
            f"dlt={org.allow_telecom_dlt}, active={org.is_active}"
        ),
    )
    db.commit()
    db.refresh(org)
    return _build_admin_tenant_row(db, org, datetime.now(timezone.utc))
