import os
import uuid
from collections import OrderedDict
from datetime import datetime, timedelta
from decimal import Decimal

from flask import (
    Flask,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    send_from_directory,
    session,
    url_for,
)
from mysql.connector import Error, IntegrityError
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.security import check_password_hash, generate_password_hash

from admin_routes import admin_bp
from db import (
    close_request_db,
    compute_seat_price,
    get_db,
    get_settings,
    query_all,
    query_one,
    ticket_hmac_signature,
    validate_password_strength,
    validate_runtime_config,
)
from security import get_csrf_token, login_required, verify_csrf
from email_service import (
    notify_booking_cancelled,
    notify_booking_confirmed,
    send_welcome_email,
)
from notification_service import (
    delete_notification,
    get_unread_count,
    get_user_notifications,
    mark_all_notifications_read,
    mark_notification_read,
    notify_inapp_account_update,
    notify_inapp_booking_cancelled,
    notify_inapp_booking_confirmed,
    notify_inapp_payment_failed,
    notify_inapp_payment_verified,
)
from payment_service import (
    PaymentError,
    compute_authoritative_order_totals,
    create_razorpay_order_for_show,
    get_payment_config,
    mark_payment_attempt_failed,
    verify_and_finalize_razorpay_payment,
)
from food_service import (
    create_food_order_for_booking,
    fetch_food_orders_for_bookings,
    get_active_food_menu,
    get_food_order_status_for_user,
)
from memories_service import (
    MemoryError,
    delete_movie_review,
    evaluate_and_unlock_achievements,
    get_cinema_passport,
    get_eligible_watch_booking,
    get_movie_public_reviews,
    upsert_movie_review,
)

# =========================================================
# APPLICATION CONFIGURATION & SECURITY
# =========================================================

_runtime_cfg = validate_runtime_config()
_is_prod = _runtime_cfg["app_env"] == "production"

app = Flask(__name__)
app.secret_key = _runtime_cfg["secret_key"]
if os.getenv("TRUST_PROXY", "1" if _is_prod else "0") == "1":
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_port=1)
app.config.update(
    APP_ENV=_runtime_cfg["app_env"],
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.getenv("SESSION_COOKIE_SECURE", "1" if _is_prod else "0") == "1",
    PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
    MAX_CONTENT_LENGTH=4 * 1024 * 1024,  # 4 MB poster upload limit
)

app.register_blueprint(admin_bp)
app.teardown_appcontext(close_request_db)


@app.before_request
def enforce_csrf():
    if app.config.get("WTF_CSRF_ENABLED", True):
        verify_csrf()


@app.context_processor
def inject_globals():
    cfg = get_settings()
    show_hints_env = os.getenv("SHOW_DEMO_HINTS", "0" if _is_prod else "1")
    uid = session.get("user_id")
    notif_unread = 0
    notif_preview = []
    if uid and not request.path.startswith("/admin") and not request.path.startswith("/static"):
        try:
            notif_unread = get_unread_count(uid)
            notif_preview = get_user_notifications(uid, limit=5)
        except Exception:
            notif_unread = 0
            notif_preview = []
    return {
        "current_user": session.get("name"),
        "current_role": session.get("role"),
        "current_email": session.get("email"),
        "app_settings": cfg,
        "csrf_token": get_csrf_token,
        "now_dt": datetime.now(),
        "is_production": _is_prod,
        "show_demo_hints": show_hints_env == "1",
        "notif_unread_count": notif_unread,
        "notif_preview": notif_preview,
    }


# =========================================================
# HOME / DISCOVER MOVIES (NOW SHOWING + COMING SOON)
# =========================================================

@app.route("/")
def index():
    search_q = request.args.get("q", "").strip()
    genre_filter = request.args.get("genre", "").strip()
    language_filter = request.args.get("language", "").strip()
    sort_by = request.args.get("sort", "featured").strip()

    movies = query_all("""
        SELECT
            m.movie_id, m.title, m.genre, m.language, m.duration_minutes,
            m.certificate, m.rating, m.release_year, m.release_date,
            m.director, m.cast_summary, m.description, m.poster_url,
            m.featured, m.status,
            COALESCE(sh_agg.upcoming_shows, 0) AS upcoming_shows,
            sh_agg.formats,
            sh_agg.min_price
        FROM movies m
        LEFT JOIN (
            SELECT
                movie_id,
                COUNT(*) AS upcoming_shows,
                GROUP_CONCAT(DISTINCT format ORDER BY format SEPARATOR ' · ') AS formats,
                MIN(base_price) AS min_price
            FROM shows
            WHERE status = 'Scheduled' AND start_time > NOW()
            GROUP BY movie_id
        ) sh_agg ON sh_agg.movie_id = m.movie_id
        WHERE m.status IN ('Active', 'Coming Soon')
        ORDER BY m.featured DESC, m.rating DESC, m.movie_id DESC
    """)

    now_showing_all = [m for m in movies if m["status"] == "Active"]
    coming_soon = [m for m in movies if m["status"] == "Coming Soon"]

    all_genres = sorted({
        part.strip()
        for m in now_showing_all
        for part in (m.get("genre") or "").split("/")
        if part.strip()
    })
    all_languages = sorted({
        (m.get("language") or "").strip()
        for m in now_showing_all
        if (m.get("language") or "").strip()
    })

    filtered = []
    for m in now_showing_all:
        if search_q:
            haystack = " ".join([
                m.get("title") or "",
                m.get("genre") or "",
                m.get("language") or "",
                m.get("director") or "",
                m.get("cast_summary") or "",
            ]).lower()
            if search_q.lower() not in haystack:
                continue
        if genre_filter and genre_filter.lower() not in (m.get("genre") or "").lower():
            continue
        if language_filter and (m.get("language") or "").lower() != language_filter.lower():
            continue
        filtered.append(m)

    if sort_by == "rating":
        filtered.sort(key=lambda x: float(x.get("rating") or 0), reverse=True)
    elif sort_by == "duration":
        filtered.sort(key=lambda x: int(x.get("duration_minutes") or 0))
    elif sort_by == "shows":
        filtered.sort(key=lambda x: int(x.get("upcoming_shows") or 0), reverse=True)
    elif sort_by == "title":
        filtered.sort(key=lambda x: (x.get("title") or "").lower())

    featured_movies = [m for m in now_showing_all if m.get("featured")] or now_showing_all[:3]

    return render_template(
        "index.html",
        movies=filtered,
        coming_soon=coming_soon,
        featured_movies=featured_movies,
        all_genres=all_genres,
        all_languages=all_languages,
        search_q=search_q,
        genre_filter=genre_filter,
        language_filter=language_filter,
        sort_by=sort_by,
    )


