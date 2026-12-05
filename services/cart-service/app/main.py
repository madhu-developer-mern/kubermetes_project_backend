from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.cart import router as cart_router
from app.core import dependencies
from app.core.config import get_settings
from shared.contracts import create_health_router, register_exception_handlers
from shared.logging import CorrelationIdMiddleware, configure_logging


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.SERVICE_NAME, settings.LOG_LEVEL)

    app = FastAPI(
        title="Cart Service",
        version="1.0.0",
        description="Redis-backed shopping cart microservice with live catalog and stock validation.",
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
            settings.SERVICE_NAME, {"redis": lambda: dependencies.cart_store.ping()}
        )
    )
    app.include_router(cart_router, prefix="/api/v1")
    return app


app = create_app()
