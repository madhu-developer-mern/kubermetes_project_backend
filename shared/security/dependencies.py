"""Reusable FastAPI security dependencies bound to service settings."""

from __future__ import annotations

import hmac
from collections.abc import Callable
from dataclasses import dataclass

from fastapi import Depends, Header
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from shared.contracts.errors import ForbiddenError, UnauthorizedError
from shared.security.jwt import decode_jwt_token

_bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class AuthenticatedUser:
    """Authenticated principal extracted from a verified access token."""

    id: str
    email: str
    role: str

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"


def make_auth_dependencies(
    secret_getter: Callable[[], str],
    algorithm_getter: Callable[[], str] = lambda: "HS256",
    service_token_getter: Callable[[], str] = lambda: "",
) -> dict[str, Callable]:
    """Create FastAPI dependencies for JWT RBAC and internal service-to-service auth."""

    def get_current_user(
        credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    ) -> AuthenticatedUser:
        if credentials is None or credentials.scheme.lower() != "bearer":
            raise UnauthorizedError("Missing bearer token")
        payload = decode_jwt_token(
            credentials.credentials,
            secret_key=secret_getter(),
            algorithm=algorithm_getter(),
            expected_type="access",
        )
        return AuthenticatedUser(id=payload.sub, email=payload.email, role=payload.role)

    def get_optional_user(
        credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    ) -> AuthenticatedUser | None:
        if credentials is None or credentials.scheme.lower() != "bearer":
            return None
        payload = decode_jwt_token(
            credentials.credentials,
            secret_key=secret_getter(),
            algorithm=algorithm_getter(),
            expected_type="access",
        )
        return AuthenticatedUser(id=payload.sub, email=payload.email, role=payload.role)

    def require_admin(
        user: AuthenticatedUser = Depends(get_current_user),
    ) -> AuthenticatedUser:
        if not user.is_admin:
            raise ForbiddenError("Administrator privileges required")
        return user

    def require_service_token(
        x_service_token: str | None = Header(default=None, alias="X-Service-Token"),
    ) -> str:
        expected = service_token_getter()
        if not expected or not x_service_token or not hmac.compare_digest(x_service_token, expected):
            raise UnauthorizedError("Invalid or missing internal service token")
        return x_service_token

    def require_service_or_admin(
        x_service_token: str | None = Header(default=None, alias="X-Service-Token"),
        credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    ) -> AuthenticatedUser | None:
        expected = service_token_getter()
        if expected and x_service_token and hmac.compare_digest(x_service_token, expected):
            return None
        if credentials is not None and credentials.scheme.lower() == "bearer":
            payload = decode_jwt_token(
                credentials.credentials,
                secret_key=secret_getter(),
                algorithm=algorithm_getter(),
                expected_type="access",
            )
            if payload.role == "admin":
                return AuthenticatedUser(id=payload.sub, email=payload.email, role=payload.role)
            raise ForbiddenError("Administrator or service credentials required")
        raise UnauthorizedError("Missing service or administrator credentials")

    return {
        "get_current_user": get_current_user,
        "get_optional_user": get_optional_user,
        "require_admin": require_admin,
        "require_service_token": require_service_token,
        "require_service_or_admin": require_service_or_admin,
    }