# =========================================================
# MOVIE DETAILS & SYSTEMATIC SHOWTIMES
# =========================================================

@app.route("/movie/<int:movie_id>")
def movie_detail(movie_id):
    movie = query_one("""
        SELECT *
        FROM movies
        WHERE movie_id = %s
          AND status IN ('Active', 'Coming Soon')
    """, (movie_id,))

    if not movie:
        flash("Movie not found.", "danger")
        return redirect(url_for("index"))

    shows = query_all("""
        SELECT
            sh.show_id, sh.start_time, sh.end_time, sh.language, sh.format, sh.base_price,
            sc.screen_id, sc.screen_name, sc.screen_type,
            th.theatre_id, th.name AS theatre_name, th.location, th.amenities,
            COALESCE(sc_cap.cap, 0) AS total_seats,
            COALESCE(sh_occ.booked, 0) AS booked_seats
        FROM shows sh
        JOIN screens sc ON sc.screen_id = sh.screen_id
        JOIN theatres th ON th.theatre_id = sc.theatre_id
        LEFT JOIN (SELECT screen_id, COUNT(*) AS cap FROM seats GROUP BY screen_id) sc_cap ON sc_cap.screen_id = sc.screen_id
        LEFT JOIN (
            SELECT show_id, COUNT(*) AS booked
            FROM seat_allocations
            GROUP BY show_id
        ) sh_occ ON sh_occ.show_id = sh.show_id
        WHERE sh.movie_id = %s
          AND sh.status = 'Scheduled'
          AND sh.start_time > NOW()
        ORDER BY sh.start_time ASC, th.name ASC
    """, (movie_id,))

    shows_by_date = OrderedDict()
    today = datetime.now().date()
    all_formats = sorted({s["format"] for s in shows if s.get("format")})

    for s in shows:
        d = s["start_time"].date()
        date_key = d.strftime("%Y-%m-%d")
        if date_key not in shows_by_date:
            if d == today:
                day_label = "Today"
            elif d == today + timedelta(days=1):
                day_label = "Tomorrow"
            else:
                day_label = d.strftime("%a")
            shows_by_date[date_key] = {
                "key": date_key,
                "day_label": day_label,
                "date_num": d.strftime("%d"),
                "month_label": d.strftime("%b"),
                "theatres": OrderedDict(),
            }

        t_id = s["theatre_id"]
        theatres_map = shows_by_date[date_key]["theatres"]
        if t_id not in theatres_map:
            theatres_map[t_id] = {
                "theatre_id": t_id,
                "name": s["theatre_name"],
                "location": s["location"],
                "amenities": s.get("amenities") or "Dolby Atmos · M-Ticket",
                "shows": [],
            }

        avail = max(0, (s["total_seats"] or 0) - (s["booked_seats"] or 0))
        ratio = (avail / s["total_seats"]) if s["total_seats"] else 0
        s["available_seats"] = avail
        s["fill_state"] = "fast" if ratio <= 0.25 else ("filling" if ratio <= 0.6 else "available")
        theatres_map[t_id]["shows"].append(s)

    uid = session.get("user_id")
    review_bundle = get_movie_public_reviews(movie_id, viewer_user_id=uid)
    eligible_watch = get_eligible_watch_booking(uid, movie_id) if uid else None
    my_review = next((r for r in review_bundle["reviews"] if r["is_owner"]), None)

    return render_template(
        "movie.html",
        movie=movie,
        shows=shows,
        shows_by_date=list(shows_by_date.values()),
        all_formats=all_formats,
        review_bundle=review_bundle,
        eligible_watch=eligible_watch,
        my_review=my_review,
    )


# =========================================================
# INTERACTIVE SEAT SELECTION
# =========================================================

