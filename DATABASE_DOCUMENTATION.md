# CineBook 2.0 — Database Documentation

## 1. Engine & Conventions
- **Database Engine:** MySQL 8.0 (`InnoDB`) with `utf8mb4` / `utf8mb4_unicode_ci`.
- **Pool:** `mysql.connector.pooling.MySQLConnectionPool` (`pool_size=12`, thread-safe singleton in `db.py`, `pool_reset_session=True`).
- **Connection Strategy:** Read queries share a request-scoped connection (`g._read_db`) closed at teardown; all state-changing operations and post-commit email/notification lookups open dedicated pooled connections so transactions and `REPEATABLE READ` snapshots remain isolated.

---

## 2. Entity-Relationship Overview

```
users (1) ──────< bookings (N) >────── shows (1) >────── movies (1)
  │                  │                   │
  │                  ├─< booking_seats   └──────> screens (1) >── theatres (1)
  │                  │        │                       │
  │                  └─< seat_allocations >───────────┴──< seats (N)
  │
  └──────< notifications (N) ──(optional FK)──> bookings

app_settings (standalone key-value config table)
```

---

## 3. Tables, Constraints & Indexes

| Table | Primary Key | Key Columns | Relationships & Constraints | Performance Indexes |
| :--- | :--- | :--- | :--- | :--- |
| `users` | `user_id` | `name`, `email` (UNIQUE), `password_hash`, `role` (`user`/`admin`), `status` (`Active`/`Inactive`), `created_at` | Unique `email`. | PK + `email` unique index. |
| `movies` | `movie_id` | `title`, `genre`, `language`, `duration_minutes`, `certificate`, `rating`, `release_year`, `release_date`, `director`, `cast_summary`, `description`, `poster_url`, `featured`, `status` (`Active`/`Coming Soon`/`Inactive`) | Referenced by `shows`. | `idx_movies_status_feat_rating(status, featured, rating)` |
| `theatres` | `theatre_id` | `name`, `location`, `amenities` | Parent of `screens`. | PK (`theatre_id`). |
| `screens` | `screen_id` | `theatre_id`, `screen_name`, `screen_type` | FK `theatre_id -> theatres(theatre_id)`. | FK index on `theatre_id`. |
| `seats` | `seat_id` | `screen_id`, `row_label`, `seat_number`, `seat_type` (`regular`/`premium`/`recliner`), `price` | FK `screen_id -> screens(screen_id)`; `UNIQUE uq_screen_seat(screen_id, row_label, seat_number)`. | `uq_screen_seat` covering index. |
| `shows` | `show_id` | `movie_id`, `screen_id`, `start_time`, `end_time`, `language`, `format`, `base_price`, `status` (`Scheduled`/`Cancelled`/`Completed`) | FK `movie_id -> movies`, `screen_id -> screens`. | `idx_show_movie_time`, `idx_shows_status_time`, `idx_shows_screen_status_time`. |
| `bookings` | `booking_id` | `booking_reference` (UNIQUE), `user_id`, `show_id`, `total_amount`, `status` (`Confirmed`/`Cancelled`), `booked_at`, `cancelled_at` | FK `user_id -> users`, `show_id -> shows`. | `idx_bookings_status_date`, `idx_bookings_user_date`. |
| `booking_seats` | `booking_seat_id` | `booking_id`, `show_id`, `seat_id`, `price`, `allocation_status` (`Held`/`Booked`/`Released`) | Historical audit ledger per reservation; FK `booking_id`, `show_id`, `seat_id`. | `idx_booking_seat_history`, `idx_bs_show_status`, `idx_bs_status_booking`. |
| `seat_allocations` | `(show_id, seat_id)` | `show_id`, `seat_id`, `booking_id`, `allocated_at` | Composite PK guarantees physical uniqueness of active occupied seats per show; deleted upon cancellation. | Composite PK `(show_id, seat_id)`, FKs `seat_id`, `booking_id`. |
| `app_settings` | `setting_key` | `setting_key`, `setting_value`, `updated_at` | Stores `site_name`, `default_city`, `convenience_fee_pct`, `cancel_cutoff_minutes`, `support_email`. | PK (`setting_key`). |
| `notifications` | `id` | `user_id`, `title`, `message`, `notification_type`, `related_booking_id` (NULL), `event_key` (NULL), `is_read`, `created_at` | FK `user_id -> users (ON DELETE CASCADE)`, `related_booking_id -> bookings (ON DELETE SET NULL)`; `UNIQUE uq_notif_user_event(user_id, event_key)`. | `idx_notif_user_unread_date(user_id, is_read, created_at)`, `idx_notif_user_date(user_id, created_at)`. |

---

## 4. Concurrency & Transaction Integrity

### Booking Transaction (`POST /book`)
1. `conn.start_transaction()` opens an InnoDB transaction.
2. Locks target show (`SELECT ... FROM shows WHERE show_id = %s AND status = 'Scheduled' AND start_time > NOW() FOR UPDATE`).
3. Validates and locks requested `seats` rows belonging to `show.screen_id` (`ORDER BY seat_id FOR UPDATE` prevents lock-order deadlocks).
4. Rechecks active `booking_seats` (`allocation_status IN ('Held', 'Booked') FOR UPDATE`).
5. Computes pricing strictly server-side using `compute_seat_price(show.base_price, seat.price, min_screen_price)` and `app_settings.convenience_fee_pct`.
6. Inserts into `bookings`, `booking_seats` (`'Booked'`), and `seat_allocations` (`PRIMARY KEY(show_id, seat_id)` acts as final DB uniqueness firewall), then commits.
7. Any `ValueError`, `IntegrityError`, or `Error` triggers `conn.rollback()`.

### Cancellation & Seat Release (`/cancel/<id>`, `/admin/bookings/<id>/cancel`, `/admin/shows/<id>/cancel`)
1. Locks booking/show row with `FOR UPDATE` (and verifies ownership + `cancel_cutoff_minutes` for customers).
2. Sets `bookings.status = 'Cancelled'`, `cancelled_at = NOW()`.
3. Preserves historical ledger by updating `booking_seats.allocation_status = 'Released'`.
4. Executes `DELETE FROM seat_allocations WHERE booking_id = %s`, immediately freeing those `(show_id, seat_id)` slots for future customers.
