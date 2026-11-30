#!/bin/sh
set -eu

mkdir -p "${STORAGE_LOCAL_DIR:-/data/storage_local}"

echo "Running TripTale Alembic migrations..."
alembic upgrade head

echo "Starting TripTale API on 0.0.0.0:${PORT:-8000}..."
exec uvicorn app.main:app \
  --host 0.0.0.0 \
  --port "${PORT:-8000}" \
  --proxy-headers \
  --forwarded-allow-ips="*"
