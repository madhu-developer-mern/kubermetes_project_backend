# User Service (Port 8008)

Manages customer profiles, shipping addresses, and administrator customer views in `user_db`.

## Run Locally
```bash
cp .env.example .env
alembic upgrade head
uvicorn app.main:app --host 0.0.0.0 --port 8008 --reload
```
