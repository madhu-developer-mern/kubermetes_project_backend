from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.inventory import InventoryItem, InventoryReservation


class InventoryRepository:
    def list_items(
        self, db: Session, page: int = 1, page_size: int = 20
    ) -> tuple[list[InventoryItem], int]:
        total = db.scalar(select(func.count(InventoryItem.id))) or 0
        stmt = (
            select(InventoryItem)
            .order_by(InventoryItem.updated_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return list(db.scalars(stmt).all()), total

    def get_by_product_id(
        self, db: Session, product_id: str, *, for_update: bool = False
    ) -> InventoryItem | None:
        stmt = select(InventoryItem).where(InventoryItem.product_id == product_id)
        if for_update:
            stmt = stmt.with_for_update()
        return db.scalar(stmt)

    def get_reservations_by_order(
        self, db: Session, order_id: str, *, for_update: bool = False
    ) -> list[InventoryReservation]:
        stmt = select(InventoryReservation).where(InventoryReservation.order_id == order_id)
        if for_update:
            stmt = stmt.with_for_update()
        return list(db.scalars(stmt).all())

    def get_reservations_by_idempotency(
        self, db: Session, idempotency_key: str
    ) -> list[InventoryReservation]:
        stmt = select(InventoryReservation).where(
            InventoryReservation.idempotency_key == idempotency_key
        )
        return list(db.scalars(stmt).all())
