from datetime import datetime, timezone

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models.auth import AuthUser, RefreshToken


class AuthRepository:
    def get_user_by_email(self, db: Session, email: str) -> AuthUser | None:
        stmt = select(AuthUser).where(
            AuthUser.email == email.lower().strip(), AuthUser.is_deleted.is_(False)
        )
        return db.scalar(stmt)

    def get_user_by_id(self, db: Session, user_id: str) -> AuthUser | None:
        stmt = select(AuthUser).where(AuthUser.id == user_id, AuthUser.is_deleted.is_(False))
        return db.scalar(stmt)

    def list_users(self, db: Session, page: int = 1, page_size: int = 20) -> tuple[list[AuthUser], int]:
        filters = [AuthUser.is_deleted.is_(False)]
        total = db.scalar(select(func.count(AuthUser.id)).where(*filters)) or 0
        stmt = (
            select(AuthUser)
            .where(*filters)
            .order_by(AuthUser.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return list(db.scalars(stmt).all()), total

    def create_user(self, db: Session, user: AuthUser) -> AuthUser:
        db.add(user)
        db.commit()
        db.refresh(user)
        return user

    def update_user(self, db: Session, user: AuthUser) -> AuthUser:
        db.add(user)
        db.commit()
        db.refresh(user)
        return user

    def create_refresh_token(self, db: Session, token: RefreshToken) -> RefreshToken:
        db.add(token)
        db.commit()
        db.refresh(token)
        return token

    def get_refresh_token_by_hash(self, db: Session, token_hash: str) -> RefreshToken | None:
        stmt = select(RefreshToken).where(RefreshToken.token_hash == token_hash)
        return db.scalar(stmt)

    def revoke_token(
        self, db: Session, token: RefreshToken, replaced_by_jti: str | None = None
    ) -> None:
        token.revoked_at = datetime.now(timezone.utc)
        if replaced_by_jti:
            token.replaced_by_jti = replaced_by_jti
        db.add(token)
        db.commit()

    def revoke_all_user_tokens(self, db: Session, user_id: str) -> None:
        now = datetime.now(timezone.utc)
        stmt = (
            update(RefreshToken)
            .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        db.execute(stmt)
        db.commit()
