"""Tenant-isolated API Key lifecycle endpoints for external integrations."""

from typing import List

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_operator
from app.core.exceptions import NotFoundException
from app.core.security import generate_api_key
from app.db.session import get_db
from app.models.api_key import ApiKey
from app.models.user import OperatorUser
from app.schemas.api_key import ApiKeyCreateRequest, ApiKeyCreateResponse, ApiKeyResponse
from app.services.log_service import record_log

router = APIRouter(prefix="/api-keys", tags=["API Keys"])


def _serialize_key(key_obj: ApiKey) -> ApiKeyResponse:
    return ApiKeyResponse(
        id=key_obj.id,
        name=key_obj.name,
        description=key_obj.description,
        key_prefix=key_obj.key_prefix,
        scopes=[s.strip() for s in key_obj.scopes.split(",") if s.strip()],
        rate_limit_per_min=key_obj.rate_limit_per_min,
        is_active=key_obj.is_active,
        usage_count=key_obj.usage_count,
        last_used_at=key_obj.last_used_at,
        created_by=key_obj.created_by,
        created_at=key_obj.created_at,
    )


@router.get("", response_model=List[ApiKeyResponse])
def list_api_keys(
    actor: OperatorUser = Depends(get_current_operator),
    db: Session = Depends(get_db),
) -> List[ApiKeyResponse]:
    """List workspace-scoped API keys (secrets hashed and never returned)."""
    keys = (
        db.query(ApiKey)
        .filter(ApiKey.organization_id == actor.organization_id)
        .order_by(ApiKey.created_at.desc())
        .all()
    )
    return [_serialize_key(k) for k in keys]


@router.post("", response_model=ApiKeyCreateResponse)
def create_api_key(
    payload: ApiKeyCreateRequest,
    actor: OperatorUser = Depends(get_current_operator),
    db: Session = Depends(get_db),
) -> ApiKeyCreateResponse:
    """Mint a new workspace-scoped API key and return its raw secret once."""
    raw_key, key_prefix, key_hash = generate_api_key()
    scopes_str = (
        ",".join(dict.fromkeys(s.strip() for s in payload.scopes if s.strip())) or "sms:send"
    )

    key_obj = ApiKey(
        organization_id=actor.organization_id,
        name=payload.name.strip(),
        description=payload.description.strip() if payload.description else None,
        key_prefix=key_prefix,
        key_hash=key_hash,
        scopes=scopes_str,
        rate_limit_per_min=payload.rate_limit_per_min,
        is_active=True,
        created_by=actor.username,
    )
    db.add(key_obj)
    db.flush()

    record_log(
        db,
        organization_id=actor.organization_id,
        level="INFO",
        event_type="API_KEY_CREATED",
        message=f"API key '{key_obj.name}' ({key_prefix}...) created by {actor.username}",
        api_key_id=key_obj.id,
    )
    db.commit()
    db.refresh(key_obj)

    base = _serialize_key(key_obj)
    return ApiKeyCreateResponse(**base.model_dump(), raw_key=raw_key)


@router.post("/{key_id}/revoke", response_model=ApiKeyResponse)
def revoke_api_key(
    key_id: int,
    actor: OperatorUser = Depends(get_current_operator),
    db: Session = Depends(get_db),
) -> ApiKeyResponse:
    """Revoke a workspace API key immediately."""
    key_obj = (
        db.query(ApiKey)
        .filter(ApiKey.id == key_id, ApiKey.organization_id == actor.organization_id)
        .first()
    )
    if not key_obj:
        raise NotFoundException(f"API key #{key_id} not found")
    key_obj.is_active = False
    record_log(
        db,
        organization_id=actor.organization_id,
        level="WARN",
        event_type="API_KEY_REVOKED",
        message=f"API key '{key_obj.name}' revoked by {actor.username}",
        api_key_id=key_obj.id,
    )
    db.commit()
    db.refresh(key_obj)
    return _serialize_key(key_obj)


@router.post("/{key_id}/activate", response_model=ApiKeyResponse)
def activate_api_key(
    key_id: int,
    actor: OperatorUser = Depends(get_current_operator),
    db: Session = Depends(get_db),
) -> ApiKeyResponse:
    """Re-activate a previously revoked workspace API key."""
    key_obj = (
        db.query(ApiKey)
        .filter(ApiKey.id == key_id, ApiKey.organization_id == actor.organization_id)
        .first()
    )
    if not key_obj:
        raise NotFoundException(f"API key #{key_id} not found")
    key_obj.is_active = True
    record_log(
        db,
        organization_id=actor.organization_id,
        level="INFO",
        event_type="API_KEY_ACTIVATED",
        message=f"API key '{key_obj.name}' re-activated by {actor.username}",
        api_key_id=key_obj.id,
    )
    db.commit()
    db.refresh(key_obj)
    return _serialize_key(key_obj)


@router.delete("/{key_id}")
def delete_api_key(
    key_id: int,
    actor: OperatorUser = Depends(get_current_operator),
    db: Session = Depends(get_db),
) -> dict:
    """Permanently delete a workspace API key."""
    key_obj = (
        db.query(ApiKey)
        .filter(ApiKey.id == key_id, ApiKey.organization_id == actor.organization_id)
        .first()
    )
    if not key_obj:
        raise NotFoundException(f"API key #{key_id} not found")
    name = key_obj.name
    db.delete(key_obj)
    record_log(
        db,
        organization_id=actor.organization_id,
        level="WARN",
        event_type="API_KEY_DELETED",
        message=f"API key '{name}' (#{key_id}) deleted by {actor.username}",
    )
    db.commit()
    return {"deleted": True, "id": key_id}
