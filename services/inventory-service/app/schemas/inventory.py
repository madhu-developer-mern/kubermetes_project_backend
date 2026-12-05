from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class StockUpsertRequest(BaseModel):
    sku: str = Field(min_length=2, max_length=64)
    total_quantity: int = Field(ge=0)


class InventoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    product_id: str
    sku: str
    total_quantity: int
    reserved_quantity: int
    available_quantity: int
    version: int
    updated_at: datetime


class ReservationItemInput(BaseModel):
    product_id: str = Field(min_length=1, max_length=36)
    quantity: int = Field(ge=1, le=1000)


class ReserveStockRequest(BaseModel):
    order_id: str = Field(min_length=1, max_length=36)
    items: list[ReservationItemInput] = Field(min_length=1)
    idempotency_key: str | None = Field(default=None, max_length=128)


class OrderStockActionRequest(BaseModel):
    order_id: str = Field(min_length=1, max_length=36)


class ReservationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    order_id: str
    product_id: str
    quantity: int
    status: str


class ReserveStockResponse(BaseModel):
    order_id: str
    status: str
    reservations: list[ReservationResponse]