@app.route("/show/<int:show_id>/seats")
def seat_selection(show_id):
    show = query_one("""
        SELECT
            sh.*,
            m.title, m.genre, m.certificate, m.poster_url, m.duration_minutes,
            sc.screen_id, sc.screen_name, sc.screen_type,
            th.name AS theatre_name, th.location, th.amenities
        FROM shows sh
        JOIN movies m ON m.movie_id = sh.movie_id
        JOIN screens sc ON sc.screen_id = sh.screen_id
        JOIN theatres th ON th.theatre_id = sc.theatre_id
        WHERE sh.show_id = %s
          AND sh.status = 'Scheduled'
          AND sh.start_time > NOW()
          AND m.status = 'Active'
    """, (show_id,))

    if not show:
        flash("Show not found or no longer open for booking.", "danger")
        return redirect(url_for("index"))

    raw_seats = query_all("""
        SELECT
            s.seat_id, s.row_label, s.seat_number, s.seat_type, s.price AS screen_seat_price,
            IF(sa.seat_id IS NULL, 0, 1) AS is_booked
        FROM seats s
        LEFT JOIN seat_allocations sa
            ON sa.seat_id = s.seat_id
            AND sa.show_id = %s
        WHERE s.screen_id = %s
        ORDER BY s.row_label DESC, s.seat_number ASC
    """, (show_id, show["screen_id"]))

    min_screen_price = min((s["screen_seat_price"] for s in raw_seats), default=Decimal("180.00"))
    cfg = get_settings()
    fee_pct = Decimal(str(cfg.get("convenience_fee_pct", "0") or "0"))

    tier_defs = OrderedDict([
        ("recliner", {"label": "Recliner Lounge", "price": None, "rows": OrderedDict()}),
        ("premium", {"label": "Executive Premium", "price": None, "rows": OrderedDict()}),
        ("regular", {"label": "Classic Regular", "price": None, "rows": OrderedDict()}),
    ])

    available_count = 0
    for seat in raw_seats:
        stype = (seat["seat_type"] or "regular").lower()
        final_price = compute_seat_price(show["base_price"], seat["screen_seat_price"], min_screen_price)
        seat["computed_price"] = float(final_price)
        if not seat["is_booked"]:
            available_count += 1
        bucket = tier_defs.get(stype, tier_defs["regular"])
        bucket["price"] = final_price
        bucket["rows"].setdefault(seat["row_label"], []).append(seat)

    non_empty_tiers = [
        {"key": k, "label": v["label"], "price": v["price"], "rows": list(v["rows"].items())}
        for k, v in tier_defs.items()
        if v["rows"]
    ]

    raw_pmt = get_payment_config()
    public_payment_cfg = {
        "mode": raw_pmt["mode"],
        "razorpay_enabled": raw_pmt["razorpay_enabled"],
        "is_test_mode": raw_pmt["is_test_mode"],
        "key_id": raw_pmt["key_id"] if raw_pmt["razorpay_enabled"] else "",
    }
    return render_template(
        "seats.html",
        show=show,
        tiers=non_empty_tiers,
        total_seats=len(raw_seats),
        available_count=available_count,
        fee_pct=float(fee_pct),
        payment_cfg=public_payment_cfg,
    )


