from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.dependencies import (
    get_event_publisher,
    get_read_db,
    get_write_db,
    require_admin,
    require_service_or_admin,
)
from app.schemas.inventory import (
    InventoryResponse,
    OrderStockActionRequest,
    ReserveStockRequest,
    ReserveStockResponse,
    StockUpsertRequest,
)
from app.services.inventory_service import InventoryService
from shared.contracts import PaginatedResponse
from shared.contracts.kafka import EventPublisher
from shared.security import AuthenticatedUser

router = APIRouter(prefix="/inventory", tags=["Inventory"])
_service = InventoryService()


@router.get("", response_model=PaginatedResponse[InventoryResponse])
def list_inventory(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_read_db),
    _admin: AuthenticatedUser = Depends(require_admin),
) -> PaginatedResponse[InventoryResponse]:
    return _service.list_inventory(db, page=page, page_size=page_size)


@router.get("/{product_id}", response_model=InventoryResponse)
def get_stock(product_id: str, db: Session = Depends(get_read_db)) -> InventoryResponse:
    return InventoryResponse.model_validate(_service.get_stock(db, product_id))


@router.put("/{product_id}", response_model=InventoryResponse)
def upsert_stock(
    product_id: str,
    payload: StockUpsertRequest,
    db: Session = Depends(get_write_db),
    _admin: AuthenticatedUser = Depends(require_admin),
) -> InventoryResponse:
    return InventoryResponse.model_validate(_service.upsert_stock(db, product_id, payload))


@router.post("/reserve", response_model=ReserveStockResponse)
def reserve_stock(
    payload: ReserveStockRequest,
    db: Session = Depends(get_write_db),
    publisher: EventPublisher = Depends(get_event_publisher),
    _auth: AuthenticatedUser | None = Depends(require_service_or_admin),
) -> ReserveStockResponse:
    return _service.reserve_stock(db, payload, publisher=publisher)


@router.post("/release", response_model=ReserveStockResponse)
def release_stock(
    payload: OrderStockActionRequest,
    db: Session = Depends(get_write_db),
    _auth: AuthenticatedUser | None = Depends(require_service_or_admin),
) -> ReserveStockResponse:
    return _service.release_stock(db, payload)


@router.post("/confirm", response_model=ReserveStockResponse)
def confirm_stock(
    payload: OrderStockActionRequest,
    db: Session = Depends(get_write_db),
    _auth: AuthenticatedUser | None = Depends(require_service_or_admin),
) -> ReserveStockResponse:
    return _service.confirm_stock(db, payload)
