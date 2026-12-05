from app.core.config import get_settings
from app.repositories.cart_store import CartStore, RedisCartStore
from shared.contracts.http_client import ResilientHttpClient
from shared.security import make_auth_dependencies

settings = get_settings()
cart_store: CartStore = RedisCartStore(settings.REDIS_URL)

_auth = make_auth_dependencies(
    secret_getter=lambda: get_settings().JWT_SECRET_KEY,
    algorithm_getter=lambda: get_settings().JWT_ALGORITHM,
    service_token_getter=lambda: get_settings().INTERNAL_SERVICE_TOKEN,
)
get_current_user = _auth["get_current_user"]
require_service_token = _auth["require_service_token"]


def get_cart_store() -> CartStore:
    return cart_store


def get_product_client() -> ResilientHttpClient:
    s = get_settings()
    return ResilientHttpClient(
        s.PRODUCT_SERVICE_URL,
        timeout_seconds=s.HTTP_TIMEOUT_SECONDS,
        service_token=s.INTERNAL_SERVICE_TOKEN,
    )


def get_inventory_client() -> ResilientHttpClient:
    s = get_settings()
    return ResilientHttpClient(
        s.INVENTORY_SERVICE_URL,
        timeout_seconds=s.HTTP_TIMEOUT_SECONDS,
        service_token=s.INTERNAL_SERVICE_TOKEN,
    )
