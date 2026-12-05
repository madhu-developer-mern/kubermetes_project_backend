#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

SERVICES=(
  "auth-service"
  "product-service"
  "order-service"
  "inventory-service"
  "cart-service"
  "payment-service"
  "notification-service"
  "user-service"
)

for svc in "${SERVICES[@]}"; do
  echo "=== Testing $svc ==="
  (cd "$ROOT_DIR/services/$svc" && pytest -v)
done

echo "=== Running cross-service integration tests ==="
(cd "$ROOT_DIR" && pytest tests -v)
