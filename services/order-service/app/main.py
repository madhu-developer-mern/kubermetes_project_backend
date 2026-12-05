import asyncio
import contextlib
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.orders import router as orders_router
from app.core import dependencies
from app.core.config import get_settings
from app.models.order import OutboxEvent
from shared.contracts import create_health_router, register_exception_handlers
from shared.contracts.kafka import dispatch_pending_outbox
from shared.logging import CorrelationIdMiddleware, configure_logging

logger = logging.getLogger(__name__)


async def _outbox_relay_loop() -> None:
    while True:
        await asyncio.sleep(5)
        try:
            db = dependencies.db_manager.WriteSessionLocal()
            try:
                dispatch_pending_outbox(db, OutboxEvent, dependencies.event_publisher)
            finally:
                db.close()
        except Exception:
            pass


@asynccontextmanager
async def lifespan(_app: FastAPI):
    task = None
    if get_settings().KAFKA_ENABLED:
        task = asyncio.create_task(_outbox_relay_loop())
    try:
        yield
    finally:
        if task:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.SERVICE_NAME, settings.LOG_LEVEL)

    app = FastAPI(
        title="Order Service",
        version="1.0.0",
        description="Idempotent order management, Saga orchestration, and transactional outbox.",
        lifespan=lifespan,
    )
    app.add_middleware(CorrelationIdMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    register_exception_handlers(app)

    app.include_router(
        create_health_router(
            settings.SERVICE_NAME, {"postgres": lambda: dependencies.db_manager.check_health()}
        )
    )
    app.include_router(orders_router, prefix="/api/v1")
    return app


app = create_app()
