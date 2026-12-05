# Notification Service (Port 8007)

Consumes Kafka domain events (`OrderCreated`, `OrderConfirmed`, `OrderCancelled`, `PaymentCompleted`, `PaymentFailed`, `InventoryReservationFailed`, `NotificationRequested`), deduplicates by `event_id` in `processed_events`, and records simulated email deliveries in `notification_db`.

## Run Locally
```bash
cp .env.example .env
alembic upgrade head
uvicorn app.main:app --host 0.0.0.0 --port 8007 --reload
```
