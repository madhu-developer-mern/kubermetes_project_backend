"""Kafka producer adapter and transactional outbox relay helpers."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any, Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from shared.contracts.events import EVENT_TOPIC_MAP, EventEnvelope

logger = logging.getLogger(__name__)


class EventPublisher(Protocol):
    """Port for publishing domain event envelopes."""

    def publish(self, topic: str, key: str, envelope: EventEnvelope) -> None: ...


class InMemoryEventPublisher:
    """In-memory publisher for unit and integration tests."""

    def __init__(self) -> None:
        self.published: list[tuple[str, str, EventEnvelope]] = []

    def publish(self, topic: str, key: str, envelope: EventEnvelope) -> None:
        self.published.append((topic, key, envelope))


class KafkaEventPublisher:
    """Kafka adapter using kafka-python when available, degrading gracefully when disabled."""

    def __init__(self, bootstrap_servers: str, *, enabled: bool = True) -> None:
        self.bootstrap_servers = bootstrap_servers
        self.enabled = enabled
        self._producer: Any = None

    def _get_producer(self) -> Any:
        if not self.enabled:
            return None
        if self._producer is not None:
            return self._producer
        try:
            from kafka import KafkaProducer  # type: ignore[import-not-found]
        except ImportError:
            logger.warning("kafka-python is not installed; Kafka publishing is skipped.")
            return None

        servers = [s.strip() for s in self.bootstrap_servers.split(",") if s.strip()]
        self._producer = KafkaProducer(
            bootstrap_servers=servers,
            value_serializer=lambda v: json.dumps(v).encode("utf-8"),
            key_serializer=lambda k: k.encode("utf-8") if k else None,
            acks="all",
            retries=2,
            request_timeout_ms=3000,
            max_block_ms=3000,
        )
        return self._producer

    def publish(self, topic: str, key: str, envelope: EventEnvelope) -> None:
        producer = self._get_producer()
        if producer is None:
            raise RuntimeError("Kafka producer unavailable")
        future = producer.send(topic, key=key, value=envelope.model_dump(mode="json"))
        future.get(timeout=3)

    def close(self) -> None:
        if self._producer is not None:
            self._producer.close()
            self._producer = None


def create_outbox_record(
    outbox_model: type[Any],
    *,
    source_service: str,
    aggregate_type: str,
    aggregate_id: str,
    event_type: str,
    payload: dict[str, Any],
    correlation_id: str | None = None,
    topic: str | None = None,
) -> Any:
    """Instantiate an outbox ORM record wrapping an EventEnvelope."""
    resolved_topic = topic or EVENT_TOPIC_MAP.get(event_type, "ecommerce.events")
    envelope = EventEnvelope(
        event_type=event_type,
        source_service=source_service,
        correlation_id=correlation_id,
        aggregate_id=aggregate_id,
        payload=payload,
    )
    return outbox_model(
        id=envelope.event_id,
        aggregate_type=aggregate_type,
        aggregate_id=aggregate_id,
        event_type=event_type,
        topic=resolved_topic,
        payload=envelope.model_dump(mode="json"),
        correlation_id=correlation_id,
        status="PENDING",
    )


def dispatch_pending_outbox(
    db: Session,
    outbox_model: type[Any],
    publisher: EventPublisher,
    *,
    batch_size: int = 50,
    max_retries: int = 5,
) -> int:
    """Publish pending outbox rows and mark them PUBLISHED (or increment retry_count)."""
    stmt = (
        select(outbox_model)
        .where(outbox_model.status == "PENDING", outbox_model.retry_count < max_retries)
        .order_by(outbox_model.created_at.asc())
        .limit(batch_size)
    )
    rows = db.scalars(stmt).all()
    published_count = 0
    for row in rows:
        try:
            envelope = EventEnvelope(**row.payload)
            publisher.publish(row.topic, row.aggregate_id, envelope)
            row.status = "PUBLISHED"
            row.published_at = datetime.now(timezone.utc)
            row.last_error = None
            published_count += 1
        except Exception as exc:
            row.retry_count += 1
            row.last_error = str(exc)[:500]
            if row.retry_count >= max_retries:
                row.status = "FAILED"
    db.commit()
    return published_count
