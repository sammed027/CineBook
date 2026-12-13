# CineBook 2.0 — Viva & Technical Interview Q&A (55 Questions)

---

### Section A: Flask & Python Architecture

1. **Why did you choose Flask over Django for CineBook?**  
   Flask is lightweight and gives explicit control over SQL queries, MySQL transactions, and Jinja2 templates without ORM overhead. For direct row locking (`SELECT ... FOR UPDATE`), writing parameterized MySQL queries cleanly in `app.py` and `admin_routes.py` is simpler and faster than fighting ORM abstractions.

2. **How is the Flask codebase structured modularly?**  
   Customer routes live in `app.py`, admin operations live in the `admin_bp` Blueprint (`admin_routes.py`), database pooling and helpers live in `db.py`, auth/CSRF/uploads live in `security.py`, SMTP mail lives in `email_service.py`, and in-app notifications live in `notification_service.py`.

3. **What is a Flask Blueprint and how does CineBook use it?**  
   A Blueprint groups related routes and templates into a reusable module. `admin_routes.py` defines `admin_bp = Blueprint("admin_bp", __name__, url_prefix="/admin")`, which `app.py` registers via `app.register_blueprint(admin_bp)`.

4. **What does `@app.context_processor` (`inject_globals`) do?**  
   It automatically injects shared variables—`current_user`, `current_role`, `app_settings`, `csrf_token`, `show_demo_hints`, and logged-in customer notification counts (`notif_unread_count`, `notif_preview`)—into every rendered Jinja2 template without repeating them in each route.

5. **How does `app.teardown_appcontext(close_request_db)` prevent connection leaks?**  
   Flask executes `close_request_db` at the end of every HTTP request—even if an exception occurs—closing `g._read_db` and returning the MySQL connection cleanly to `MySQLConnectionPool`.

6. **Why does CineBook use `Decimal` instead of `float` for ticket prices?**  
   Floating-point binary arithmetic (`0.1 + 0.2 = 0.30000000000000004`) introduces rounding drift in money. `db.compute_seat_price()` and `/book` use Python `Decimal` with `.quantize(Decimal("0.01"))` to match MySQL `DECIMAL(10,2)` accurately.

7. **How does `validate_runtime_config()` protect production startups?**  
   Called on import in `app.py`, it verifies valid `DB_HOST`/`DB_USER`/`DB_NAME`/`DB_PORT` and, when `APP_ENV=production`, fails fast with a `RuntimeError` if `SECRET_KEY` is `< 32` characters/placeholder or `DB_PASSWORD` is missing.

8. **How do custom `@app.errorhandler` functions (`403`, `404`, `413`, `500`) improve security?**  
   They catch HTTP and server errors and render `templates/error.html` cleanly instead of leaking raw Python stack traces or server paths to users when `FLASK_DEBUG=0`.

---

### Section B: MySQL, Schema & Database Design

9. **Why use MySQL 8 InnoDB instead of SQLite or MyISAM?**  
   SQLite locks the whole database file during writes and MyISAM lacks transactions and row-level locking. InnoDB provides ACID transactions, foreign keys, and row-level `SELECT ... FOR UPDATE` concurrency locks needed for simultaneous seat booking.

10. **What is the difference between a Primary Key and a Foreign Key in CineBook?**  
    A Primary Key uniquely identifies every row in a table (e.g., `movie_id` in `movies`, or composite PK `(show_id, seat_id)` in `seat_allocations`). A Foreign Key enforces referential integrity across tables (e.g., `shows.screen_id` references `screens.screen_id`).

11. **Why does `seats` have a `UNIQUE KEY uq_screen_seat(screen_id, row_label, seat_number)`?**  
    It prevents accidentally creating two `A1` seats in the same auditorium screen while allowing different screens (`Screen 1` and `Audi 1`) to each have their own `A1` seat.

