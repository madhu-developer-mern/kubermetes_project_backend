import json
import logging
import threading
from collections.abc import Callable

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.services.notification_service import NotificationService
from shared.contracts.events import EventEnvelope, TopicName

logger = logging.getLogger(__name__)


class NotificationKafkaConsumer:
    """Background Kafka consumer polling domain topics and deduplicating by event_id."""

    def __init__(self, session_factory: Callable[[], Session]) -> None:
        self.session_factory = session_factory
        self.service = NotificationService()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        settings = get_settings()
        if not settings.KAFKA_ENABLED:
            return
        self._thread = threading.Thread(target=self._run, daemon=True, name="kafka-consumer")
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=3)

    def _run(self) -> None:
        settings = get_settings()
        try:
            from kafka import KafkaConsumer  # type: ignore[import-not-found]
        except ImportError:
            logger.warning("kafka-python not installed; notification consumer disabled.")
            return

        servers = [s.strip() for s in settings.KAFKA_BOOTSTRAP_SERVERS.split(",") if s.strip()]
        topics = [
            TopicName.ORDERS.value,
            TopicName.PAYMENTS.value,
            TopicName.INVENTORY.value,
            TopicName.NOTIFICATIONS.value,
        ]
        try:
            consumer = KafkaConsumer(
                *topics,
                bootstrap_servers=servers,
                group_id=settings.KAFKA_CONSUMER_GROUP,
                auto_offset_reset="earliest",
                enable_auto_commit=True,
                value_deserializer=lambda m: json.loads(m.decode("utf-8")),
                consumer_timeout_ms=1000,
            )
        except Exception as exc:
            logger.warning("Kafka consumer connection failed (%s); continuing in HTTP mode.", exc)
            return

        try:
            while not self._stop_event.is_set():
                for msg in consumer:
                    if self._stop_event.is_set():
                        break
                    try:
                        envelope = EventEnvelope(**msg.value)
                        db = self.session_factory()
                        try:
                            self.service.process_event(db, envelope, settings.KAFKA_CONSUMER_GROUP)
                        finally:
                            db.close()
                    except Exception as exc:
                        logger.error("Failed processing Kafka message: %s", exc)
        finally:
            consumer.close()
