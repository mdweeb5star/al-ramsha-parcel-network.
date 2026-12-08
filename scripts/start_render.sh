#!/bin/sh
set -eu

alembic upgrade head
python scripts/seed_tripoli_network.py

exec uvicorn app.main:app \
  --host 0.0.0.0 \
  --port "${PORT:-8000}" \
  --workers 1 \
  --proxy-headers \
  --forwarded-allow-ips="*"
