from fastapi import APIRouter, Depends, Header, Query, status
from sqlalchemy.orm import Session

from app.core.dependencies import (
    get_cart_client,
    get_current_user,
    get_event_publisher,
    get_inventory_client,
    get_payment_client,
    get_product_client,
    get_read_db,
    get_write_db,
    require_admin,
)
from app.schemas.order import (
    AdminStatusUpdateRequest,
    CancelOrderRequest,
    CreateOrderRequest,
    OrderResponse,
)
from app.services.order_service import OrderService
from shared.contracts import PaginatedResponse
from shared.contracts.http_client import ResilientHttpClient
from shared.contracts.kafka import EventPublisher
from shared.security import AuthenticatedUser

router = APIRouter(prefix="/orders", tags=["Orders"])
_service = OrderService()


@router.post("", response_model=OrderResponse, status_code=status.HTTP_201_CREATED)
def create_order(
    payload: CreateOrderRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    db: Session = Depends(get_write_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
    product_client: ResilientHttpClient = Depends(get_product_client),
    inventory_client: ResilientHttpClient = Depends(get_inventory_client),
    payment_client: ResilientHttpClient = Depends(get_payment_client),
    cart_client: ResilientHttpClient = Depends(get_cart_client),
    publisher: EventPublisher = Depends(get_event_publisher),
) -> OrderResponse:
    order = _service.create_order(
        db,
        current_user,
        payload,
        header_idempotency_key=idempotency_key,
        product_client=product_client,
        inventory_client=inventory_client,
        payment_client=payment_client,
        cart_client=cart_client,
        publisher=publisher,
    )
    return OrderResponse.model_validate(order)


@router.get("", response_model=PaginatedResponse[OrderResponse])
def list_my_orders(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_read_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> PaginatedResponse[OrderResponse]:
    return _service.list_orders(db, current_user, page=page, page_size=page_size)


@router.get("/admin/all", response_model=PaginatedResponse[OrderResponse])
def list_all_orders(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_read_db),
    _admin: AuthenticatedUser = Depends(require_admin),
) -> PaginatedResponse[OrderResponse]:
    return _service.list_all_orders(db, page=page, page_size=page_size)


@router.patch("/admin/{order_id}/status", response_model=OrderResponse)
def admin_update_status(
    order_id: str,
    payload: AdminStatusUpdateRequest,
    db: Session = Depends(get_write_db),
    _admin: AuthenticatedUser = Depends(require_admin),
    inventory_client: ResilientHttpClient = Depends(get_inventory_client),
    payment_client: ResilientHttpClient = Depends(get_payment_client),
    publisher: EventPublisher = Depends(get_event_publisher),
) -> OrderResponse:
    return OrderResponse.model_validate(
        _service.admin_update_status(
            db,
            order_id,
            payload,
            inventory_client=inventory_client,
            payment_client=payment_client,
            publisher=publisher,
        )
    )


@router.get("/{order_id}", response_model=OrderResponse)
def get_order(
    order_id: str,
    db: Session = Depends(get_read_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> OrderResponse:
    return OrderResponse.model_validate(_service.get_order(db, order_id, current_user))


@router.post("/{order_id}/cancel", response_model=OrderResponse)
def cancel_order(
    order_id: str,
    payload: CancelOrderRequest = CancelOrderRequest(),
    db: Session = Depends(get_write_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
    inventory_client: ResilientHttpClient = Depends(get_inventory_client),
    payment_client: ResilientHttpClient = Depends(get_payment_client),
    publisher: EventPublisher = Depends(get_event_publisher),
) -> OrderResponse:
    return OrderResponse.model_validate(
        _service.cancel_order(
            db,
            order_id,
            current_user,
            payload.reason,
            inventory_client=inventory_client,
            payment_client=payment_client,
            publisher=publisher,
        )
    )
