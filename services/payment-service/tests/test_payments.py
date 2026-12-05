from tests.conftest import user_headers


def test_health_endpoints(client):
    assert client.get("/health/live").status_code == 200
    assert client.get("/health/ready").status_code == 200


def test_idempotent_payment_failure_simulation_and_refund(client, publisher):
    headers = user_headers("cust-1")

    # Successful idempotent payment
    p1 = client.post(
        "/api/v1/payments/process",
        json={"order_id": "ord-100", "amount": 99.50, "payment_method": "card_sim"},
        headers={**headers, "Idempotency-Key": "pay-key-1"},
    )
    assert p1.status_code == 200
    assert p1.json()["status"] == "COMPLETED"
    pay_id = p1.json()["id"]

    # Repeat same idempotency key returns identical payment
    p1_dup = client.post(
        "/api/v1/payments/process",
        json={"order_id": "ord-100", "amount": 99.50, "payment_method": "card_sim"},
        headers={**headers, "Idempotency-Key": "pay-key-1"},
    )
    assert p1_dup.status_code == 200
    assert p1_dup.json()["id"] == pay_id

    # Ownership check prevents another user from reading cust-1's payment
    assert client.get(f"/api/v1/payments/{pay_id}", headers=user_headers("cust-2")).status_code == 403

    # Mock refund
    ref = client.post(f"/api/v1/payments/{pay_id}/refund", headers=headers)
    assert ref.status_code == 200
    assert ref.json()["status"] == "REFUNDED"

    # Simulated failure
    fail = client.post(
        "/api/v1/payments/process",
        json={"order_id": "ord-101", "amount": 50.00, "simulate_failure": True},
        headers={**headers, "Idempotency-Key": "pay-key-fail"},
    )
    assert fail.status_code == 200
    assert fail.json()["status"] == "FAILED"
    assert client.post(f"/api/v1/payments/{fail.json()['id']}/refund", headers=headers).status_code == 409

    event_types = [evt.event_type for _, _, evt in publisher.published]
    assert "PaymentCompleted" in event_types
    assert "PaymentFailed" in event_types
