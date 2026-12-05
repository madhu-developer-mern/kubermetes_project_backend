from tests.conftest import service_headers, user_headers


def test_health_endpoints(client):
    assert client.get("/health/live").status_code == 200
    assert client.get("/health/ready").status_code == 200


def test_event_processing_and_duplicate_deduplication(client):
    envelope = {
        "event_id": "evt-unique-100",
        "event_type": "OrderConfirmed",
        "source_service": "order-service",
        "correlation_id": "corr-1",
        "aggregate_id": "ord-1",
        "payload": {
            "order_id": "ord-1",
            "order_number": "ORD-100",
            "user_id": "cust-1",
            "user_email": "cust1@example.com",
            "total_amount": "129.99",
        },
    }

    # First delivery processes & records notification
    r1 = client.post("/api/v1/notifications/internal/send", json=envelope, headers=service_headers())
    assert r1.status_code == 200
    assert r1.json()["processed"] is True
    assert r1.json()["duplicate"] is False

    # Second delivery with same event_id is deduplicated
    r2 = client.post("/api/v1/notifications/internal/send", json=envelope, headers=service_headers())
    assert r2.status_code == 200
    assert r2.json()["processed"] is False
    assert r2.json()["duplicate"] is True

    # Customer sees 1 notification
    hist = client.get("/api/v1/notifications", headers=user_headers("cust-1"))
    assert hist.status_code == 200
    assert hist.json()["total"] == 1
    assert "ORD-100" in hist.json()["items"][0]["subject"]

    # Another customer cannot read cust-1's notification
    notif_id = hist.json()["items"][0]["id"]
    assert (
        client.get(f"/api/v1/notifications/{notif_id}", headers=user_headers("cust-2")).status_code
        == 403
    )
