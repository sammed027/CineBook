# CINEBOOK 2.0 — Movie Ticket Booking & Seat Allocation System
## Final Academic Project Report

---

## 1. Title Page Details & Project Abstract

| Field | Details |
| :--- | :--- |
| **Project Title** | **CineBook 2.0 — Movie Ticket Booking & Seat Allocation System** |
| **Domain** | Full-Stack Web Engineering, Transactional Database Systems & SaaS Administration |
| **Team / Authors** | Team 09 — `[Member 1 Name (USN/Roll No)]`, `[Member 2 Name (USN/Roll No)]`, `[Member 3 Name (USN/Roll No)]`, `[Member 4 Name (USN/Roll No)]` |
| **Department** | `[Department of Computer Science & Engineering / Information Science]` |
| **Institution** | `[College / University Name]` |
| **Project Guide** | `[Guide Name & Designation]` |
| **Academic Year** | `[2025–2026 / Semester VII or VIII]` |
| **Submission Date** | `[Date of Submission]` |

### Abstract
**CineBook 2.0** is a full-stack cinema ticketing storefront and multiplex operations platform built using **Python Flask**, **MySQL 8 (InnoDB)**, **HTML5**, **CSS3**, **Vanilla JavaScript**, **Chart.js**, **Lucide Icons**, and **QRCode.js**. Modern online movie ticketing requires deterministic seat inventory accuracy under concurrent demand alongside an intuitive customer interface and structured operational tooling. CineBook addresses double-booking race conditions by combining InnoDB row-level pessimistic locking (`SELECT ... FOR UPDATE`), deterministic seat lock ordering (`ORDER BY seat_id`), and a composite primary key constraint `(show_id, seat_id)` in `seat_allocations`, while preserving full audit history in `booking_seats`. Beyond customer booking, M-Ticket QR verification, and cutoff-based cancellation, the platform delivers a dedicated SaaS-style `/admin` control center backed strictly by live database aggregates, persistent in-app notifications, optional SMTP email triggers, and container-ready Gunicorn + Docker deployment tooling. Checkout currently operates in clearly labelled **Simulated Demo Checkout** mode for academic demonstration.

---

## 2. Introduction & Problem Statement

### Introduction
Traditional theatre ticketing and naive student booking prototypes often rely on manual booking tables or optimistic read-then-insert application queries without database row locks. As multiplex auditoriums operate multiple screen types (2D, 3D, IMAX, 4DX) and tiered seating (Regular, Executive Premium, Recliner Lounge) concurrently, booking workflows must preserve strict data consistency, prevent overlapping show schedules, enforce cutoff policies, and provide transparent operations analytics.

### Problem Statement
Design and engineer a reliable, responsive web platform that:
1. Prevents two customers from reserving the same physical seat for the same showtime simultaneously.
2. Enforces server-side price, fee, and ownership calculations rather than trusting client-submitted totals.
3. Separates customer cinema discovery from administrative CRUD, conflict checking, and financial analytics.
4. Supports digital M-Ticket QR verification, time-gated cancellations with atomic seat release, in-app activity notifications, and production deployment readiness.

---

## 3. Objectives & Scope

### Primary Objectives
- Build an editorial, responsive customer web application for discovering movies, inspecting showtimes, selecting tiered auditorium seats, and managing bookings (`/` to `/my-bookings`, `/profile`, `/notifications`).
- Guarantee zero double-booked seats under parallel HTTP traffic using MySQL InnoDB ACID transactions.
- Deliver a modular `/admin` control center supporting KPI analytics, movie/poster management, theatre/screen seat configuration, overlap-checked show scheduling, booking ledger CSV exports, customer account moderation, and configurable rules.
- Harden security (scrypt hashing, HMAC CSRF protection, magic-byte file uploads, SQL parameterization, XSS escaping, open-redirect validation, production secret validation).
- Package the project for local execution, Gunicorn WSGI serving, and Docker Compose deployment.

