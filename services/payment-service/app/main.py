from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.payments import router as payments_router
from app.core import dependencies
from app.core.config import get_settings
from shared.contracts import create_health_router, register_exception_handlers
from shared.logging import CorrelationIdMiddleware, configure_logging


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.SERVICE_NAME, settings.LOG_LEVEL)

    app = FastAPI(
        title="Payment Service (Simulated)",
        version="1.0.0",
        description="Idempotent simulated payment processing, failure simulation, and mock refunds.",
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
    app.include_router(payments_router, prefix="/api/v1")
    return app


app = create_app()
