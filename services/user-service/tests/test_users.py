from app.core.config import get_settings
from tests.conftest import user_headers


def test_health_endpoints(client):
    assert client.get("/health/live").status_code == 200
    assert client.get("/health/ready").status_code == 200


def test_profile_and_address_ownership(client):
    # Internal provisioning requires X-Service-Token
    unauth_internal = client.post(
        "/api/v1/users/internal/profiles",
        json={"user_id": "u1", "email": "u1@example.com", "full_name": "User One"},
    )
    assert unauth_internal.status_code == 401

    svc_token = get_settings().INTERNAL_SERVICE_TOKEN
    ok_internal = client.post(
        "/api/v1/users/internal/profiles",
        json={"user_id": "u1", "email": "u1@example.com", "full_name": "User One"},
        headers={"X-Service-Token": svc_token},
    )
    assert ok_internal.status_code == 201

    # Update profile
    upd = client.put(
        "/api/v1/users/me",
        json={"full_name": "Updated One", "phone": "+15550101"},
        headers=user_headers("u1", "customer", "u1@example.com"),
    )
    assert upd.status_code == 200
    assert upd.json()["full_name"] == "Updated One"

    # Create address
    addr = client.post(
        "/api/v1/users/me/addresses",
        json={
            "label": "Home",
            "recipient_name": "Updated One",
            "phone": "+15550101",
            "line1": "100 Cloud Ave",
            "city": "Austin",
            "state": "TX",
            "postal_code": "78701",
            "country": "US",
            "is_default": True,
        },
        headers=user_headers("u1", "customer", "u1@example.com"),
    )
    assert addr.status_code == 201
    addr_id = addr.json()["id"]

    # Another customer cannot update or delete u1's address
    forbidden = client.delete(
        f"/api/v1/users/me/addresses/{addr_id}",
        headers=user_headers("u2", "customer", "u2@example.com"),
    )
    assert forbidden.status_code == 403

    # Admin can list customers
    custs = client.get(
        "/api/v1/users/admin/customers",
        headers=user_headers("admin-1", "admin", "admin@example.com"),
    )
    assert custs.status_code == 200
    assert custs.json()["total"] == 1
