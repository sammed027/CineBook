# CineBook 2.0 — Movie Ticket Booking & Seat Allocation System

A full-stack cinema ticketing storefront and SaaS operations control center built with **Python Flask**, **MySQL 8 (InnoDB)**, **Chart.js**, **Lucide Icons**, and **QRCode.js**.

> **Payment Notice:** Ticket checkout operates in clearly labelled **Simulated Demo Checkout** mode for academic demonstration and portfolio showcase. No live payment gateway or real card/UPI charge is processed.

---

## Overview

CineBook 2.0 handles end-to-end cinema operations across two distinct interfaces:
- **Customer Platform (Midnight Navy & Coral):** Editorial movie discovery, real-time showtime filtering, tiered auditorium seating maps (`Regular`, `Premium`, `Recliner`), InnoDB row-locked reservations, HMAC-signed digital QR M-Tickets, cutoff-enforced cancellations, and persistent in-app notifications.
- **Admin Control Center (`/admin`, Light SaaS Workspace):** Database-driven KPIs, `Chart.js` visualizations, Movie/Poster CRUD, Theatre/Screen tier pricing, overlap-checked Showtime scheduling (`+20m` buffer), Booking Ledger + CSV exports, Customer management, Reports, and configurable rules.

---

## Screenshots

### Customer Experience
| Homepage (`1440px` Desktop) | My Tickets & Cancelled Stub (`1440px`) |
| :---: | :---: |
| ![CineBook Homepage](docs/screenshots/homepage-desktop.png) | ![CineBook My Tickets](docs/screenshots/my-tickets.png) |

### Notifications & Admin Control Center
| Notification Activity Center | Admin Overview (Desktop) | Admin Overview (Mobile `390px`) |
| :---: | :---: | :---: |
| ![Notification Center](docs/screenshots/notifications-center.png) | ![Admin Dashboard Desktop](docs/screenshots/admin-overview-desktop.png) | ![Admin Dashboard Mobile](docs/screenshots/admin-overview-mobile.png) |

---

## Key Features

### Customer Experience
- **Movie Discovery (`/`):** Spotlight Hero, **Now Showing** (`14` films) & **Coming Soon** (`3` films) sections, search by title/actor/director/genre, language chips, genre filters, and sorting.
- **Showtime Selection (`/movie/<id>`):** Date selector tabs (`Today`, `Tomorrow`, upcoming), format filter chips (`2D`, `3D`, `IMAX`, `4DX`), theatre listings, and seat availability cues.
- **Auditorium Seat Map (`/show/<id>/seats`):** Interactive tiered seating across *Recliner Lounge*, *Executive Premium*, and *Classic Regular* rows with live price calculation and Simulated Demo Checkout confirmation.
- **M-Tickets & Cancellation (`/my-bookings`):** Physical cinema pass cards with paper-ivory stubs, HMAC-signed client-side QR codes (`qrcode.min.js`), and automatic seat release respecting configurable cutoff times.
- **Notifications & Account (`/notifications`, `/profile`):** Navbar bell dropdown with unread badge, mark-read/all-read/dismiss actions, and profile/password controls.

### Admin Control Center (`/admin`)
- **Analytics Overview:** Live MySQL KPIs, Revenue & Booking trends, Movie revenue bars, Theatre occupancy bars, and activity log.
- **Catalogue & Venue CRUD:** Add/Edit/Spotlight/Archive movies with magic-byte validated poster uploads (`<= 4 MB` JPG/PNG/WEBP); configure theatres, screens, layouts, and seat category prices.
- **Scheduler, Ledger & Reports:** Overlap-protected show scheduler, booking JSON modal & filtered CSV exports, customer account activation/history, and Daily/Weekly/Monthly revenue analytics.

---

## Technology Stack

- **Backend:** Python 3, Flask 3+, Werkzeug (`scrypt`, `ProxyFix`), Gunicorn (`gthread`), `python-dotenv`
- **Database:** MySQL 8.0 (`InnoDB`), `mysql-connector-python` thread-safe connection pooling
- **Frontend:** Jinja2 HTML5, CSS3 Design Tokens (`tokens.css`, `customer.css`, `admin.css`), Vanilla JS (`app.js`)
- **Vendored Assets:** `Chart.js`, `Lucide Icons`, `QRCode.js`
- **Communication & DevOps:** Stdlib `smtplib` (STARTTLS), persistent SQL `notifications`, Docker, Docker Compose, `Procfile`

