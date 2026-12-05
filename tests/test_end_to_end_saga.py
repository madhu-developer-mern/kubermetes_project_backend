"""Cross-service integration test wiring real FastAPI microservices together in-process."""

import importlib.util
import sys
from pathlib import Path

import httpx
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from shared.contracts.db import DatabaseManager  # noqa: E402
from shared.contracts.http_client import ResilientHttpClient  # noqa: E402
from shared.contracts.kafka import InMemoryEventPublisher  # noqa: E402


def _load_service_module(service_dir: str, alias: str, model_module: str | None = None):
    service_path = REPO_ROOT / "services" / service_dir
    # Temporarily isolate 'app' package imports per service
    for key in list(sys.modules.keys()):
        if key == "app" or key.startswith("app."):
            del sys.modules[key]
    sys.path.insert(0, str(service_path))
    try:
        spec = importlib.util.spec_from_file_location(f"{alias}.main", service_path / "app" / "main.py")
        main_mod = importlib.util.module_from_spec(spec)
        assert spec and spec.loader
        spec.loader.exec_module(main_mod)
        deps_mod = sys.modules["app.core.dependencies"]
        base_cls = sys.modules[model_module].Base if model_module else None
        return main_mod, deps_mod, base_cls
    finally:
        sys.path.remove(str(service_path))


def _bridge_client(target_client: TestClient, base_url: str, service_token: str) -> ResilientHttpClient:
    def handler(req: httpx.Request) -> httpx.Response:
        resp = target_client.request(
            method=req.method,
            url=str(req.url.raw_path.decode()),
            content=req.content,
            headers=dict(req.headers),
        )
        return httpx.Response(resp.status_code, content=resp.content, headers=dict(resp.headers))

    return ResilientHttpClient(
        base_url, transport=httpx.MockTransport(handler), max_retries=0, service_token=service_token
    )


