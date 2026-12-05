# Cart Service (Port 8005)

Redis-backed customer shopping cart service that validates product availability and stock levels before persisting items.

## Run Locally
```bash
cp .env.example .env
uvicorn app.main:app --host 0.0.0.0 --port 8005 --reload
```
