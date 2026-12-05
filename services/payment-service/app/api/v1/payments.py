from fastapi import APIRouter, Depends, Header, Query
from sqlalchemy.orm import Session

from app.core.dependencies import (
    get_actor_or_service,
    get_current_user,
    get_event_publisher,
    get_read_db,
    get_write_db,
)
from app.schemas.payment import PaymentResponse, ProcessPaymentRequest
from app.services.payment_service import PaymentService
from shared.contracts import PaginatedResponse
from shared.contracts.kafka import EventPublisher
from shared.security import AuthenticatedUser

router = APIRouter(prefix="/payments", tags=["Simulated Payments"])
_service = PaymentService()


@router.post("/process", response_model=PaymentResponse)
def process_payment(
    payload: ProcessPaymentRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    db: Session = Depends(get_write_db),
    publisher: EventPublisher = Depends(get_event_publisher),
    actor: AuthenticatedUser | None = Depends(get_actor_or_service),
) -> PaymentResponse:
    payment = _service.process_payment(
        db,
        payload,
        actor=actor,
        header_idempotency_key=idempotency_key,
        publisher=publisher,
    )
    return PaymentResponse.model_validate(payment)


@router.get("", response_model=PaginatedResponse[PaymentResponse])
def list_payments(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_read_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> PaginatedResponse[PaymentResponse]:
    return _service.list_payments(db, current_user, page=page, page_size=page_size)


@router.get("/order/{order_id}", response_model=PaymentResponse)
def get_payment_by_order(
    order_id: str,
    db: Session = Depends(get_read_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> PaymentResponse:
    return PaymentResponse.model_validate(_service.get_by_order(db, order_id, current_user))


@router.get("/{payment_id}", response_model=PaymentResponse)
def get_payment(
    payment_id: str,
    db: Session = Depends(get_read_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> PaymentResponse:
    return PaymentResponse.model_validate(_service.get_payment(db, payment_id, current_user))


@router.post("/{payment_id}/refund", response_model=PaymentResponse)
def refund_payment(
    payment_id: str,
    db: Session = Depends(get_write_db),
    actor: AuthenticatedUser | None = Depends(get_actor_or_service),
) -> PaymentResponse:
    return PaymentResponse.model_validate(_service.refund_payment(db, payment_id, actor))
