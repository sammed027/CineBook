# CineBook 2.0 — Known Limitations & Scope Boundaries

1. **Simulated Checkout Only (No Live Payment Gateway)**
   - The checkout modal in `templates/seats.html` (`"Simulated Demo Checkout — No real payment is processed."`) creates confirmed bookings directly upon customer confirmation.
   - Real Razorpay Checkout integration (Phase J — timed non-blocking seat holds, `payments` table, HMAC signature & webhook verification) was scoped/planned in inspection but not integrated because Test Mode API credentials were not provisioned.
   - Consequence: Booking cancellations release seat inventory immediately and display a non-refund disclaimer (`no live bank/card charge was processed`).

2. **SMTP Email Delivery Requires External Relay Credentials**
   - `email_service.py` uses Python's `smtplib` (`STARTTLS`) and skips cleanly when `MAIL_SERVER` is blank in `.env`.
   - Transactional emails (Welcome, Confirmation, Cancellation) were verified end-to-end against an in-process SMTP mock; delivery to a third-party inbox (e.g., Mailtrap or Gmail) requires configuring `MAIL_*` credentials in `.env`.
   - Email duplicate suppression (`_sent_events`) is in-process (`threading.Lock` + bounded dict) rather than persisted in a DB outbox column, and server-side QR image attachments are omitted because QR generation uses client-side `qrcode.min.js`.

3. **In-App Notifications Polling & Payment-Hook Status**
   - Notification counts update on navigation and mark-read/delete actions without WebSockets or SSE streaming.
   - `payment_success`, `payment_failed`, and `booking_expired` notification service helpers exist (and enforce `verified=True` guards) but await a live payment gateway + timed-hold workflow before firing automatically during checkout.

4. **Prototype Defaults & Development Utilities**
   - In `APP_ENV=development` (default for local academic demos), `/login` shows demo credential autofill buttons and permits an empty MySQL `root` password with fallback `SECRET_KEY`.
   - Always set `APP_ENV=production`, `FLASK_DEBUG=0`, `SHOW_DEMO_HINTS=0`, `SESSION_COOKIE_SECURE=1` (behind TLS), a 32+ character `SECRET_KEY`, and a strong `DB_PASSWORD` before hosting publicly.

5. **Single-Host Uploaded Assets**
   - Admin-uploaded movie posters are saved locally to `static/uploads/posters/` (mounted to `cinebook_uploads` in Docker Compose). Multi-node horizontal scaling would require shared object storage (e.g., S3/GCS).
