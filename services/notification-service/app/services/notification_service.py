import logging

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.notification import Notification, ProcessedEvent
from app.repositories.notification_repository import NotificationRepository
from app.schemas.notification import EventProcessResult, NotificationResponse
from shared.contracts import ForbiddenError, NotFoundError, PaginatedResponse
from shared.contracts.events import EventEnvelope, EventType
from shared.security import AuthenticatedUser

logger = logging.getLogger(__name__)


class NotificationService:
    def __init__(self, repo: NotificationRepository | None = None) -> None:
        self.repo = repo or NotificationRepository()

    def process_event(
        self, db: Session, envelope: EventEnvelope, consumer_group: str | None = None
    ) -> EventProcessResult:
        if self.repo.is_event_processed(db, envelope.event_id):
            return EventProcessResult(processed=False, duplicate=True, notification=None)

        user_id = str(envelope.payload.get("user_id") or "")
        if not user_id:
            db.add(
                ProcessedEvent(
                    event_id=envelope.event_id,
                    event_type=envelope.event_type,
                    consumer_group=consumer_group or get_settings().KAFKA_CONSUMER_GROUP,
                )
            )
            db.commit()
            return EventProcessResult(processed=True, duplicate=False, notification=None)

        recipient_email = (
            envelope.payload.get("recipient_email")
            or envelope.payload.get("user_email")
            or f"{user_id}@customers.local"
        )
        order_id = envelope.payload.get("order_id")
        subject, body = self._render_message(envelope)

        notification = Notification(
            user_id=user_id,
            recipient_email=recipient_email,
            order_id=order_id,
            event_id=envelope.event_id,
            event_type=envelope.event_type,
            channel="EMAIL",
            subject=subject,
            body=body,
            status="SENT",
            correlation_id=envelope.correlation_id,
        )
        processed = ProcessedEvent(
            event_id=envelope.event_id,
            event_type=envelope.event_type,
            consumer_group=consumer_group or get_settings().KAFKA_CONSUMER_GROUP,
        )
        try:
            db.add(processed)
            db.add(notification)
            db.commit()
            db.refresh(notification)
        except IntegrityError:
            db.rollback()
            return EventProcessResult(processed=False, duplicate=True, notification=None)

        logger.info(
            "Simulated email sent to %s | subject=%s | event_id=%s",
            recipient_email,
            subject,
            envelope.event_id,
        )
        return EventProcessResult(
            processed=True,
            duplicate=False,
            notification=NotificationResponse.model_validate(notification),
        )

    def _render_message(self, envelope: EventEnvelope) -> tuple[str, str]:
        p = envelope.payload
        order_ref = p.get("order_number") or p.get("order_id") or envelope.aggregate_id
        if envelope.event_type == EventType.NOTIFICATION_REQUESTED:
            return (
                str(p.get("subject") or f"Order Update: {order_ref}"),
                str(p.get("body") or "Your order status has been updated."),
            )
        if envelope.event_type == EventType.ORDER_CONFIRMED:
            return (
                f"Order Confirmed: {order_ref}",
                f"Your order {order_ref} for ${p.get('total_amount', '0.00')} has been confirmed.",
            )
        if envelope.event_type == EventType.ORDER_CANCELLED:
            return (
                f"Order Cancelled: {order_ref}",
                f"Your order {order_ref} was cancelled. Reason: {p.get('reason', 'N/A')}.",
            )
        if envelope.event_type == EventType.PAYMENT_COMPLETED:
            return (
                f"Payment Received for {order_ref}",
                f"Simulated payment {p.get('transaction_ref', '')} of ${p.get('amount', '0.00')} succeeded.",
            )
        if envelope.event_type == EventType.PAYMENT_FAILED:
            return (
                f"Payment Failed for {order_ref}",
                f"Your payment attempt failed: {p.get('reason', 'Declined')}.",
            )
        return (
            f"Order Notification ({envelope.event_type})",
            f"Update received for order {order_ref}.",
        )

    def list_notifications(
        self, db: Session, actor: AuthenticatedUser, page: int = 1, page_size: int = 20
    ) -> PaginatedResponse[NotificationResponse]:
        user_filter = None if actor.is_admin else actor.id
        items, total = self.repo.list_notifications(
            db, user_id=user_filter, page=page, page_size=page_size
        )
        return PaginatedResponse.create(
            items=[NotificationResponse.model_validate(n) for n in items],
            total=total,
            page=page,
            page_size=page_size,
        )

    def get_notification(
        self, db: Session, notification_id: str, actor: AuthenticatedUser
    ) -> Notification:
        item = self.repo.get_by_id(db, notification_id)
        if not item:
            raise NotFoundError("Notification not found")
        if item.user_id != actor.id and not actor.is_admin:
            raise ForbiddenError("Cannot access another user's notification")
        return item
