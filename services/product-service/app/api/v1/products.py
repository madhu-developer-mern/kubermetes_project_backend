from decimal import Decimal

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.dependencies import get_read_db, get_write_db, require_admin
from app.schemas.product import (
    CategoryCreate,
    CategoryResponse,
    ProductCreate,
    ProductResponse,
    ProductUpdate,
)
from app.services.product_service import ProductService
from shared.contracts import PaginatedResponse
from shared.security import AuthenticatedUser

router = APIRouter(tags=["Products & Categories"])
_service = ProductService()


@router.get("/categories", response_model=list[CategoryResponse])
def list_categories(db: Session = Depends(get_read_db)) -> list[CategoryResponse]:
    return [CategoryResponse.model_validate(c) for c in _service.list_categories(db)]


@router.post("/categories", response_model=CategoryResponse, status_code=status.HTTP_201_CREATED)
def create_category(
    payload: CategoryCreate,
    db: Session = Depends(get_write_db),
    _admin: AuthenticatedUser = Depends(require_admin),
) -> CategoryResponse:
    return CategoryResponse.model_validate(_service.create_category(db, payload))


@router.get("/products", response_model=PaginatedResponse[ProductResponse])
def list_products(
    q: str | None = Query(default=None),
    category_id: str | None = Query(default=None),
    min_price: Decimal | None = Query(default=None, ge=0),
    max_price: Decimal | None = Query(default=None, ge=0),
    is_available: bool | None = Query(default=None),
    sort: str = Query(default="newest", pattern="^(newest|price_asc|price_desc|name_asc)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=12, ge=1, le=100),
    db: Session = Depends(get_read_db),
) -> PaginatedResponse[ProductResponse]:
    return _service.list_products(
        db,
        q=q,
        category_id=category_id,
        min_price=min_price,
        max_price=max_price,
        is_available=is_available,
        sort=sort,
        page=page,
        page_size=page_size,
    )


@router.get("/products/{product_id}", response_model=ProductResponse)
def get_product(product_id: str, db: Session = Depends(get_read_db)) -> ProductResponse:
    return ProductResponse.model_validate(_service.get_product(db, product_id))


@router.post("/products", response_model=ProductResponse, status_code=status.HTTP_201_CREATED)
def create_product(
    payload: ProductCreate,
    db: Session = Depends(get_write_db),
    _admin: AuthenticatedUser = Depends(require_admin),
) -> ProductResponse:
    return ProductResponse.model_validate(_service.create_product(db, payload))


@router.put("/products/{product_id}", response_model=ProductResponse)
def update_product(
    product_id: str,
    payload: ProductUpdate,
    db: Session = Depends(get_write_db),
    _admin: AuthenticatedUser = Depends(require_admin),
) -> ProductResponse:
    return ProductResponse.model_validate(_service.update_product(db, product_id, payload))


@router.delete("/products/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_product(
    product_id: str,
    db: Session = Depends(get_write_db),
    _admin: AuthenticatedUser = Depends(require_admin),
) -> None:
    _service.delete_product(db, product_id)
