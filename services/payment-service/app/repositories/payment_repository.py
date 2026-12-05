from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.payment import Payment


class PaymentRepository:
    def get_by_id(self, db: Session, payment_id: str) -> Payment | None:
        return db.scalar(select(Payment).where(Payment.id == payment_id))

    def get_by_idempotency_key(self, db: Session, key: str) -> Payment | None:
        return db.scalar(select(Payment).where(Payment.idempotency_key == key))

    def get_by_order_id(self, db: Session, order_id: str) -> Payment | None:
        stmt = select(Payment).where(Payment.order_id == order_id).order_by(Payment.created_at.desc())
        return db.scalar(stmt)

    def list_payments(
        self, db: Session, *, user_id: str | None = None, page: int = 1, page_size: int = 20
    ) -> tuple[list[Payment], int]:
        filters = []
        if user_id:
            filters.append(Payment.user_id == user_id)
        total = db.scalar(select(func.count(Payment.id)).where(*filters)) or 0
        stmt = (
            select(Payment)
            .where(*filters)
            .order_by(Payment.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return list(db.scalars(stmt).all()), total
