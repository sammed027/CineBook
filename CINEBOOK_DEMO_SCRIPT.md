# CineBook 2.0 — Live Demonstration Script (10–12 Minutes)

> **Before You Start (2-Minute Pre-Check):**
> 1. Ensure MySQL 8 is running and run `python3 init_db.py --seed-demo` (safe & idempotent; seeds missing demo shows/notifications without overwriting existing data).
> 2. Start the server: `python3 app.py` and confirm `http://127.0.0.1:5050/health` returns `{"status": "ok", "database": "connected"}`.
> 3. Open two browser windows (or normal + incognito tab): one for Customer Demo and one ready for Admin Console (`/login`).
> 4. **Key Transparency Rule:** Clearly state during checkout that payment confirmation uses **Simulated Demo Checkout** — no live money or card transaction is processed.

---

## Timed Presentation Flow

### 0:00 – 1:00 · Introduction & Login (`/login`)
- **Open:** `http://127.0.0.1:5050/login`
- **Demonstrate:** Point out the split editorial login card, Show/Hide password toggle, and Academic Prototype demo autofill box (shown only in `development` mode). Click **Customer Demo → Autofill** and sign in.
- **Explain:** Passwords use salted `scrypt` hashing (`werkzeug.security`), all POST forms carry per-session HMAC CSRF tokens, and open-redirect checks harden the `next` parameter.
- **Expected Result:** Redirects to Homepage with navbar chip showing `Aarav` and the notification bell badge.

### 1:00 – 2:30 · Homepage & Movie Discovery (`/`)
- **Open:** `http://127.0.0.1:5050/`
- **Demonstrate:** Showcase the Featured Spotlight hero (*Interstellar*), scroll to **Now Showing** (`14` films) and **Coming Soon** (`3` films). Type `"Nolan"` in search, toggle a Language chip (`English` / `Telugu`), filter by Genre, change Sort (`Rating`), and click **Reset**.
- **Explain:** Every film card and poster comes live from MySQL (`movies` + aggregated `shows` counts). Responsive 4-col desktop → 2-col mobile grid with zero heavy frameworks.
- **Expected Result:** Instant filtered movie cards with accurate counts and empty-state handling when no match exists.

### 2:30 – 3:45 · Movie Details & Showtime Selection (`/movie/7` or `/movie/1`)
- **Open:** Click **Book Tickets** on **RRR** (or **Interstellar**).
- **Demonstrate:** Switch Date selector pills (`Today` / `Tomorrow`), filter by Format (`IMAX` / `2D`), and click an open showtime pill (e.g., **10:15 AM** at **CineMax Central**).
- **Explain:** Backend groups upcoming `Scheduled` shows (`start_time > NOW()`) by date and theatre, computing real-time seat availability (`total_seats - booked_seats`).
- **Expected Result:** Opens `/show/<id>/seats` auditorium map.

### 3:45 – 5:15 · Seat Selection, Pricing & Simulated Checkout (`/show/8/seats`)
- **Open:** `/show/<id>/seats`
- **Demonstrate:** Point out **SCREEN THIS WAY**, the 3 tiers (*Recliner Lounge*, *Executive Premium*, *Classic Regular*), and booked (`×`) disabled seats. Click 1–2 available seats (e.g., `E4` + `G2`) and observe the summary sidebar updating live; click **Continue to Checkout**.
- **Explain:**
  - Frontend updates subtotal + `convenience_fee_pct` instantly for UX, **but the server recalculates every rupee inside `/book`** using `Decimal` arithmetic (`compute_seat_price`).
  - Explicitly highlight the modal header: **"Simulated Demo Checkout — No real payment is processed."**
- **Expected Result:** Modal displays Movie, Theatre, Showtime, Selected Seats, Fee, and Total Payable cleanly.

### 5:15 – 6:45 · Atomic Booking, QR M-Ticket & Notifications (`/my-bookings`, `/notifications`)
- **Demonstrate:**
  1. Click **Confirm Booking** → lands on `/my-bookings?highlight=CB...`.
  2. Click **View M-Ticket** on the highlighted cinema pass card to reveal the scannable QR code modal (`qrcode.min.js`).
  3. Click the **Notification Bell (`#notif-toggle`)** in the top navbar → point out the new unread badge (`Booking Confirmed: ...`) → click **View all notifications →** to open `/notifications` and click **Mark Read**.
