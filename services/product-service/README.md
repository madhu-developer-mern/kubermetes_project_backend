# Product Service (Port 8002)

Manages product catalog, categories, search, filtering, sorting, and pagination using `product_db`.

## Run Locally
```bash
cp .env.example .env
alembic upgrade head
python -m app.db.seed
uvicorn app.main:app --host 0.0.0.0 --port 8002 --reload
```

## Run Tests
```bash
pytest -v
```
