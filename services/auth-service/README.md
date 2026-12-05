# Authentication Service (Port 8001)

Handles user registration, login, bcrypt password hashing, JWT access tokens, rotating refresh tokens with reuse detection, logout revocation, and RBAC (`customer`, `admin`).

## Run Locally
```bash
cp .env.example .env
alembic upgrade head
uvicorn app.main:app --host 0.0.0.0 --port 8001 --reload
```
