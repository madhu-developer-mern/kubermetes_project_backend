from datetime import timedelta

import httpx
import pytest
from fastapi.testclient import TestClient

import app  # noqa: F401
from app.core.config import get_settings
from app.core.dependencies import get_read_db, get_user_service_client, get_write_db
from app.main import create_app
from app.models.auth import Base
from shared.contracts.db import DatabaseManager
from shared.contracts.http_client import ResilientHttpClient
from shared.security import create_jwt_token


@pytest.fixture()
def test_db():
    manager = DatabaseManager("sqlite:///:memory:")
    Base.metadata.create_all(bind=manager.primary_engine)
    yield manager
    Base.metadata.drop_all(bind=manager.primary_engine)
    manager.dispose()


@pytest.fixture()
def client(test_db, monkeypatch):
    from app.core import dependencies

    monkeypatch.setattr(dependencies, "db_manager", test_db)
    application = create_app()
    application.dependency_overrides[get_write_db] = test_db.get_write_db
    application.dependency_overrides[get_read_db] = test_db.get_read_db

    # Mock downstream User Service calls
    transport = httpx.MockTransport(lambda req: httpx.Response(201, json={"ok": True}))
    application.dependency_overrides[get_user_service_client] = lambda: ResilientHttpClient(
        "http://user-service", transport=transport, max_retries=0
    )

    with TestClient(application) as c:
        yield c


def make_admin_headers() -> dict[str, str]:
    settings = get_settings()
    token, _, _ = create_jwt_token(
        subject="admin-1",
        email="admin@example.com",
        role="admin",
        token_type="access",
        secret_key=settings.JWT_SECRET_KEY,
        expires_delta=timedelta(minutes=15),
    )
    return {"Authorization": f"Bearer {token}"}
