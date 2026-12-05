import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password, hash_token, verify_password
from app.models.auth import AuthUser, RefreshToken
from app.repositories.auth_repository import AuthRepository
from app.schemas.auth import (
    AdminUserUpdate,
    AuthUserResponse,
    LoginRequest,
    RegisterRequest,
    TokenResponse,
)
from shared.contracts import ConflictError, ForbiddenError, NotFoundError, PaginatedResponse, UnauthorizedError
from shared.contracts.http_client import ResilientHttpClient
from shared.security import create_jwt_token, decode_jwt_token

logger = logging.getLogger(__name__)


class AuthService:
    def __init__(self, repo: AuthRepository | None = None) -> None:
        self.repo = repo or AuthRepository()

    def register(
        self,
        db: Session,
        data: RegisterRequest,
        user_client: ResilientHttpClient | None = None,
    ) -> AuthUser:
        normalized_email = data.email.lower().strip()
        if self.repo.get_user_by_email(db, normalized_email):
            raise ConflictError("An account with this email already exists")

        user = AuthUser(
            email=normalized_email,
            password_hash=hash_password(data.password),
            role="customer",
            is_active=True,
        )
        created = self.repo.create_user(db, user)

        if user_client is not None:
            try:
                user_client.request(
                    "POST",
                    "/api/v1/users/internal/profiles",
                    json={
                        "user_id": created.id,
                        "email": created.email,
                        "full_name": data.full_name or created.email.split("@")[0],
                    },
                    idempotency_key=f"profile-{created.id}",
                )
            except Exception as exc:
                logger.warning(
                    "User Service profile provisioning deferred for user %s (%s)",
                    created.id,
                    exc.__class__.__name__,
                )
        return created

    def login(self, db: Session, data: LoginRequest) -> TokenResponse:
        user = self.repo.get_user_by_email(db, data.email)
        if not user or not verify_password(data.password, user.password_hash):
            raise UnauthorizedError("Invalid email or password")
        if not user.is_active:
            raise ForbiddenError("Account is disabled")
        return self._issue_token_pair(db, user)

    def refresh(self, db: Session, raw_refresh_token: str) -> TokenResponse:
        settings = get_settings()
        payload = decode_jwt_token(
            raw_refresh_token,
            secret_key=settings.JWT_SECRET_KEY,
            algorithm=settings.JWT_ALGORITHM,
            expected_type="refresh",
        )
        token_record = self.repo.get_refresh_token_by_hash(db, hash_token(raw_refresh_token))
        if not token_record:
            raise UnauthorizedError("Refresh token not recognized")

        if token_record.revoked_at is not None:
            # Reuse detection: revoke all active sessions for this user
            self.repo.revoke_all_user_tokens(db, token_record.user_id)
            raise UnauthorizedError("Refresh token reuse detected; all sessions revoked")

        expires_at = token_record.expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if expires_at <= datetime.now(timezone.utc):
            raise UnauthorizedError("Refresh token has expired")

        user = self.repo.get_user_by_id(db, payload.sub)
        if not user or not user.is_active:
            raise UnauthorizedError("User account inactive or missing")

        response = self._issue_token_pair(db, user)
        new_payload = decode_jwt_token(
            response.refresh_token,
            secret_key=settings.JWT_SECRET_KEY,
            algorithm=settings.JWT_ALGORITHM,
            expected_type="refresh",
        )
        self.repo.revoke_token(db, token_record, replaced_by_jti=new_payload.jti)
        return response

    def logout(self, db: Session, raw_refresh_token: str) -> None:
        token_record = self.repo.get_refresh_token_by_hash(db, hash_token(raw_refresh_token))
        if token_record and token_record.revoked_at is None:
            self.repo.revoke_token(db, token_record)

    def list_users(self, db: Session, page: int = 1, page_size: int = 20) -> PaginatedResponse[AuthUserResponse]:
        users, total = self.repo.list_users(db, page=page, page_size=page_size)
        return PaginatedResponse.create(
            items=[AuthUserResponse.model_validate(u) for u in users],
            total=total,
            page=page,
            page_size=page_size,
        )

    def admin_update_user(self, db: Session, user_id: str, data: AdminUserUpdate) -> AuthUser:
        user = self.repo.get_user_by_id(db, user_id)
        if not user:
            raise NotFoundError("User not found")
        if data.role is not None:
            user.role = data.role
        if data.is_active is not None:
            user.is_active = data.is_active
        return self.repo.update_user(db, user)

    def _issue_token_pair(self, db: Session, user: AuthUser) -> TokenResponse:
        settings = get_settings()
        access_token, _, _ = create_jwt_token(
            subject=user.id,
            email=user.email,
            role=user.role,
            token_type="access",
            secret_key=settings.JWT_SECRET_KEY,
            expires_delta=timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
            algorithm=settings.JWT_ALGORITHM,
        )
        refresh_token, refresh_jti, refresh_exp = create_jwt_token(
            subject=user.id,
            email=user.email,
            role=user.role,
            token_type="refresh",
            secret_key=settings.JWT_SECRET_KEY,
            expires_delta=timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
            algorithm=settings.JWT_ALGORITHM,
        )
        self.repo.create_refresh_token(
            db,
            RefreshToken(
                user_id=user.id,
                token_hash=hash_token(refresh_token),
                jti=refresh_jti,
                expires_at=refresh_exp,
            ),
        )
        return TokenResponse(
            access_token=access_token,
            refresh_token=refresh_token,
            expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            user=AuthUserResponse.model_validate(user),
        )
