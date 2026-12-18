"""
Razorpay Payment Preparation Service for CineBook 2.0.

Security & correctness rules:
- Payment mode defaults to `simulated`. Real Razorpay checkout only activates
  when PAYMENT_MODE=razorpay_test (or razorpay_live with ALLOW_LIVE_PAYMENTS=1).
- Strictly separates Test Mode (`rzp_test_*`) from Live Mode (`rzp_live_*`).
- All order amounts are computed strictly server-side from MySQL show/seat prices.
- Payment success NEVER trusts frontend callbacks alone: HMAC-SHA256 verification
  (`order_id|payment_id`) against RAZORPAY_KEY_SECRET is mandatory.
- Zero card numbers, CVVs, or secret keys are ever stored in DB or exposed to UI.
"""
import hashlib
import hmac
import json
import logging
import os
import uuid
from decimal import Decimal

import razorpay
from mysql.connector import Error, IntegrityError

from db import compute_seat_price, get_db, get_settings, ticket_hmac_signature
from food_service import (
    FoodOrderError,
    create_food_order_for_booking,
    parse_food_selection,
    price_food_selection,
)

logger = logging.getLogger("cinebook.payments")


class PaymentError(Exception):
    """Domain error carrying an HTTP status code for API handlers."""

    def __init__(self, message, status_code=400):
        super().__init__(message)
        self.status_code = status_code


def get_payment_config():
    """Return safe public/server Razorpay configuration without leaking secret externally."""
    raw_mode = os.getenv("PAYMENT_MODE", "simulated").strip().lower()
    if raw_mode not in ("simulated", "razorpay_test", "razorpay_live"):
        raw_mode = "simulated"

    key_id = os.getenv("RAZORPAY_KEY_ID", "").strip()
    key_secret = os.getenv("RAZORPAY_KEY_SECRET", "").strip()
    allow_live = os.getenv("ALLOW_LIVE_PAYMENTS", "0").strip() == "1"

    razorpay_enabled = False
    mode = "simulated"

    if raw_mode == "razorpay_test" and key_id and key_secret:
        if key_id.startswith("rzp_live_"):
            logger.warning("Refusing rzp_live_ key while PAYMENT_MODE=razorpay_test.")
        else:
            razorpay_enabled = True
            mode = "razorpay_test"
    elif raw_mode == "razorpay_live" and allow_live and key_id.startswith("rzp_live_") and key_secret:
        razorpay_enabled = True
        mode = "razorpay_live"

    return {
        "mode": mode,
        "razorpay_enabled": razorpay_enabled,
        "is_test_mode": mode != "razorpay_live",
        "key_id": key_id if razorpay_enabled else "",
        "key_secret": key_secret if razorpay_enabled else "",
    }


def _get_razorpay_client(cfg=None):
    cfg = cfg or get_payment_config()
    if not cfg["razorpay_enabled"]:
        raise PaymentError("Razorpay gateway is not enabled in this environment.", 503)
    return razorpay.Client(auth=(cfg["key_id"], cfg["key_secret"]))