@app.route("/show/<int:show_id>/food")
@login_required
def food_selection(show_id):
    seat_ids = sorted(set(request.args.getlist("seat_ids", type=int)))
    if not seat_ids:
        flash("Select at least one seat before choosing snacks.", "warning")
        return redirect(url_for("seat_selection", show_id=show_id))
    if len(seat_ids) > 10:
        flash("You can book at most 10 seats in a single reservation.", "warning")
        return redirect(url_for("seat_selection", show_id=show_id))

    show = query_one("""
        SELECT
            sh.show_id, sh.screen_id, sh.start_time, sh.format, sh.language, sh.base_price,
            m.movie_id, m.title, m.poster_url, m.certificate, m.duration_minutes,
            sc.screen_name, sc.screen_type, th.theatre_id, th.name AS theatre_name, th.location
        FROM shows sh
        JOIN movies m ON m.movie_id = sh.movie_id
        JOIN screens sc ON sc.screen_id = sh.screen_id
        JOIN theatres th ON th.theatre_id = sc.theatre_id
        WHERE sh.show_id = %s
          AND sh.status = 'Scheduled'
          AND sh.start_time > NOW()
          AND m.status = 'Active'
    """, (show_id,))
    if not show:
        flash("Show not found or no longer open for booking.", "danger")
        return redirect(url_for("index"))

    placeholders = ",".join(["%s"] * len(seat_ids))
    seats = query_all(
        f"""
        SELECT s.seat_id, s.row_label, s.seat_number, s.seat_type, s.price AS screen_seat_price,
               IF(sa.seat_id IS NULL, 0, 1) AS is_booked
        FROM seats s
        LEFT JOIN seat_allocations sa ON sa.seat_id = s.seat_id AND sa.show_id = %s
        WHERE s.screen_id = %s AND s.seat_id IN ({placeholders})
        ORDER BY s.row_label, s.seat_number
        """,
        tuple([show_id, show["screen_id"]] + seat_ids),
    )
    if len(seats) != len(seat_ids):
        flash("One or more selected seats do not belong to this screen.", "danger")
        return redirect(url_for("seat_selection", show_id=show_id))
    if any(s["is_booked"] for s in seats):
        flash("Sorry! One or more selected seats were just booked by another customer. Please pick fresh seats.", "danger")
        return redirect(url_for("seat_selection", show_id=show_id))

    min_row = query_one("SELECT MIN(price) AS min_price FROM seats WHERE screen_id = %s", (show["screen_id"],))
    min_screen_price = min_row["min_price"] if min_row and min_row["min_price"] is not None else Decimal("180.00")

    cfg = get_settings()
    fee_pct = Decimal(str(cfg.get("convenience_fee_pct", "0") or "0"))
    food_tax_pct = Decimal(str(cfg.get("food_tax_pct", "5") or "5"))

    tier_labels = {"recliner": "Recliner", "premium": "Premium", "regular": "Regular"}
    selected_seat_rows = []
    ticket_subtotal = Decimal("0.00")
    for s in seats:
        price = compute_seat_price(show["base_price"], s["screen_seat_price"], min_screen_price)
        ticket_subtotal += price
        selected_seat_rows.append({
            "seat_id": s["seat_id"],
            "label": f"{s['row_label']}{s['seat_number']}",
            "tier": tier_labels.get((s["seat_type"] or "regular").lower(), "Regular"),
            "price": float(price),
        })

    ticket_fee = (ticket_subtotal * fee_pct / Decimal("100")).quantize(Decimal("0.01"))
    ticket_total = (ticket_subtotal + ticket_fee).quantize(Decimal("0.01"))

    raw_pmt = get_payment_config()
    public_payment_cfg = {
        "mode": raw_pmt["mode"],
        "razorpay_enabled": raw_pmt["razorpay_enabled"],
        "is_test_mode": raw_pmt["is_test_mode"],
        "key_id": raw_pmt["key_id"] if raw_pmt["razorpay_enabled"] else "",
    }

    return render_template(
        "food.html",
        show=show,
        selected_seats=selected_seat_rows,
        seat_ids=seat_ids,
        ticket_subtotal=float(ticket_subtotal),
        ticket_fee=float(ticket_fee),
        ticket_total=float(ticket_total),
        fee_pct=float(fee_pct),
        food_tax_pct=float(food_tax_pct),
        food_groups=get_active_food_menu(),
        payment_cfg=public_payment_cfg,
    )


# =========================================================
# USER AUTHENTICATION & PROFILE
# =========================================================

@app.route("/register", methods=["GET", "POST"])
def register():
    if session.get("user_id"):
        return redirect(url_for("index"))

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm = request.form.get("confirm_password", "")

        if not name or not email or "@" not in email:
            flash("Enter your full name and a valid email address.", "danger")
            return render_template("auth.html", mode="register")

        if "confirm_password" in request.form and password != confirm:
            flash("Passwords do not match.", "danger")
            return render_template("auth.html", mode="register")

        pw_err = validate_password_strength(password)
        if pw_err:
            flash(pw_err, "danger")
            return render_template("auth.html", mode="register")

        conn = get_db()
        created = False
        new_user_id = None
        try:
            cur = conn.cursor()
            cur.execute("""
                INSERT INTO users (name, email, password_hash, role, status)
                VALUES (%s, %s, %s, 'user', 'Active')
            """, (name, email, generate_password_hash(password)))
            new_user_id = cur.lastrowid
            conn.commit()
            created = True
        except IntegrityError:
            conn.rollback()
            flash("An account with that email already exists.", "danger")
        finally:
            conn.close()

        if created:
            if new_user_id:
                notify_inapp_account_update(
                    new_user_id,
                    "Welcome to CineBook",
                    f"Hi {name}, your account is active. Browse showtimes and manage digital M-Tickets anytime.",
                    event_key=f"welcome:{new_user_id}",
                )
            try:
                send_welcome_email(name, email)
            except Exception:
                pass
            flash("Account created successfully! Please sign in.", "success")
            return redirect(url_for("login"))

    return render_template("auth.html", mode="register")


@app.route("/login", methods=["GET", "POST"])
def login():
    if session.get("user_id"):
        return redirect(url_for("admin_bp.overview" if session.get("role") == "admin" else "index"))

    next_url = request.args.get("next") or request.form.get("next") or ""

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        user = query_one("SELECT * FROM users WHERE email = %s", (email,))

        if (
            user
            and (user.get("status") or "Active").lower() == "active"
            and check_password_hash(user["password_hash"], password)
        ):
            csrf_keep = session.get("_csrf_token")
            session.clear()
            if csrf_keep:
                session["_csrf_token"] = csrf_keep
            session.permanent = True
            session.update({
                "user_id": user["user_id"],
                "name": user["name"],
                "email": user["email"],
                "role": user["role"],
            })
            flash(f"Welcome back, {user['name']}!", "success")

            if (
                next_url
                and next_url.startswith("/")
                and not next_url.startswith("//")
                and "\\" not in next_url
                and "\r" not in next_url
                and "\n" not in next_url
            ):
                return redirect(next_url)
            if user["role"] == "admin":
                return redirect(url_for("admin_bp.overview"))
            return redirect(url_for("index"))

        if user and (user.get("status") or "").lower() != "active":
            flash("Your account has been deactivated. Contact support for assistance.", "danger")
        else:
            flash("Incorrect email or password.", "danger")

    return render_template("auth.html", mode="login", next_url=next_url)