12. **Why does CineBook separate `booking_seats` from `seat_allocations`?**  
    `booking_seats` preserves complete historical records (`'Booked'` → `'Released'` on cancellation) for financial audits and admin reports, whereas `seat_allocations` holds ONLY currently occupied seats (`PRIMARY KEY (show_id, seat_id)`) and is deleted on cancellation so seats can be re-booked cleanly.

13. **Explain the foreign-key delete rules on `notifications`.**  
    `user_id` uses `ON DELETE CASCADE` (deleting a user removes their notifications), while `related_booking_id` uses `ON DELETE SET NULL` (if a booking row is ever purged, the notification record stays intact with a `NULL` link rather than failing integrity checks).

14. **Which composite indexes speed up CineBook's most frequent queries?**  
    `idx_show_movie_time(movie_id, start_time)` speeds up movie showtime lookups (`EXPLAIN` index range scan), `idx_movies_status_feat_rating` accelerates homepage sorting, and `idx_notif_user_unread_date` makes unread notification counts fast.

15. **How does `init_db.py` stay idempotent without deleting production data?**  
    `schema.sql` uses `CREATE TABLE IF NOT EXISTS` and `INSERT ... WHERE NOT EXISTS`, and `init_db.py --seed-demo` checks `COUNT(*)` before seeding sample users, shows, or starter notifications—so re-running it never drops tables or overwrites user data.

16. **Why did MySQL `REPEATABLE READ` cause stale counts before our Phase K/L fix?**  
    In InnoDB `REPEATABLE READ`, a persistent read connection (`g._read_db` opened by `@login_required`) sees a snapshot frozen at its first query—so commits made on a separate write connection (`conn = get_db()`) weren't visible on `g._read_db`. Opening a fresh connection (`fresh=True` / inside `email_service.py`) guarantees post-commit visibility.

---

### Section C: Transactions, ACID, Locks & Concurrency

17. **Explain the 4 ACID properties using CineBook's `/book` route.**  
    - **Atomicity:** Either `bookings`, `booking_seats`, and `seat_allocations` all commit together, or `conn.rollback()` undoes everything.
    - **Consistency:** Server-calculated `total_amount` and foreign-key/PK constraints always remain valid.
    - **Isolation:** `SELECT ... FOR UPDATE` prevents concurrent users from seeing or claiming an uncommitted seat.
    - **Durability:** Once `conn.commit()` returns, MySQL persists the booking across server restarts (verified via Docker restart test).

18. **How does `SELECT ... FOR UPDATE` prevent a double booking?**  
    In `/book`, `SELECT ... FROM shows ... FOR UPDATE` and `SELECT ... FROM seats ... FOR UPDATE` acquire exclusive InnoDB row locks. Any second concurrent transaction requesting that show/seat blocks until the first commits, then reads the newly inserted row and aborts with `"just booked"`.

19. **What is a Race Condition in movie ticketing?**  
    It occurs when two customers read seat `G1` as "Available" at the exact same millisecond before either inserts a booking. Without locking, both insert and double-sell `G1`. CineBook blocks this via `FOR UPDATE` + `seat_allocations` PK.

20. **How does CineBook prevent Deadlocks when booking multiple seats?**  
    Suppose User A books `[seat 5, seat 2]` and User B books `[seat 2, seat 5]`. `app.py` executes `seat_ids = sorted(set(seat_ids))` and locks rows with `ORDER BY seat_id FOR UPDATE`, guaranteeing every transaction locks seats in the exact same ascending order—eliminating circular wait deadlocks.

21. **How did you test concurrency objectively?**  
    Using Python `threading.Barrier(2)` to release two authenticated sessions simultaneously on `POST /book` for the same `seat_id`. Exactly `1` thread confirmed and `1` received the conflict rejection flash.

22. **What happens during booking cancellation inside the DB transaction?**  
    `/cancel/<booking_id>` locks the booking row (`WHERE booking_id = %s AND user_id = %s FOR UPDATE`), checks `Confirmed` status and `cancel_cutoff_minutes`, sets `bookings.status = 'Cancelled'`, updates `booking_seats.allocation_status = 'Released'`, deletes from `seat_allocations`, and commits.

