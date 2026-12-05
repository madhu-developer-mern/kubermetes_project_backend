from decimal import Decimal

from pydantic import BaseModel, Field


class AddCartItemRequest(BaseModel):
    product_id: str = Field(min_length=1, max_length=64)
    quantity: int = Field(default=1, ge=1, le=100)


class UpdateCartItemRequest(BaseModel):
    quantity: int = Field(ge=0, le=100)


class CartItemResponse(BaseModel):
    product_id: str
    sku: str
    product_name: str
    unit_price: Decimal
    quantity: int
    subtotal: Decimal
    image_url: str | None = None


class CartResponse(BaseModel):
    user_id: str
    items: list[CartItemResponse]
    total_items: int
    total_amount: Decimal
    currency: str = "USD"
