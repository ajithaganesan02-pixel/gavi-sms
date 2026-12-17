"""FastAPI dependencies for JWT Operator auth and API Key auth."""

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

from fastapi import Depends, Header, Query, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.exceptions import ForbiddenException, UnauthorizedException
from app.core.security import decode_access_token, hash_api_key
from app.db.session import get_db
from app.models.api_key import ApiKey
from app.models.user import OperatorUser

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass
class AuthActor:
    """Unified caller context representing either an OperatorUser or an ApiKey."""

    actor_type: str  # "OPERATOR" | "API_KEY" | "SERVICE_BASIC"
    identifier: str
    organization_id: int = 1
    operator: Optional[OperatorUser] = None
    api_key: Optional[ApiKey] = None


def _resolve_api_key(db: Session, raw_key: str) -> ApiKey:
    key_hash = hash_api_key(raw_key.strip())
    key_obj = db.query(ApiKey).filter(ApiKey.key_hash == key_hash).first()
    if not key_obj:
        raise UnauthorizedException("Invalid API key")
    if not key_obj.is_active:
        raise ForbiddenException("API key has been revoked")
    key_obj.usage_count += 1
    key_obj.last_used_at = datetime.now(timezone.utc)
    db.flush()
    return key_obj


def get_current_operator(
    credentials: Optional[HTTPAuthorizationCredentials] = Security(bearer_scheme),
    token: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
) -> OperatorUser:
    """Require valid JWT Bearer token belonging to an active OperatorUser."""
    raw_token = credentials.credentials if credentials else token
    if not raw_token:
        raise UnauthorizedException("Missing Bearer authentication token")

    payload = decode_access_token(raw_token)
    if not payload or not payload.get("sub"):
        raise UnauthorizedException("Invalid or expired authentication token")

    user = (
        db.query(OperatorUser)
        .filter(OperatorUser.username == payload["sub"], OperatorUser.is_active.is_(True))
        .first()
    )
    if not user:
        raise UnauthorizedException("Operator account not found or inactive")
    return user


def get_super_admin_operator(
    current_user: OperatorUser = Depends(get_current_operator),
) -> OperatorUser:
    """Require Product Owner (SUPER_ADMIN) privileges."""
    if current_user.role != "SUPER_ADMIN":
        raise ForbiddenException("Product Owner (SUPER_ADMIN) access required")
    return current_user


def get_auth_actor(
    credentials: Optional[HTTPAuthorizationCredentials] = Security(bearer_scheme),
    x_api_key: Optional[str] = Header(default=None, alias="X-API-Key"),
    db: Session = Depends(get_db),
) -> AuthActor:
    """Authenticate caller via either Operator JWT Bearer OR X-API-Key."""
    if x_api_key and x_api_key.strip():
        key_obj = _resolve_api_key(db, x_api_key)
        return AuthActor(
            actor_type="API_KEY",
            identifier=f"key:{key_obj.name}",
            organization_id=key_obj.organization_id,
            api_key=key_obj,
        )

    if credentials and credentials.credentials:
        raw = credentials.credentials.strip()
        if raw.startswith("gavi_sms_"):
            key_obj = _resolve_api_key(db, raw)
            return AuthActor(
                actor_type="API_KEY",
                identifier=f"key:{key_obj.name}",
                organization_id=key_obj.organization_id,
                api_key=key_obj,
            )
        payload = decode_access_token(raw)
        if not payload or not payload.get("sub"):
            raise UnauthorizedException("Invalid or expired Bearer token")
        user = (
            db.query(OperatorUser)
            .filter(OperatorUser.username == payload["sub"], OperatorUser.is_active.is_(True))
            .first()
        )
        if not user:
            raise UnauthorizedException("Operator account not found or inactive")
        return AuthActor(
            actor_type="OPERATOR",
            identifier=user.username,
            organization_id=user.organization_id,
            operator=user,
        )

    raise UnauthorizedException("Provide Bearer token or X-API-Key header")


def require_scope(scope: str):
    """Dependency factory verifying API key scope (Operators have full access)."""

    def _checker(actor: AuthActor = Depends(get_auth_actor)) -> AuthActor:
        if actor.actor_type == "OPERATOR":
            return actor
        if actor.api_key is None:
            raise ForbiddenException("API key context missing")
        scopes = {s.strip() for s in actor.api_key.scopes.split(",") if s.strip()}
        if scope not in scopes and "admin" not in scopes:
            raise ForbiddenException(f"API key lacks required scope '{scope}'")
        return actor

    return _checker
