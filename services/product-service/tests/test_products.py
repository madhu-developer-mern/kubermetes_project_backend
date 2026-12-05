from tests.conftest import auth_headers


def test_health_endpoints(client):
    live = client.get("/health/live")
    assert live.status_code == 200
    assert live.json()["status"] == "alive"

    ready = client.get("/health/ready")
    assert ready.status_code in (200, 503)


def test_admin_only_product_crud_and_catalog_search(client):
    # Customer cannot create category
    resp = client.post(
        "/api/v1/categories",
        json={"name": "Electronics"},
        headers=auth_headers("customer"),
    )
    assert resp.status_code == 403

    # Admin creates category
    cat_resp = client.post(
        "/api/v1/categories",
        json={"name": "Electronics", "description": "Tech gear"},
        headers=auth_headers("admin"),
    )
    assert cat_resp.status_code == 201
    category_id = cat_resp.json()["id"]

    # Admin creates two products
    p1 = client.post(
        "/api/v1/products",
        json={
            "sku": "SKU-001",
            "name": "Mechanical Keyboard",
            "description": "Tactile switch keyboard",
            "price": 120.00,
            "category_id": category_id,
        },
        headers=auth_headers("admin"),
    )
    assert p1.status_code == 201
    p1_id = p1.json()["id"]

    p2 = client.post(
        "/api/v1/products",
        json={
            "sku": "SKU-002",
            "name": "USB-C Hub",
            "description": "7-in-1 adapter",
            "price": 45.00,
            "category_id": category_id,
        },
        headers=auth_headers("admin"),
    )
    assert p2.status_code == 201

    # Search, price filter, and sort
    search_resp = client.get("/api/v1/products", params={"q": "Keyboard", "min_price": 50})
    assert search_resp.status_code == 200
    body = search_resp.json()
    assert body["total"] == 1
    assert body["items"][0]["sku"] == "SKU-001"

    # Update product
    upd = client.put(
        f"/api/v1/products/{p1_id}",
        json={"price": 110.00},
        headers=auth_headers("admin"),
    )
    assert upd.status_code == 200
    assert float(upd.json()["price"]) == 110.0

    # Soft delete product
    del_resp = client.delete(f"/api/v1/products/{p1_id}", headers=auth_headers("admin"))
    assert del_resp.status_code == 204
    assert client.get(f"/api/v1/products/{p1_id}").status_code == 404


def test_invalid_product_input(client):
    resp = client.post(
        "/api/v1/products",
        json={"sku": "X", "name": "Bad", "price": -10, "category_id": "missing"},
        headers=auth_headers("admin"),
    )
    assert resp.status_code == 422