def compute_authoritative_order_totals(cur, show_id, seat_ids, food_items=None, skip_food=False):
    """Validate show, seats, and optional snacks inside DB transaction and compute authoritative INR paise."""
    if not show_id or not seat_ids:
        raise PaymentError("Select at least one seat to continue.", 400)

    clean_ids = sorted(set(int(s) for s in seat_ids))
    if len(clean_ids) > 10:
        raise PaymentError("You can book at most 10 seats in a single reservation.", 400)

    try:
        parsed_food = parse_food_selection(food_items, skip_food=skip_food)
    except FoodOrderError as exc:
        raise PaymentError(str(exc), exc.status_code)

    cur.execute(
        """
        SELECT sh.show_id, sh.screen_id, sc.theatre_id, sh.base_price, sh.start_time, m.title
        FROM shows sh
        JOIN screens sc ON sc.screen_id = sh.screen_id
        JOIN movies m ON m.movie_id = sh.movie_id
        WHERE sh.show_id = %s
          AND sh.status = 'Scheduled'
          AND sh.start_time > NOW()
          AND m.status = 'Active'
        FOR UPDATE
        """,
        (show_id,),
    )
    show = cur.fetchone()
    if not show:
        raise PaymentError("This show is no longer open for booking.", 400)

    cur.execute("SELECT MIN(price) AS min_price FROM seats WHERE screen_id = %s", (show["screen_id"],))
    min_row = cur.fetchone()
    min_screen_price = min_row["min_price"] if min_row and min_row["min_price"] is not None else Decimal("180.00")

    placeholders = ",".join(["%s"] * len(clean_ids))
    cur.execute(
        f"""
        SELECT seat_id, price
        FROM seats
        WHERE screen_id = %s
          AND seat_id IN ({placeholders})
        ORDER BY seat_id
        FOR UPDATE
        """,
        tuple([show["screen_id"]] + clean_ids),
    )
    selected = cur.fetchall()
    if len(selected) != len(clean_ids):
        raise PaymentError("One or more selected seats do not belong to this screen.", 400)

    cur.execute(
        f"""
        SELECT seat_id
        FROM booking_seats
        WHERE show_id = %s
          AND seat_id IN ({placeholders})
          AND allocation_status IN ('Held', 'Booked')
        FOR UPDATE
        """,
        tuple([show_id] + clean_ids),
    )
    if cur.fetchall():
        raise PaymentError("Sorry! One or more selected seats were just booked by another customer.", 409)

    cfg = get_settings()
    fee_pct = Decimal(str(cfg.get("convenience_fee_pct", "0") or "0"))
    food_tax_pct = Decimal(str(cfg.get("food_tax_pct", "5") or "5"))
    seat_prices = [
        (seat["seat_id"], compute_seat_price(show["base_price"], seat["price"], min_screen_price))
        for seat in selected
    ]
    ticket_subtotal = sum(p for _, p in seat_prices)
    ticket_fee = (ticket_subtotal * fee_pct / Decimal("100")).quantize(Decimal("0.01"))
    ticket_total = (ticket_subtotal + ticket_fee).quantize(Decimal("0.01"))

    try:
        priced_food = price_food_selection(cur, parsed_food, tax_pct=food_tax_pct)
    except FoodOrderError as exc:
        raise PaymentError(str(exc), exc.status_code)

    total = (ticket_total + priced_food["food_total_with_tax"]).quantize(Decimal("0.01"))
    amount_paise = int((total * Decimal("100")).to_integral_value())

    if amount_paise < 100:
        raise PaymentError("Minimum payable order amount is 100 paise (₹1.00).", 400)

    return {
        "show": show,
        "seat_ids": clean_ids,
        "seat_prices": seat_prices,
        "ticket_subtotal": ticket_subtotal,
        "ticket_fee": ticket_fee,
        "ticket_total": ticket_total,
        "priced_food": priced_food,
        "parsed_food": parsed_food,
        "total": total,
        "amount_paise": amount_paise,
    }


def verify_razorpay_signature(order_id, payment_id, signature, key_secret=None):
    """Constant-time HMAC-SHA256(order_id|payment_id, RAZORPAY_KEY_SECRET) check."""
    secret = (key_secret if key_secret is not None else get_payment_config()["key_secret"]).strip()
    if not secret or not order_id or not payment_id or not signature:
        return False
    payload = f"{order_id}|{payment_id}".encode("utf-8")
    expected = hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, str(signature).strip())


