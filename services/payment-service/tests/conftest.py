from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

import app  # noqa: F401
from app.core.config import get_settings
from app.core.dependencies import get_event_publisher, get_read_db, get_write_db
from app.main import create_app
from app.models.payment import Base
from shared.contracts.db import DatabaseManager
from shared.contracts.kafka import InMemoryEventPublisher
from shared.security import create_jwt_token


@pytest.fixture()
def test_db():
    manager = DatabaseManager("sqlite:///:memory:")
    Base.metadata.create_all(bind=manager.primary_engine)
    yield manager
    Base.metadata.drop_all(bind=manager.primary_engine)
    manager.dispose()


@pytest.fixture()
def publisher():
    return InMemoryEventPublisher()


@pytest.fixture()
def client(test_db, publisher, monkeypatch):
    from app.core import dependencies

    monkeypatch.setattr(dependencies, "db_manager", test_db)
    application = create_app()
    application.dependency_overrides[get_write_db] = test_db.get_write_db
    application.dependency_overrides[get_read_db] = test_db.get_read_db
    application.dependency_overrides[get_event_publisher] = lambda: publisher
    with TestClient(application) as c:
        yield c


def user_headers(user_id: str = "cust-1", role: str = "customer") -> dict[str, str]:
    settings = get_settings()
    token, _, _ = create_jwt_token(
        subject=user_id,
        email=f"{user_id}@example.com",
        role=role,
        token_type="access",
        secret_key=settings.JWT_SECRET_KEY,
        expires_delta=timedelta(minutes=15),
    )
    return {"Authorization": f"Bearer {token}"}
