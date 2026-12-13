"""
SMTP Email Notification Service for CineBook 2.0.

Design guarantees:
- Uses Python standard library `smtplib` + `email.message.EmailMessage` (no external mail deps).
- Never holds MySQL connections or row locks during SMTP I/O.
- Catches all delivery/config errors so bookings, registrations, and cancellations never fail.
- Never logs SMTP credentials (`MAIL_USERNAME` / `MAIL_PASSWORD`).
- Validates recipients against header-injection characters before opening SMTP connections.
- Prevents duplicate notifications via a bounded thread-safe deduplication cache.
"""
import logging
import os
import re
import smtplib
import ssl
import threading
import time
from collections import OrderedDict
from email.message import EmailMessage

from dotenv import load_dotenv
from flask import current_app, render_template, url_for

from db import get_db, ticket_hmac_signature

load_dotenv(override=False)

logger = logging.getLogger("cinebook.mail")

_EMAIL_RE = re.compile(r"^[^@\s\r\n]+@[^@\s\r\n]+\.[^@\s\r\n]+$")
_SENT_DEDUP_MAX = 2000
_sent_events = OrderedDict()
_sent_lock = threading.Lock()


def get_mail_config():
    """Read SMTP configuration dynamically from environment variables."""
    server = os.getenv("MAIL_SERVER", "").strip()
    port_raw = os.getenv("MAIL_PORT", "587").strip() or "587"
    try:
        port = int(port_raw)
    except ValueError:
        port = 587
    use_tls = os.getenv("MAIL_USE_TLS", "1").strip().lower() in ("1", "true", "yes", "on")
    username = os.getenv("MAIL_USERNAME", "").strip()
    password = os.getenv("MAIL_PASSWORD", "")
    sender = os.getenv("MAIL_DEFAULT_SENDER", "").strip() or (username if "@" in username else "CineBook <noreply@cinebook.in>")
    return {
        "server": server,
        "port": port,
        "use_tls": use_tls,
        "username": username,
        "password": password,
        "sender": sender,
    }


def is_valid_recipient(address):
    """Ensure recipient email is syntactically valid and free of CRLF injection characters."""
    if not address or not isinstance(address, str):
        return False
    cleaned = address.strip()
    if "\r" in address or "\n" in address:
        return False
    return bool(_EMAIL_RE.match(cleaned))


def clear_dedup_cache():
    """Clear in-memory deduplication history (intended for automated tests)."""
    with _sent_lock:
        _sent_events.clear()


def _claim_dedup_key(dedup_key):
    if not dedup_key:
        return True
    with _sent_lock:
        if dedup_key in _sent_events:
            return False
        _sent_events[dedup_key] = time.monotonic()
        while len(_sent_events) > _SENT_DEDUP_MAX:
            _sent_events.popitem(last=False)
        return True


def _release_dedup_key(dedup_key):
    if not dedup_key:
        return
    with _sent_lock:
        _sent_events.pop(dedup_key, None)


def _deliver_smtp(cfg, recipient, subject, text_body, html_body, dedup_key=None, retries=1, smtp_factory=None):
    """Execute SMTP transmission with optional retry; never raises uncaught exceptions."""
    msg = EmailMessage()
    msg["Subject"] = subject.replace("\r", " ").replace("\n", " ").strip()
    msg["From"] = cfg["sender"].replace("\r", " ").replace("\n", " ").strip()
    msg["To"] = recipient.strip()
    msg.set_content(text_body, subtype="plain", charset="utf-8")
    msg.add_alternative(html_body, subtype="html", charset="utf-8")

    factory = smtp_factory or smtplib.SMTP
    last_exc = None

    for attempt in range(retries + 1):
        try:
            with factory(cfg["server"], cfg["port"], timeout=10) as client:
                client.ehlo()
                if cfg["use_tls"]:
                    client.starttls(context=ssl.create_default_context())
                    client.ehlo()
                if cfg["username"] and cfg["password"]:
                    client.login(cfg["username"], cfg["password"])
                client.send_message(msg)
            return {"sent": True, "reason": "delivered"}
        except (smtplib.SMTPException, OSError) as exc:
            last_exc = exc
            # Do not retry permanent recipient rejections
            if isinstance(exc, smtplib.SMTPRecipientsRefused):
                break
            if attempt < retries:
                time.sleep(0.25)

    _release_dedup_key(dedup_key)
    logger.warning(
        "Email delivery failed for event=%s host=%s:%s error=%s",
        dedup_key[0] if dedup_key else "unknown",
        cfg["server"],
        cfg["port"],
        type(last_exc).__name__,
    )
    return {"sent": False, "reason": f"smtp_error:{type(last_exc).__name__}"}