def create_razorpay_order_for_show(user_id, show_id, seat_ids, client_override=None, food_items=None, skip_food=False):
    """Validate seat & optional snack availability and create a Razorpay order without holding DB locks."""
    cfg = get_payment_config()
    if client_override is None and not cfg["razorpay_enabled"]:
        raise PaymentError("Razorpay Test/Live gateway is not activated on this server.", 503)

    conn = get_db()
    try:
        conn.start_transaction()
        cur = conn.cursor(dictionary=True)
        totals = compute_authoritative_order_totals(cur, show_id, seat_ids, food_items=food_items, skip_food=skip_food)
        conn.rollback()  # Release read/validation locks cleanly before external HTTP call
    finally:
        conn.close()

    receipt = f"CBORD_{uuid.uuid4().hex[:12].upper()}"
    client = client_override or _get_razorpay_client(cfg)
    food_payload_str = json.dumps(totals["parsed_food"]) if totals["parsed_food"] else None
    try:
        order = client.order.create(
            {
                "amount": totals["amount_paise"],
                "currency": "INR",
                "receipt": receipt,
                "notes": {
                    "show_id": str(show_id),
                    "user_id": str(user_id),
                    "seats": ",".join(str(x) for x in totals["seat_ids"]),
                },
            }
        )
    except razorpay.errors.BadRequestError as exc:
        logger.warning("Razorpay order bad request: %s", exc)
        raise PaymentError("Invalid payment order request.", 400)
    except razorpay.errors.GatewayError as exc:
        logger.error("Razorpay gateway error: %s", exc)
        raise PaymentError("Payment gateway error while creating order.", 500)
    except Exception as exc:
        msg = str(exc)
        if "Authentication failed" in msg or "401" in msg:
            logger.error("Razorpay authentication failed.")
            raise PaymentError("Payment gateway authentication failed.", 401)
        logger.error("Razorpay order creation failed: %s", type(exc).__name__)
        raise PaymentError("Unable to initialize payment order.", 500)

    order_id = order.get("id")
    if not order_id:
        raise PaymentError("Payment gateway returned an invalid order.", 500)

    conn2 = get_db()
    try:
        cur2 = conn2.cursor()
        cur2.execute(
            """
            INSERT INTO payments
                (user_id, show_id, mode, razorpay_order_id, amount_paise, currency, status, food_payload_json)
            VALUES (%s, %s, %s, %s, %s, %s, 'Created', %s)
            """,
            (user_id, show_id, cfg["mode"], order_id, totals["amount_paise"], order.get("currency", "INR"), food_payload_str),
        )
        conn2.commit()
    except Error:
        conn2.rollback()
        raise PaymentError("Failed to persist payment order record.", 500)
    finally:
        conn2.close()

    return {
        "order_id": order_id,
        "amount": totals["amount_paise"],
        "currency": order.get("currency", "INR"),
        "key_id": cfg["key_id"],
        "mode": cfg["mode"],
        "movie_title": totals["show"]["title"],
    }