@app.route("/logout")
def logout():
    session.clear()
    flash("You have been signed out.", "info")
    return redirect(url_for("index"))


@app.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    if request.method == "POST":
        action = request.form.get("action", "update_info")
        conn = get_db()
        account_event = None
        try:
            cur = conn.cursor(dictionary=True)
            if action == "update_info":
                name = request.form.get("name", "").strip()
                if not name:
                    raise ValueError("Name cannot be empty.")
                cur.execute("UPDATE users SET name = %s WHERE user_id = %s", (name, session["user_id"]))
                conn.commit()
                session["name"] = name
                account_event = ("Profile Updated", f"Your display name was updated to {name}.")
                flash("Profile updated successfully.", "success")

            elif action == "change_password":
                current_pw = request.form.get("current_password", "")
                new_pw = request.form.get("new_password", "")
                confirm_pw = request.form.get("confirm_password", "")

                cur.execute("SELECT password_hash FROM users WHERE user_id = %s", (session["user_id"],))
                u = cur.fetchone()
                if not u or not check_password_hash(u["password_hash"], current_pw):
                    raise ValueError("Current password is incorrect.")
                if new_pw != confirm_pw:
                    raise ValueError("New passwords do not match.")
                pw_err = validate_password_strength(new_pw)
                if pw_err:
                    raise ValueError(pw_err)

                cur.execute("UPDATE users SET password_hash = %s WHERE user_id = %s", (generate_password_hash(new_pw), session["user_id"]))
                conn.commit()
                account_event = ("Password Changed", "Your CineBook account password was updated successfully.")
                flash("Password changed successfully.", "success")

        except ValueError as exc:
            conn.rollback()
            flash(str(exc), "danger")
        except Error:
            conn.rollback()
            flash("Could not update profile.", "danger")
        finally:
            conn.close()

        if account_event:
            notify_inapp_account_update(session["user_id"], account_event[0], account_event[1])
        return redirect(url_for("profile"))

    user = query_one("SELECT user_id, name, email, role, status, created_at FROM users WHERE user_id = %s", (session["user_id"],))
    stats = query_one("""
        SELECT
            COUNT(*) AS total_bookings,
            SUM(CASE WHEN status = 'Confirmed' THEN 1 ELSE 0 END) AS confirmed_bookings,
            COALESCE(SUM(CASE WHEN status = 'Confirmed' THEN total_amount ELSE 0 END), 0) AS total_spent
        FROM bookings
        WHERE user_id = %s
    """, (session["user_id"],))
    recent = query_all("""
        SELECT b.booking_reference, b.total_amount, b.status, b.booked_at, m.title, sh.start_time
        FROM bookings b
        JOIN shows sh ON sh.show_id = b.show_id
        JOIN movies m ON m.movie_id = sh.movie_id
        WHERE b.user_id = %s
        ORDER BY b.booked_at DESC
        LIMIT 5
    """, (session["user_id"],))

    return render_template("profile.html", user=user, stats=stats, recent_bookings=recent)


# =========================================================
# BOOK MOVIE TICKETS (TRANSACTION-SAFE + BATCH ALLOCATION)
# =========================================================

@app.route("/book", methods=["POST"])
@login_required
def book():
    show_id = request.form.get("show_id", type=int)
    seat_ids = request.form.getlist("seat_ids", type=int)
    skip_food = request.form.get("skip_food", "0").strip() == "1"
    food_items_raw = "" if skip_food else request.form.get("food_items_json", "")

    if not show_id or not seat_ids:
        flash("Select at least one seat to proceed.", "warning")
        return redirect(request.referrer or url_for("index"))

    seat_ids = sorted(set(seat_ids))
    if len(seat_ids) > 10:
        flash("You can book at most 10 seats in a single reservation.", "warning")
        return redirect(url_for("seat_selection", show_id=show_id))

    conn = get_db()
    confirmed_booking_id = None
    confirmed_ref = None

    try:
        conn.start_transaction()
        cur = conn.cursor(dictionary=True)

        totals = compute_authoritative_order_totals(
            cur,
            show_id,
            seat_ids,
            food_items=food_items_raw,
            skip_food=skip_food,
        )
        booking_reference = "CB" + uuid.uuid4().hex[:10].upper()

        cur.execute("""
            INSERT INTO bookings (
                booking_reference, user_id, show_id,
                total_amount, ticket_amount, food_amount, tax_amount, status
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, 'Confirmed')
        """, (
            booking_reference,
            session["user_id"],
            show_id,
            totals["total"],
            totals["ticket_total"],
            totals["priced_food"]["food_subtotal"],
            totals["priced_food"]["food_tax"],
        ))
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
            session["user_id"],
            totals["show"]["theatre_id"],
            show_id,
            totals["priced_food"],
        )

        conn.commit()
        confirmed_booking_id = booking_id
        confirmed_ref = booking_reference

    except (PaymentError, ValueError, IntegrityError) as exc:
        conn.rollback()
        flash(str(exc) if str(exc) else "Those seats are no longer available.", "danger")
        return redirect(url_for("seat_selection", show_id=show_id))

    except Error:
        conn.rollback()
        flash("Booking could not be completed. Please try again.", "danger")
        return redirect(url_for("seat_selection", show_id=show_id))

    finally:
        conn.close()

    if confirmed_booking_id:
        notify_inapp_booking_confirmed(confirmed_booking_id)
        notify_booking_confirmed(confirmed_booking_id, app.secret_key)
        try:
            evaluate_and_unlock_achievements(session["user_id"])
        except Exception:
            pass
        flash(f"Booking confirmed! E-Ticket Reference: {confirmed_ref}", "success")
        return redirect(url_for("my_bookings", highlight=confirmed_ref, celebrate="1"))
    return redirect(url_for("my_bookings"))


