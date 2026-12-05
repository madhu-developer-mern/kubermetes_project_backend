from concurrent.futures import ThreadPoolExecutor

from app.schemas.inventory import ReservationItemInput, ReserveStockRequest
from app.services.inventory_service import InventoryService
from shared.contracts import ConflictError
from tests.conftest import admin_headers, service_headers


def test_health_endpoints(client):
    assert client.get("/health/live").status_code == 200
    assert client.get("/health/ready").status_code == 200


def test_reserve_confirm_release_and_idempotency(client, publisher):
    # Admin sets stock to 5
    up = client.put(
        "/api/v1/inventory/prod-1",
        json={"sku": "SKU-1", "total_quantity": 5},
        headers=admin_headers(),
    )
    assert up.status_code == 200
    assert up.json()["available_quantity"] == 5

    # Reserve 3 units
    res = client.post(
        "/api/v1/inventory/reserve",
        json={"order_id": "ord-1", "items": [{"product_id": "prod-1", "quantity": 3}]},
        headers=service_headers(),
    )
    assert res.status_code == 200
    assert res.json()["status"] == "RESERVED"

    # Idempotent retry for same order does NOT double reserve
    res_dup = client.post(
        "/api/v1/inventory/reserve",
        json={"order_id": "ord-1", "items": [{"product_id": "prod-1", "quantity": 3}]},
        headers=service_headers(),
    )
    assert res_dup.status_code == 200
    stock = client.get("/api/v1/inventory/prod-1").json()
    assert stock["reserved_quantity"] == 3
    assert stock["available_quantity"] == 2

    # Attempt to oversell (request 3 when only 2 available) -> 409
    over = client.post(
        "/api/v1/inventory/reserve",
        json={"order_id": "ord-2", "items": [{"product_id": "prod-1", "quantity": 3}]},
        headers=service_headers(),
    )
    assert over.status_code == 409

    # Confirm ord-1 deducts total_quantity from 5 -> 2 and reserved -> 0
    conf = client.post(
        "/api/v1/inventory/confirm",
        json={"order_id": "ord-1"},
        headers=service_headers(),
    )
    assert conf.status_code == 200
    after_conf = client.get("/api/v1/inventory/prod-1").json()
    assert after_conf["total_quantity"] == 2
    assert after_conf["reserved_quantity"] == 0
    assert after_conf["available_quantity"] == 2

    # Reserve 2 for ord-3, then release (Saga compensation)
    client.post(
        "/api/v1/inventory/reserve",
        json={"order_id": "ord-3", "items": [{"product_id": "prod-1", "quantity": 2}]},
        headers=service_headers(),
    )
    rel = client.post(
        "/api/v1/inventory/release",
        json={"order_id": "ord-3"},
        headers=service_headers(),
    )
    assert rel.status_code == 200
    after_rel = client.get("/api/v1/inventory/prod-1").json()
    assert after_rel["available_quantity"] == 2
    assert any(evt.event_type == "InventoryReserved" for _, _, evt in publisher.published)
    assert any(evt.event_type == "InventoryReservationFailed" for _, _, evt in publisher.published)


def test_concurrent_reservations_prevent_overselling(client, test_db):
    client.put(
        "/api/v1/inventory/prod-conc",
        json={"sku": "SKU-CONC", "total_quantity": 2},
        headers=admin_headers(),
    )
    svc = InventoryService()

    def try_reserve(idx: int) -> bool:
        db = test_db.WriteSessionLocal()
        try:
            svc.reserve_stock(
                db,
                ReserveStockRequest(
                    order_id=f"conc-ord-{idx}",
                    items=[ReservationItemInput(product_id="prod-conc", quantity=1)],
                ),
            )
            return True
        except (ConflictError, Exception):
            return False
        finally:
            db.close()

    with ThreadPoolExecutor(max_workers=5) as pool:
        results = list(pool.map(try_reserve, range(5)))

    assert sum(1 for ok in results if ok) <= 2
    stock = client.get("/api/v1/inventory/prod-conc").json()
    assert stock["reserved_quantity"] <= 2
    assert stock["available_quantity"] >= 0
