"""Stateless JWT creation and verification helpers."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Literal

import jwt
from pydantic import BaseModel

from shared.contracts.errors import UnauthorizedError


class TokenPayload(BaseModel):
    """Validated claims carried by access and refresh JWTs."""

    sub: str
    email: str
    role: str
    type: Literal["access", "refresh"]
    jti: str
    iat: int
    exp: int


def create_jwt_token(
    *,
    subject: str,
    email: str,
    role: str,
    token_type: Literal["access", "refresh"],
    secret_key: str,
    expires_delta: timedelta,
    algorithm: str = "HS256",
    jti: str | None = None,
) -> tuple[str, str, datetime]:
    """Create a signed JWT and return (token, jti, expires_at)."""
    now = datetime.now(timezone.utc)
    expires_at = now + expires_delta
    token_jti = jti or str(uuid.uuid4())
    payload = {
        "sub": subject,
        "email": email,
        "role": role,
        "type": token_type,
        "jti": token_jti,
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
    }
    encoded = jwt.encode(payload, secret_key, algorithm=algorithm)
    return encoded, token_jti, expires_at


def decode_jwt_token(
    token: str,
    secret_key: str,
    algorithm: str = "HS256",
    expected_type: Literal["access", "refresh"] | None = None,
) -> TokenPayload:
    """Decode and validate a JWT signature, expiry, and optional token type."""
    try:
        raw = jwt.decode(token, secret_key, algorithms=[algorithm])
        payload = TokenPayload(**raw)
    except jwt.ExpiredSignatureError as exc:
        raise UnauthorizedError("Token has expired") from exc
    except Exception as exc:
        raise UnauthorizedError("Invalid authentication token") from exc

    if expected_type and payload.type != expected_type:
        raise UnauthorizedError(f"Expected {expected_type} token")
    return payload
