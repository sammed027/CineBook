"""
In-App Notification Service for CineBook 2.0.

Design guarantees:
- All database writes execute safely on short-lived independent connections after
  core booking/registration/profile transactions commit.
- Duplicate events are blocked at the database layer via `UNIQUE(user_id, event_key)`.
- Payment success notifications strictly reject unverified flags (`verified=True` required).
- Failures are logged safely and never break customer booking, cancellation, or account flows.
"""
import logging

from mysql.connector import Error

from db import get_db, query_all, query_one

logger = logging.getLogger("cinebook.notifications")

ALLOWED_TYPES = {
    "booking_confirmed",
    "booking_cancelled",
    "payment_success",
    "payment_failed",
    "booking_expired",
    "account_update",
}


def create_notification(
    user_id,
    title,
    message,
    notification_type="account_update",
    related_booking_id=None,
    event_key=None,
):
    """Persist an in-app notification safely; uses INSERT IGNORE for idempotency."""
    if not user_id or not title or not message:
        return False
    ntype = notification_type if notification_type in ALLOWED_TYPES else "account_update"
    clean_title = str(title).strip()[:140]
    clean_msg = str(message).strip()[:500]
    clean_key = str(event_key).strip()[:120] if event_key else None

    conn = get_db()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            INSERT IGNORE INTO notifications
                (user_id, title, message, notification_type, related_booking_id, event_key, is_read)
            VALUES (%s, %s, %s, %s, %s, %s, 0)
            """,
            (user_id, clean_title, clean_msg, ntype, related_booking_id, clean_key),
        )
        inserted = cur.rowcount > 0
        conn.commit()
        return inserted
    except Error as exc:
        try:
            conn.rollback()
        except Exception:
            pass
        logger.warning("Failed to write in-app notification type=%s err=%s", ntype, type(exc).__name__)
        return False
    finally:
        conn.close()


def _fetch_booking_context(booking_id):
    """Fetch fresh post-commit booking details on an independent connection."""
    conn = get_db()
    try:
        cur = conn.cursor(dictionary=True)
        cur.execute(
            """
            SELECT
                b.booking_id, b.user_id, b.booking_reference, b.total_amount, b.status,
                m.title, sh.start_time, th.name AS theatre_name, sc.screen_name,
                GROUP_CONCAT(CONCAT(s.row_label, s.seat_number) ORDER BY s.row_label, s.seat_number SEPARATOR ', ') AS seat_names
            FROM bookings b
            JOIN shows sh ON sh.show_id = b.show_id
            JOIN movies m ON m.movie_id = sh.movie_id
            JOIN screens sc ON sc.screen_id = sh.screen_id
            JOIN theatres th ON th.theatre_id = sc.theatre_id
            LEFT JOIN booking_seats bs ON bs.booking_id = b.booking_id
            LEFT JOIN seats s ON s.seat_id = bs.seat_id
            WHERE b.booking_id = %s
            GROUP BY
                b.booking_id, b.user_id, b.booking_reference, b.total_amount, b.status,
                m.title, sh.start_time, th.name, sc.screen_name
            """,
            (booking_id,),
        )
        return cur.fetchone()
    finally:
        conn.close()


def notify_inapp_booking_confirmed(booking_id):
    """Create booking confirmation notification strictly after commit if booking is Confirmed."""
    try:
        b = _fetch_booking_context(booking_id)
        if not b or b["status"] != "Confirmed":
            return False
        show_str = b["start_time"].strftime("%d %b, %I:%M %p")
        seats = b["seat_names"] or "Selected seats"
        return create_notification(
            user_id=b["user_id"],
            title=f"Booking Confirmed: {b['title']}",
            message=f"Ref {b['booking_reference']} · {b['theatre_name']} ({show_str}) · Seats: {seats} · ₹{float(b['total_amount']):.2f}.",
            notification_type="booking_confirmed",
            related_booking_id=booking_id,
            event_key=f"booking_confirmed:{booking_id}",
        )
    except Exception as exc:
        logger.warning("In-app confirm notification failed cleanly: %s", type(exc).__name__)
        return False


def notify_inapp_booking_cancelled(booking_id, initiated_by="customer"):
    """Create cancellation notification strictly after commit if booking is Cancelled."""
    try:
        b = _fetch_booking_context(booking_id)
        if not b or b["status"] != "Cancelled":
            return False
        prefix = "Show cancelled by venue" if initiated_by == "admin_show" else (
            "Cancelled by administrator" if initiated_by == "admin" else "Booking cancelled"
        )
        seats = b["seat_names"] or "reserved seats"
        return create_notification(
            user_id=b["user_id"],
            title=f"{prefix}: {b['title']}",
            message=f"Ref {b['booking_reference']} · Seats ({seats}) were released back to inventory.",
            notification_type="booking_cancelled",
            related_booking_id=booking_id,
            event_key=f"booking_cancelled:{booking_id}",
        )
    except Exception as exc:
        logger.warning("In-app cancel notification failed cleanly: %s", type(exc).__name__)
        return False


def notify_inapp_payment_verified(user_id, booking_id, payment_ref, amount_inr, verified=False):
    """Emit a payment_success notification ONLY when server-side verification succeeded."""
    if not verified:
        logger.warning("Blocked unverified payment_success notification attempt for user_id=%s", user_id)
        return False
    return create_notification(
        user_id=user_id,
        title="Payment Verified",
        message=f"Payment {payment_ref} for ₹{float(amount_inr):.2f} was verified.",
        notification_type="payment_success",
        related_booking_id=booking_id,
        event_key=f"payment_success:{payment_ref}",
    )


def notify_inapp_payment_failed(user_id, booking_id=None, reason="Payment was not completed."):
    """Emit a payment_failed notification cleanly."""
    return create_notification(
        user_id=user_id,
        title="Payment Failed",
        message=reason,
        notification_type="payment_failed",
        related_booking_id=booking_id,
    )


def notify_inapp_booking_expired(user_id, booking_id, booking_reference=""):
    """Emit a booking_expired notification cleanly when a temporary hold expires."""
    ref_txt = f" ({booking_reference})" if booking_reference else ""
    return create_notification(
        user_id=user_id,
        title="Reservation Expired",
        message=f"Your seat hold{ref_txt} expired before confirmation and seats were released.",
        notification_type="booking_expired",
        related_booking_id=booking_id,
        event_key=f"booking_expired:{booking_id}" if booking_id else None,
    )


def notify_inapp_account_update(user_id, title, message, event_key=None):
    """Create account-related notifications (welcome, profile update, password change)."""
    return create_notification(
        user_id=user_id,
        title=title,
        message=message,
        notification_type="account_update",
        related_booking_id=None,
        event_key=event_key,
    )


def get_unread_count(user_id, fresh=False):
    sql = "SELECT COUNT(*) AS cnt FROM notifications WHERE user_id = %s AND is_read = 0"
    if fresh:
        conn = get_db()
        try:
            cur = conn.cursor(dictionary=True)
            cur.execute(sql, (user_id,))
            row = cur.fetchone()
        finally:
            conn.close()
    else:
        row = query_one(sql, (user_id,))
    return int(row["cnt"] if row else 0)


def get_user_notifications(user_id, unread_only=False, limit=60):
    extra = "AND n.is_read = 0" if unread_only else ""
    return query_all(
        f"""
        SELECT
            n.id, n.title, n.message, n.notification_type,
            n.related_booking_id, n.is_read, n.created_at,
            b.booking_reference
        FROM notifications n
        LEFT JOIN bookings b ON b.booking_id = n.related_booking_id
        WHERE n.user_id = %s {extra}
        ORDER BY n.created_at DESC, n.id DESC
        LIMIT %s
        """,
        (user_id, limit),
    )


def mark_notification_read(user_id, notif_id):
    conn = get_db()
    try:
        cur = conn.cursor()
        cur.execute("SELECT 1 FROM notifications WHERE id = %s AND user_id = %s", (notif_id, user_id))
        if not cur.fetchone():
            return False
        cur.execute(
            "UPDATE notifications SET is_read = 1 WHERE id = %s AND user_id = %s AND is_read = 0",
            (notif_id, user_id),
        )
        conn.commit()
        return True
    finally:
        conn.close()


def mark_all_notifications_read(user_id):
    conn = get_db()
    try:
        cur = conn.cursor()
        cur.execute(
            "UPDATE notifications SET is_read = 1 WHERE user_id = %s AND is_read = 0",
            (user_id,),
        )
        count = cur.rowcount
        conn.commit()
        return count
    finally:
        conn.close()


def delete_notification(user_id, notif_id):
    conn = get_db()
    try:
        cur = conn.cursor()
        cur.execute(
            "DELETE FROM notifications WHERE id = %s AND user_id = %s",
            (notif_id, user_id),
        )
        deleted = cur.rowcount > 0
        conn.commit()
        return deleted
    finally:
        conn.close()
