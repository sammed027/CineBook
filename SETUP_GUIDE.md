# CineBook 2.0 — Setup & Deployment Guide

## 1. Prerequisites

**Local Development / Gunicorn:**
- Python **3.10+** (tested on Python 3.12 / 3.13)
- MySQL Server **8.0+** with InnoDB enabled and CLI tools (`mysql`, `mysqldump`)

**Docker Deployment:**
- Docker Engine **24+** and Docker Compose v2 (`docker compose`)

---

## 2. Local Setup & Database Initialization

```bash
# 1. Enter project directory
cd "movie_booking_bms 2"

# 2. Create and activate virtual environment
python3 -m venv .venv
source .venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Copy environment template and edit credentials
cp .env.example .env
```

Initialize the MySQL database safely (never drops or overwrites existing records):

```bash
# Creates schema, indexes, theatres/screens/seats/movies + demo users & shows if empty
python3 init_db.py --seed-demo
```

---

## 3. Environment Variables Reference

Copy [`.env.example`](.env.example) to `.env` (`.env` is excluded by `.gitignore` and `.dockerignore`).

| Variable | Description | Dev Default | Production Requirement |
| :--- | :--- | :--- | :--- |
| `APP_ENV` | Runtime mode (`development` or `production`) | `development` | `production` |
| `FLASK_DEBUG` | Werkzeug interactive debugger (`1` / `0`) | `1` | **`0`** |
| `HOST` / `PORT` | Bind host & port | `127.0.0.1` / `5050` | `0.0.0.0` / `5050` |
| `SECRET_KEY` | Session, CSRF & QR HMAC secret | Dev fallback | **Required >= 32 random chars** |
| `SESSION_COOKIE_SECURE` | Secure-only cookies over HTTPS (`1` / `0`) | `0` | **`1` behind HTTPS/TLS** |
| `SHOW_DEMO_HINTS` | Show demo login autofill box on `/login` | `1` | `0` (recommended) |
| `DB_HOST` | MySQL host (`localhost` or Docker `db`) | `localhost` | Required |
| `DB_PORT` | MySQL port (`1–65535`) | `3306` | `3306` |
| `DB_NAME` | Database name | `movie_booking` | `movie_booking` |
| `DB_USER` | MySQL user | `root` | Dedicated app user (`cinebook`) |
| `DB_PASSWORD` | MySQL password | Empty allowed | **Required non-placeholder** |
| `DB_POOL_SIZE` | `MySQLConnectionPool` size | `12` | `12` |
| `MYSQL_ROOT_PASSWORD` | Root password for Docker `db` container | — | **Required for Docker** |
| `GUNICORN_WORKERS` | Gunicorn worker processes | `2` | `2–4` |
| `GUNICORN_THREADS` | Threads per worker (`gthread`) | `4` | `4` |
| `SEED_DEMO_DATA` | Seed demo data on empty DB (`1` / `0`) | `1` | `0` (after initial bootstrap) |
| `APP_BASE_URL` | Base URL for CTA links in emails | `http://127.0.0.1:5050` | Public HTTPS URL |
| `MAIL_SERVER` | SMTP hostname (empty skips email safely) | Empty | SMTP relay host |
| `MAIL_PORT` / `MAIL_USE_TLS` | SMTP port & STARTTLS (`1` / `0`) | `587` / `1` | `587` / `1` |
| `MAIL_USERNAME` / `MAIL_PASSWORD` | SMTP credentials | Empty | Keep in `.env` only |
| `MAIL_DEFAULT_SENDER` | Sender header | `CineBook <noreply@cinebook.in>` | Verified domain sender |

---

## 4. Startup Commands

### Development Server
```bash
python3 app.py
# Storefront: http://127.0.0.1:5050 | Admin: http://127.0.0.1:5050/admin | Health: /health
```

### Production WSGI Server (Gunicorn)
Generate a 48-byte secret key first:
```bash
python3 -c "import secrets; print(secrets.token_urlsafe(48))"
```
Run with `APP_ENV=production`, `FLASK_DEBUG=0`, and real `SECRET_KEY` + `DB_PASSWORD` in `.env`:
```bash
gunicorn --workers 2 --worker-class gthread --threads 4 --timeout 60 --bind 0.0.0.0:5050 app:app
```

### Docker Compose Stack
```bash
cp .env.example .env   # Set strong SECRET_KEY, DB_PASSWORD, MYSQL_ROOT_PASSWORD
docker compose up -d --build --wait
docker compose ps
curl -fsS http://127.0.0.1:5050/health
```
To restart containers while retaining the database volume:
```bash
docker compose restart
```
To stop containers safely (**omit `-v`** so database volumes stay intact):
```bash
docker compose down
```

---

## 5. Database Backup & Restore

**Local MySQL:**
```bash
mysqldump -u root -p --single-transaction --set-gtid-purged=OFF movie_booking > cinebook_backup.sql
mysql -u root -p -e "CREATE DATABASE IF NOT EXISTS movie_booking CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
mysql -u root -p movie_booking < cinebook_backup.sql
```

**Docker MySQL:**
```bash
docker compose exec -T db mysqldump -u root -p"$MYSQL_ROOT_PASSWORD" --single-transaction --set-gtid-purged=OFF "$DB_NAME" > cinebook_docker_backup.sql
docker compose exec -T db mysql -u root -p"$MYSQL_ROOT_PASSWORD" "$DB_NAME" < cinebook_docker_backup.sql
```

---

## 6. Troubleshooting

- **`RuntimeError: CineBook configuration error`**: In `APP_ENV=production`, `validate_runtime_config()` intentionally blocks weak/default `SECRET_KEY` (`< 32` chars) or empty/placeholder `DB_PASSWORD`.
- **Login does not stick on `http://localhost`**: Ensure `SESSION_COOKIE_SECURE=0` unless serving over HTTPS.
- **`/health` returns `503`**: Verify MySQL is running and credentials match `.env` (`DB_HOST=db` in Docker Compose).
- **Port `5050` busy**: Override `PORT=5051` locally or `HOST_PORT=5051` for Docker Compose.
