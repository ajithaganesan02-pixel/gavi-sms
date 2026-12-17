"""Cryptographic helpers for password hashing, JWT tokens, and API key hashing."""

import hashlib
import hmac
import logging
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional, Tuple

from jose import JWTError, jwt

from app.core.config import get_settings

logger = logging.getLogger("gavisms.security")


def hash_password(password: str) -> str:
    """Hash a password using PBKDF2-HMAC-SHA256 with a random 16-byte salt."""
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
    return f"pbkdf2_sha256${salt}${digest.hex()}"


def verify_password(plain_password: str, stored_hash: str) -> bool:
    """Constant-time password verification against stored PBKDF2-HMAC-SHA256 hash."""
    if not stored_hash or "$" not in stored_hash:
        return False
    try:
        scheme, salt, expected_hex = stored_hash.split("$", 2)
        if scheme != "pbkdf2_sha256":
            return False
        actual = hashlib.pbkdf2_hmac(
            "sha256", plain_password.encode("utf-8"), salt.encode("utf-8"), 120_000
        ).hex()
        return hmac.compare_digest(actual, expected_hex)
    except ValueError:
        return False


def create_access_token(
    subject: str,
    role: str = "ADMIN",
    organization_id: int = 1,
    expires_hours: Optional[int] = None,
) -> str:
    """Mint a signed JWT Bearer token for dashboard operator authentication."""
    settings = get_settings()
    ttl_hours = expires_hours if expires_hours is not None else settings.jwt_expiration_hours
    now = datetime.now(timezone.utc)
    payload: Dict[str, Any] = {
        "sub": subject,
        "role": role,
        "org_id": organization_id,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=ttl_hours)).timestamp()),
        "jti": secrets.token_hex(12),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> Optional[Dict[str, Any]]:
    """Verify and decode a JWT Bearer token; returns None if invalid or expired."""
    settings = get_settings()
    try:
        return jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    except JWTError as exc:
        logger.debug("Invalid or expired JWT token: %s", exc)
        return None


def generate_api_key(prefix: str = "gavi_sms_live_") -> Tuple[str, str, str]:
    """Generate a new API key returning (raw_key, key_prefix, sha256_hash)."""
    token_part = secrets.token_urlsafe(24)
    raw_key = f"{prefix}{token_part}"
    key_prefix = raw_key[:20]
    key_hash = hash_api_key(raw_key)
    return raw_key, key_prefix, key_hash


def hash_api_key(raw_key: str) -> str:
    """Return deterministic SHA-256 hex digest of an API key."""
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()