def test_cross_service_checkout_and_saga_compensation(tmp_path):
    # Boot isolated SQLite DBs for stateful services
    dbs = {}
    for name in ["auth", "user", "product", "inventory", "order", "payment", "notification"]:
        mgr = DatabaseManager(f"sqlite:///{tmp_path / f'{name}.db'}")
        dbs[name] = mgr

    # Load each service independently
    user_main, user_deps, user_base = _load_service_module("user-service", "user_svc", "app.models.user")
    user_base.metadata.create_all(bind=dbs["user"].primary_engine)
    user_app = user_main.create_app()
    user_app.dependency_overrides[user_deps.get_write_db] = dbs["user"].get_write_db
    user_app.dependency_overrides[user_deps.get_read_db] = dbs["user"].get_read_db
    user_tc = TestClient(user_app)

    auth_main, auth_deps, auth_base = _load_service_module("auth-service", "auth_svc", "app.models.auth")
    auth_base.metadata.create_all(bind=dbs["auth"].primary_engine)
    auth_app = auth_main.create_app()
    auth_app.dependency_overrides[auth_deps.get_write_db] = dbs["auth"].get_write_db
    auth_app.dependency_overrides[auth_deps.get_read_db] = dbs["auth"].get_read_db
    svc_tok = auth_deps.get_settings().INTERNAL_SERVICE_TOKEN
    auth_app.dependency_overrides[auth_deps.get_user_service_client] = lambda: _bridge_client(
        user_tc, "http://user", svc_tok
    )
    auth_tc = TestClient(auth_app)

    prod_main, prod_deps, prod_base = _load_service_module("product-service", "prod_svc", "app.models.product")
    prod_base.metadata.create_all(bind=dbs["product"].primary_engine)
    prod_app = prod_main.create_app()
    prod_app.dependency_overrides[prod_deps.get_write_db] = dbs["product"].get_write_db
    prod_app.dependency_overrides[prod_deps.get_read_db] = dbs["product"].get_read_db
    prod_tc = TestClient(prod_app)

    inv_main, inv_deps, inv_base = _load_service_module("inventory-service", "inv_svc", "app.models.inventory")
    inv_base.metadata.create_all(bind=dbs["inventory"].primary_engine)
    inv_pub = InMemoryEventPublisher()
    inv_app = inv_main.create_app()
    inv_app.dependency_overrides[inv_deps.get_write_db] = dbs["inventory"].get_write_db
    inv_app.dependency_overrides[inv_deps.get_read_db] = dbs["inventory"].get_read_db
    inv_app.dependency_overrides[inv_deps.get_event_publisher] = lambda: inv_pub
    inv_tc = TestClient(inv_app)

    pay_main, pay_deps, pay_base = _load_service_module("payment-service", "pay_svc", "app.models.payment")
    pay_base.metadata.create_all(bind=dbs["payment"].primary_engine)
    pay_pub = InMemoryEventPublisher()
    pay_app = pay_main.create_app()
    pay_app.dependency_overrides[pay_deps.get_write_db] = dbs["payment"].get_write_db
    pay_app.dependency_overrides[pay_deps.get_read_db] = dbs["payment"].get_read_db
    pay_app.dependency_overrides[pay_deps.get_event_publisher] = lambda: pay_pub
    pay_tc = TestClient(pay_app)

    cart_main, cart_deps, _ = _load_service_module("cart-service", "cart_svc")
    from importlib import import_module
    mem_store = import_module("app.repositories.cart_store").InMemoryCartStore()
    cart_app = cart_main.create_app()
    cart_app.dependency_overrides[cart_deps.get_cart_store] = lambda: mem_store
    cart_app.dependency_overrides[cart_deps.get_product_client] = lambda: _bridge_client(
        prod_tc, "http://product", svc_tok
    )
    cart_app.dependency_overrides[cart_deps.get_inventory_client] = lambda: _bridge_client(
        inv_tc, "http://inventory", svc_tok
    )
    cart_tc = TestClient(cart_app)

    notif_main, notif_deps, notif_base = _load_service_module(
        "notification-service", "notif_svc", "app.models.notification"
    )
    notif_base.metadata.create_all(bind=dbs["notification"].primary_engine)
    notif_app = notif_main.create_app()
    notif_app.dependency_overrides[notif_deps.get_write_db] = dbs["notification"].get_write_db
    notif_app.dependency_overrides[notif_deps.get_read_db] = dbs["notification"].get_read_db
    notif_tc = TestClient(notif_app)

    order_main, order_deps, order_base = _load_service_module("order-service", "order_svc", "app.models.order")
    order_base.metadata.create_all(bind=dbs["order"].primary_engine)
    order_pub = InMemoryEventPublisher()
    order_app = order_main.create_app()
    order_app.dependency_overrides[order_deps.get_write_db] = dbs["order"].get_write_db
    order_app.dependency_overrides[order_deps.get_read_db] = dbs["order"].get_read_db
    order_app.dependency_overrides[order_deps.get_event_publisher] = lambda: order_pub
    order_app.dependency_overrides[order_deps.get_product_client] = lambda: _bridge_client(
        prod_tc, "http://product", svc_tok
    )
    order_app.dependency_overrides[order_deps.get_inventory_client] = lambda: _bridge_client(
        inv_tc, "http://inventory", svc_tok
    )
    order_app.dependency_overrides[order_deps.get_payment_client] = lambda: _bridge_client(
        pay_tc, "http://payment", svc_tok
    )
    order_app.dependency_overrides[order_deps.get_cart_client] = lambda: _bridge_client(
        cart_tc, "http://cart", svc_tok
    )
    order_tc = TestClient(order_app)

    # 1. Register customer -> auto-creates profile in User Service
    reg = auth_tc.post(
        "/api/v1/auth/register",
        json={"email": "e2e@example.com", "password": "StrongPassword123", "full_name": "E2E User"},
    )
    assert reg.status_code == 201
    login = auth_tc.post(
        "/api/v1/auth/login",
        json={"email": "e2e@example.com", "password": "StrongPassword123"},
    )
    cust_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    # Verify profile exists in User Service
    prof = user_tc.get("/api/v1/users/me", headers=cust_headers)
    assert prof.status_code == 200
    assert prof.json()["full_name"] == "E2E User"

    # 2. Admin creates category, product, and inventory
    from datetime import timedelta
    from shared.security import create_jwt_token
    admin_tok, _, _ = create_jwt_token(
        subject="admin-e2e",
        email="admin@example.com",
        role="admin",
        token_type="access",
        secret_key=auth_deps.get_settings().JWT_SECRET_KEY,
        expires_delta=timedelta(minutes=15),
    )
    admin_hdrs = {"Authorization": f"Bearer {admin_tok}"}

    cat = prod_tc.post("/api/v1/categories", json={"name": "Gadgets"}, headers=admin_hdrs)
    prod = prod_tc.post(
        "/api/v1/products",
        json={"sku": "G-1", "name": "Cloud Watch", "price": 100.0, "category_id": cat.json()["id"]},
        headers=admin_hdrs,
    )
    product_id = prod.json()["id"]
    inv_tc.put(
        f"/api/v1/inventory/{product_id}",
        json={"sku": "G-1", "total_quantity": 10},
        headers=admin_hdrs,
    )

    # 3. Customer adds to cart
    cart_res = cart_tc.post(
        "/api/v1/cart/items",
        json={"product_id": product_id, "quantity": 2},
        headers=cust_headers,
    )
    assert cart_res.status_code == 200
    assert float(cart_res.json()["total_amount"]) == 200.0

    # 4. Checkout with simulated payment failure -> Saga releases inventory back to 10!
    fail_order = order_tc.post(
        "/api/v1/orders",
        json={
            "items": [{"product_id": product_id, "quantity": 2}],
            "shipping_address": {
                "recipient_name": "E2E User",
                "line1": "10 K8s Way",
                "city": "Austin",
                "postal_code": "78701",
            },
            "simulate_payment_failure": True,
        },
        headers={**cust_headers, "Idempotency-Key": "e2e-fail"},
    )
    assert fail_order.status_code == 201
    assert fail_order.json()["status"] == "FAILED"
    assert inv_tc.get(f"/api/v1/inventory/{product_id}").json()["available_quantity"] == 10

    # 5. Successful checkout -> confirms stock (10 -> 8), clears cart, emits events
    ok_order = order_tc.post(
        "/api/v1/orders",
        json={
            "items": [{"product_id": product_id, "quantity": 2}],
            "shipping_address": {
                "recipient_name": "E2E User",
                "line1": "10 K8s Way",
                "city": "Austin",
                "postal_code": "78701",
            },
            "simulate_payment_failure": False,
        },
        headers={**cust_headers, "Idempotency-Key": "e2e-ok"},
    )
    assert ok_order.status_code == 201
    assert ok_order.json()["status"] == "CONFIRMED"
    assert inv_tc.get(f"/api/v1/inventory/{product_id}").json()["available_quantity"] == 8
    assert cart_tc.get("/api/v1/cart", headers=cust_headers).json()["total_items"] == 0

    # 6. Forward outbox events into Notification Service (simulating Kafka consumer delivery)
    for _, _, envelope in order_pub.published:
        notif_tc.post(
            "/api/v1/notifications/internal/send",
            json=envelope.model_dump(mode="json"),
            headers={"X-Service-Token": svc_tok},
        )
    notifs = notif_tc.get("/api/v1/notifications", headers=cust_headers)
    assert notifs.status_code == 200
    assert notifs.json()["total"] >= 2

    for mgr in dbs.values():
        mgr.dispose()
