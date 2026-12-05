from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.dependencies import (
    get_current_user,
    get_read_db,
    get_write_db,
    require_service_token,
)
from app.schemas.notification import EventProcessResult, NotificationResponse
from app.services.notification_service import NotificationService
from shared.contracts import PaginatedResponse
from shared.contracts.events import EventEnvelope
from shared.security import AuthenticatedUser

router = APIRouter(prefix="/notifications", tags=["Notifications"])
_service = NotificationService()


@router.get("", response_model=PaginatedResponse[NotificationResponse])
def list_notifications(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_read_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> PaginatedResponse[NotificationResponse]:
    return _service.list_notifications(db, current_user, page=page, page_size=page_size)


@router.get("/{notification_id}", response_model=NotificationResponse)
def get_notification(
    notification_id: str,
    db: Session = Depends(get_read_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> NotificationResponse:
    return NotificationResponse.model_validate(
        _service.get_notification(db, notification_id, current_user)
    )


@router.post("/internal/send", response_model=EventProcessResult)
def process_event_internal(
    envelope: EventEnvelope,
    db: Session = Depends(get_write_db),
    _svc: str = Depends(require_service_token),
) -> EventProcessResult:
    return _service.process_event(db, envelope)
