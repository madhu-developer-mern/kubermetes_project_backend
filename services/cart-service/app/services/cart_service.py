from decimal import Decimal

from app.core.config import get_settings
from app.repositories.cart_store import CartStore
from app.schemas.cart import CartItemResponse, CartResponse
from shared.contracts import ConflictError, NotFoundError, ServiceUnavailableError
from shared.contracts.http_client import ResilientHttpClient


class CartService:
    def _validate_product_and_stock(
        self,
        product_id: str,
        required_qty: int,
        product_client: ResilientHttpClient,
        inventory_client: ResilientHttpClient,
    ) -> dict:
        try:
            prod_resp = product_client.request("GET", f"/api/v1/products/{product_id}")
        except Exception as exc:
            raise ServiceUnavailableError("Product Service unavailable") from exc

        if prod_resp.status_code == 404:
            raise NotFoundError("Product not found")
        if prod_resp.status_code >= 400:
            raise ServiceUnavailableError("Unable to verify product")

        product = prod_resp.json()
        if not product.get("is_available", False):
            raise ConflictError("Product is currently unavailable")

        try:
            inv_resp = inventory_client.request("GET", f"/api/v1/inventory/{product_id}")
        except Exception as exc:
            raise ServiceUnavailableError("Inventory Service unavailable") from exc

        if inv_resp.status_code == 404:
            raise ConflictError("Product has no available inventory")
        if inv_resp.status_code >= 400:
            raise ServiceUnavailableError("Unable to verify inventory")

        stock = inv_resp.json()
        available = int(stock.get("available_quantity", 0))
        if available < required_qty:
            raise ConflictError(f"Only {available} unit(s) available in stock")

        return product

    def _build_response(self, user_id: str, raw_cart: dict | None) -> CartResponse:
        items_dict = (raw_cart or {}).get("items", {})
        items: list[CartItemResponse] = []
        total_items = 0
        total_amount = Decimal("0.00")
        currency = (raw_cart or {}).get("currency", "USD")

        for item in items_dict.values():
            unit_price = Decimal(str(item["unit_price"]))
            qty = int(item["quantity"])
            subtotal = (unit_price * qty).quantize(Decimal("0.01"))
            items.append(
                CartItemResponse(
                    product_id=item["product_id"],
                    sku=item["sku"],
                    product_name=item["product_name"],
                    unit_price=unit_price,
                    quantity=qty,
                    subtotal=subtotal,
                    image_url=item.get("image_url"),
                )
            )
            total_items += qty
            total_amount += subtotal

        return CartResponse(
            user_id=user_id,
            items=items,
            total_items=total_items,
            total_amount=total_amount.quantize(Decimal("0.01")),
            currency=currency,
        )

    def get_cart(self, store: CartStore, user_id: str) -> CartResponse:
        return self._build_response(user_id, store.get_cart(user_id))

    def add_item(
        self,
        store: CartStore,
        user_id: str,
        product_id: str,
        quantity: int,
        product_client: ResilientHttpClient,
        inventory_client: ResilientHttpClient,
    ) -> CartResponse:
        raw = store.get_cart(user_id) or {"currency": "USD", "items": {}}
        existing_qty = int(raw["items"].get(product_id, {}).get("quantity", 0))
        new_qty = existing_qty + quantity

        product = self._validate_product_and_stock(
            product_id, new_qty, product_client, inventory_client
        )
        raw["currency"] = product.get("currency", "USD")
        raw["items"][product_id] = {
            "product_id": product["id"],
            "sku": product["sku"],
            "product_name": product["name"],
            "unit_price": str(product["price"]),
            "quantity": new_qty,
            "image_url": product.get("image_url"),
        }
        store.save_cart(user_id, raw, get_settings().CART_TTL_SECONDS)
        return self._build_response(user_id, raw)

    def update_item(
        self,
        store: CartStore,
        user_id: str,
        product_id: str,
        quantity: int,
        product_client: ResilientHttpClient,
        inventory_client: ResilientHttpClient,
    ) -> CartResponse:
        raw = store.get_cart(user_id) or {"currency": "USD", "items": {}}
        if product_id not in raw["items"]:
            raise NotFoundError("Item not in cart")

        if quantity == 0:
            raw["items"].pop(product_id, None)
        else:
            product = self._validate_product_and_stock(
                product_id, quantity, product_client, inventory_client
            )
            raw["items"][product_id]["quantity"] = quantity
            raw["items"][product_id]["unit_price"] = str(product["price"])
            raw["items"][product_id]["product_name"] = product["name"]

        store.save_cart(user_id, raw, get_settings().CART_TTL_SECONDS)
        return self._build_response(user_id, raw)

    def remove_item(self, store: CartStore, user_id: str, product_id: str) -> CartResponse:
        raw = store.get_cart(user_id) or {"currency": "USD", "items": {}}
        raw["items"].pop(product_id, None)
        store.save_cart(user_id, raw, get_settings().CART_TTL_SECONDS)
        return self._build_response(user_id, raw)

    def clear_cart(self, store: CartStore, user_id: str) -> None:
        store.delete_cart(user_id)
