"""Resilient HTTP client with timeouts, bounded exponential backoff, and correlation IDs."""

from __future__ import annotations

import logging
import random
import time
from typing import Any

import httpx

from shared.logging import get_correlation_id

logger = logging.getLogger(__name__)

RETRYABLE_STATUS_CODES = frozenset({502, 503, 504})


class ResilientHttpClient:
    """Synchronous HTTP client adapter for service-to-service communication."""

    def __init__(
        self,
        base_url: str,
        *,
        timeout_seconds: float = 5.0,
        max_retries: int = 2,
        backoff_base_seconds: float = 0.15,
        service_token: str = "",
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self.backoff_base_seconds = backoff_base_seconds
        self.service_token = service_token
        self.transport = transport

    def request(
        self,
        method: str,
        path: str,
        *,
        json: Any = None,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        idempotency_key: str | None = None,
    ) -> httpx.Response:
        req_headers: dict[str, str] = {}
        if headers:
            req_headers.update(headers)
        cid = get_correlation_id()
        if cid and "X-Correlation-ID" not in req_headers:
            req_headers["X-Correlation-ID"] = cid
        if self.service_token and "X-Service-Token" not in req_headers:
            req_headers["X-Service-Token"] = self.service_token
        if idempotency_key:
            req_headers["Idempotency-Key"] = idempotency_key

        can_retry = method.upper() in {"GET", "HEAD", "PUT", "DELETE"} or bool(idempotency_key)
        attempts = (self.max_retries + 1) if can_retry else 1
        last_exc: Exception | None = None

        with httpx.Client(
            base_url=self.base_url,
            timeout=self.timeout_seconds,
            transport=self.transport,
        ) as client:
            for attempt in range(attempts):
                try:
                    response = client.request(
                        method=method,
                        url=path,
                        json=json,
                        params=params,
                        headers=req_headers,
                    )
                    if response.status_code in RETRYABLE_STATUS_CODES and attempt < attempts - 1:
                        self._sleep_backoff(attempt)
                        continue
                    return response
                except (httpx.TimeoutException, httpx.TransportError) as exc:
                    last_exc = exc
                    if attempt < attempts - 1:
                        logger.warning(
                            "Retrying %s %s%s after error (%s)",
                            method,
                            self.base_url,
                            path,
                            exc.__class__.__name__,
                        )
                        self._sleep_backoff(attempt)
                        continue
                    raise

        assert last_exc is not None
        raise last_exc

    def _sleep_backoff(self, attempt: int) -> None:
        delay = self.backoff_base_seconds * (2**attempt) + random.uniform(0, 0.05)
        time.sleep(delay)
