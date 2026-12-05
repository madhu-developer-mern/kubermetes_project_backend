import logging
import uuid
from decimal import Decimal

from sqlalchemy.orm import Session

from app.models.order import Order, OrderItem, OrderStatusHistory, OutboxEvent
from app.repositories.order_repository import OrderRepository
from app.schemas.order import (
    AdminStatusUpdateRequest,
    CreateOrderRequest,
    OrderResponse,
)
from shared.contracts import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    PaginatedResponse,
    ServiceUnavailableError,
)
from shared.contracts.events import EventType
from shared.contracts.http_client import ResilientHttpClient
from shared.contracts.kafka import EventPublisher, create_outbox_record, dispatch_pending_outbox
from shared.logging import get_correlation_id
from shared.security import AuthenticatedUser

logger = logging.getLogger(__name__)

ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "PENDING": {"INVENTORY_RESERVED", "PAYMENT_PENDING", "CONFIRMED", "CANCELLED", "FAILED"},
    "INVENTORY_RESERVED": {"PAYMENT_PENDING", "CONFIRMED", "CANCELLED", "FAILED"},
    "PAYMENT_PENDING": {"CONFIRMED", "CANCELLED", "FAILED"},
    "CONFIRMED": {"CANCELLED"},
    "CANCELLED": set(),
    "FAILED": set(),
}