23. **How does Showtime Scheduling prevent overlapping shows?**  
    `admin_routes.py` computes `end_dt = start_dt + duration + 20 minutes` (cleanup buffer) and queries `shows` on the same `screen_id` where `NOT (sh.end_time <= start_dt OR sh.start_time >= end_dt)`, rejecting overlapping entries cleanly.

---

### Section D: Security, Auth, Sessions & CSRF

24. **How are passwords stored in CineBook?**  
    Using Werkzeug's `generate_password_hash()` (which uses salted `scrypt` by default in Werkzeug 3.x) and verified via `check_password_hash()`. Plain-text passwords are never stored or logged.

25. **What password strength rules does CineBook enforce?**  
    `db.validate_password_strength()` requires at least 8 characters, at least one uppercase letter, one lowercase letter, and one digit.

26. **How does CineBook's CSRF protection work?**  
    `security.get_csrf_token()` stores a 32-byte URL-safe random token in the signed Flask session. Every `POST`/`PUT`/`PATCH`/`DELETE` goes through `@app.before_request` → `verify_csrf()`, which compares the submitted `csrf_token` (or `X-CSRF-Token` header) using constant-time `hmac.compare_digest()` and aborts `403` on mismatch.

27. **What happens if an admin deactivates a user while that user is already logged in?**  
    Every `@login_required` and `@admin_required` call invokes `_load_active_session_user()`, which queries `users.status` from MySQL on that request—if `status != 'Active'`, it runs `session.clear()` and boots the user to `/login`.

28. **How does CineBook prevent SQL Injection?**  
    All user inputs (search queries, filters, IDs, forms) are passed via parameterized tuple placeholders (`%s`) in `mysql-connector-python`, separating SQL structure from data. Even dynamic filter lists only append static column clauses with `%s` placeholders.

29. **How does CineBook prevent XSS (Cross-Site Scripting)?**  
    Jinja2 auto-escapes template variables (`{{ ... }}`), JavaScript modals in `bookings.html` and `customers.html` run `escHtml()` before `innerHTML` insertion, and destructive forms use `data-confirm="..."` with `app.js` listeners instead of raw inline string interpolation (`onsubmit="return confirm('... {{ var }}')"`).

