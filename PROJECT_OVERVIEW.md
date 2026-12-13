# CineBook 2.0 — Project Overview & Demo Walkthrough

## 1. System Summary

**CineBook 2.0** is a full-stack Movie Ticket Booking, Auditorium Seat Allocation, and Multiplex Operations platform built with **Python Flask**, **MySQL 8 (InnoDB)**, **HTML5/CSS3**, **Vanilla JavaScript**, **Chart.js**, **Lucide Icons**, and **QRCode.js**.

> **Important Scope Note:** Ticket checkout uses a clearly labelled **Simulated Demo Checkout**. No real card/UPI gateway is charged. Optional SMTP email sending requires third-party SMTP relay credentials in `.env`.

---

## 2. Module Architecture

| File / Folder | Responsibility |
| :--- | :--- |
| `app.py` | Flask entry point, customer storefront routes (`/`), showtime picker (`/movie/<id>`), seat selection (`/show/<id>/seats`), atomic booking (`/book`), cancellations (`/cancel/<id>`), authentication & profile, `/notifications` center, `/health`, and error handlers (`403`, `404`, `413`, `500`). |
| `admin_routes.py` | `/admin` Blueprint powering Overview Analytics, Movie CRUD + poster upload, Theatre/Screen/Tier Pricing CRUD, Overlap-Checked Show Scheduler, Booking Ledger + CSV Export, Customer Management, Performance Reports + CSV Export, and Platform/Admin Settings. |
| `db.py` | Thread-safe `MySQLConnectionPool`, request-scoped read connections, 30s `app_settings` TTL cache, seat-tier pricing formula, password strength validator, HMAC M-Ticket signature helper, `.env` loader, and production config validator (`validate_runtime_config`). |
| `security.py` | Per-session HMAC CSRF validation (`verify_csrf`), active-account decorators (`login_required`, `admin_required`), and magic-byte verified image upload saving (`save_uploaded_poster`). |
| `email_service.py` | Stdlib `smtplib` HTML + plain-text email service (Welcome, Booking Confirmation, Cancellation) executed asynchronously after DB commits with deduplication and safe logging. |
| `notification_service.py` | Persistent in-app notifications helper (post-commit triggers, `UNIQUE(user_id, event_key)` duplicate protection, strict verified-payment guard, ownership-scoped read/delete). |
| `init_db.py` | Idempotent schema runner and safe demo-data seeder (`--seed-demo`). Never overwrites existing user or booking data. |
| `templates/` | Jinja2 templates organized across customer views, `templates/admin/*` SaaS back-office views, and `templates/emails/*` HTML email templates. |
| `static/css/` | Tokenized architecture: `tokens.css` (palette/type/spacing), `customer.css` (midnight-navy `#091320` + coral `#e84a5f`), `admin.css` (light SaaS `#f5f7fa` + navy sidebar). |
| `static/js/app.js` | Frontend interactivity: Spotlight carousel, show filters, auditorium seat calculator, checkout modal, M-Ticket QR hook, notification bell dropdown, password visibility toggles, safe `data-confirm` prompts, and admin mobile sidebar drawer. |

---

## 3. Feature Implementation Status

| Feature Area | Status | Notes |
| :--- | :--- | :--- |
| Customer Discovery, Search, Filters & Coming Soon | **Implemented** | Real MySQL catalog (14 Active, 3 Coming Soon with local posters). |
| Movie Details, Date/Format/Theatre Filters | **Implemented** | Live show availability badges & sold-out protection. |
| Tiered Seat Map & Concurrency Locking | **Implemented** | Regular / Premium / Recliner tiers; InnoDB `SELECT ... FOR UPDATE` + `seat_allocations` PK prevents double booking. |
| Checkout & Payment Processing | **Simulated** | Labelled **Simulated Demo Checkout**; real Razorpay payment gateway (Phase J) was planned but not yet integrated. |
| M-Ticket QR Codes & Cutoff Cancellation | **Implemented** | Client-side `qrcode.min.js` + HMAC signature; enforces `cancel_cutoff_minutes` (default `30m`). |
| In-App Notifications & Bell Dropdown | **Implemented** | Persisted in MySQL `notifications`; updates on welcome, profile/password, confirmation, and cancellation. |
| Transactional Email Notifications | **Implemented (Local/Mock Tested)** | Triggers on welcome, confirmation, and cancellation; requires SMTP relay credentials in `.env` for live inbox delivery. |
| Executive Admin Dashboard (`/admin`) | **Implemented** | Real DB KPIs, Chart.js analytics, full CRUD for movies/theatres/screens/shows, CSV exports, customer management. |
| Production Packaging (`Gunicorn` + Docker) | **Implemented** | `Dockerfile`, `docker-compose.yml`, non-root container, healthchecks, and backup/restore scripts. |

---

## 4. Recommended Faculty Demo Walkthrough (12-Step Script)

Use the seeded demo credentials (visible in development mode on `/login`):
- **Customer Demo:** `demo@cinebook.in` / `User@123`
- **Admin Console:** `admin@cinebook.in` / `Admin@123`

1. **Registration & Login (`/register`, `/login`):** Register a sample user to observe password validation (`>=8` chars, upper, lower, digit) or sign in cleanly using Customer Demo Autofill (`demo@cinebook.in`).
2. **Homepage Discovery (`/`):** Showcase the Spotlight Hero, search (`"Nolan"`), language/genre filters, sort options, **Now Showing**, and **Coming Soon** sections.
3. **Movie Details (`/movie/<id>`):** Click *RRR* or *Interstellar*, toggle Date pills (`Today` / `Tomorrow`) and Format chips (`IMAX` / `2D`), and select an open show slot.
4. **Seat Selection (`/show/<id>/seats`):** Toggle Regular, Premium, and Recliner seats to show live subtotal/fee/total updates and booked (`×`) seats locked from selection.
5. **Simulated Checkout & Confirmation:** Click **Continue to Checkout** to show the clearly labelled **Simulated Demo Checkout** summary modal, then click **Confirm Booking**.
6. **Digital M-Ticket & QR Code (`/my-bookings`):** Open **View M-Ticket** on the new booking card to present the modal QR pass (`qrcode.min.js`), booking reference, and theatre details.
7. **Cancellation & Seat Release:** Click **Cancel Ticket**, confirm, verify it moves to **Cancelled**, and revisit `/show/<id>/seats` to show the released seat is bookable again.
8. **Notification Center (`/notifications` & Bell):** Open the navbar bell (`#notif-toggle`) to view unread booking confirmation and cancellation alerts, open **View all notifications →**, test **Mark Read** / **Mark All as Read**.
9. **Admin Dashboard (`/admin/`):** Sign in as `admin@cinebook.in` to view live KPIs, Revenue/Booking Velocity charts, Movie Revenue, Theatre Occupancy, and Recent Bookings.
10. **Movie, Theatre & Showtime Management:** Visit `/admin/movies` (Edit/Spotlight), `/admin/theatres` (screen tier pricing), and `/admin/shows` (try scheduling an overlapping show to demonstrate the 20-minute screen conflict rejection).
11. **Bookings & Customers:** Inspect `/admin/bookings` (**Details** modal + **Export CSV**) and `/admin/customers` (**History** modal + account activation toggle).
12. **Reports (`/admin/reports`) & Settings (`/admin/settings`):** Toggle `Daily` / `Weekly` / `Monthly` chart granularity, export Performance CSV, and show configurable Convenience Fee % / Cancellation Cutoff settings.
