web: python3 init_db.py && gunicorn --workers ${GUNICORN_WORKERS:-2} --worker-class gthread --threads ${GUNICORN_THREADS:-4} --timeout 60 --bind 0.0.0.0:${PORT:-5050} app:app
