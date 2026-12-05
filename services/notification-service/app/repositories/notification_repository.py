from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.notification import Notification, ProcessedEvent


class NotificationRepository:
    def is_event_processed(self, db: Session, event_id: str) -> bool:
        return db.scalar(select(ProcessedEvent).where(ProcessedEvent.event_id == event_id)) is not None

    def get_by_id(self, db: Session, notification_id: str) -> Notification | None:
        return db.scalar(select(Notification).where(Notification.id == notification_id))

    def list_notifications(
        self, db: Session, *, user_id: str | None = None, page: int = 1, page_size: int = 20
    ) -> tuple[list[Notification], int]:
        filters = []
        if user_id:
            filters.append(Notification.user_id == user_id)
        total = db.scalar(select(func.count(Notification.id)).where(*filters)) or 0
        stmt = (
            select(Notification)
            .where(*filters)
            .order_by(Notification.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return list(db.scalars(stmt).all()), total
