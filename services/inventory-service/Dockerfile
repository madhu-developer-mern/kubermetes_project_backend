# syntax=docker/dockerfile:1.7

FROM python:3.12.10-slim AS builder
WORKDIR /build
COPY services/inventory-service/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

FROM python:3.12.10-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app

RUN addgroup --system --gid 10001 appgroup && \
    adduser --system --uid 10001 --ingroup appgroup --no-create-home appuser

WORKDIR /app/services/inventory-service
COPY --from=builder /install /usr/local
COPY --chown=10001:10001 shared /app/shared
COPY --chown=10001:10001 services/inventory-service /app/services/inventory-service

EXPOSE 8004
USER 10001
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8004"]
