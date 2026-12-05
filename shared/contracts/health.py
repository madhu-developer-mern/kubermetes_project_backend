"""Kubernetes-ready liveness and readiness probe endpoints."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from fastapi import APIRouter, status
from fastapi.responses import JSONResponse


def create_health_router(
    service_name: str,
    readiness_checks: dict[str, Callable[[], bool]] | None = None,
) -> APIRouter:
    """Build /health/live and /health/ready endpoints for a microservice."""
    router = APIRouter(prefix="/health", tags=["Health"])
    checks = readiness_checks or {}

    @router.get("/live", status_code=status.HTTP_200_OK)
    def liveness() -> dict[str, str]:
        return {"status": "alive", "service": service_name}

    @router.get("/ready")
    def readiness() -> JSONResponse:
        results: dict[str, str] = {}
        all_healthy = True
        for dep_name, check_fn in checks.items():
            try:
                ok = bool(check_fn())
            except Exception:
                ok = False
            results[dep_name] = "ok" if ok else "unhealthy"
            if not ok:
                all_healthy = False

        payload: dict[str, Any] = {
            "status": "ready" if all_healthy else "not_ready",
            "service": service_name,
            "dependencies": results,
        }
        return JSONResponse(
            status_code=status.HTTP_200_OK if all_healthy else status.HTTP_503_SERVICE_UNAVAILABLE,
            content=payload,
        )

    return router
