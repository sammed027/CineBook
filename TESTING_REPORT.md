# CineBook 2.0 — Final Testing & QA Report

This report records actual executed tests and observed outcomes across the final release state (`Phase M`) and prior verification gates where application code/templates remain unchanged.

---

## 1. Final Release Verification (`Phase M` Post-Cleanup & Seed Run)

| Area | Status | Observed Result |
| :--- | :--- | :--- |
| **Idempotent DB Init (`python3 init_db.py --seed-demo`)** | **PASS** | Ran twice against active `movie_booking` MySQL DB without duplicating rows or overwriting existing data (`14` Active movies, `3` Coming Soon, `3` theatres, `6` screens, `336` seats, `69` upcoming shows, starter notifications seeded safely). |
| **Production Config & Debug Guard (`APP_ENV=production`)** | **PASS** | Rejected weak `SECRET_KEY` (`returncode != 0`); booted cleanly with 32+ char `SECRET_KEY` + `DB_PASSWORD`, confirming `app.debug == False` and `SESSION_COOKIE_SECURE == True`. |
| **Health, Customer & Notification Routes (`app.test_client()`)** | **PASS** | `/health` (`status: "ok"`), `/` (`q`, `genre`, `language`, `sort` queries), `/movie/1`, `/show/8/seats`, `/my-bookings`, `/profile`, and `/notifications` (`all` + `unread`) all returned HTTP `200`. |
| **CSRF & Admin Authorization** | **PASS** | Unauthenticated `/login` POST without CSRF returned `403`; customer account accessing `/admin/` redirected (`302`); admin account passed all 10 `/admin/*` & CSV export routes with HTTP `200`. |
| **2-Thread Concurrency Race & Cancellation** | **PASS** | Two `threading.Barrier(2)` threads competing for the same `seat_id` on an upcoming show yielded exactly **1 Confirmed** and **1 conflict rejection** (`"just booked"`). Winner cancellation returned `"Booking cancelled and seats have been released."` |
| **Database Integrity Audit** | **PASS** | Verified `0` duplicate active (`Held`/`Booked`) seat allocations and `0` orphaned/cancelled rows in `seat_allocations`. |

---

## 2. Prior Phase Verification Summary (Unmodified Subsystems)

| Subsystem | Phase Executed | Status | Scope & Notes |
| :--- | :--- | :--- | :--- |
| **Email Notifications (`email_service.py`)** | Phase K | **PASS (Mock SMTP)** | Verified Welcome, Booking Confirmation, Cancellation, Admin Cancel, `MAIL_SERVER=""` skip, SMTP retry & credential-free logs, duplicate prevention, and CRLF/bad recipient rejection against an in-process mock `FakeSMTP`. **External third-party SMTP delivery: NOT TESTED** (credentials unset). |
| **In-App Notifications (`notification_service.py`)** | Phase L | **PASS** | Verified `notifications` persistence, duplicate blocking (`uq_notif_user_event`), strict `verified=True` payment guard, cross-user `404` isolation, AJAX mark-read / read-all / dismiss, empty states, and live browser bell/page checks across `1440x900`, `1280x800`, `768x1024`, and `390x844` (`0` console errors, `0` horizontal overflow). |
| **Responsive UI & Browser Flows** | Phases C–H, L | **PASS** | Verified Homepage, Movie Details, Seat Map + Checkout modal (`Simulated Demo Checkout`), M-Ticket QR (`128x128` `#tk-qr`), Profile, Auth toggles, all 8 `/admin/*` modules, Chart.js graphs, and mobile sidebar drawer across `1440px`, `1280px`, `768px`, and `390px` with zero broken poster images and zero page horizontal overflow. |
| **Gunicorn & Docker Compose Stack** | Phase I | **PASS** | Verified Gunicorn `27.0.1` (`2` `gthread` workers), isolated `mysql:8.0` + `web` Docker containers (`(healthy)`), end-to-end containerized booking persistence across `docker compose restart`, and `mysqldump` / `mysql` backup & restore (`17` movies, `76` shows restored). *(Executed before Phase L added the `notifications` table.)* |
| **Real Payment Gateway (Razorpay)** | Phase J | **NOT IMPLEMENTED** | Scoped/planned only; checkout uses clearly labelled **Simulated Demo Checkout**. |
