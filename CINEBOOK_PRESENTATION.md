# CineBook 2.0 — Project Presentation Deck (15 Slides)

---

## Slide 1 — Title
### **CineBook 2.0: Movie Ticket Booking & Seat Allocation System**
- **Tagline:** Full-Stack Cinema Ticketing Platform with InnoDB Seat-Locking & SaaS Operations Console
- **Presented By:** Team 09 — `[Team Member Names & Roll Numbers]`
- **Guided By:** `[Faculty Guide Name]`
- **Institution:** `[Department Name]`, `[College Name]` (`[Academic Year]`)

---

## Slide 2 — Introduction
- Cinema ticketing demands accurate real-time seat inventory, fast showtime discovery, and clear back-office analytics.
- **CineBook 2.0** transforms a basic prototype into a cohesive, production-structured web application built with **Flask**, **MySQL 8 (InnoDB)**, and **Vanilla JS**.
- Serves two distinct user personas:
  - **Moviegoers:** Midnight-navy editorial storefront (`#091320` + `#e84a5f` coral).
  - **Multiplex Administrators:** Clean light SaaS operations dashboard (`#f5f7fa` + `#ffffff`).

---

## Slide 3 — Problem Statement
- **Double-Booking Risk:** Unsynchronized read-then-insert queries allow two users to book the same seat simultaneously.
- **Price Tampering Risk:** Relying on frontend prices exposes applications to tampered checkout payloads.
- **Operational Blind Spots:** Lack of overlap protection when scheduling shows, sparse analytics, and missing audit trails upon seat cancellation.
- **Fragmented Experience:** Generic UIs without clear digital tickets, notification history, or production readiness.

---

## Slide 4 — Objectives
1. Guarantee **zero double bookings** using MySQL InnoDB pessimistic row locks and database constraints.
2. Enforce **server-side pricing & validation** for tiered auditorium seats (`Regular`, `Premium`, `Recliner`).
3. Provide a complete **customer journey**: Discovery → Showtimes → Seat Map → Simulated Checkout → QR M-Ticket → Notifications & Cancellation.
4. Build a database-driven **Admin Control Center** covering Movies, Theatres, Showtimes, Bookings, Customers, Reports, and Settings.
5. Harden security (CSRF, scrypt, magic-byte upload checks) and prepare **Gunicorn + Docker** cloud deployment.

---

## Slide 5 — Proposed Solution
- **Atomic Booking Core:** Serializes conflicting seat reservations via `SELECT ... FOR UPDATE` and `seat_allocations` primary-key enforcement.
- **Separated Architecture:** Modular Flask entry (`app.py`) + Admin Blueprint (`admin_routes.py`) + isolated Security (`security.py`), Mail (`email_service.py`), and Notifications (`notification_service.py`) services.
- **Audit-Friendly Cancellation:** Deletes active slot in `seat_allocations` while preserving historical records as `'Released'` in `booking_seats`.
- **Self-Contained & Fast:** Thread-safe MySQL pool, composite indexes, and vendored UI assets (`Chart.js`, `Lucide`, `QRCode.js`).

---

## Slide 6 — Technology Stack
- **Backend:** Python 3, Flask 3, Werkzeug (`scrypt`, `ProxyFix`), Gunicorn (`gthread`), `python-dotenv`
- **Database:** MySQL 8.0 (`InnoDB` engine, `mysql-connector-python` connection pooling)
- **Frontend:** Jinja2 HTML5, CSS3 Design Tokens (`tokens.css`, `customer.css`, `admin.css`), Vanilla JS (`app.js`)
- **Libraries (Vendored):** `Chart.js` (analytics), `Lucide Icons` (UI icons), `QRCode.js` (M-Tickets)
- **DevOps & Mail:** Stdlib `smtplib` (STARTTLS), Docker, Docker Compose, `init_db.py`

---

## Slide 7 — System Architecture
- **Presentation Tier:** Dark-navy Customer UI & Light-workspace Admin SaaS UI (`1440px` desktop down to `390px` mobile).
- **Application Tier:** Gunicorn WSGI + `ProxyFix` → Flask Core & Admin Blueprint → Global CSRF + Role Decorators.
- **Service Tier:** Transactional Notification Service & Non-Blocking Post-Commit SMTP Email Service.
- **Data Tier:** Thread-safe MySQL Connection Pool → 11-table InnoDB Schema with foreign keys & composite indexes.

---

