from datetime import timedelta

import httpx
import pytest
from fastapi.testclient import TestClient

import app  # noqa: F401
from app.core.config import get_settings
from app.core.dependencies import get_cart_store, get_inventory_client, get_product_client
from app.main import create_app
from app.repositories.cart_store import InMemoryCartStore
from shared.contracts.http_client import ResilientHttpClient
from shared.security import create_jwt_token


@pytest.fixture()
def memory_store():
    return InMemoryCartStore()


@pytest.fixture()
def client(memory_store, monkeypatch):
    from app.core import dependencies

    monkeypatch.setattr(dependencies, "cart_store", memory_store)
    application = create_app()
    application.dependency_overrides[get_cart_store] = lambda: memory_store

    def prod_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/p1"):
            return httpx.Response(
                200,
                json={
                    "id": "p1",
                    "sku": "SKU-1",
                    "name": "Keyboard",
                    "price": "50.00",
                    "currency": "USD",
                    "is_available": True,
                },
            )
        return httpx.Response(404, json={"error": {"message": "Not found"}})

    def inv_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/p1"):
            return httpx.Response(200, json={"product_id": "p1", "available_quantity": 3})
        return httpx.Response(404, json={"error": {"message": "Not found"}})

    application.dependency_overrides[get_product_client] = lambda: ResilientHttpClient(
        "http://product-service", transport=httpx.MockTransport(prod_handler), max_retries=0
    )
    application.dependency_overrides[get_inventory_client] = lambda: ResilientHttpClient(
        "http://inventory-service", transport=httpx.MockTransport(inv_handler), max_retries=0
    )

    with TestClient(application) as c:
        yield c


def customer_headers(user_id: str = "cust-1") -> dict[str, str]:
    settings = get_settings()
    token, _, _ = create_jwt_token(
        subject=user_id,
        email="cust@example.com",
        role="customer",
        token_type="access",
        secret_key=settings.JWT_SECRET_KEY,
        expires_delta=timedelta(minutes=15),
    )
    return {"Authorization": f"Bearer {token}"}