### Scope & Boundaries
- **In Scope:** Full customer ticketing lifecycle, admin operations & analytics, simulated payment checkout confirmation, client-side QR M-Ticket generation, persistent in-app notifications, SMTP notification service, and deployment scripts/docs.
- **Out of Scope (Current Release):** Live monetary payment gateway charging (Razorpay Test Mode integration was designed in Phase J inspection and remains unintegrated).

---

## 4. Existing System & Proposed System

### Limitations of Naive / Legacy Systems (`pre_v2` Baseline Audit)
- Read-before-write seat checks without `FOR UPDATE` allowed concurrent double allocations.
- Client-side or unvalidated inline actions lacked CSRF consistency and pooled DB lifecycle cleanup.
- Limited catalogue, generic unstyled UI, mixed inline styles across customer/admin views, and missing production deployment guards.
- Lack of customer notification center, email triggers, or structured reports/exports.

### Proposed System (**CineBook 2.0**)
- **Transactional Concurrency Core:** Serializes conflicting seat reservations using `SHOWS ... FOR UPDATE`, ordered `SEATS ... FOR UPDATE`, and `seat_allocations` primary-key enforcement inside InnoDB transactions.
- **Separated Design Systems:** Distinct dark navy/coral cinema storefront (`tokens.css` + `customer.css`) and light SaaS operations console (`admin.css`) with zero bloated JS frameworks.
- **End-to-End Observability & Communication:** Real SQL-driven charts (`Chart.js`), CSV ledger/performance exports, persistent `notifications` table + bell dropdown, and non-blocking post-commit SMTP email alerts (`email_service.py`).

---

## 5. Functional & Non-Functional Requirements

### Functional Requirements
1. **Authentication & Account Security:** Registration with complexity rules (`>= 8` chars, uppercase, lowercase, digit), login/logout, deactivated account blocking, profile edits, password updates.
2. **Movie Discovery & Showtimes:** Keyword search (title/cast/director/genre), language/genre filters, sorting, Now Showing vs. Coming Soon separation, showtime filtering by date and format (`2D`, `3D`, `IMAX`, `4DX`).
3. **Seat Selection & Booking:** Tiered map rendering (`recliner`, `premium`, `regular`), blocked booked seats, max 10 seats/reservation, server-recalculated subtotal + convenience fee, simulated checkout modal, atomic DB confirmation, unique `CB...` reference.
4. **M-Ticket & Cancellation:** HMAC-SHA256 signed QR payload rendered via `qrcode.min.js`; cancellation blocked within `cancel_cutoff_minutes` (default `30` mins); seat release frees `seat_allocations` while retaining `'Released'` audit trail in `booking_seats`.
5. **In-App Notifications & Email:** Persistent alerts + navbar unread badge on welcome, profile/password changes, booking confirmation, and cancellations; read/all-read/dismiss APIs.
6. **Admin Operations (`/admin`):** Real-time KPIs & trends, Movie CRUD + poster upload (`<= 4 MB`), Theatre/Screen creation & tier pricing, Show scheduler rejecting overlaps within movie duration + 20-minute cleanup buffer, Booking JSON modal & CSV export, Customer history/status toggle, Reports & Settings.

### Non-Functional Requirements
- **Consistency & Reliability:** ACID transactions with automatic rollback on invalid seats, conflicts, or SQL errors; email/notification errors never fail committed bookings.
- **Performance:** Thread-safe MySQL connection pool (`pool_size=12`), composite/covering SQL indexes, request-scoped read connections, selective asset loading (`Chart.js` only on admin charts, `QRCode.js` only on `/my-bookings`).
- **Security:** CSRF on all state-changing routes, scrypt password hashes, parameterized `%s` queries, `HttpOnly`/`SameSite=Lax` cookies (`Secure` under HTTPS), magic-byte image verification, strict production startup config validator.
- **Responsiveness:** Zero horizontal page overflow verified across `1440px`, `1280px`, `768px`, and `390px` viewports.

