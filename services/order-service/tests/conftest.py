from datetime import timedelta

import httpx
import pytest
from fastapi.testclient import TestClient

import app  # noqa: F401
from app.core.config import get_settings
from app.core.dependencies import (
    get_cart_client,
    get_event_publisher,
    get_inventory_client,
    get_payment_client,
    get_product_client,
    get_read_db,
    get_write_db,
)
from app.main import create_app
from app.models.order import Base
from shared.contracts.db import DatabaseManager
from shared.contracts.http_client import ResilientHttpClient
from shared.contracts.kafka import InMemoryEventPublisher
from shared.security import create_jwt_token


@pytest.fixture()
def test_db():
    manager = DatabaseManager("sqlite:///:memory:")
    Base.metadata.create_all(bind=manager.primary_engine)
    yield manager
    Base.metadata.drop_all(bind=manager.primary_engine)
    manager.dispose()


@pytest.fixture()
def publisher():
    return InMemoryEventPublisher()


@pytest.fixture()
def call_log():
    return {"inv_calls": [], "pay_calls": [], "cart_cleared": False}


@pytest.fixture()
def client(test_db, publisher, call_log, monkeypatch):
    from app.core import dependencies

    monkeypatch.setattr(dependencies, "db_manager", test_db)
    application = create_app()
    application.dependency_overrides[get_write_db] = test_db.get_write_db
    application.dependency_overrides[get_read_db] = test_db.get_read_db
    application.dependency_overrides[get_event_publisher] = lambda: publisher

    def prod_handler(req: httpx.Request) -> httpx.Response:
        if req.url.path.endswith("/p1"):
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

    def inv_handler(req: httpx.Request) -> httpx.Response:
        call_log["inv_calls"].append(req.url.path)
        return httpx.Response(200, json={"order_id": "x", "status": "OK", "reservations": []})

    def pay_handler(req: httpx.Request) -> httpx.Response:
        import json as _json

        call_log["pay_calls"].append(req.url.path)
        if req.url.path.endswith("/refund"):
            return httpx.Response(200, json={"id": "pay-1", "status": "REFUNDED"})
        body = _json.loads(req.content.decode())
        if body.get("simulate_failure"):
            return httpx.Response(
                200,
                json={
                    "id": "pay-fail-1",
                    "status": "FAILED",
                    "failure_reason": "Simulated card decline",
                },
            )
        return httpx.Response(200, json={"id": "pay-ok-1", "status": "COMPLETED"})

    def cart_handler(_req: httpx.Request) -> httpx.Response:
        call_log["cart_cleared"] = True
        return httpx.Response(204)

    application.dependency_overrides[get_product_client] = lambda: ResilientHttpClient(
        "http://product", transport=httpx.MockTransport(prod_handler), max_retries=0
    )
    application.dependency_overrides[get_inventory_client] = lambda: ResilientHttpClient(
        "http://inventory", transport=httpx.MockTransport(inv_handler), max_retries=0
    )
    application.dependency_overrides[get_payment_client] = lambda: ResilientHttpClient(
        "http://payment", transport=httpx.MockTransport(pay_handler), max_retries=0
    )
    application.dependency_overrides[get_cart_client] = lambda: ResilientHttpClient(
        "http://cart", transport=httpx.MockTransport(cart_handler), max_retries=0
    )

    with TestClient(application) as c:
        yield c


def user_headers(user_id: str = "cust-1", role: str = "customer") -> dict[str, str]:
    settings = get_settings()
    token, _, _ = create_jwt_token(
        subject=user_id,
        email=f"{user_id}@example.com",
        role=role,
        token_type="access",
        secret_key=settings.JWT_SECRET_KEY,
        expires_delta=timedelta(minutes=15),
    )
    return {"Authorization": f"Bearer {token}"}
