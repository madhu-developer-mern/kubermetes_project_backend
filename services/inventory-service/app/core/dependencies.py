from app.core.config import get_settings
from shared.contracts.db import DatabaseManager
from shared.contracts.kafka import EventPublisher, KafkaEventPublisher
from shared.security import make_auth_dependencies

settings = get_settings()
db_manager = DatabaseManager(settings.DATABASE_PRIMARY_URL, settings.DATABASE_REPLICA_URL)
event_publisher: EventPublisher = KafkaEventPublisher(
    settings.KAFKA_BOOTSTRAP_SERVERS, enabled=settings.KAFKA_ENABLED
)

get_write_db = db_manager.get_write_db
get_read_db = db_manager.get_read_db

_auth = make_auth_dependencies(
    secret_getter=lambda: get_settings().JWT_SECRET_KEY,
    algorithm_getter=lambda: get_settings().JWT_ALGORITHM,
    service_token_getter=lambda: get_settings().INTERNAL_SERVICE_TOKEN,
)
require_admin = _auth["require_admin"]
require_service_or_admin = _auth["require_service_or_admin"]


def get_event_publisher() -> EventPublisher:
    return event_publisher
