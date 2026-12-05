from fastapi import APIRouter, Depends, status

from app.core.dependencies import (
    get_cart_store,
    get_current_user,
    get_inventory_client,
    get_product_client,
    require_service_token,
)
from app.repositories.cart_store import CartStore
from app.schemas.cart import AddCartItemRequest, CartResponse, UpdateCartItemRequest
from app.services.cart_service import CartService
from shared.contracts.http_client import ResilientHttpClient
from shared.security import AuthenticatedUser

router = APIRouter(prefix="/cart", tags=["Shopping Cart"])
_service = CartService()


@router.get("", response_model=CartResponse)
def get_cart(
    store: CartStore = Depends(get_cart_store),
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> CartResponse:
    return _service.get_cart(store, current_user.id)


@router.post("/items", response_model=CartResponse)
def add_item(
    payload: AddCartItemRequest,
    store: CartStore = Depends(get_cart_store),
    current_user: AuthenticatedUser = Depends(get_current_user),
    product_client: ResilientHttpClient = Depends(get_product_client),
    inventory_client: ResilientHttpClient = Depends(get_inventory_client),
) -> CartResponse:
    return _service.add_item(
        store,
        current_user.id,
        payload.product_id,
        payload.quantity,
        product_client,
        inventory_client,
    )


@router.put("/items/{product_id}", response_model=CartResponse)
def update_item(
    product_id: str,
    payload: UpdateCartItemRequest,
    store: CartStore = Depends(get_cart_store),
    current_user: AuthenticatedUser = Depends(get_current_user),
    product_client: ResilientHttpClient = Depends(get_product_client),
    inventory_client: ResilientHttpClient = Depends(get_inventory_client),
) -> CartResponse:
    return _service.update_item(
        store,
        current_user.id,
        product_id,
        payload.quantity,
        product_client,
        inventory_client,
    )


@router.delete("/items/{product_id}", response_model=CartResponse)
def remove_item(
    product_id: str,
    store: CartStore = Depends(get_cart_store),
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> CartResponse:
    return _service.remove_item(store, current_user.id, product_id)


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
def clear_cart(
    store: CartStore = Depends(get_cart_store),
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> None:
    _service.clear_cart(store, current_user.id)


@router.delete("/internal/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def clear_cart_internal(
    user_id: str,
    store: CartStore = Depends(get_cart_store),
    _svc: str = Depends(require_service_token),
) -> None:
    _service.clear_cart(store, user_id)
