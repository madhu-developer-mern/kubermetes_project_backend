from tests.conftest import customer_headers


def test_health_endpoints(client):
    assert client.get("/health/live").status_code == 200
    assert client.get("/health/ready").status_code == 200


def test_cart_lifecycle_and_stock_validation(client):
    headers = customer_headers("cust-1")

    # Add 2 units
    res = client.post("/api/v1/cart/items", json={"product_id": "p1", "quantity": 2}, headers=headers)
    assert res.status_code == 200
    assert res.json()["total_items"] == 2
    assert float(res.json()["total_amount"]) == 100.0

    # Exceeding available stock (3) fails with 409
    over = client.post("/api/v1/cart/items", json={"product_id": "p1", "quantity": 2}, headers=headers)
    assert over.status_code == 409

    # Update quantity to 3
    upd = client.put("/api/v1/cart/items/p1", json={"quantity": 3}, headers=headers)
    assert upd.status_code == 200
    assert float(upd.json()["total_amount"]) == 150.0

    # Remove item
    rem = client.delete("/api/v1/cart/items/p1", headers=headers)
    assert rem.status_code == 200
    assert rem.json()["total_items"] == 0

    # Clear cart
    client.post("/api/v1/cart/items", json={"product_id": "p1", "quantity": 1}, headers=headers)
    clr = client.delete("/api/v1/cart", headers=headers)
    assert clr.status_code == 204
    assert client.get("/api/v1/cart", headers=headers).json()["total_items"] == 0
