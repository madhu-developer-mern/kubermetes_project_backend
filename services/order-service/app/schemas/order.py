from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class OrderItemInput(BaseModel):
    product_id: str = Field(min_length=1, max_length=36)
    quantity: int = Field(ge=1, le=100)


class ShippingAddressInput(BaseModel):
    recipient_name: str = Field(min_length=1, max_length=150)
    phone: str = Field(default="", max_length=32)
    line1: str = Field(min_length=2, max_length=255)
    line2: str | None = Field(default=None, max_length=255)
    city: str = Field(min_length=1, max_length=100)
    state: str = Field(default="", max_length=100)
    postal_code: str = Field(min_length=2, max_length=24)
    country: str = Field(default="US", max_length=64)


class CreateOrderRequest(BaseModel):
    items: list[OrderItemInput] = Field(min_length=1)
    shipping_address: ShippingAddressInput
    payment_method: Literal["card_sim", "upi_sim", "wallet_sim"] = "card_sim"
    simulate_payment_failure: bool = False
    idempotency_key: str | None = Field(default=None, max_length=128)


class CancelOrderRequest(BaseModel):
    reason: str | None = Field(default="Cancelled by customer", max_length=500)


class AdminStatusUpdateRequest(BaseModel):
    status: Literal[
        "PENDING", "INVENTORY_RESERVED", "PAYMENT_PENDING", "CONFIRMED", "CANCELLED", "FAILED"
    ]
    reason: str | None = Field(default=None, max_length=500)


class OrderItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    product_id: str
    product_name: str
    sku: str
    unit_price: Decimal
    quantity: int
    subtotal: Decimal


class OrderStatusHistoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    from_status: str | None
    to_status: str
    reason: str | None
    created_at: datetime


class OrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    order_number: str
    user_id: str
    user_email: str
    status: str
    total_amount: Decimal
    currency: str
    shipping_address_snapshot: dict
    payment_id: str | None
    cancellation_reason: str | None
    created_at: datetime
    updated_at: datetime
    items: list[OrderItemResponse] = []
    status_history: list[OrderStatusHistoryResponse] = []