def dispatch_email(recipient, subject, text_body, html_body, dedup_key=None, async_send=None, smtp_factory=None):
    """Validate config/recipient, deduplicate, and send email safely (async unless disabled)."""
    if not is_valid_recipient(recipient):
        logger.warning("Email skipped: invalid recipient format.")
        return {"sent": False, "reason": "invalid_recipient"}

    cfg = get_mail_config()
    if not cfg["server"]:
        logger.info("Email skipped: MAIL_SERVER is not configured.")
        return {"sent": False, "reason": "unconfigured"}

    if not _claim_dedup_key(dedup_key):
        return {"sent": False, "reason": "duplicate"}

    if async_send is None:
        is_testing = bool(current_app and current_app.config.get("TESTING"))
        env_async = os.getenv("MAIL_ASYNC", "1").strip().lower() in ("1", "true", "yes")
        async_send = env_async and not is_testing and smtp_factory is None

    if async_send:
        t = threading.Thread(
            target=_deliver_smtp,
            args=(cfg, recipient, subject, text_body, html_body, dedup_key, 1, None),
            daemon=True,
        )
        t.start()
        return {"sent": True, "queued": True, "reason": "queued"}

    return _deliver_smtp(
        cfg,
        recipient,
        subject,
        text_body,
        html_body,
        dedup_key=dedup_key,
        retries=1,
        smtp_factory=smtp_factory,
    )


def _external_url(endpoint, **values):
    """Build an absolute URL for emails using APP_BASE_URL fallback outside HTTP requests."""
    base = os.getenv("APP_BASE_URL", "").strip().rstrip("/")
    path = url_for(endpoint, **values)
    if base:
        return f"{base}{path}"
    try:
        return url_for(endpoint, _external=True, **values)
    except RuntimeError:
        return path


def send_welcome_email(name, email, async_send=None, smtp_factory=None):
    """Send customer welcome email after successful registration."""
    login_url = _external_url("login")
    html_body = render_template(
        "emails/welcome.html",
        customer_name=name,
        login_url=login_url,
    )
    text_body = (
        f"Welcome to CineBook, {name}!\n\n"
        "Your CineBook account is active. You can browse showtimes, pick seats on the auditorium map, "
        "and manage your digital M-Tickets anytime.\n\n"
        f"Sign in here: {login_url}\n"
    )
    return dispatch_email(
        recipient=email,
        subject="Welcome to CineBook",
        text_body=text_body,
        html_body=html_body,
        dedup_key=("welcome", (email or "").strip().lower()),
        async_send=async_send,
        smtp_factory=smtp_factory,
    )


def send_booking_confirmation_email(details, async_send=None, smtp_factory=None):
    """Send booking confirmation email after booking commit completes."""
    tickets_url = _external_url("my_bookings", highlight=details["booking_reference"])
    html_body = render_template(
        "emails/booking_confirmation.html",
        b=details,
        tickets_url=tickets_url,
    )
    text_body = (
        f"Booking Confirmed — {details['booking_reference']}\n\n"
        f"Hi {details['customer_name']},\n"
        "Your CineBook reservation is confirmed.\n\n"
        f"Movie: {details['title']} ({details.get('format', '2D')} · {details.get('language', 'English')})\n"
        f"Theatre: {details['theatre_name']} · {details['screen_name']}\n"
        f"Showtime: {details['showtime_str']}\n"
        f"Seats: {details['seat_names']}\n"
        f"Total Paid: INR {details['total_amount']:.2f}\n"
        f"Status: {details['status']}\n"
        f"M-Ticket Pass Code: {details['qr_payload']}\n\n"
        f"View your interactive QR M-Ticket: {tickets_url}\n"
    )
    return dispatch_email(
        recipient=details["customer_email"],
        subject=f"Booking Confirmed: {details['title']} ({details['booking_reference']})",
        text_body=text_body,
        html_body=html_body,
        dedup_key=("booking_confirmed", details["booking_id"]),
        async_send=async_send,
        smtp_factory=smtp_factory,
    )