---

## 6. Technology Stack & Justification

| Layer | Technology | Justification |
| :--- | :--- | :--- |
| **Backend Framework** | Python 3 + Flask (`app.py`, Blueprint `admin_routes.py`) | Lightweight routing, explicit request/DB control, modular Blueprint separation, ideal for direct SQL transactions. |
| **Database** | MySQL 8.0 (`InnoDB`) + `mysql-connector-python` | Industry-standard RDBMS with row-level `FOR UPDATE` locking, ACID transactions, foreign keys, and native connection pooling. |
| **Templating & UI** | Jinja2 HTML5, CSS3 (`tokens.css`, `customer.css`, `admin.css`), Vanilla JS (`app.js`) | Zero build-step complexity, fast initial server-rendered page loads, full control over responsive layout and accessibility. |
| **Data Visualization & Utilities** | Vendored `Chart.js`, `Lucide Icons`, `QRCode.js` | Offline-capable static vendor bundles avoiding fragile runtime CDN dependencies. |
| **Notifications & Auth** | `Werkzeug` (`scrypt`, `ProxyFix`), stdlib `smtplib` + `hmac` | Zero bloated third-party auth/mail wrappers; built-in cryptographic signing and TLS SMTP. |
| **Deployment** | Gunicorn (`gthread`), `python-dotenv`, Docker & Docker Compose | Production WSGI concurrency, 12-factor environment config, repeatable containerized `db` + `web` stack. |

---

## 7. System Architecture

```mermaid
flowchart LR
    U["Customer / Admin Browser"] -->|HTTPS / HTTP| WSGI["Gunicorn WSGI + ProxyFix"]
    WSGI --> APP["Flask Core (app.py)"]
    WSGI --> ADM["Admin Blueprint (admin_routes.py)"]
    APP --> SEC["Security Guard (security.py: CSRF, Auth, Uploads)"]
    ADM --> SEC
    APP --> NOTIF["In-App Notifications (notification_service.py)"]
    APP --> MAIL["SMTP Email Service (email_service.py)"]
    ADM --> NOTIF
    ADM --> MAIL
    APP --> DBPOOL["MySQL Connection Pool (db.py)"]
    ADM --> DBPOOL
    NOTIF --> DBPOOL
    MAIL --> DBPOOL
    DBPOOL --> MYSQL[("MySQL 8 InnoDB (11 Tables)")]
    MAIL -->|STARTTLS| SMTP["External SMTP Relay (Optional)"]
```

---

## 8. Module Descriptions

- **`app.py`:** Initializes validated runtime config, registers `admin_bp`, attaches `ProxyFix` when behind TLS proxies, enforces global CSRF, injects global settings + customer notification summaries, and serves storefront, showtimes, seat booking, cancellations, notifications, health checks, and clean HTTP error pages (`403`, `404`, `413`, `500`).
- **`admin_routes.py`:** Protected by `@admin_required`, implements pagination, Chart.js overview payloads, CRUD forms/JSON endpoints, CSV streaming exports (`bookings`, `reports`), overlap-checked showtimes, and platform settings updates.
- **`db.py`:** Parses standard `DB_*` vars or `DATABASE_URL`/`MYSQL_URL`, enforces production secret/password validation (`validate_runtime_config`), manages a thread-safe `MySQLConnectionPool`, caches `app_settings` (30s TTL), calculates tier pricing (`compute_seat_price`), and generates HMAC M-Ticket tokens.
- **`security.py`:** Generates and timing-safely verifies per-session CSRF tokens (`hmac.compare_digest`), checks active database status on every protected request (`_load_active_session_user`), and validates uploaded poster extension + JPEG/PNG/WEBP magic bytes.
- **`notification_service.py`:** Persists typed in-app alerts cleanly on dedicated post-commit connections using `INSERT IGNORE` + `UNIQUE(user_id, event_key)` and enforces `verified=True` guards for payment alerts.
- **`email_service.py`:** Renders responsive HTML + plain-text emails from `templates/emails/` and dispatches asynchronously over stdlib `smtplib` without retaining DB locks or leaking credentials in logs.
- **`init_db.py`:** Idempotent CLI initializer and optional `--seed-demo` bootstrapper supporting both local and containerized MySQL databases.

