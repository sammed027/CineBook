#!/usr/bin/env sh
set -eu

# Wait for MySQL readiness and idempotently ensure tables / optional demo data exist
python3 init_db.py

PORT_VAL="${PORT:-5050}"
WORKERS_VAL="${GUNICORN_WORKERS:-2}"
THREADS_VAL="${GUNICORN_THREADS:-4}"

exec gunicorn \
  --bind "0.0.0.0:${PORT_VAL}" \
  --workers "${WORKERS_VAL}" \
  --threads "${THREADS_VAL}" \
  --worker-class gthread \
  --timeout 60 \
  --access-logfile - \
  --error-logfile - \
  app:app