@app.route("/api/create-order", methods=["POST"])
@login_required
def api_create_order():
    payload = request.get_json(silent=True) or {}
    try:
        show_id = int(payload.get("show_id") or 0)
    except (TypeError, ValueError):
        return jsonify(error="Invalid show selection."), 400
    raw_seats = payload.get("seat_ids") or []
    try:
        seat_ids = [int(sid) for sid in raw_seats]
    except (TypeError, ValueError):
        return jsonify(error="Invalid seat selection."), 400
    skip_food = bool(payload.get("skip_food"))
    food_items = payload.get("food_items") or []
    try:
        order = create_razorpay_order_for_show(
            session["user_id"],
            show_id,
            seat_ids,
            food_items=food_items,
            skip_food=skip_food,
        )
        return jsonify(order), 200
    except PaymentError as exc:
        return jsonify(error=str(exc)), exc.status_code


@app.route("/api/verify-payment", methods=["POST"])
@login_required
def api_verify_payment():
    payload = request.get_json(silent=True) or {}
    try:
        show_id = int(payload.get("show_id") or 0)
    except (TypeError, ValueError):
        return jsonify(error="Invalid show identifier."), 400
    raw_seats = payload.get("seat_ids") or []
    try:
        seat_ids = [int(sid) for sid in raw_seats]
    except (TypeError, ValueError):
        return jsonify(error="Invalid seat selection."), 400

    order_id = str(payload.get("razorpay_order_id") or "").strip()
    payment_id = str(payload.get("razorpay_payment_id") or "").strip()
    signature = str(payload.get("razorpay_signature") or "").strip()

    try:
        res = verify_and_finalize_razorpay_payment(
            session["user_id"],
            show_id,
            seat_ids,
            order_id,
            payment_id,
            signature,
        )
    except PaymentError as exc:
        notify_inapp_payment_failed(session["user_id"], reason=str(exc))
        return jsonify(error=str(exc)), exc.status_code

    if not res.get("already_confirmed"):
        amount_inr = Decimal(res["amount_paise"]) / Decimal("100")
        notify_inapp_payment_verified(
            session["user_id"],
            res["booking_id"],
            payment_id,
            amount_inr,
            verified=True,
        )
        notify_inapp_booking_confirmed(res["booking_id"])
        notify_booking_confirmed(res["booking_id"], app.secret_key)
        try:
            evaluate_and_unlock_achievements(session["user_id"])
        except Exception:
            pass

    flash(f"Payment verified and booking confirmed! Reference: {res['booking_reference']}", "success")
    return jsonify(
        success=True,
        booking_reference=res["booking_reference"],
        redirect_url=url_for("my_bookings", highlight=res["booking_reference"], celebrate="1"),
    ), 200


@app.route("/api/payment-failed", methods=["POST"])
@login_required
def api_payment_failed():
    payload = request.get_json(silent=True) or {}
    order_id = str(payload.get("razorpay_order_id") or "").strip()
    reason = str(payload.get("reason") or "Payment was cancelled or did not complete.").strip()[:240]
    mark_payment_attempt_failed(session["user_id"], order_id, reason=reason)
    notify_inapp_payment_failed(session["user_id"], reason=reason)
    return jsonify(recorded=True), 200


# =========================================================
# MY TICKETS & CANCELLATION (WITH CUTOFF VALIDATION)
# =========================================================

