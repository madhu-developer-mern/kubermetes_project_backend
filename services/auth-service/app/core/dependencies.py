from app.core.config import get_settings
from shared.contracts.db import DatabaseManager
from shared.contracts.http_client import ResilientHttpClient
from shared.security import make_auth_dependencies

settings = get_settings()
db_manager = DatabaseManager(settings.DATABASE_PRIMARY_URL, settings.DATABASE_REPLICA_URL)

get_write_db = db_manager.get_write_db
get_read_db = db_manager.get_read_db

_auth = make_auth_dependencies(
    secret_getter=lambda: get_settings().JWT_SECRET_KEY,
    algorithm_getter=lambda: get_settings().JWT_ALGORITHM,
    service_token_getter=lambda: get_settings().INTERNAL_SERVICE_TOKEN,
)
get_current_user = _auth["get_current_user"]
require_admin = _auth["require_admin"]


def get_user_service_client() -> ResilientHttpClient:
    s = get_settings()
    return ResilientHttpClient(
        s.USER_SERVICE_URL,
        timeout_seconds=s.HTTP_TIMEOUT_SECONDS,
        max_retries=1,
        service_token=s.INTERNAL_SERVICE_TOKEN,
    )
