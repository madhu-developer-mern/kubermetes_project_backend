# Inventory Service (Port 8004)

Manages stock levels, concurrency-safe reservations, release compensations, and stock deductions in `inventory_db`.

## Run Locally
```bash
cp .env.example .env
alembic upgrade head
python -m app.db.seed
uvicorn app.main:app --host 0.0.0.0 --port 8004 --reload
```
