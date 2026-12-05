# Order Service (Port 8003)

Orchestrates idempotent order creation, inventory reservation, simulated payment processing, Saga compensation, cancellations, and transactional outbox publishing in `order_db`.

## Run Locally
```bash
cp .env.example .env
alembic upgrade head
uvicorn app.main:app --host 0.0.0.0 --port 8003 --reload
```