---

## 9. Database Design & ER Diagram

CineBook uses **11 normalized InnoDB tables**: `users`, `movies`, `theatres`, `screens`, `seats`, `shows`, `bookings`, `booking_seats`, `seat_allocations`, `app_settings`, and `notifications`.

```mermaid
erDiagram
    USERS ||--o{ BOOKINGS : places
    USERS ||--o{ NOTIFICATIONS : receives
    MOVIES ||--o{ SHOWS : scheduled_in
    THEATRES ||--o{ SCREENS : contains
    SCREENS ||--o{ SEATS : defines
    SCREENS ||--o{ SHOWS : hosts
    SHOWS ||--o{ BOOKINGS : receives
    BOOKINGS ||--|{ BOOKING_SEATS : audits
    BOOKINGS ||--o{ SEAT_ALLOCATIONS : holds
    BOOKINGS |o--o{ NOTIFICATIONS : links
    SHOWS ||--o{ SEAT_ALLOCATIONS : occupies
    SEATS ||--o{ BOOKING_SEATS : referenced_by
    SEATS ||--o{ SEAT_ALLOCATIONS : allocated_as

    USERS {
        int user_id PK
        varchar email UK
        enum role
        enum status
    }
    MOVIES {
        int movie_id PK
        varchar title
        int duration_minutes
        enum status
        tinyint featured
    }
    SHOWS {
        int show_id PK
        int movie_id FK
        int screen_id FK
        datetime start_time
        decimal base_price
        enum status
    }
    BOOKINGS {
        int booking_id PK
        varchar booking_reference UK
        int user_id FK
        int show_id FK
        decimal total_amount
        enum status
    }
    SEAT_ALLOCATIONS {
        int show_id PK,FK
        int seat_id PK,FK
        int booking_id FK
    }
    NOTIFICATIONS {
        int id PK
        int user_id FK
        enum notification_type
        int related_booking_id FK
        varchar event_key
        tinyint is_read
    }
```

---

## 10. Data Flow & Workflows

### Customer Booking Workflow
```mermaid
flowchart TD
    A["Browse Now Showing (/)"] --> B["Select Movie & Showtime (/movie/id)"]
    B --> C["Load Tiered Seat Map (/show/id/seats)"]
    C --> D{"Authenticated?"}
    D -- No --> L["Redirect to /login?next=..."]
    L --> C
    D -- Yes --> E["Select Available Seats (<= 10) & Open Simulated Checkout"]
    E --> F["POST /book + CSRF Token"]
    F --> G{"InnoDB Row Lock + Seat Check OK?"}
    G -- Conflict / Invalid --> H["Rollback + Flash Error -> Return to Seat Map"]
    G -- Available --> I["Insert bookings, booking_seats, seat_allocations + Commit"]
    I --> J["Post-Commit: Trigger In-App Notification & Async Email"]
    J --> K["Display E-Ticket & QR Pass (/my-bookings)"]
```

### Admin Operations Workflow
```mermaid
flowchart TD
    AA["Admin Login (/login -> /admin/)"] --> AB["Overview KPIs & Chart.js Trends"]
    AA --> AC["Movies (/admin/movies): Add, Edit, Upload Poster, Toggle/Delete"]
    AA --> AD["Theatres (/admin/theatres): Create Multiplex, Add Screens, Set Tier Prices"]
    AA --> AE["Showtimes (/admin/shows): Schedule + 20m Overlap Validation / Cancel"]
    AA --> AF["Bookings & Customers (/admin/bookings, /admin/customers): Inspect, Cancel, Export CSV"]
    AA --> AG["Reports & Settings (/admin/reports, /admin/settings): Granularity Charts, Fee %, Cutoff"]
```

