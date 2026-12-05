from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.dependencies import (
    get_current_user,
    get_read_db,
    get_user_service_client,
    get_write_db,
    require_admin,
)
from app.schemas.auth import (
    AdminUserUpdate,
    AuthUserResponse,
    LoginRequest,
    LogoutRequest,
    RefreshRequest,
    RegisterRequest,
    TokenResponse,
)
from app.services.auth_service import AuthService
from shared.contracts import PaginatedResponse
from shared.contracts.http_client import ResilientHttpClient
from shared.security import AuthenticatedUser

router = APIRouter(prefix="/auth", tags=["Authentication"])
_service = AuthService()


@router.post("/register", response_model=AuthUserResponse, status_code=status.HTTP_201_CREATED)
def register(
    payload: RegisterRequest,
    db: Session = Depends(get_write_db),
    user_client: ResilientHttpClient = Depends(get_user_service_client),
) -> AuthUserResponse:
    return AuthUserResponse.model_validate(_service.register(db, payload, user_client=user_client))


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_write_db)) -> TokenResponse:
    return _service.login(db, payload)


@router.post("/refresh", response_model=TokenResponse)
def refresh(payload: RefreshRequest, db: Session = Depends(get_write_db)) -> TokenResponse:
    return _service.refresh(db, payload.refresh_token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(payload: LogoutRequest, db: Session = Depends(get_write_db)) -> None:
    _service.logout(db, payload.refresh_token)


@router.get("/me", response_model=AuthUserResponse)
def me(current_user: AuthenticatedUser = Depends(get_current_user)) -> AuthUserResponse:
    return AuthUserResponse(
        id=current_user.id,
        email=current_user.email,
        role=current_user.role,
        is_active=True,
    )


@router.get("/admin/users", response_model=PaginatedResponse[AuthUserResponse])
def list_users(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_read_db),
    _admin: AuthenticatedUser = Depends(require_admin),
) -> PaginatedResponse[AuthUserResponse]:
    return _service.list_users(db, page=page, page_size=page_size)


@router.patch("/admin/users/{user_id}", response_model=AuthUserResponse)
def update_user(
    user_id: str,
    payload: AdminUserUpdate,
    db: Session = Depends(get_write_db),
    _admin: AuthenticatedUser = Depends(require_admin),
) -> AuthUserResponse:
    return AuthUserResponse.model_validate(_service.admin_update_user(db, user_id, payload))
