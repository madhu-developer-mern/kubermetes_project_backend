from tests.conftest import make_admin_headers


def test_health_endpoints(client):
    assert client.get("/health/live").status_code == 200
    assert client.get("/health/ready").status_code == 200


def test_register_login_refresh_rotation_and_reuse_detection(client):
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": "Alice@Example.com", "password": "StrongPassword123", "full_name": "Alice"},
    )
    assert reg.status_code == 201
    assert reg.json()["email"] == "alice@example.com"
    assert reg.json()["role"] == "customer"

    # Duplicate registration fails
    dup = client.post(
        "/api/v1/auth/register",
        json={"email": "alice@example.com", "password": "StrongPassword123"},
    )
    assert dup.status_code == 409

    # Login
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "alice@example.com", "password": "StrongPassword123"},
    )
    assert login.status_code == 200
    tokens = login.json()
    access_1 = tokens["access_token"]
    refresh_1 = tokens["refresh_token"]

    # /me with access token
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {access_1}"})
    assert me.status_code == 200
    assert me.json()["email"] == "alice@example.com"

    # Rotate refresh token
    refreshed = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_1})
    assert refreshed.status_code == 200
    refresh_2 = refreshed.json()["refresh_token"]
    assert refresh_2 != refresh_1

    # Reusing revoked refresh_1 triggers reuse detection and revokes refresh_2 as well
    reused = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_1})
    assert reused.status_code == 401
    assert "reuse" in reused.json()["error"]["message"].lower()

    after_reuse = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_2})
    assert after_reuse.status_code == 401


def test_logout_revocation_and_rbac(client):
    client.post(
        "/api/v1/auth/register",
        json={"email": "bob@example.com", "password": "StrongPassword123"},
    )
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "bob@example.com", "password": "StrongPassword123"},
    )
    access_token = login.json()["access_token"]
    refresh_token = login.json()["refresh_token"]

    # Customer blocked from admin endpoint
    forbidden = client.get(
        "/api/v1/auth/admin/users",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert forbidden.status_code == 403

    # Admin allowed
    admin_ok = client.get("/api/v1/auth/admin/users", headers=make_admin_headers())
    assert admin_ok.status_code == 200
    assert admin_ok.json()["total"] == 1

    # Logout revokes refresh token
    out = client.post("/api/v1/auth/logout", json={"refresh_token": refresh_token})
    assert out.status_code == 204
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_token}).status_code == 401
