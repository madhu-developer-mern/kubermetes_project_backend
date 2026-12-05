# E-Commerce Platform — Backend Microservices

Modular Python/FastAPI microservices backend for the e-commerce platform.

## Microservices (`services/`)
- `auth-service` (`8001`) — Authentication, JWT access & rotating refresh tokens, RBAC (`auth_db`)
- `product-service` (`8002`) — Product catalog, categories, search & pagination (`product_db`)
- `order-service` (`8003`) — Idempotent checkout, Saga orchestration, transactional outbox (`order_db`)
- `inventory-service` (`8004`) — Stock reservations, concurrency safety, confirmations (`inventory_db`)
- `cart-service` (`8005`) — Redis-backed shopping cart with live price/stock checks
- `payment-service` (`8006`) — Simulated idempotent payments & mock refunds (`payment_db`)
- `notification-service` (`8007`) — Kafka consumer with deduplication & email simulation (`notification_db`)
- `user-service` (`8008`) — Customer profiles, addresses, admin directory (`user_db`)

## Shared Kernel (`shared/`)
Stateless utilities (`shared/logging`, `shared/security`, `shared/contracts`) with zero cross-service model coupling.

## Quick Test Run
```powershell
.\scripts\run-tests.ps1
```
```bash
./scripts/run-tests.sh
```