def send_booking_cancellation_email(details, async_send=None, smtp_factory=None):
    """Send booking cancellation confirmation after cancellation commit completes."""
    home_url = _external_url("index")
    html_body = render_template(
        "emails/booking_cancelled.html",
        b=details,
        home_url=home_url,
    )
    text_body = (
        f"Booking Cancelled — {details['booking_reference']}\n\n"
        f"Hi {details['customer_name']},\n"
        "Your CineBook reservation has been cancelled and your seats have been released.\n\n"
        f"Movie: {details['title']}\n"
        f"Theatre: {details['theatre_name']} · {details['screen_name']}\n"
        f"Showtime: {details['showtime_str']}\n"
        f"Cancelled Seats: {details['seat_names']}\n"
        f"Original Amount: INR {details['total_amount']:.2f}\n"
        "Status: Cancelled\n"
        "Refund Note: Checkout runs in simulated demo mode; no live bank/card charge was processed.\n\n"
        f"Browse upcoming movies: {home_url}\n"
    )
    return dispatch_email(
        recipient=details["customer_email"],
        subject=f"Booking Cancelled: {details['title']} ({details['booking_reference']})",
        text_body=text_body,
        html_body=html_body,
        dedup_key=("booking_cancelled", details["booking_id"]),
        async_send=async_send,
        smtp_factory=smtp_factory,
    )


def fetch_booking_email_payload(booking_id, secret_key):
    """Fetch complete booking, user, show, theatre, and seat details using a fresh post-commit connection."""
    conn = get_db()
    try:
        cur = conn.cursor(dictionary=True)
        cur.execute("""
            SELECT
                b.booking_id, b.booking_reference, b.total_amount, b.status,
                u.name AS customer_name, u.email AS customer_email,
                m.title, sh.show_id, sh.start_time, sh.format, sh.language,
                th.name AS theatre_name, sc.screen_name,
                GROUP_CONCAT(CONCAT(s.row_label, s.seat_number) ORDER BY s.row_label, s.seat_number SEPARATOR ', ') AS seat_names
            FROM bookings b
            JOIN users u ON u.user_id = b.user_id
            JOIN shows sh ON sh.show_id = b.show_id
            JOIN movies m ON m.movie_id = sh.movie_id
            JOIN screens sc ON sc.screen_id = sh.screen_id
            JOIN theatres th ON th.theatre_id = sc.theatre_id
            LEFT JOIN booking_seats bs ON bs.booking_id = b.booking_id
            LEFT JOIN seats s ON s.seat_id = bs.seat_id
            WHERE b.booking_id = %s
            GROUP BY
                b.booking_id, b.booking_reference, b.total_amount, b.status,
                u.name, u.email, m.title, sh.show_id, sh.start_time, sh.format, sh.language,
                th.name, sc.screen_name
        """, (booking_id,))
        row = cur.fetchone()
    finally:
        conn.close()
    if not row:
        return None
    sig = ticket_hmac_signature(row["booking_reference"], row["show_id"], secret_key)
    return {
        "booking_id": row["booking_id"],
        "booking_reference": row["booking_reference"],
        "total_amount": float(row["total_amount"] or 0),
        "status": row["status"],
        "customer_name": row["customer_name"],
        "customer_email": row["customer_email"],
        "title": row["title"],
        "format": row.get("format") or "2D",
        "language": row.get("language") or "English",
        "theatre_name": row["theatre_name"],
        "screen_name": row["screen_name"],
        "showtime_str": row["start_time"].strftime("%a, %d %b %Y · %I:%M %p"),
        "seat_names": row["seat_names"] or "—",
        "qr_payload": f"CINEBOOK|{row['booking_reference']}|{row['show_id']}|{sig}",
    }


def notify_booking_confirmed(booking_id, secret_key, async_send=None, smtp_factory=None):
    """Safely send booking confirmation email post-commit; never raises."""
    try:
        details = fetch_booking_email_payload(booking_id, secret_key)
        if not details or details["status"] != "Confirmed":
            return {"sent": False, "reason": "not_confirmed"}
        return send_booking_confirmation_email(details, async_send=async_send, smtp_factory=smtp_factory)
    except Exception as exc:
        logger.warning("Confirmation email trigger failed cleanly: %s", type(exc).__name__)
        return {"sent": False, "reason": f"trigger_error:{type(exc).__name__}"}


def notify_booking_cancelled(booking_id, secret_key, async_send=None, smtp_factory=None):
    """Safely send booking cancellation email post-commit; never raises."""
    try:
        details = fetch_booking_email_payload(booking_id, secret_key)
        if not details or details["status"] != "Cancelled":
            return {"sent": False, "reason": "not_cancelled"}
        return send_booking_cancellation_email(details, async_send=async_send, smtp_factory=smtp_factory)
    except Exception as exc:
        logger.warning("Cancellation email trigger failed cleanly: %s", type(exc).__name__)
        return {"sent": False, "reason": f"trigger_error:{type(exc).__name__}"}