- **Explain:**
  - `/book` uses `SELECT ... FOR UPDATE` on `shows` and ordered `seats` inside an InnoDB transaction plus a composite PK `(show_id, seat_id)` on `seat_allocations`—making double-booking impossible under race conditions.
  - Notifications and optional SMTP emails execute **strictly after `conn.commit()`** so DB locks never wait on mail/alerts.
- **Expected Result:** QR renders cleanly; unread badge decrements when marked read.

### 6:45 – 7:45 · Booking Cancellation & Seat Release
- **Open:** `/my-bookings`
- **Demonstrate:** Click **Cancel Ticket** on the newly booked show, accept the confirmation prompt, wait for `"Cancelled"` tab update, then briefly reopen the same show's seat map (`/show/<id>/seats`) to show the seat is bookable again.
- **Explain:** Cancellation enforces `cancel_cutoff_minutes` (`30m` before showtime), updates `booking_seats` to `'Released'` for audit history, deletes from `seat_allocations` to free inventory, and emits a cancellation notification.
- **Expected Result:** Cancelled pass moves under **Cancelled**, seat reappears as Available, and new cancellation notification appears in the bell.

### 7:45 – 11:30 · Executive Admin Control Center (`/admin/`)
- **Open:** Sign out (or switch window) → `/login` → Admin Console Autofill → `/admin/`.
- **Demonstrate:**
  1. **Overview (`/admin/`):** Show KPI cards (`Box Office Revenue`, `Tickets Sold`, `Seat Occupancy`, `Active Catalogue`), secondary counts strip, `Chart.js` graphs, and toggle `7 Days` / `14 Days` / `30 Days`.
  2. **Movies (`/admin/movies`):** Click **Edit** on a movie to show `#edit-movie-modal` and mention magic-byte checked poster uploads (`<= 4 MB`).
  3. **Theatres & Screens (`/admin/theatres`):** Click **Configure** on a screen to show dynamic Regular/Premium/Recliner tier pricing.
  4. **Showtime Conflict Guard (`/admin/shows`):** Try scheduling a show overlapping an existing slot on the same screen—show the automatic conflict rejection (`duration + 20-min cleanup buffer`).
  5. **Bookings & Customers (`/admin/bookings`, `/admin/customers`):** Click **Details** (`CB...`) to show fetched JSON breakdown, show **Export CSV**, and open **History** on a customer.
  6. **Reports & Settings (`/admin/reports`, `/admin/settings`):** Switch `Daily` / `Weekly` / `Monthly` charts and show configurable Convenience Fee % and Cutoff minutes.
- **Explain:** Every chart, count, and table on `/admin/*` queries live MySQL records—zero hardcoded dummy numbers. Role-based `@admin_required` blocks non-admin customers from all `/admin` endpoints.

### 11:30 – 12:00 · Wrap-Up & Mobile Preview
- **Demonstrate:** Press DevTools responsive mode (`390x844`) on `/` or `/admin/` briefly to show zero horizontal overflow and working mobile sidebar drawer.
- **Explain:** Packaged with Gunicorn (`Procfile`), `Dockerfile`, and `docker-compose.yml` (`mysql:8.0` + `web`), ready for Railway/Render deployment.

---

## Recovery Plan (If Something Goes Wrong Live)

| Issue During Demo | Immediate Recovery Action |
| :--- | :--- |
| **"Showtime has no available upcoming shows"** | Open `/admin/shows` (or run `python3 init_db.py --seed-demo`) to add a future showtime cleanly in 5 seconds. |
| **Port `5050` already in use when starting** | Run `PORT=5051 python3 app.py` and open `http://127.0.0.1:5051`. |
| **MySQL connection refused (`/health` returns `503`)** | Start local MySQL (`brew services start mysql` on macOS or `sudo systemctl start mysql` on Linux), then reload page. |
| **Customer has no unread notifications to show** | Book any seat using Simulated Checkout—a fresh unread confirmation notification is created immediately. |
| **Browser asks for CSRF error (`403`) on stale tab** | Reload the page (`Cmd+R` / `F5`) to refresh the per-session CSRF token and resubmit. |