30. **What is an Open Redirect vulnerability, and how did you fix it in `/login`?**  
    An attacker crafts `/login?next=//evil.com` or `/login?next=/\evil.com` so the victim redirects off-site after login. `app.py` checks `next_url.startswith("/")`, blocks `//`, and rejects backslashes (`\`) and newlines (`\r`, `\n`).

31. **How are uploaded movie posters secured?**  
    `app.config["MAX_CONTENT_LENGTH"]` caps uploads at `4 MB` (`413` over limit), `security.save_uploaded_poster` sanitizes filenames via `secure_filename`, checks extension whitelist (`.jpg/.jpeg/.png/.webp`), reads the first 16 header bytes (`_is_valid_image_bytes`) to verify real JPEG/PNG/WEBP magic bytes, and saves under a random UUID filename.

32. **Explain the session cookie security flags used in CineBook.**  
    `SESSION_COOKIE_HTTPONLY=True` blocks JavaScript `document.cookie` access (mitigating XSS cookie theft), `SESSION_COOKIE_SAMESITE="Lax"` mitigates cross-site POST CSRF, `PERMANENT_SESSION_LIFETIME=timedelta(hours=8)` expires idle sessions, and `SESSION_COOKIE_SECURE=1` restricts cookies to HTTPS in production.

33. **How do you prevent a customer from cancelling or deleting another customer's bookings or notifications?**  
    Every query scopes strictly by `session["user_id"]`: `WHERE booking_id = %s AND user_id = %s` in `/cancel/<id>` and `WHERE id = %s AND user_id = %s` in `/notifications/<id>/read` and `/delete`.

---

### Section E: APIs, QR Tickets & Frontend

34. **What is the difference between server-rendered routes and JSON API endpoints in CineBook?**  
    Pages like `/`, `/movie/<id>`, and `/admin/bookings` render Jinja2 HTML server-side, whereas `/health`, `/admin/bookings/<id>/json`, `/admin/customers/<id>/json`, and `fetch` calls to `/notifications/<id>/read` return JSON responses (`jsonify(...)`) for dynamic modals and dropdowns.

35. **How are M-Ticket QR codes generated and signed?**  
    The backend computes `sig = hmac.new(secret_key, f"{booking_reference}:{show_id}", sha256).hexdigest()[:12].upper()` (`qr_payload = CINEBOOK|ref|show_id|sig`). On `/my-bookings`, `static/vendor/qrcode.min.js` renders that signed payload into a `128x128` QR pass client-side.

36. **Why verify QR tokens with an HMAC signature instead of just encoding the booking reference?**  
    A booking reference alone could be guessed if someone tried sequential or forged strings; adding a 12-char `SECRET_KEY` HMAC allows gate scanners verifying server-side to detect forged QR payloads immediately.

37. **Why did you design separate CSS files (`tokens.css`, `customer.css`, `admin.css`) instead of Bootstrap or Tailwind?**  
    Separating `tokens.css` (shared color/font/spacing scale) from dark-navy `customer.css` and light-SaaS `admin.css` gives complete visual distinction between storefront and back-office, eliminates external CSS bloat, and avoids loading admin table rules on customer pages.

38. **How does CineBook ensure price accuracy if someone edits `data-price` in browser DevTools?**  
    `data-price` is used ONLY for UI preview calculation in `app.js`. On `POST /book`, the backend reads ONLY `show_id` and `seat_ids[]`, then computes the authoritative price and fee from MySQL `shows`, `seats`, and `app_settings` inside the transaction.

39. **Why load `chart.umd.min.js` and `qrcode.min.js` only on specific pages?**  
    Loading `Chart.js` (`201 KB`) only in `overview.html` / `reports.html` and `QRCode.js` (`19.5 KB`) only in `bookings.html` keeps the customer Homepage and Seat Selection pages fast and lightweight.

40. **How did you fix the `platform_stats` performance issue in Phase H?**  
    After Phase C removed the decorative statistics strip from `templates/index.html`, `app.py` was still executing a 4-subquery `COUNT(*)` query (`platform_stats`) on every `/` visit. Removing that dead query cut average warm `/` latency from `4.11 ms` to `2.16 ms`.

---

### Section F: Notifications, Email & Payment Concepts

41. **Why must email sending NEVER happen inside a MySQL `FOR UPDATE` transaction?**  
    SMTP network I/O can take seconds or hang on timeouts. Holding MySQL locks open during network calls stalls other customers trying to book on the same show. CineBook calls `email_service` strictly after `conn.commit()` and `conn.close()` on a background daemon thread.

42. **How does CineBook ensure SMTP failures don't break confirmed bookings?**  
    `_deliver_smtp()` catches `(smtplib.SMTPException, OSError)`, performs 1 bounded retry, logs only the exception type & `host:port` (zero credentials), and returns cleanly without throwing or rolling back the booking.

43. **How does `notification_service.py` prevent duplicate in-app notifications?**  
    The `notifications` table defines `UNIQUE KEY uq_notif_user_event (user_id, event_key)` and inserts use `INSERT IGNORE`. Even if a confirmation or welcome trigger runs twice for the same `(user_id, booking_id)`, MySQL discards the duplicate cleanly.

44. **Why does `notify_inapp_payment_verified` require `verified=True`?**  
    A client browser must never be trusted to emit a "Payment Verified" notification directly via a fake form/API call; only trusted server-side payment/webhook verification code may pass `verified=True`.

45. **How does CineBook handle checkout payments right now, and how would Razorpay work?**  
    Currently checkout is a clearly labelled **Simulated Demo Checkout**. To integrate real Razorpay (as planned in Phase J): backend creates a 10-minute `hold_expires_at` reservation (releasing DB row locks immediately), generates a Razorpay Order ID, frontend opens Razorpay Checkout, and backend verifies `razorpay_signature` + amount/currency + webhook events before marking the booking `Confirmed`.

46. **Why shouldn't you hold MySQL `FOR UPDATE` row locks while waiting for a user to type UPI/card details in Razorpay?**  
    User payment entry takes 30–300+ seconds, which exhausts MySQL connection pools and lock wait timeouts (`innodb_lock_wait_timeout`). Instead, production gateways use short-lived **timed database holds (`hold_expires_at`)** committed quickly, with automatic expiry cleanup.

---

### Section G: Gunicorn, Docker, Testing & Deployment

47. **Why do we use Gunicorn instead of `python3 app.py` in production?**  
    Flask's `app.run()` uses Werkzeug's single-process development server (which isn't built for concurrent production traffic and shouldn't run with `debug=True`). Gunicorn runs multiple worker processes (`--workers 2 --worker-class gthread --threads 4`) with graceful worker restarts.

48. **What does `ProxyFix` do in cloud deployments like Railway or Render?**  
    Cloud load balancers terminate TLS (HTTPS) and forward plain HTTP to the Gunicorn container with `X-Forwarded-Proto: https` and `X-Forwarded-Host`. `ProxyFix` translates those headers so Flask knows the external connection is HTTPS and sets `Secure` cookies and `https://` links accurately.

49. **Why does `docker-compose.yml` use `depends_on: db: condition: service_healthy`?**  
    Container start ≠ database readiness (`mysql:8.0` needs ~10–15 seconds to initialize InnoDB on first boot). Pairing `mysqladmin ping` healthchecks with `condition: service_healthy` and `init_db.py`'s `wait_for_db()` prevents Flask from crashing at boot.

50. **Why shouldn't `Dockerfile` run as `root`?**  
    If a vulnerability occurs in an application process, running as non-root (`USER cinebook`) minimizes container host privilege exposure while still granting write access only to `/app/static/uploads`.

51. **Why did you create both `Dockerfile` and `docker-compose.yml` + `Procfile`?**  
    `docker-compose.yml` runs the entire two-tier app (`web` + `mysql:8.0`) locally with one command; `Dockerfile` deploys directly to Docker-enabled PaaS (Railway/Render), and `Procfile` supports Python buildpack deployments.

52. **Why doesn't Render's free tier work out-of-the-box for persistent MySQL + poster uploads?**  
    Render has no native managed MySQL add-on (free Postgres expires after 30 days), free web services spin down after 15m idle, and free disk storage is ephemeral across deploys. That's why Railway (native MySQL + persistent Volume) or Render + TiDB Cloud Starter (using Poster URLs) is recommended.

53. **How do you back up and restore MySQL 8 safely without breaking GTIDs?**  
    Using `mysqldump --single-transaction --set-gtid-purged=OFF movie_booking > backup.sql` (takes a consistent non-blocking InnoDB snapshot) and restoring via `mysql movie_booking < backup.sql`.

54. **What does the `/health` endpoint verify?**  
    It executes a lightweight `SELECT 1 AS ok` against the MySQL connection pool and returns HTTP `200` (`{"status":"ok","database":"connected","env":...}`), or HTTP `503` if MySQL is unreachable—allowing Docker/Railway/Render load balancers to detect unhealthy nodes automatically.

55. **How did you ensure no secrets or personal data are exposed on GitHub?**  
    Credentials live exclusively in `.env` (excluded via `.gitignore` and `.dockerignore`), `.env.example` contains only placeholder keys, `APP_ENV=production` rejects placeholder `SECRET_KEY`s, and SMTP failures log only exception class names without usernames/passwords.
