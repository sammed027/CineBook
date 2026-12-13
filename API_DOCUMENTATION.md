# CineBook 2.0 — API & Route Documentation

All `POST` endpoints enforce per-session HMAC CSRF validation via `csrf_token` (form field) or `X-CSRF-Token` (fetch header). Unauthenticated protected routes redirect to `/login`; unauthorized customer access to `/admin/*` redirects to `/`.

---

## 1. Customer & Public Routes (`app.py`)

| Method | Path | Auth | Purpose & Key Inputs |
| :--- | :--- | :--- | :--- |
| `GET` | `/` | Public | Homepage storefront. Query params: `q` (search), `genre`, `language`, `sort` (`featured`, `rating`, `duration`, `shows`, `title`). |
| `GET` | `/movie/<movie_id>` | Public | Movie detail sheet & grouped showtimes by date and theatre. |
| `GET` | `/show/<show_id>/seats` | Public | Interactive auditorium seat map & server-computed tier pricing. |
| `GET, POST` | `/register` | Public | Customer sign-up (`name`, `email`, `password`, `confirm_password`). Validates password policy; triggers welcome email + notification. |
| `GET, POST` | `/login` | Public | Sign-in (`email`, `password`, optional `next` validated against open redirects). Rejects inactive accounts. |
| `GET` | `/logout` | Session | Clears session and redirects to `/`. |
| `GET, POST` | `/profile` | `@login_required` | View stats/recent history; `action=update_info` (`name`) or `action=change_password` (`current_password`, `new_password`, `confirm_password`). |
| `POST` | `/book` | `@login_required` | Atomic InnoDB seat reservation (`show_id`, `seat_ids[]`, max 10 seats). Triggers confirmation email + in-app notification. |
| `GET` | `/my-bookings` | `@login_required` | Upcoming, Completed, and Cancelled tickets + HMAC-signed `qr_payload` + `highlight` ref focus. |
| `POST` | `/cancel/<booking_id>` | `@login_required` | Owner-verified booking cancellation (enforces `cancel_cutoff_minutes`); releases `seat_allocations`; triggers email + notification. |
| `GET` | `/notifications` | `@login_required` | Notification Activity Center (`?filter=all` \| `unread`). |
| `POST` | `/notifications/<notif_id>/read` | `@login_required` | Marks single owned notification read. Supports `X-Requested-With: fetch` returning `{"ok": true, "unread_count": N}` (or `404`). |
| `POST` | `/notifications/read-all` | `@login_required` | Marks all unread notifications read (`{"ok": true, "unread_count": 0}` on fetch). |
| `POST` | `/notifications/<notif_id>/delete` | `@login_required` | Deletes single owned notification (`404` if not owned/missing on fetch). |
| `GET` | `/health` | Public | Health check returning JSON `{"status": "ok", "database": "connected", "env": ...}` (`503` if DB unreachable). |

---

## 2. Admin Routes (`admin_routes.py`, `@admin_required`)

| Method | Path | Purpose & Key Inputs |
| :--- | :--- | :--- |
| `GET` | `/admin/` | Overview dashboard (`?period=7d\|14d\|30d`): KPIs, Chart.js datasets, recent bookings, live activity log. |
| `GET` | `/admin/movies` | Movie catalogue (`?q=`, `?status=`, `?page=`). |
| `POST` | `/admin/movies/add` | Create movie (supports optional `poster_file` upload <= 4 MB JPG/PNG/WEBP with magic-byte check). |
| `POST` | `/admin/movies/<movie_id>/edit` | Update movie metadata / poster. |
| `POST` | `/admin/movies/<movie_id>/toggle` | Toggle movie `Active` ↔ `Inactive`. |
| `POST` | `/admin/movies/<movie_id>/featured` | Toggle homepage Spotlight status. |
| `POST` | `/admin/movies/<movie_id>/delete` | Hard-deletes movie if unscheduled, or safely marks `Inactive` when historical shows exist. |
| `GET` | `/admin/theatres` | Lists multiplexes, screens, capacities, and tier rates. |
| `POST` | `/admin/theatres/add` | Atomically creates theatre, initial screen, and generated row/seat map. |
| `POST` | `/admin/theatres/<theatre_id>/edit` | Updates theatre name, location, amenities. |
| `POST` | `/admin/screens/add` | Adds auditorium screen and generates seat layout. |
| `POST` | `/admin/screens/<screen_id>/edit` | Updates screen metadata and Regular/Premium/Recliner tier prices. |
| `GET` | `/admin/shows` | Show scheduler (`?status=upcoming\|past\|cancelled\|all`, `?movie_id=`, `?page=`). |
| `POST` | `/admin/shows/add` | Schedules future show; rejects screen overlaps including a 20-minute cleanup buffer. |
| `POST` | `/admin/shows/<show_id>/cancel` | Cancels show, cancels linked confirmed bookings, releases seats, and notifies affected customers. |
| `GET` | `/admin/bookings` | Booking ledger (`?q=`, `?status=`, `?date_from=`, `?date_to=`, `?page=`). |
| `GET` | `/admin/bookings/<booking_id>/json` | Returns JSON reservation & seat price breakdown for detail modal. |
| `POST` | `/admin/bookings/<booking_id>/cancel` | Cancels confirmed booking, releases seats, notifies customer. |
| `GET` | `/admin/bookings/export` | Downloads filtered bookings CSV (`cinebook_bookings_report.csv`). |
| `GET` | `/admin/customers` | Registered customers (`?q=`, `?status=Active\|Inactive`, `?page=`). |
| `GET` | `/admin/customers/<user_id>/json` | Returns JSON customer profile summary & up to 15 booking records. |
| `POST` | `/admin/customers/<user_id>/toggle` | Activates/deactivates customer account (blocks self/admin deactivation). |
| `GET` | `/admin/reports` | Daily/Weekly/Monthly revenue & booking charts, movie/theatre performance (`?granularity=`). |
| `GET` | `/admin/reports/export` | Downloads movie performance CSV (`cinebook_performance_report.csv`). |
| `GET, POST` | `/admin/settings` | Updates `app_settings` (`action=app_settings`) or admin profile/password (`action=admin_profile`). |