## Slide 8 — Database Design
- **11 Normalized InnoDB Tables:**
  - Core Catalog: `movies`, `theatres`, `screens`, `seats` (`UNIQUE(screen_id, row_label, seat_number)`)
  - Scheduling & Sales: `shows`, `bookings`, `booking_seats` (historical audit), `seat_allocations` (`PK(show_id, seat_id)`)
  - Users & System: `users`, `app_settings`, `notifications` (`UNIQUE(user_id, event_key)`)
- **Key Performance Indexes:** `idx_show_movie_time`, `idx_movies_status_feat_rating`, `idx_notif_user_unread_date`.

---

## Slide 9 — Customer Module
- **Storefront (`/`):** Spotlight Hero, Now Showing (`14` films) & Coming Soon (`3` films), search, language/genre filters, and sorting.
- **Movie Details (`/movie/<id>`):** Date tabs, format chips (`2D`/`3D`/`IMAX`/`4DX`), theatre slots with availability indicators.
- **Auditorium & Checkout (`/show/<id>/seats`):** 3 seat categories, live subtotal + fee calculator, **Simulated Demo Checkout** modal.
- **M-Tickets & Activity (`/my-bookings`, `/notifications`, `/profile`):** Client-side QR M-Ticket (`HMAC`-signed payload), cutoff cancellation (`30m`), and bell dropdown notifications.

---

## Slide 10 — Admin Module (`/admin`)
- **Overview Dashboard:** Live box-office revenue, tickets sold, seat occupancy %, and 3 `Chart.js` visualizations.
- **Movies & Theatres:** Add/Edit/Spotlight/Safe Delete, magic-byte validated poster upload (`<= 4 MB`), customizable rows/columns and category prices.
- **Showtimes & Bookings:** Conflict detection (`duration + 20m buffer`), booking detail modal (`/json`), and **Export CSV**.
- **Customers, Reports & Settings:** Account activation/deactivation, Daily/Weekly/Monthly reports, and live convenience fee / cutoff configuration.

---

## Slide 11 — Booking Concurrency & Security
- **Concurrency Protection:**
  1. `conn.start_transaction()`
  2. `SELECT ... FROM shows ... FOR UPDATE` + `SELECT ... FROM seats ... ORDER BY seat_id FOR UPDATE`
  3. Recheck `booking_seats` `FOR UPDATE` + insert into `seat_allocations (show_id, seat_id)`
  4. Automatic `conn.rollback()` on any error or conflict.
- **Security Controls:** Per-session HMAC CSRF tokens, `scrypt` passwords, `HttpOnly`/`SameSite`/`Secure` cookies, SQL `%s` parameterization, magic-byte upload checks, and strict production env checks.

---

## Slide 12 — Testing & Results
- **Concurrency Race (`PASS`):** 2 parallel `threading.Barrier` threads on the same seat produced **1 Confirmed** and **1 conflict block** (`0` duplicates).
- **DB Integrity (`PASS`):** Verified `0` duplicate active seat allocations and `0` orphaned `seat_allocations`.
- **Security & Performance (`PASS`):** CSRF (`403`), Admin isolation (`302`), upload magic-byte rejection, backslash open-redirect fix; warm `GET /` latency dropped `4.11 ms → 2.16 ms`.
- **UI & Deployment (`PASS`):** `0` console errors & `0` horizontal overflow (`1440px`–`390px`); verified Gunicorn, `ProxyFix`, Docker restart persistence, and `mysqldump` restore. *(External SMTP inbox **NOT TESTED** without live credentials.)*

---

## Slide 13 — Limitations
- **Simulated Checkout:** Payment step confirms demo reservations without charging real money or calling Razorpay APIs.
- **SMTP Credentials Required:** Live inbox delivery depends on external SMTP credentials configured in `.env`.
- **Ephemeral Free-Tier Uploads:** Local uploaded posters require a persistent volume (e.g., Railway Volume) or external HTTPS URLs in cloud deployments.

---

### Slide 14 — Future Enhancements
- **Razorpay Test/Live Gateway (Phase J):** Timed 10-minute `hold_expires_at` holds, `payments` ledger, backend signature & webhook verification.
- **Cloud Object Storage:** Migrate poster uploads to S3 / Cloudflare R2 for multi-instance horizontal scaling.
- **Live Push Updates:** Add SSE or WebSockets for instant seat-map occupancy refresh and live bell alerts.

---

### Slide 15 — Conclusion
- **Summary:** CineBook 2.0 delivers a cohesive customer ticketing platform and SaaS operations suite engineered around real database concurrency safety, clean UI separation, security hardening, and deployment readiness.
- **Ready for Live Demo & Questions!**
