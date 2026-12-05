from sqlalchemy import update
from sqlalchemy.orm import Session

from app.models.inventory import InventoryItem, InventoryReservation, OutboxEvent
from app.repositories.inventory_repository import InventoryRepository
from app.schemas.inventory import (
    InventoryResponse,
    OrderStockActionRequest,
    ReservationResponse,
    ReserveStockRequest,
    ReserveStockResponse,
    StockUpsertRequest,
)
from shared.contracts import ConflictError, NotFoundError, PaginatedResponse
from shared.contracts.events import EventType
from shared.contracts.kafka import EventPublisher, create_outbox_record, dispatch_pending_outbox
from shared.logging import get_correlation_id


class InventoryService:
    def __init__(self, repo: InventoryRepository | None = None) -> None:
        self.repo = repo or InventoryRepository()

    def list_inventory(
        self, db: Session, page: int = 1, page_size: int = 20
    ) -> PaginatedResponse[InventoryResponse]:
        items, total = self.repo.list_items(db, page=page, page_size=page_size)
        return PaginatedResponse.create(
            items=[InventoryResponse.model_validate(i) for i in items],
            total=total,
            page=page,
            page_size=page_size,
        )

    def get_stock(self, db: Session, product_id: str) -> InventoryItem:
        item = self.repo.get_by_product_id(db, product_id)
        if not item:
            raise NotFoundError("Inventory record not found for product")
        return item

    def upsert_stock(
        self, db: Session, product_id: str, data: StockUpsertRequest
    ) -> InventoryItem:
        item = self.repo.get_by_product_id(db, product_id, for_update=True)
        if item:
            if data.total_quantity < item.reserved_quantity:
                raise ConflictError(
                    f"total_quantity cannot be less than reserved_quantity ({item.reserved_quantity})"
                )
            item.sku = data.sku
            item.total_quantity = data.total_quantity
            item.version += 1
        else:
            item = InventoryItem(
                product_id=product_id,
                sku=data.sku,
                total_quantity=data.total_quantity,
                reserved_quantity=0,
            )
            db.add(item)
        db.commit()
        db.refresh(item)
        return item

    def reserve_stock(
        self,
        db: Session,
        data: ReserveStockRequest,
        publisher: EventPublisher | None = None,
    ) -> ReserveStockResponse:
        idem_key = data.idempotency_key or f"reserve-{data.order_id}"
        existing = self.repo.get_reservations_by_idempotency(db, idem_key)
        if existing:
            return ReserveStockResponse(
                order_id=data.order_id,
                status=existing[0].status,
                reservations=[ReservationResponse.model_validate(r) for r in existing],
            )

        existing_order = self.repo.get_reservations_by_order(db, data.order_id)
        if existing_order:
            return ReserveStockResponse(
                order_id=data.order_id,
                status=existing_order[0].status,
                reservations=[ReservationResponse.model_validate(r) for r in existing_order],
            )

        # Deterministic sort prevents deadlocks on multi-item concurrent orders
        sorted_items = sorted(data.items, key=lambda x: x.product_id)
        locked_items: dict[str, InventoryItem] = {}

        try:
            for req_item in sorted_items:
                inv = self.repo.get_by_product_id(db, req_item.product_id, for_update=True)
                if not inv:
                    raise ConflictError(f"Product {req_item.product_id} has no inventory record")
                if inv.available_quantity < req_item.quantity:
                    raise ConflictError(
                        f"Insufficient stock for product {req_item.product_id}: "
                        f"requested {req_item.quantity}, available {inv.available_quantity}"
                    )
                locked_items[req_item.product_id] = inv

            reservations: list[InventoryReservation] = []
            for req_item in sorted_items:
                inv = locked_items[req_item.product_id]
                upd = db.execute(
                    update(InventoryItem)
                    .where(
                        InventoryItem.id == inv.id,
                        InventoryItem.version == inv.version,
                        InventoryItem.reserved_quantity + req_item.quantity
                        <= InventoryItem.total_quantity,
                    )
                    .values(
                        reserved_quantity=InventoryItem.reserved_quantity + req_item.quantity,
                        version=InventoryItem.version + 1,
                    )
                )
                if upd.rowcount != 1:
                    raise ConflictError(
                        f"Concurrent inventory update or insufficient stock for {req_item.product_id}"
                    )
                res = InventoryReservation(
                    order_id=data.order_id,
                    product_id=req_item.product_id,
                    quantity=req_item.quantity,
                    status="RESERVED",
                    idempotency_key=idem_key,
                )
                db.add(res)
                reservations.append(res)

            db.add(
                create_outbox_record(
                    OutboxEvent,
                    source_service="inventory-service",
                    aggregate_type="Order",
                    aggregate_id=data.order_id,
                    event_type=EventType.INVENTORY_RESERVED,
                    payload={
                        "order_id": data.order_id,
                        "items": [i.model_dump() for i in sorted_items],
                    },
                    correlation_id=get_correlation_id() or None,
                )
            )
            db.commit()
            for res in reservations:
                db.refresh(res)
        except ConflictError as exc:
            db.rollback()
            db.add(
                create_outbox_record(
                    OutboxEvent,
                    source_service="inventory-service",
                    aggregate_type="Order",
                    aggregate_id=data.order_id,
                    event_type=EventType.INVENTORY_RESERVATION_FAILED,
                    payload={"order_id": data.order_id, "reason": exc.message},
                    correlation_id=get_correlation_id() or None,
                )
            )
            db.commit()
            if publisher:
                self._best_effort_dispatch(db, publisher)
            raise

        if publisher:
            self._best_effort_dispatch(db, publisher)

        return ReserveStockResponse(
            order_id=data.order_id,
            status="RESERVED",
            reservations=[ReservationResponse.model_validate(r) for r in reservations],
        )

    def release_stock(self, db: Session, data: OrderStockActionRequest) -> ReserveStockResponse:
        reservations = self.repo.get_reservations_by_order(db, data.order_id, for_update=True)
        if not reservations:
            return ReserveStockResponse(order_id=data.order_id, status="RELEASED", reservations=[])

        for res in sorted(reservations, key=lambda r: r.product_id):
            if res.status == "RESERVED":
                inv = self.repo.get_by_product_id(db, res.product_id, for_update=True)
                if inv:
                    inv.reserved_quantity = max(0, inv.reserved_quantity - res.quantity)
                    inv.version += 1
                res.status = "RELEASED"
        db.commit()
        return ReserveStockResponse(
            order_id=data.order_id,
            status="RELEASED",
            reservations=[ReservationResponse.model_validate(r) for r in reservations],
        )

    def confirm_stock(self, db: Session, data: OrderStockActionRequest) -> ReserveStockResponse:
        reservations = self.repo.get_reservations_by_order(db, data.order_id, for_update=True)
        if not reservations:
            raise NotFoundError("No reservations found for order")

        for res in sorted(reservations, key=lambda r: r.product_id):
            if res.status == "RESERVED":
                inv = self.repo.get_by_product_id(db, res.product_id, for_update=True)
                if inv:
                    inv.reserved_quantity = max(0, inv.reserved_quantity - res.quantity)
                    inv.total_quantity = max(0, inv.total_quantity - res.quantity)
                    inv.version += 1
                res.status = "CONFIRMED"
        db.commit()
        return ReserveStockResponse(
            order_id=data.order_id,
            status="CONFIRMED",
            reservations=[ReservationResponse.model_validate(r) for r in reservations],
        )

    def _best_effort_dispatch(self, db: Session, publisher: EventPublisher) -> None:
        try:
            dispatch_pending_outbox(db, OutboxEvent, publisher)
        except Exception:
            pass
