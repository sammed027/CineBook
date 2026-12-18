#!/usr/bin/env sh
set -eu

mkdir -p /app/static/uploads/posters /app/static/uploads/food

# Ensure mounted persistent volume at /app/static/uploads is writable by cinebook user
if [ "$(id -u)" = "0" ]; then
  chown -R cinebook:cinebook /app/static/uploads
  export HOME=/home/cinebook
  exec setpriv --reuid=cinebook --regid=cinebook --clear-groups --no-new-privs sh -c '
    python3 init_db.py
    exec gunicorn \
      --bind "0.0.0.0:${PORT:-5050}" \
      --workers "${GUNICORN_WORKERS:-2}" \
      --threads "${GUNICORN_THREADS:-4}" \
      --worker-class gthread \
      --timeout 60 \
      --access-logfile - \
      --error-logfile - \
      app:app
  '
fi

python3 init_db.py
exec gunicorn \
  --bind "0.0.0.0:${PORT:-5050}" \
  --workers "${GUNICORN_WORKERS:-2}" \
  --threads "${GUNICORN_THREADS:-4}" \
  --worker-class gthread \
  --timeout 60 \
  --access-logfile - \
  --error-logfile - \
  app:app
