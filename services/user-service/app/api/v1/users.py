from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.dependencies import (
    get_current_user,
    get_read_db,
    get_write_db,
    require_admin,
    require_service_token,
)
from app.schemas.user import (
    AddressCreate,
    AddressResponse,
    AddressUpdate,
    CustomerDetailResponse,
    InternalProfileCreate,
    ProfileResponse,
    ProfileUpdate,
)
from app.services.user_service import UserService
from shared.contracts import PaginatedResponse
from shared.security import AuthenticatedUser

router = APIRouter(prefix="/users", tags=["Users & Addresses"])
_service = UserService()


@router.get("/me", response_model=ProfileResponse)
def get_my_profile(
    db: Session = Depends(get_write_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> ProfileResponse:
    return ProfileResponse.model_validate(_service.get_or_create_my_profile(db, current_user))


@router.put("/me", response_model=ProfileResponse)
def update_my_profile(
    payload: ProfileUpdate,
    db: Session = Depends(get_write_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> ProfileResponse:
    return ProfileResponse.model_validate(_service.update_my_profile(db, current_user, payload))


@router.get("/me/addresses", response_model=list[AddressResponse])
def list_my_addresses(
    db: Session = Depends(get_write_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> list[AddressResponse]:
    return [AddressResponse.model_validate(a) for a in _service.list_my_addresses(db, current_user)]


@router.post("/me/addresses", response_model=AddressResponse, status_code=status.HTTP_201_CREATED)
def create_address(
    payload: AddressCreate,
    db: Session = Depends(get_write_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> AddressResponse:
    return AddressResponse.model_validate(_service.create_address(db, current_user, payload))


@router.put("/me/addresses/{address_id}", response_model=AddressResponse)
def update_address(
    address_id: str,
    payload: AddressUpdate,
    db: Session = Depends(get_write_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> AddressResponse:
    return AddressResponse.model_validate(
        _service.update_address(db, current_user, address_id, payload)
    )


@router.delete("/me/addresses/{address_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_address(
    address_id: str,
    db: Session = Depends(get_write_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> None:
    _service.delete_address(db, current_user, address_id)


@router.post("/internal/profiles", response_model=ProfileResponse, status_code=status.HTTP_201_CREATED)
def provision_profile(
    payload: InternalProfileCreate,
    db: Session = Depends(get_write_db),
    _svc: str = Depends(require_service_token),
) -> ProfileResponse:
    return ProfileResponse.model_validate(_service.provision_profile(db, payload))


@router.get("/admin/customers", response_model=PaginatedResponse[ProfileResponse])
def list_customers(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_read_db),
    _admin: AuthenticatedUser = Depends(require_admin),
) -> PaginatedResponse[ProfileResponse]:
    return _service.list_customers(db, page=page, page_size=page_size)


@router.get("/admin/customers/{user_id}", response_model=CustomerDetailResponse)
def get_customer_detail(
    user_id: str,
    db: Session = Depends(get_read_db),
    _admin: AuthenticatedUser = Depends(require_admin),
) -> CustomerDetailResponse:
    return _service.get_customer_detail(db, user_id)