---

## 11. Seat Locking & Concurrency Management

When two customers attempt to book the exact same seat simultaneously (`T1` and `T2`):
1. Both start explicit InnoDB transactions (`conn.start_transaction()`).
2. Both execute `SELECT ... FROM shows WHERE show_id = %s ... FOR UPDATE`, causing MySQL InnoDB to serialize execution so the second thread blocks cleanly until the first commits or rolls back.
3. Both also lock target `seats` ordered by `seat_id` (`ORDER BY seat_id FOR UPDATE`) and re-verify `booking_seats WHERE show_id = %s AND seat_id IN (...) AND allocation_status IN ('Held', 'Booked') FOR UPDATE`.
4. `T1` inserts into `bookings`, `booking_seats`, and `seat_allocations` (protected by `PRIMARY KEY (show_id, seat_id)`) and commits.
5. `T2` acquires the lock, finds the seat now booked (or hits `IntegrityError`), executes `conn.rollback()`, and flashes `"Sorry! One or more selected seats were just booked by another customer."`

```mermaid
sequenceDiagram
    participant U1 as Customer A
    participant U2 as Customer B
    participant Flask as Flask (/book)
    participant DB as MySQL InnoDB

    U1->>Flask: POST /book (show=8, seat=G1)
    U2->>Flask: POST /book (show=8, seat=G1)
    Flask->>DB: Tx1 START + SELECT show FOR UPDATE
    Flask->>DB: Tx2 START + SELECT show FOR UPDATE (waits)
    DB-->>Flask: Tx1 acquires lock, verifies G1 unbooked
    Flask->>DB: Tx1 INSERT bookings, booking_seats, seat_allocations + COMMIT
    DB-->>Flask: Tx1 committed; lock released
    Flask-->>U1: 302 -> /my-bookings (Confirmed)
    DB-->>Flask: Tx2 acquires lock, finds G1 Booked in booking_seats
    Flask->>DB: Tx2 ROLLBACK
    Flask-->>U2: 302 -> /show/8/seats (Seat already booked notice)
```

---

## 12. Authentication & Security

- **Password Security:** `werkzeug.security.generate_password_hash` (`scrypt`) and `check_password_hash`; complexity rules require `>= 8` characters with uppercase, lowercase, and numeric characters.
- **Session & Cookie Protection:** `HttpOnly=True`, `SameSite="Lax"`, 8-hour `PERMANENT_SESSION_LIFETIME`, `SESSION_COOKIE_SECURE` auto-enabled in production TLS environments, `ProxyFix` header trust behind proxies, and live `users.status == 'Active'` revalidation on every protected request.
- **CSRF & Injection Defenses:** Global `@app.before_request` HMAC token checks on `POST`/`PUT`/`PATCH`/`DELETE`; parameterized `%s` SQL queries throughout; Jinja auto-escaping + `escHtml` in admin modals + `data-confirm` handlers; backslash/control-character open-redirect rejection on `next`.
- **File Uploads & Config Safety:** 4 MB `MAX_CONTENT_LENGTH`, allowed extensions `.jpg`/`.jpeg`/`.png`/`.webp`, header magic-byte validation (`_is_valid_image_bytes`), `.env` git-ignored, and strict startup refusal if `APP_ENV=production` lacks a strong 32+ char `SECRET_KEY` or real `DB_PASSWORD`.

---

## 13. Customer & Admin Functionality

- **Customer Storefront:** Personalized greeting, navbar search, Now Showing (`14`) & Coming Soon (`3`), language/genre/sort controls, movie synopsis/cast details, auditorium seat map across 3 pricing tiers, Simulated Demo Checkout modal, M-Ticket QR wallet, cutoff-protected cancellation, customer profile, and notification center.
- **Admin Control Center:** Real-time metrics (revenue, tickets, occupancy %, catalogue count, secondary summary strip), Chart.js trend/movie/occupancy/time-series visualizations, full movie/theatre/screen/show CRUD, JSON modal breakdowns, CSV exports, customer account activation controls, and dynamic fee/cutoff configuration.

