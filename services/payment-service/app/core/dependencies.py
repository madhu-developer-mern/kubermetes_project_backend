import hmac

from fastapi import Depends, Header
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import get_settings
from shared.contracts.db import DatabaseManager
from shared.contracts.errors import UnauthorizedError
from shared.contracts.kafka import EventPublisher, KafkaEventPublisher
from shared.security import AuthenticatedUser, decode_jwt_token, make_auth_dependencies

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
get_current_user = _auth["get_current_user"]
_bearer = HTTPBearer(auto_error=False)


def get_actor_or_service(
    x_service_token: str | None = Header(default=None, alias="X-Service-Token"),
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> AuthenticatedUser | None:
    expected = get_settings().INTERNAL_SERVICE_TOKEN
    if expected and x_service_token and hmac.compare_digest(x_service_token, expected):
        return None
    if credentials is not None and credentials.scheme.lower() == "bearer":
        payload = decode_jwt_token(
            credentials.credentials,
            secret_key=get_settings().JWT_SECRET_KEY,
            algorithm=get_settings().JWT_ALGORITHM,
            expected_type="access",
        )
        return AuthenticatedUser(id=payload.sub, email=payload.email, role=payload.role)
    raise UnauthorizedError("Missing bearer token or internal service token")


def get_event_publisher() -> EventPublisher:
    return event_publisher
