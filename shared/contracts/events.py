"""Canonical Kafka event envelope and event type constants."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class TopicName(StrEnum):
    ORDERS = "ecommerce.orders"
    INVENTORY = "ecommerce.inventory"
    PAYMENTS = "ecommerce.payments"
    NOTIFICATIONS = "ecommerce.notifications"


class EventType(StrEnum):
    ORDER_CREATED = "OrderCreated"
    INVENTORY_RESERVED = "InventoryReserved"
    INVENTORY_RESERVATION_FAILED = "InventoryReservationFailed"
    PAYMENT_COMPLETED = "PaymentCompleted"
    PAYMENT_FAILED = "PaymentFailed"
    ORDER_CONFIRMED = "OrderConfirmed"
    ORDER_CANCELLED = "OrderCancelled"
    NOTIFICATION_REQUESTED = "NotificationRequested"


EVENT_TOPIC_MAP: dict[str, str] = {
    EventType.ORDER_CREATED: TopicName.ORDERS,
    EventType.ORDER_CONFIRMED: TopicName.ORDERS,
    EventType.ORDER_CANCELLED: TopicName.ORDERS,
    EventType.INVENTORY_RESERVED: TopicName.INVENTORY,
    EventType.INVENTORY_RESERVATION_FAILED: TopicName.INVENTORY,
    EventType.PAYMENT_COMPLETED: TopicName.PAYMENTS,
    EventType.PAYMENT_FAILED: TopicName.PAYMENTS,
    EventType.NOTIFICATION_REQUESTED: TopicName.NOTIFICATIONS,
}


class EventEnvelope(BaseModel):
    """Standard event schema published to Kafka via transactional outbox."""

    event_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    event_type: str
    event_version: str = "1.0"
    source_service: str
    correlation_id: str | None = None
    occurred_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    aggregate_id: str
    payload: dict[str, Any]