class OrderService:
    def __init__(self, repo: OrderRepository | None = None) -> None:
        self.repo = repo or OrderRepository()

    def create_order(
        self,
        db: Session,
        user: AuthenticatedUser,
        data: CreateOrderRequest,
        *,
        header_idempotency_key: str | None,
        product_client: ResilientHttpClient,
        inventory_client: ResilientHttpClient,
        payment_client: ResilientHttpClient,
        cart_client: ResilientHttpClient,
        publisher: EventPublisher | None = None,
    ) -> Order:
        idem_key = header_idempotency_key or data.idempotency_key or str(uuid.uuid4())
        existing = self.repo.get_by_idempotency_key(db, idem_key)
        if existing:
            return existing

        # 1. Validate products & fetch authoritative prices
        order_items: list[OrderItem] = []
        total_amount = Decimal("0.00")
        currency = "USD"
        for item_in in data.items:
            try:
                prod_resp = product_client.request("GET", f"/api/v1/products/{item_in.product_id}")
            except Exception as exc:
                raise ServiceUnavailableError("Product Service unavailable") from exc
            if prod_resp.status_code == 404:
                raise NotFoundError(f"Product {item_in.product_id} not found")
            if prod_resp.status_code >= 400:
                raise ServiceUnavailableError("Unable to fetch product details")
            product = prod_resp.json()
            if not product.get("is_available", False):
                raise ConflictError(f"Product '{product.get('name')}' is not available")

            unit_price = Decimal(str(product["price"]))
            subtotal = (unit_price * item_in.quantity).quantize(Decimal("0.01"))
            total_amount += subtotal
            currency = product.get("currency", "USD")
            order_items.append(
                OrderItem(
                    product_id=product["id"],
                    product_name=product["name"],
                    sku=product["sku"],
                    unit_price=unit_price,
                    quantity=item_in.quantity,
                    subtotal=subtotal,
                )
            )

        # 2. Persist initial Order (PENDING) + Outbox(OrderCreated)
        order = Order(
            order_number=f"ORD-{uuid.uuid4().hex[:8].upper()}",
            user_id=user.id,
            user_email=user.email,
            status="PENDING",
            total_amount=total_amount.quantize(Decimal("0.01")),
            currency=currency,
            shipping_address_snapshot=data.shipping_address.model_dump(),
            idempotency_key=idem_key,
            correlation_id=get_correlation_id() or None,
            items=order_items,
            status_history=[OrderStatusHistory(from_status=None, to_status="PENDING", reason="Order created")],
        )
        db.add(order)
        db.flush()

        db.add(
            create_outbox_record(
                OutboxEvent,
                source_service="order-service",
                aggregate_type="Order",
                aggregate_id=order.id,
                event_type=EventType.ORDER_CREATED,
                payload={
                    "order_id": order.id,
                    "order_number": order.order_number,
                    "user_id": order.user_id,
                    "user_email": order.user_email,
                    "total_amount": str(order.total_amount),
                    "currency": order.currency,
                },
                correlation_id=order.correlation_id,
            )
        )
        db.commit()
        db.refresh(order)

        # 3. Reserve Inventory
        try:
            inv_resp = inventory_client.request(
                "POST",
                "/api/v1/inventory/reserve",
                json={
                    "order_id": order.id,
                    "items": [{"product_id": i.product_id, "quantity": i.quantity} for i in order.items],
                    "idempotency_key": f"reserve-{order.id}",
                },
                idempotency_key=f"reserve-{order.id}",
            )
        except Exception as exc:
            self._transition(db, order, "FAILED", "Inventory Service unreachable")
            self._enqueue_notification(
                db, order, "Order Failed", f"Order {order.order_number} failed: inventory unreachable."
            )
            db.commit()
            self._dispatch_outbox(db, publisher)
            raise ServiceUnavailableError("Inventory Service unavailable") from exc

        if inv_resp.status_code >= 400:
            reason = inv_resp.json().get("error", {}).get("message", "Insufficient inventory")
            self._transition(db, order, "FAILED", reason)
            db.add(
                create_outbox_record(
                    OutboxEvent,
                    source_service="order-service",
                    aggregate_type="Order",
                    aggregate_id=order.id,
                    event_type=EventType.INVENTORY_RESERVATION_FAILED,
                    payload={"order_id": order.id, "user_id": order.user_id, "reason": reason},
                    correlation_id=order.correlation_id,
                )
            )
            self._enqueue_notification(
                db, order, "Order Stock Unavailable", f"Order {order.order_number} could not reserve stock: {reason}"
            )
            db.commit()
            self._dispatch_outbox(db, publisher)
            raise ConflictError(reason)

        self._transition(db, order, "INVENTORY_RESERVED", "Inventory reserved")
        db.commit()

        # 4. Process Payment
        try:
            pay_resp = payment_client.request(
                "POST",
                "/api/v1/payments/process",
                json={
                    "order_id": order.id,
                    "user_id": order.user_id,
                    "amount": str(order.total_amount),
                    "currency": order.currency,
                    "payment_method": data.payment_method,
                    "simulate_failure": data.simulate_payment_failure,
                    "idempotency_key": f"pay-{order.id}",
                },
                idempotency_key=f"pay-{order.id}",
            )
        except Exception:
            # Saga Compensation: release reserved inventory
            self._compensate_release_inventory(inventory_client, order.id)
            self._transition(db, order, "FAILED", "Payment service unavailable; inventory released")
            self._enqueue_notification(
                db, order, "Payment Unavailable", f"Order {order.order_number} failed due to payment outage."
            )
            db.commit()
            self._dispatch_outbox(db, publisher)
            return self.repo.get_by_id(db, order.id) or order

        pay_body = pay_resp.json()
        order.payment_id = pay_body.get("id")
        if pay_resp.status_code >= 400 or pay_body.get("status") != "COMPLETED":
            # Saga Compensation: release reserved inventory on payment decline
            self._compensate_release_inventory(inventory_client, order.id)
            reason = pay_body.get("failure_reason") or "Payment declined"
            self._transition(db, order, "FAILED", f"{reason}; inventory released (Saga compensation)")
            self._enqueue_notification(
                db,
                order,
                f"Payment Failed for {order.order_number}",
                f"Your simulated payment failed ({reason}). Reserved stock has been released.",
            )
            db.commit()
            self._dispatch_outbox(db, publisher)
            return self.repo.get_by_id(db, order.id) or order

        # 5. Confirm Inventory Deduction & Confirm Order
        try:
            inventory_client.request(
                "POST",
                "/api/v1/inventory/confirm",
                json={"order_id": order.id},
                idempotency_key=f"confirm-{order.id}",
            )
        except Exception as exc:
            logger.warning("Inventory confirmation warning for order %s: %s", order.id, exc)

        self._transition(db, order, "CONFIRMED", "Payment completed and stock confirmed")
        db.add(
            create_outbox_record(
                OutboxEvent,
                source_service="order-service",
                aggregate_type="Order",
                aggregate_id=order.id,
                event_type=EventType.ORDER_CONFIRMED,
                payload={
                    "order_id": order.id,
                    "order_number": order.order_number,
                    "user_id": order.user_id,
                    "user_email": order.user_email,
                    "total_amount": str(order.total_amount),
                    "payment_id": order.payment_id,
                },
                correlation_id=order.correlation_id,
            )
        )
        self._enqueue_notification(
            db,
            order,
            f"Order Confirmed: {order.order_number}",
            f"Thank you! Your order {order.order_number} for ${order.total_amount} is confirmed.",
        )
        db.commit()
        self._dispatch_outbox(db, publisher)

        # 6. Clear cart (best-effort)
        try:
            cart_client.request("DELETE", f"/api/v1/cart/internal/{user.id}")
        except Exception:
            pass

        return self.repo.get_by_id(db, order.id) or order

    def list_orders(
        self, db: Session, user: AuthenticatedUser, page: int = 1, page_size: int = 20
    ) -> PaginatedResponse[OrderResponse]:
        items, total = self.repo.list_orders(db, user_id=user.id, page=page, page_size=page_size)
        return PaginatedResponse.create(
            items=[OrderResponse.model_validate(o) for o in items],
            total=total,
            page=page,
            page_size=page_size,
        )

    def list_all_orders(
        self, db: Session, page: int = 1, page_size: int = 20
    ) -> PaginatedResponse[OrderResponse]:
        items, total = self.repo.list_orders(db, user_id=None, page=page, page_size=page_size)
        return PaginatedResponse.create(
            items=[OrderResponse.model_validate(o) for o in items],
            total=total,
            page=page,
            page_size=page_size,
        )

    def get_order(self, db: Session, order_id: str, actor: AuthenticatedUser) -> Order:
        order = self.repo.get_by_id(db, order_id)
        if not order:
            raise NotFoundError("Order not found")
        if order.user_id != actor.id and not actor.is_admin:
            raise ForbiddenError("Cannot access another user's order")
        return order

    def cancel_order(
        self,
        db: Session,
        order_id: str,
        actor: AuthenticatedUser,
        reason: str | None,
        *,
        inventory_client: ResilientHttpClient,
        payment_client: ResilientHttpClient,
        publisher: EventPublisher | None = None,
    ) -> Order:
        order = self.get_order(db, order_id, actor)
        if order.status == "CANCELLED":
            return order
        if "CANCELLED" not in ALLOWED_TRANSITIONS.get(order.status, set()):
            raise ConflictError(f"Order in status {order.status} cannot be cancelled")

        previous_status = order.status
        if previous_status in {"PENDING", "INVENTORY_RESERVED"}:
            self._compensate_release_inventory(inventory_client, order.id)
        if previous_status == "CONFIRMED" and order.payment_id:
            try:
                payment_client.request(
                    "POST",
                    f"/api/v1/payments/{order.payment_id}/refund",
                    idempotency_key=f"refund-{order.id}",
                )
            except Exception as exc:
                logger.warning("Refund call failed during cancel for order %s: %s", order.id, exc)

        order.cancellation_reason = reason or "Cancelled"
        self._transition(db, order, "CANCELLED", order.cancellation_reason)
        db.add(
            create_outbox_record(
                OutboxEvent,
                source_service="order-service",
                aggregate_type="Order",
                aggregate_id=order.id,
                event_type=EventType.ORDER_CANCELLED,
                payload={
                    "order_id": order.id,
                    "order_number": order.order_number,
                    "user_id": order.user_id,
                    "user_email": order.user_email,
                    "reason": order.cancellation_reason,
                },
                correlation_id=order.correlation_id,
            )
        )
        self._enqueue_notification(
            db,
            order,
            f"Order Cancelled: {order.order_number}",
            f"Your order {order.order_number} has been cancelled ({order.cancellation_reason}).",
        )
        db.commit()
        self._dispatch_outbox(db, publisher)
        return self.repo.get_by_id(db, order.id) or order

    def admin_update_status(
        self,
        db: Session,
        order_id: str,
        data: AdminStatusUpdateRequest,
        *,
        inventory_client: ResilientHttpClient,
        payment_client: ResilientHttpClient,
        publisher: EventPublisher | None = None,
    ) -> Order:
        order = self.repo.get_by_id(db, order_id)
        if not order:
            raise NotFoundError("Order not found")
        if data.status == "CANCELLED":
            admin_actor = AuthenticatedUser(id="admin", email="admin@system", role="admin")
            return self.cancel_order(
                db,
                order_id,
                admin_actor,
                data.reason,
                inventory_client=inventory_client,
                payment_client=payment_client,
                publisher=publisher,
            )
        if data.status not in ALLOWED_TRANSITIONS.get(order.status, set()):
            raise ConflictError(f"Invalid transition from {order.status} to {data.status}")
        self._transition(db, order, data.status, data.reason or "Updated by administrator")
        db.commit()
        return self.repo.get_by_id(db, order.id) or order

    def _transition(self, db: Session, order: Order, to_status: str, reason: str | None) -> None:
        prev = order.status
        order.status = to_status
        db.add(
            OrderStatusHistory(
                order_id=order.id,
                from_status=prev,
                to_status=to_status,
                reason=reason,
            )
        )

    def _compensate_release_inventory(
        self, inventory_client: ResilientHttpClient, order_id: str
    ) -> None:
        try:
            inventory_client.request(
                "POST",
                "/api/v1/inventory/release",
                json={"order_id": order_id},
                idempotency_key=f"release-{order_id}",
            )
        except Exception as exc:
            logger.error("Compensation inventory release failed for %s: %s", order_id, exc)

    def _enqueue_notification(
        self, db: Session, order: Order, subject: str, body: str
    ) -> None:
        db.add(
            create_outbox_record(
                OutboxEvent,
                source_service="order-service",
                aggregate_type="Order",
                aggregate_id=order.id,
                event_type=EventType.NOTIFICATION_REQUESTED,
                payload={
                    "user_id": order.user_id,
                    "recipient_email": order.user_email,
                    "order_id": order.id,
                    "subject": subject,
                    "body": body,
                },
                correlation_id=order.correlation_id,
            )
        )

    def _dispatch_outbox(self, db: Session, publisher: EventPublisher | None) -> None:
        if publisher:
            try:
                dispatch_pending_outbox(db, OutboxEvent, publisher)
            except Exception:
                pass
