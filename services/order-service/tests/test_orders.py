from tests.conftest import user_headers

SHIPPING = {
    "recipient_name": "Alice",
    "phone": "555-1000",
    "line1": "123 Cloud St",
    "city": "Seattle",
    "state": "WA",
    "postal_code": "98101",
    "country": "US",
}


def test_health_endpoints(client):
    assert client.get("/health/live").status_code == 200
    assert client.get("/health/ready").status_code == 200


def test_idempotent_order_creation_and_cancellation(client, publisher, call_log):
    headers = {**user_headers("cust-1"), "Idempotency-Key": "order-idem-1"}
    payload = {
        "items": [{"product_id": "p1", "quantity": 2}],
        "shipping_address": SHIPPING,
        "payment_method": "card_sim",
    }

    res1 = client.post("/api/v1/orders", json=payload, headers=headers)
    assert res1.status_code == 201
    order = res1.json()
    assert order["status"] == "CONFIRMED"
    assert float(order["total_amount"]) == 100.0
    assert call_log["cart_cleared"] is True
    assert "/api/v1/inventory/reserve" in call_log["inv_calls"]
    assert "/api/v1/inventory/confirm" in call_log["inv_calls"]

    # Replay with same idempotency key returns same order without re-running Saga
    res2 = client.post("/api/v1/orders", json=payload, headers=headers)
    assert res2.status_code == 201
    assert res2.json()["id"] == order["id"]
    assert len(call_log["pay_calls"]) == 1

    # Another user cannot read order
    assert client.get(f"/api/v1/orders/{order['id']}", headers=user_headers("cust-2")).status_code == 403

    # Cancel confirmed order triggers refund and transitions to CANCELLED
    cancel = client.post(
        f"/api/v1/orders/{order['id']}/cancel",
        json={"reason": "Changed mind"},
        headers=user_headers("cust-1"),
    )
    assert cancel.status_code == 200
    assert cancel.json()["status"] == "CANCELLED"
    assert any(p.endswith("/refund") for p in call_log["pay_calls"])

    # Invalid transition from CANCELLED -> CONFIRMED rejected
    bad = client.patch(
        f"/api/v1/orders/admin/{order['id']}/status",
        json={"status": "CONFIRMED"},
        headers=user_headers("admin-1", role="admin"),
    )
    assert bad.status_code == 409

    event_types = [evt.event_type for _, _, evt in publisher.published]
    assert "OrderCreated" in event_types
    assert "OrderConfirmed" in event_types
    assert "OrderCancelled" in event_types


def test_saga_compensation_releases_inventory_on_payment_failure(client, publisher, call_log):
    res = client.post(
        "/api/v1/orders",
        json={
            "items": [{"product_id": "p1", "quantity": 1}],
            "shipping_address": SHIPPING,
            "simulate_payment_failure": True,
        },
        headers={**user_headers("cust-1"), "Idempotency-Key": "order-fail-1"},
    )
    assert res.status_code == 201
    body = res.json()
    assert body["status"] == "FAILED"
    assert "/api/v1/inventory/reserve" in call_log["inv_calls"]
    assert "/api/v1/inventory/release" in call_log["inv_calls"]
    assert any(evt.event_type == "NotificationRequested" for _, _, evt in publisher.published)
