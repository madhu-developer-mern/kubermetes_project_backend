# Payment Service (Port 8006)

Simulated, idempotent payment processing microservice backed by `payment_db`. Performs no real financial transactions.

## Run Locally
```bash
cp .env.example .env
alembic upgrade head
uvicorn app.main:app --host 0.0.0.0 --port 8006 --reload
```