def verify_and_finalize_razorpay_payment(
    user_id,
    show_id,
    seat_ids,
    razorpay_order_id,
    razorpay_payment_id,
    razorpay_signature,
    secret_override=None,
):
    """Verify Razorpay signature server-side, then atomically reserve seats & confirm booking."""
    if not (razorpay_order_id and razorpay_payment_id and razorpay_signature and show_id and seat_ids):
        raise PaymentError("Missing required payment verification fields.", 400)

    cfg = get_payment_config()
    secret = secret_override or cfg["key_secret"]

    if not verify_razorpay_signature(razorpay_order_id, razorpay_payment_id, razorpay_signature, key_secret=secret):
        conn_fail = get_db()
        try:
            cur_f = conn_fail.cursor()
            cur_f.execute(
                """
                UPDATE payments
                SET status = 'Failed', failure_reason = 'Invalid payment signature'
                WHERE razorpay_order_id = %s AND user_id = %s AND status IN ('Created', 'Pending')
                """,
                (razorpay_order_id, user_id),
            )
            conn_fail.commit()
        finally:
            conn_fail.close()
        raise PaymentError("Payment signature verification failed.", 400)

    conn = get_db()
    try:
        conn.start_transaction()
        cur = conn.cursor(dictionary=True)

        cur.execute(
            "SELECT * FROM payments WHERE razorpay_order_id = %s AND user_id = %s FOR UPDATE",
            (razorpay_order_id, user_id),
        )
        pay_row = cur.fetchone()
        if not pay_row:
            raise PaymentError("Payment order not found for this account.", 404)

        # Idempotent callback protection
        if pay_row["status"] == "Successful" and pay_row["booking_id"]:
            cur.execute("SELECT booking_reference FROM bookings WHERE booking_id = %s", (pay_row["booking_id"],))
            b_existing = cur.fetchone()
            conn.commit()
            return {
                "booking_id": pay_row["booking_id"],
                "booking_reference": b_existing["booking_reference"] if b_existing else "",
                "amount_paise": pay_row["amount_paise"],
                "already_confirmed": True,
            }

        totals = compute_authoritative_order_totals(
            cur,
            show_id,
            seat_ids,
            food_items=pay_row.get("food_payload_json"),
            skip_food=not bool(pay_row.get("food_payload_json")),
        )
        if totals["amount_paise"] != int(pay_row["amount_paise"]):
            raise PaymentError("Verified order amount does not match selected seats and snacks.", 400)

        booking_reference = "CB" + uuid.uuid4().hex[:10].upper()
        cur.execute(
            """
            INSERT INTO bookings (
                booking_reference, user_id, show_id,
                total_amount, ticket_amount, food_amount, tax_amount, status
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, 'Confirmed')
            """,
            (
                booking_reference,
                user_id,
                show_id,
                totals["total"],
                totals["ticket_total"],
                totals["priced_food"]["food_subtotal"],
                totals["priced_food"]["food_tax"],
            ),
        )
        booking_id = cur.lastrowid

        cur.executemany(
            "INSERT INTO booking_seats (booking_id, show_id, seat_id, price, allocation_status) VALUES (%s,%s,%s,%s,'Booked')",
            [(booking_id, show_id, sid, price) for sid, price in totals["seat_prices"]],
        )
        cur.executemany(
            "INSERT INTO seat_allocations (show_id, seat_id, booking_id) VALUES (%s,%s,%s)",
            [(show_id, sid, booking_id) for sid, _ in totals["seat_prices"]],
        )
        create_food_order_for_booking(
            cur,
            booking_id,
            user_id,
            totals["show"]["theatre_id"],
            show_id,
            totals["priced_food"],
        )

        cur.execute(
            """
            UPDATE payments
            SET booking_id = %s,
                razorpay_payment_id = %s,
                status = 'Successful',
                verified_signature = 1
            WHERE payment_id = %s
            """,
            (booking_id, razorpay_payment_id, pay_row["payment_id"]),
        )
        conn.commit()
        return {
            "booking_id": booking_id,
            "booking_reference": booking_reference,
            "amount_paise": totals["amount_paise"],
            "already_confirmed": False,
        }
    except PaymentError:
        conn.rollback()
        raise
    except IntegrityError:
        conn.rollback()
        raise PaymentError("Selected seats were already booked while payment completed.", 409)
    except Error:
        conn.rollback()
        raise PaymentError("Could not finalize verified payment booking.", 500)
    finally:
        conn.close()


def mark_payment_attempt_failed(user_id, razorpay_order_id, reason="Payment cancelled or failed"):
    """Record failed/dismissed checkout attempts cleanly without affecting other bookings."""
    if not razorpay_order_id:
        return False
    conn = get_db()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            UPDATE payments
            SET status = 'Failed', failure_reason = %s
            WHERE razorpay_order_id = %s AND user_id = %s AND status IN ('Created', 'Pending')
            """,
            (str(reason)[:250], razorpay_order_id, user_id),
        )
        updated = cur.rowcount > 0
        conn.commit()
        return updated
    finally:
        conn.close()
