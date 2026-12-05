from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ProcessPaymentRequest(BaseModel):
    order_id: str = Field(min_length=1, max_length=36)
    user_id: str | None = Field(default=None, max_length=36)
    amount: Decimal = Field(gt=0)
    currency: str = Field(default="USD", min_length=3, max_length=3)
    payment_method: Literal["card_sim", "upi_sim", "wallet_sim"] = "card_sim"
    simulate_failure: bool = False
    idempotency_key: str | None = Field(default=None, max_length=128)


class PaymentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    order_id: str
    user_id: str
    amount: Decimal
    currency: str
    status: str
    payment_method: str
    simulate_failure: bool
    failure_reason: str | None
    transaction_ref: str
    created_at: datetime
    updated_at: datetime