---

## 14. Testing Methodology & Actual Results

Testing combined automated `app.test_client()` suites, `threading.Barrier` concurrency races, Gunicorn & Docker Compose runtime verification, and live Chromium browser checks across `1440x900`, `1280x800`, `768x1024`, and `390x844` viewports (details recorded in [TESTING_REPORT.md](TESTING_REPORT.md)):
- **Concurrency & DB Integrity (`PASS`):** 2-thread race produced `1` Confirmed booking and `1` conflict rejection; post-cleanup audit returned `0` duplicate active allocations and `0` orphaned `seat_allocations`.
- **Security & Auth (`PASS`):** Missing/invalid CSRF returned `403`; customer access to `/admin/` redirected `302`; deactivated accounts blocked; cross-customer cancel & cross-user notification actions rejected (`404`/error); backslash open-redirect `/\evil.com` neutralized to `/`; malicious disguised uploads rejected.
- **Performance Optimization (`PASS`):** Removing an unused 4-subquery `platform_stats` query on `GET /` reduced warm 5-run average homepage latency from `4.11 ms` to `2.16 ms`; MySQL `EXPLAIN` verified index range scans (`idx_show_movie_time`) and covering seat lookups (`uq_screen_seat`).
- **Notifications & Email (`PASS`):** In-app notification triggers, unread counts, duplicate blocking, and verified-payment guard passed cleanly (`PASS`). Email service passed Welcome, Confirmation, Cancellation, missing-config skip, SMTP retry with credential-free logs, and invalid recipient checks using an in-process mock (`FakeSMTP`; live external SMTP delivery was **NOT TESTED** without third-party relay credentials).
- **Responsive Browser & Deployment (`PASS`):** Zero console errors, zero broken poster images, zero horizontal overflow across all 4 viewports; Gunicorn WSGI, `DATABASE_URL` + `ProxyFix`, Docker production stack healthchecks, restart persistence (`CBA11A8A24F0`), and `mysqldump`/`mysql` backup & restore (`17` movies, `76` shows) all passed.

---

## 15. Limitations & Future Enhancements

### Current Limitations
- Checkout is simulated (`Simulated Demo Checkout`) with no live card/UPI charges or automated bank refunds.
- Third-party SMTP email delivery requires external `MAIL_*` credentials in `.env`.
- Local poster uploads live on container/host disk (`static/uploads/posters/`) unless paired with a cloud volume or external poster URLs.

### Future Enhancements
- Complete Phase J **Razorpay Payment Gateway** integration (`payments` table, timed 10-minute `hold_expires_at` holds, signature & webhook reconciliation).
- Object storage (AWS S3 / Cloudflare R2) for multi-instance uploaded posters.
- WebSocket / Server-Sent Events (SSE) for real-time live seat map updates and push notifications.

---

## 16. Conclusion & References

### Conclusion
**CineBook 2.0** demonstrates an end-to-end, production-minded engineering solution to cinema seat reservation, concurrency safety, administrative analytics, and user communication using Flask and MySQL 8 without framework bloat.

### References
- Flask Documentation — Blueprints, Sessions, and Error Handling: https://flask.palletsprojects.com/
- MySQL 8.0 Reference Manual — InnoDB Locking Reads (`SELECT ... FOR UPDATE`): https://dev.mysql.com/doc/refman/8.0/en/innodb-locking-reads.html
- Gunicorn Documentation — Worker Types & Deployment: https://docs.gunicorn.org/
- OWASP Cheat Sheet Series — CSRF & Session Management: https://cheatsheetseries.owasp.org/
- Chart.js Documentation: https://www.chartjs.org/docs/
