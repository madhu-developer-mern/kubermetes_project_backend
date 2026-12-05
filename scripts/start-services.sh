#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PID_DIR="$ROOT_DIR/.pids"
LOG_DIR="$ROOT_DIR/.logs"
mkdir -p "$PID_DIR" "$LOG_DIR"

SERVICES=(
  "auth-service:8001"
  "product-service:8002"
  "order-service:8003"
  "inventory-service:8004"
  "cart-service:8005"
  "payment-service:8006"
  "notification-service:8007"
  "user-service:8008"
)

for entry in "${SERVICES[@]}"; do
  svc="${entry%%:*}"
  port="${entry##*:}"
  svc_dir="$ROOT_DIR/services/$svc"
  python_bin="python3"
  if [[ -x "$svc_dir/.venv/bin/python" ]]; then
    python_bin="$svc_dir/.venv/bin/python"
  fi
  echo "Starting $svc on port $port..."
  (
    cd "$svc_dir"
    nohup "$python_bin" -m uvicorn app.main:app --host 0.0.0.0 --port "$port" \
      >"$LOG_DIR/$svc.log" 2>&1 &
    echo $! >"$PID_DIR/$svc.pid"
  )
done

echo "All backend services launched. Logs in $LOG_DIR"
