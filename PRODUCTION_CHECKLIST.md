# CineBook 2.0 — Production Pre-Flight Checklist

Complete every item below before exposing CineBook on a public cloud URL.

## Security & Secrets
- [ ] `APP_ENV=production` and `FLASK_DEBUG=0` set in cloud environment variables.
- [ ] `SECRET_KEY` generated randomly (`>= 32` chars) — never reused from `.env.example` or dev defaults.
- [ ] `.env` is **not** tracked in Git (`.gitignore` active) and `.dockerignore` excludes `.env`, `_backups/`, and `static/uploads/`.
- [ ] Strong unique `DB_PASSWORD` configured (never root with empty password in production).
- [ ] `SESSION_COOKIE_SECURE=1` and `TRUST_PROXY=1` enabled behind HTTPS reverse proxy.
- [ ] `SHOW_DEMO_HINTS=0` set so demo account credentials are hidden from public `/login`.
- [ ] Default `admin@cinebook.in` password rotated in `/admin/settings` after initial seed.
- [ ] Verified `error.html` handlers active for `403`, `404`, `413`, and `500` (no stack traces leaked).

## Database & Concurrency
- [ ] MySQL 8 InnoDB database provisioned with automated daily backups enabled.
- [ ] `python3 init_db.py` verified schema tables (`11` tables including `notifications` and `seat_allocations`).
- [ ] `DB_SSL_CA` / `DB_SSL_VERIFY=1` configured if cloud DB requires TLS.
- [ ] `SEED_DEMO_DATA=0` set after initial seed so future restarts do not touch demo seed logic.
- [ ] Tested transactional `mysqldump --single-transaction --set-gtid-purged=OFF` backup and restore into a scratch DB.

## WSGI, Storage & Observability
- [ ] Gunicorn configured with `--workers 2 --worker-class gthread --threads 4 --bind 0.0.0.0:$PORT app:app`.
- [ ] Platform healthcheck configured on `GET /health` expecting HTTP `200` (`status: ok`).
- [ ] Persistent volume mounted on `/app/static/uploads` (or admins instructed to use HTTPS `Poster URL`s if running on ephemeral free-tier storage).
- [ ] Optional `MAIL_*` SMTP credentials verified in a test inbox if email alerts are enabled.
- [ ] Checkout remains clearly labelled **Simulated Demo Checkout** (do not enable live payments without full Razorpay integration & testing).
