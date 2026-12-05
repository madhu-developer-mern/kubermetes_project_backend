from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, selectinload

from app.models.user import Address, UserProfile


class UserRepository:
    def get_profile_by_user_id(self, db: Session, user_id: str) -> UserProfile | None:
        stmt = (
            select(UserProfile)
            .options(selectinload(UserProfile.addresses))
            .where(UserProfile.user_id == user_id, UserProfile.is_deleted.is_(False))
        )
        return db.scalar(stmt)

    def create_profile(self, db: Session, profile: UserProfile) -> UserProfile:
        db.add(profile)
        db.commit()
        db.refresh(profile)
        return profile

    def update_profile(self, db: Session, profile: UserProfile) -> UserProfile:
        db.add(profile)
        db.commit()
        db.refresh(profile)
        return profile

    def list_profiles(
        self, db: Session, page: int = 1, page_size: int = 20
    ) -> tuple[list[UserProfile], int]:
        filters = [UserProfile.is_deleted.is_(False)]
        total = db.scalar(select(func.count(UserProfile.id)).where(*filters)) or 0
        stmt = (
            select(UserProfile)
            .where(*filters)
            .order_by(UserProfile.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return list(db.scalars(stmt).all()), total

    def list_addresses(self, db: Session, user_id: str) -> list[Address]:
        stmt = (
            select(Address)
            .where(Address.user_id == user_id, Address.is_deleted.is_(False))
            .order_by(Address.is_default.desc(), Address.created_at.desc())
        )
        return list(db.scalars(stmt).all())

    def get_address_by_id(self, db: Session, address_id: str) -> Address | None:
        stmt = select(Address).where(Address.id == address_id, Address.is_deleted.is_(False))
        return db.scalar(stmt)

    def clear_default_addresses(self, db: Session, user_id: str) -> None:
        db.execute(
            update(Address)
            .where(Address.user_id == user_id, Address.is_deleted.is_(False))
            .values(is_default=False)
        )

    def create_address(self, db: Session, address: Address) -> Address:
        db.add(address)
        db.commit()
        db.refresh(address)
        return address

    def update_address(self, db: Session, address: Address) -> Address:
        db.add(address)
        db.commit()
        db.refresh(address)
        return address
