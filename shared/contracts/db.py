"""Database engine manager supporting primary/replica read-write separation and ORM mixins."""

from __future__ import annotations

import uuid
from collections.abc import Generator
from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, Integer, String, create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker
from sqlalchemy.pool import StaticPool


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    """Base SQLAlchemy declarative class."""


def create_service_base() -> type[DeclarativeBase]:
    """Create an isolated DeclarativeBase (with its own MetaData) per microservice."""

    class ServiceBase(DeclarativeBase):
        pass

    return ServiceBase


class TimestampMixin:
    """Audit timestamps for created_at and updated_at."""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )


class SoftDeleteMixin:
    """Soft-deletion support."""

    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)


class OutboxEventMixin:
    """Reusable transactional outbox columns for microservices emitting Kafka events."""

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    aggregate_type: Mapped[str] = mapped_column(String(64), nullable=False)
    aggregate_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    topic: Mapped[str] = mapped_column(String(128), nullable=False)
    payload: Mapped[dict] = mapped_column(JSON, nullable=False)
    correlation_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(24), default="PENDING", nullable=False, index=True)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_error: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


def _create_configured_engine(url: str, echo: bool = False) -> Engine:
    if url.startswith("sqlite"):
        kwargs: dict = {"connect_args": {"check_same_thread": False}, "echo": echo}
        if ":memory:" in url:
            kwargs["poolclass"] = StaticPool
        return create_engine(url, **kwargs)
    return create_engine(
        url,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=10,
        connect_args={"connect_timeout": 2},
        echo=echo,
    )


class DatabaseManager:
    """Manages primary (write) and replica (read) SQLAlchemy engines and session factories."""

    def __init__(
        self,
        primary_url: str,
        replica_url: str | None = None,
        *,
        echo: bool = False,
    ) -> None:
        self.primary_url = primary_url
        self.replica_url = replica_url or primary_url
        self.primary_engine = _create_configured_engine(self.primary_url, echo=echo)
        if self.replica_url == self.primary_url:
            self.replica_engine = self.primary_engine
        else:
            self.replica_engine = _create_configured_engine(self.replica_url, echo=echo)

        self.WriteSessionLocal = sessionmaker(
            bind=self.primary_engine, autoflush=False, autocommit=False, expire_on_commit=False
        )
        self.ReadSessionLocal = sessionmaker(
            bind=self.replica_engine, autoflush=False, autocommit=False, expire_on_commit=False
        )

    def get_write_db(self) -> Generator[Session, None, None]:
        db = self.WriteSessionLocal()
        try:
            yield db
        finally:
            db.close()

    def get_read_db(self) -> Generator[Session, None, None]:
        db = self.ReadSessionLocal()
        try:
            yield db
        finally:
            db.close()

    def check_health(self) -> bool:
        try:
            with self.primary_engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            return True
        except Exception:
            return False

    def dispose(self) -> None:
        self.primary_engine.dispose()
        if self.replica_engine is not self.primary_engine:
            self.replica_engine.dispose()
