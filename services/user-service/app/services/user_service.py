from sqlalchemy.orm import Session

from app.models.user import Address, UserProfile
from app.repositories.user_repository import UserRepository
from app.schemas.user import (
    AddressCreate,
    AddressUpdate,
    CustomerDetailResponse,
    InternalProfileCreate,
    ProfileResponse,
    ProfileUpdate,
)
from shared.contracts import ForbiddenError, NotFoundError, PaginatedResponse
from shared.security import AuthenticatedUser


class UserService:
    def __init__(self, repo: UserRepository | None = None) -> None:
        self.repo = repo or UserRepository()

    def provision_profile(self, db: Session, data: InternalProfileCreate) -> UserProfile:
        existing = self.repo.get_profile_by_user_id(db, data.user_id)
        if existing:
            return existing
        profile = UserProfile(
            user_id=data.user_id,
            email=data.email.lower(),
            full_name=data.full_name or data.email.split("@")[0],
        )
        return self.repo.create_profile(db, profile)

    def get_or_create_my_profile(self, db: Session, user: AuthenticatedUser) -> UserProfile:
        existing = self.repo.get_profile_by_user_id(db, user.id)
        if existing:
            return existing
        return self.provision_profile(
            db,
            InternalProfileCreate(
                user_id=user.id,
                email=user.email,
                full_name=user.email.split("@")[0],
            ),
        )

    def update_my_profile(
        self, db: Session, user: AuthenticatedUser, data: ProfileUpdate
    ) -> UserProfile:
        profile = self.get_or_create_my_profile(db, user)
        profile.full_name = data.full_name
        profile.phone = data.phone
        profile.avatar_url = data.avatar_url
        return self.repo.update_profile(db, profile)

    def list_my_addresses(self, db: Session, user: AuthenticatedUser) -> list[Address]:
        self.get_or_create_my_profile(db, user)
        return self.repo.list_addresses(db, user.id)

    def create_address(
        self, db: Session, user: AuthenticatedUser, data: AddressCreate
    ) -> Address:
        profile = self.get_or_create_my_profile(db, user)
        if data.is_default:
            self.repo.clear_default_addresses(db, user.id)
        address = Address(
            user_id=user.id,
            profile_id=profile.id,
            **data.model_dump(),
        )
        return self.repo.create_address(db, address)

    def update_address(
        self, db: Session, user: AuthenticatedUser, address_id: str, data: AddressUpdate
    ) -> Address:
        address = self.repo.get_address_by_id(db, address_id)
        if not address:
            raise NotFoundError("Address not found")
        if address.user_id != user.id and not user.is_admin:
            raise ForbiddenError("Cannot modify another user's address")
        updates = data.model_dump(exclude_unset=True)
        if updates.get("is_default"):
            self.repo.clear_default_addresses(db, address.user_id)
        for field, value in updates.items():
            setattr(address, field, value)
        return self.repo.update_address(db, address)

    def delete_address(self, db: Session, user: AuthenticatedUser, address_id: str) -> None:
        address = self.repo.get_address_by_id(db, address_id)
        if not address:
            raise NotFoundError("Address not found")
        if address.user_id != user.id and not user.is_admin:
            raise ForbiddenError("Cannot delete another user's address")
        address.is_deleted = True
        self.repo.update_address(db, address)

    def list_customers(
        self, db: Session, page: int = 1, page_size: int = 20
    ) -> PaginatedResponse[ProfileResponse]:
        items, total = self.repo.list_profiles(db, page=page, page_size=page_size)
        return PaginatedResponse.create(
            items=[ProfileResponse.model_validate(p) for p in items],
            total=total,
            page=page,
            page_size=page_size,
        )

    def get_customer_detail(self, db: Session, user_id: str) -> CustomerDetailResponse:
        profile = self.repo.get_profile_by_user_id(db, user_id)
        if not profile:
            raise NotFoundError("Customer profile not found")
        active_addresses = [a for a in profile.addresses if not a.is_deleted]
        resp = CustomerDetailResponse.model_validate(profile)
        resp.addresses = active_addresses
        return resp
