from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models.order import Order


class OrderRepository:
    def get_by_id(self, db: Session, order_id: str) -> Order | None:
        stmt = (
            select(Order)
            .options(selectinload(Order.items), selectinload(Order.status_history))
            .where(Order.id == order_id)
        )
        return db.scalar(stmt)

    def get_by_idempotency_key(self, db: Session, idempotency_key: str) -> Order | None:
        stmt = (
            select(Order)
            .options(selectinload(Order.items), selectinload(Order.status_history))
            .where(Order.idempotency_key == idempotency_key)
        )
        return db.scalar(stmt)

    def list_orders(
        self, db: Session, *, user_id: str | None = None, page: int = 1, page_size: int = 20
    ) -> tuple[list[Order], int]:
        filters = []
        if user_id:
            filters.append(Order.user_id == user_id)
        total = db.scalar(select(func.count(Order.id)).where(*filters)) or 0
        stmt = (
            select(Order)
            .options(selectinload(Order.items), selectinload(Order.status_history))
            .where(*filters)
            .order_by(Order.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return list(db.scalars(stmt).all()), total