@app.route("/my-bookings")
@login_required
def my_bookings():
    highlight_ref = request.args.get("highlight", "").strip()
    celebrate = request.args.get("celebrate", "") == "1"
    cfg = get_settings()
    cutoff_minutes = int(cfg.get("cancel_cutoff_minutes", "30") or "30")

    bookings = query_all("""
        SELECT
            b.booking_id, b.booking_reference, b.total_amount, b.ticket_amount,
            b.food_amount, b.tax_amount, b.status, b.booked_at, b.cancelled_at,
            m.movie_id, m.title, m.poster_url, m.certificate,
            sh.show_id, sh.start_time, sh.format, sh.language,
            th.name AS theatre_name, th.location, sc.screen_name,
            COUNT(bs.seat_id) AS seat_count,
            GROUP_CONCAT(
                CONCAT(s.row_label, s.seat_number)
                ORDER BY s.row_label, s.seat_number
                SEPARATOR ', '
            ) AS seat_names
        FROM bookings b
        JOIN shows sh ON sh.show_id = b.show_id
        JOIN movies m ON m.movie_id = sh.movie_id
        JOIN screens sc ON sc.screen_id = sh.screen_id
        JOIN theatres th ON th.theatre_id = sc.theatre_id
        LEFT JOIN booking_seats bs ON bs.booking_id = b.booking_id
        LEFT JOIN seats s ON s.seat_id = bs.seat_id
        WHERE b.user_id = %s
        GROUP BY
            b.booking_id, b.booking_reference, b.total_amount, b.ticket_amount,
            b.food_amount, b.tax_amount, b.status, b.booked_at, b.cancelled_at,
            m.movie_id, m.title, m.poster_url, m.certificate, sh.show_id, sh.start_time,
            sh.format, sh.language, th.name, th.location, sc.screen_name
        ORDER BY b.booked_at DESC
    """, (session["user_id"],))

    food_map = fetch_food_orders_for_bookings(
        [b["booking_id"] for b in bookings],
        secret_key=app.secret_key,
    )

    now = datetime.now()
    cutoff_delta = timedelta(minutes=cutoff_minutes)

    upcoming, completed, cancelled = [], [], []
    celebrate_booking = None
    for b in bookings:
        b["food_order"] = food_map.get(b["booking_id"])
        sig = ticket_hmac_signature(b["booking_reference"], b["show_id"], app.secret_key)
        b["qr_payload"] = f"CINEBOOK|{b['booking_reference']}|{b['show_id']}|{sig}"
        b["can_cancel"] = (
            b["status"] == "Confirmed"
            and b["start_time"] > (now + cutoff_delta)
        )
        if celebrate and highlight_ref and b["booking_reference"] == highlight_ref and b["status"] == "Confirmed":
            celebrate_booking = b
        if b["status"] == "Cancelled":
            cancelled.append(b)
        elif b["start_time"] >= now:
            upcoming.append(b)
        else:
            completed.append(b)

    return render_template(
        "bookings.html",
        bookings=bookings,
        upcoming=upcoming,
        completed=completed,
        cancelled=cancelled,
        highlight_ref=highlight_ref,
        celebrate_booking=celebrate_booking,
        cutoff_minutes=cutoff_minutes,
    )


@app.route("/api/food-orders/<string:food_ref>/status")
@login_required
def api_food_order_status(food_ref):
    info = get_food_order_status_for_user(food_ref, session["user_id"])
    if not info:
        return jsonify(error="Food order not found."), 404
    return jsonify(info), 200


# =========================================================
# CINEBOOK MEMORIES: CINEMA PASSPORT, REVIEWS & BADGES
# =========================================================

@app.route("/memories")
@login_required
def memories():
    passport = get_cinema_passport(session["user_id"])
    return render_template("memories.html", passport=passport)


def _handle_review_post(movie_id):
    rating = request.form.get("rating")
    headline = request.form.get("headline", "")
    review_text = request.form.get("review_text", "")
    next_target = request.form.get("next", "").strip()

    fallback_url = url_for("memories") if next_target == "memories" else (
        url_for("movie_detail", movie_id=movie_id) + "#reviews" if movie_id else url_for("memories")
    )
    try:
        upsert_movie_review(session["user_id"], movie_id, rating, headline=headline, review_text=review_text)
        flash("Your verified rating and review have been saved.", "success")
    except MemoryError as exc:
        flash(str(exc), "danger")
    return redirect(fallback_url)


@app.route("/movie/<int:movie_id>/review", methods=["POST"])
@login_required
def submit_review(movie_id):
    return _handle_review_post(movie_id)


@app.route("/memories/reviews", methods=["POST"])
@login_required
def submit_review_from_passport():
    movie_id = request.form.get("movie_id", type=int) or 0
    return _handle_review_post(movie_id)


@app.route("/memories/reviews/<int:review_id>/delete", methods=["POST"])
@login_required
def delete_review_route(review_id):
    next_target = request.form.get("next", "").strip()
    movie_id = request.form.get("movie_id", type=int)
    deleted = delete_movie_review(session["user_id"], review_id)
    if deleted:
        flash("Your review has been deleted.", "info")
    else:
        flash("Review not found or you do not have permission to delete it.", "danger")

    if next_target == "movie" and movie_id:
        return redirect(url_for("movie_detail", movie_id=movie_id) + "#reviews")
    return redirect(url_for("memories"))