---

## Architecture

```
Browser (Desktop / Tablet / Mobile)
  └── Gunicorn WSGI + ProxyFix (app.py + admin_routes.py)
        ├── security.py (HMAC CSRF, Session Status Guard, Magic-Byte Uploads)
        ├── notification_service.py (Post-Commit Alerts + Dedup Key)
        ├── email_service.py (Optional Non-Blocking STARTTLS SMTP)
        └── db.py (Thread-Safe Pool, DATABASE_URL / TLS, Pricing Engine)
              └── MySQL 8 InnoDB (11 Tables · SELECT ... FOR UPDATE · seat_allocations PK)
```

---

## Installation & Quick Start

1. **Install dependencies (inside a virtual environment):**
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```
2. **Configure environment variables:**
   ```bash
   cp .env.example .env
   # Update .env with your local MySQL credentials (never commit .env)
   ```
3. **Initialize schema & safe demo records (idempotent — never overwrites existing data):**
   ```bash
   python3 init_db.py --seed-demo
   ```
4. **Run locally (Development):**
   ```bash
   python3 app.py
   # Storefront: http://127.0.0.1:5050 | Admin: http://127.0.0.1:5050/admin | Health: /health
   ```

For **Production WSGI (`Gunicorn`)**, **Docker Compose**, and **Cloud Deployment** instructions, see [`SETUP_GUIDE.md`](SETUP_GUIDE.md) and [`DEPLOYMENT_GUIDE.md`](DEPLOYMENT_GUIDE.md).

---

## Demo Instructions

When bootstrapped with `python3 init_db.py --seed-demo` in `APP_ENV=development` (`SHOW_DEMO_HINTS=1`), `/login` displays quick **Autofill** buttons for the seeded **Customer Demo** and **Admin Console** academic accounts (rotate or disable `SHOW_DEMO_HINTS=0` before public hosting).

Follow the 12-step walkthrough in [`CINEBOOK_DEMO_SCRIPT.md`](CINEBOOK_DEMO_SCRIPT.md) to demonstrate discovery, tiered seat selection, concurrency safety, QR M-Tickets, cancellations, in-app notifications, and `/admin` analytics.

---

## Known Limitations

- **Simulated Payment Only:** Checkout runs in simulated demo mode (`Simulated Demo Checkout`); no real payment gateway charges or automatic refunds are connected.
- **Optional External SMTP:** Email alerts require setting `MAIL_SERVER`, `MAIL_USERNAME`, and `MAIL_PASSWORD` in `.env` (skips cleanly when left blank; verified locally against an in-process SMTP mock).
- **Ephemeral Free-Tier Uploads:** Uploaded posters are written to local disk (`static/uploads/posters`); cloud hosts without a persistent volume should use HTTPS `Poster URL`s.

See [`KNOWN_LIMITATIONS.md`](KNOWN_LIMITATIONS.md) for complete scope boundaries.

---

## Submission & Technical Documentation

- [`CINEBOOK_PROJECT_REPORT.md`](CINEBOOK_PROJECT_REPORT.md) — Complete 16-section academic project report with 5 Mermaid architecture/ER/concurrency diagrams.
- [`CINEBOOK_PRESENTATION.md`](CINEBOOK_PRESENTATION.md) — 15-slide engineering presentation outline.
- [`CINEBOOK_VIVA_QUESTIONS.md`](CINEBOOK_VIVA_QUESTIONS.md) — 55 technical viva Q&As grounded in CineBook's implementation.
- [`CINEBOOK_DEMO_SCRIPT.md`](CINEBOOK_DEMO_SCRIPT.md) — 10–12 minute live demonstration guide & recovery checklist.
- [`PROJECT_OVERVIEW.md`](PROJECT_OVERVIEW.md) · [`SETUP_GUIDE.md`](SETUP_GUIDE.md) · [`DATABASE_DOCUMENTATION.md`](DATABASE_DOCUMENTATION.md) · [`API_DOCUMENTATION.md`](API_DOCUMENTATION.md)
- [`TESTING_REPORT.md`](TESTING_REPORT.md) · [`DEPLOYMENT_GUIDE.md`](DEPLOYMENT_GUIDE.md) · [`PRODUCTION_CHECKLIST.md`](PRODUCTION_CHECKLIST.md) · [`KNOWN_LIMITATIONS.md`](KNOWN_LIMITATIONS.md)
