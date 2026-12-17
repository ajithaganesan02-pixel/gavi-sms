"""Authentication & Multi-Tenant Workspace registration endpoints for GaviSMS."""

import re
import secrets

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_operator
from app.core.config import get_settings
from app.core.exceptions import BadRequestException, UnauthorizedException
from app.core.phone_utils import normalize_gateway_base_url
from app.core.security import create_access_token, hash_password, verify_password
from app.db.session import get_db
from app.models.gateway_config import GatewayConfig
from app.models.organization import Organization
from app.models.rate_limit import RateLimitConfig
from app.models.user import OperatorUser
from app.schemas.auth import (
    LoginRequest,
    LoginResponse,
    UserProfileResponse,
    WorkspaceRegisterRequest,
)
from app.services.log_service import record_log

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _slugify_org_name(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")
    return (base or "workspace")[:60]


def _get_user_organization(db: Session, user: OperatorUser) -> Organization:
    org = db.query(Organization).filter(Organization.id == user.organization_id).first()
    if org is not None:
        return org
    return Organization(
        id=user.organization_id,
        slug=f"org-{user.organization_id}",
        name="GaviSMS Workspace",
        category="GENERAL",
        is_active=True,
    )


def _serialize_profile(user: OperatorUser, org: Organization) -> UserProfileResponse:
    return UserProfileResponse(
        id=user.id,
        organization_id=user.organization_id,
        organization_name=org.name,
        organization_slug=org.slug,
        organization_category=org.category,
        plan_name=org.plan_name,
        max_daily_sms=org.max_daily_sms,
        max_monthly_sms=org.max_monthly_sms,
        allow_telecom_dlt=org.allow_telecom_dlt,
        username=user.username,
        full_name=user.full_name,
        role=user.role,
        is_active=user.is_active,
    )


@router.post("/login", response_model=LoginResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> LoginResponse:
    """Authenticate operator and issue tenant-scoped JWT Bearer token."""
    user = db.query(OperatorUser).filter(OperatorUser.username == payload.username.strip()).first()
    if not user or not user.is_active or not verify_password(payload.password, user.password_hash):
        raise UnauthorizedException("Invalid username or password")

    org = _get_user_organization(db, user)
    if not org.is_active:
        raise UnauthorizedException("Workspace account is suspended or inactive")

    token = create_access_token(
        subject=user.username,
        role=user.role,
        organization_id=user.organization_id,
    )
    record_log(
        db,
        organization_id=user.organization_id,
        level="INFO",
        event_type="OPERATOR_LOGIN",
        message=f"Operator '{user.username}' signed in to '{org.name}'",
        commit=True,
    )
    return LoginResponse(
        access_token=token,
        user=_serialize_profile(user, org),
    )


@router.post("/register", response_model=LoginResponse)
def register_workspace(
    payload: WorkspaceRegisterRequest, db: Session = Depends(get_db)
) -> LoginResponse:
    """Create a new isolated multi-tenant workspace and sign in its primary operator."""
    clean_username = payload.username.strip()
    if db.query(OperatorUser).filter(OperatorUser.username == clean_username).first():
        raise BadRequestException(f"Username '{clean_username}' is already taken")

    base_slug = _slugify_org_name(payload.organization_name)
    slug = base_slug
    if db.query(Organization).filter(Organization.slug == slug).first():
        slug = f"{base_slug}-{secrets.token_hex(2)}"

    org = Organization(
        slug=slug,
        name=payload.organization_name.strip(),
        category=payload.category,
        is_active=True,
    )
    db.add(org)
    db.flush()

    user = OperatorUser(
        organization_id=org.id,
        username=clean_username,
        full_name=payload.full_name.strip(),
        role="ADMIN",
        password_hash=hash_password(payload.password),
        is_active=True,
    )
    db.add(user)

    settings = get_settings()
    gw = GatewayConfig(
        organization_id=org.id,
        gateway_name=f"{org.name[:60]} Phone Bridge",
        gateway_url=normalize_gateway_base_url(settings.smsgate_local_url)
        or "http://192.168.1.100:8080",
        username=settings.smsgate_username,
        password="",
        sim_number=1,
        timeout_seconds=settings.smsgate_timeout,
        is_enabled=True,
        mode=settings.gateway_mode,
        sandbox_latency_ms=220,
        sandbox_failure_rate=0.0,
        sandbox_auto_deliver=True,
        service_username=f"gavisms_{org.id}",
        service_password=secrets.token_urlsafe(8),
        cloud_api_enabled=True,
        auto_start_worker=True,
        last_health_status="UNKNOWN",
    )
    db.add(gw)

    rl = RateLimitConfig(
        organization_id=org.id,
        enabled=True,
        per_minute_limit=15,
        per_hour_limit=120,
        per_day_limit=600,
        recipient_cooldown_seconds=15,
        overflow_action="QUEUE_DEFER",
    )
    db.add(rl)

    record_log(
        db,
        organization_id=org.id,
        level="INFO",
        event_type="WORKSPACE_CREATED",
        message=f"Created isolated workspace '{org.name}' ({org.category}) by '{clean_username}'",
    )
    db.commit()
    db.refresh(org)
    db.refresh(user)

    token = create_access_token(
        subject=user.username,
        role=user.role,
        organization_id=org.id,
    )
    return LoginResponse(
        access_token=token,
        user=_serialize_profile(user, org),
    )


@router.get("/me", response_model=UserProfileResponse)
def get_me(
    current_user: OperatorUser = Depends(get_current_operator),
    db: Session = Depends(get_db),
) -> UserProfileResponse:
    """Return authenticated operator profile and workspace metadata."""
    org = _get_user_organization(db, current_user)
    return _serialize_profile(current_user, org)