@app.route("/cancel/<int:booking_id>", methods=["POST"])
@login_required
def cancel(booking_id):
    cfg = get_settings()
    cutoff_minutes = int(cfg.get("cancel_cutoff_minutes", "30") or "30")
    conn = get_db()
    cancelled_ok = False

    try:
        conn.start_transaction()
        cur = conn.cursor(dictionary=True)

        cur.execute("""
            SELECT b.*, sh.start_time
            FROM bookings b
            JOIN shows sh ON sh.show_id = b.show_id
            WHERE b.booking_id = %s
              AND b.user_id = %s
            FOR UPDATE
        """, (booking_id, session["user_id"]))
        booking = cur.fetchone()

        if not booking or (booking["status"] or "").lower() != "confirmed":
            raise ValueError("This booking cannot be cancelled.")

        if booking["start_time"] <= datetime.now() + timedelta(minutes=cutoff_minutes):
            raise ValueError(f"Cancellation is closed within {cutoff_minutes} minutes of showtime.")

        cur.execute("UPDATE bookings SET status = 'Cancelled', cancelled_at = NOW() WHERE booking_id = %s", (booking_id,))
        cur.execute(
            "UPDATE booking_seats SET allocation_status = 'Released' WHERE booking_id = %s AND allocation_status IN ('Held', 'Booked')",
            (booking_id,),
        )
        cur.execute("DELETE FROM seat_allocations WHERE booking_id = %s", (booking_id,))
        cur.execute(
            "UPDATE food_orders SET status = 'Cancelled' WHERE booking_id = %s AND status != 'Collected'",
            (booking_id,),
        )

        conn.commit()
        cancelled_ok = True
        flash("Booking cancelled and seats have been released.", "success")

    except ValueError as exc:
        conn.rollback()
        flash(str(exc), "danger")

    except Error:
        conn.rollback()
        flash("Cancellation failed. Please try again.", "danger")

    finally:
        conn.close()

    if cancelled_ok:
        notify_inapp_booking_cancelled(booking_id, initiated_by="customer")
        notify_booking_cancelled(booking_id, app.secret_key)

    return redirect(url_for("my_bookings"))


# =========================================================
# IN-APP NOTIFICATIONS & ACTIVITY CENTER
# =========================================================

@app.route("/notifications")
@login_required
def notifications_page():
    filter_mode = request.args.get("filter", "all").strip().lower()
    unread_only = filter_mode == "unread"
    items = get_user_notifications(session["user_id"], unread_only=unread_only, limit=60)
    unread_count = get_unread_count(session["user_id"])
    return render_template(
        "notifications.html",
        notifications=items,
        unread_count=unread_count,
        filter_mode="unread" if unread_only else "all",
    )


@app.route("/notifications/<int:notif_id>/read", methods=["POST"])
@login_required
def notification_mark_read(notif_id):
    updated = mark_notification_read(session["user_id"], notif_id)
    is_fetch = request.headers.get("X-Requested-With") == "fetch"
    if is_fetch:
        if not updated:
            return jsonify(ok=False, error="Notification not found"), 404
        return jsonify(ok=True, unread_count=get_unread_count(session["user_id"], fresh=True))
    if not updated:
        flash("Notification not found.", "warning")
    return redirect(request.referrer or url_for("notifications_page"))


@app.route("/notifications/read-all", methods=["POST"])
@login_required
def notification_mark_all_read():
    mark_all_notifications_read(session["user_id"])
    if request.headers.get("X-Requested-With") == "fetch":
        return jsonify(ok=True, unread_count=0)
    flash("All notifications marked as read.", "info")
    return redirect(request.referrer or url_for("notifications_page"))


@app.route("/notifications/<int:notif_id>/delete", methods=["POST"])
@login_required
def notification_delete(notif_id):
    deleted = delete_notification(session["user_id"], notif_id)
    is_fetch = request.headers.get("X-Requested-With") == "fetch"
    if is_fetch:
        if not deleted:
            return jsonify(ok=False, error="Notification not found"), 404
        return jsonify(ok=True, unread_count=get_unread_count(session["user_id"], fresh=True))
    if not deleted:
        flash("Notification not found.", "warning")
    return redirect(request.referrer or url_for("notifications_page"))


# =========================================================
# HEALTH CHECK
# =========================================================

@app.route("/favicon.ico")
def favicon():
    return send_from_directory(
        os.path.join(app.root_path, "static"),
        "favicon.ico",
        mimetype="image/x-icon",
    )


@app.route("/health")
def health():
    try:
        query_one("SELECT 1 AS ok")
        return jsonify(status="ok", database="connected", env=app.config.get("APP_ENV", "development"))
    except Exception:
        return jsonify(status="error", database="unavailable"), 503


# =========================================================
# CLEAN ERROR HANDLERS (PREVENT STACK TRACE EXPOSURE)
# =========================================================

def _render_error(code, title, message):
    if request.path.startswith("/api/"):
        return jsonify(error=message, code=code), code
    return (
        render_template("error.html", error_code=code, error_title=title, error_message=message),
        code,
    )


@app.errorhandler(403)
def handle_403(_err):
    return _render_error(403, "Access Denied", "Security validation or permission check failed. Refresh the page and try again.")


@app.errorhandler(404)
def handle_404(_err):
    return _render_error(404, "Page Not Found", "The requested page or resource could not be found.")


@app.errorhandler(413)
def handle_413(_err):
    return _render_error(413, "File Too Large", "Uploaded files must not exceed 4 MB.")


@app.errorhandler(500)
def handle_500(_err):
    return _render_error(500, "Server Error", "An unexpected error occurred while processing your request.")


if __name__ == "__main__":
    default_debug = "0" if _is_prod else "1"
    app.run(
        debug=os.getenv("FLASK_DEBUG", default_debug) == "1",
        host=os.getenv("HOST", "127.0.0.1"),
        port=int(os.getenv("PORT", "5050")),
    )
