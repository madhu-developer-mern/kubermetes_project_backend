import uuid

from sqlalchemy.orm import Session

from app.models.payment import OutboxEvent, Payment
from app.repositories.payment_repository import PaymentRepository
from app.schemas.payment import PaymentResponse, ProcessPaymentRequest
from shared.contracts import ConflictError, ForbiddenError, NotFoundError, PaginatedResponse, ValidationError
from shared.contracts.events import EventType
from shared.contracts.kafka import EventPublisher, create_outbox_record, dispatch_pending_outbox
from shared.logging import get_correlation_id
from shared.security import AuthenticatedUser


class PaymentService:
    def __init__(self, repo: PaymentRepository | None = None) -> None:
        self.repo = repo or PaymentRepository()

    def process_payment(
        self,
        db: Session,
        data: ProcessPaymentRequest,
        *,
        actor: AuthenticatedUser | None,
        header_idempotency_key: str | None,
        publisher: EventPublisher | None = None,
    ) -> Payment:
        idem_key = header_idempotency_key or data.idempotency_key or f"pay-{data.order_id}"
        existing = self.repo.get_by_idempotency_key(db, idem_key)
        if existing:
            return existing

        user_id = actor.id if actor else (data.user_id or "")
        if not user_id:
            raise ValidationError("user_id is required when invoked as internal service")

        tx_ref = f"SIM-{uuid.uuid4().hex[:12].upper()}"
        status_val = "FAILED" if data.simulate_failure else "COMPLETED"
        failure_reason = "Simulated payment gateway decline" if data.simulate_failure else None

        payment = Payment(
            order_id=data.order_id,
            user_id=user_id,
            amount=data.amount,
            currency=data.currency.upper(),
            status=status_val,
            payment_method=data.payment_method,
            simulate_failure=data.simulate_failure,
            failure_reason=failure_reason,
            idempotency_key=idem_key,
            transaction_ref=tx_ref,
        )
        db.add(payment)
        db.flush()

        event_type = EventType.PAYMENT_FAILED if data.simulate_failure else EventType.PAYMENT_COMPLETED
        payload = {
            "payment_id": payment.id,
            "order_id": payment.order_id,
            "user_id": payment.user_id,
            "amount": str(payment.amount),
            "currency": payment.currency,
            "transaction_ref": payment.transaction_ref,
            "reason": failure_reason,
        }
        db.add(
            create_outbox_record(
                OutboxEvent,
                source_service="payment-service",
                aggregate_type="Payment",
                aggregate_id=payment.id,
                event_type=event_type,
                payload=payload,
                correlation_id=get_correlation_id() or None,
            )
        )
        db.commit()
        db.refresh(payment)

        if publisher:
            try:
                dispatch_pending_outbox(db, OutboxEvent, publisher)
            except Exception:
                pass
        return payment

    def get_payment(self, db: Session, payment_id: str, actor: AuthenticatedUser) -> Payment:
        payment = self.repo.get_by_id(db, payment_id)
        if not payment:
            raise NotFoundError("Payment not found")
        if payment.user_id != actor.id and not actor.is_admin:
            raise ForbiddenError("Cannot access another user's payment")
        return payment

    def get_by_order(self, db: Session, order_id: str, actor: AuthenticatedUser) -> Payment:
        payment = self.repo.get_by_order_id(db, order_id)
        if not payment:
            raise NotFoundError("Payment not found for order")
        if payment.user_id != actor.id and not actor.is_admin:
            raise ForbiddenError("Cannot access another user's payment")
        return payment

    def list_payments(
        self, db: Session, actor: AuthenticatedUser, page: int = 1, page_size: int = 20
    ) -> PaginatedResponse[PaymentResponse]:
        user_filter = None if actor.is_admin else actor.id
        items, total = self.repo.list_payments(
            db, user_id=user_filter, page=page, page_size=page_size
        )
        return PaginatedResponse.create(
            items=[PaymentResponse.model_validate(p) for p in items],
            total=total,
            page=page,
            page_size=page_size,
        )

    def refund_payment(
        self, db: Session, payment_id: str, actor: AuthenticatedUser | None
    ) -> Payment:
        payment = self.repo.get_by_id(db, payment_id)
        if not payment:
            raise NotFoundError("Payment not found")
        if actor is not None and payment.user_id != actor.id and not actor.is_admin:
            raise ForbiddenError("Cannot refund another user's payment")
        if payment.status == "REFUNDED":
            return payment
        if payment.status != "COMPLETED":
            raise ConflictError(f"Cannot refund payment in status {payment.status}")
        payment.status = "REFUNDED"
        db.add(payment)
        db.commit()
        db.refresh(payment)
        return payment
