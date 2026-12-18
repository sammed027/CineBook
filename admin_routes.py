import csv
import io
import math
import os
from datetime import datetime, timedelta
from decimal import Decimal

from flask import (
    Blueprint,
    Response,
    current_app,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from mysql.connector import Error
from werkzeug.security import check_password_hash, generate_password_hash

from db import (
    get_db,
    get_settings,
    invalidate_settings_cache,
    query_all,
    query_one,
    validate_password_strength,
)
from security import admin_required, save_uploaded_image, save_uploaded_poster
from email_service import notify_booking_cancelled
from food_service import (
    FOOD_CATEGORIES,
    FOOD_ORDER_STATUSES,
    fetch_food_orders_for_bookings,
    verify_and_collect_food_order,
)
from notification_service import create_notification, notify_inapp_booking_cancelled

admin_bp = Blueprint("admin_bp", __name__, url_prefix="/admin")

PER_PAGE = 12


def _paginate(total_items, page, per_page=PER_PAGE):
    total_pages = max(1, math.ceil(total_items / per_page))
    page = max(1, min(page, total_pages))
    return page, total_pages, (page - 1) * per_page


# =========================================================
# A. OVERVIEW DASHBOARD
# =========================================================

@admin_bp.route("/")
@admin_required
def overview():
    period = request.args.get("period", "14d")
    days = 30 if period == "30d" else (7 if period == "7d" else 14)

    kpis = query_one("""
        SELECT
            COALESCE((SELECT SUM(total_amount) FROM bookings WHERE status = 'Confirmed'), 0) AS total_revenue,
            (SELECT COUNT(*) FROM bookings) AS total_bookings,
            (SELECT COUNT(*) FROM bookings WHERE status = 'Confirmed') AS confirmed_bookings,
            (SELECT COUNT(*) FROM bookings WHERE status = 'Cancelled') AS cancelled_bookings,
            (SELECT COUNT(*) FROM booking_seats WHERE allocation_status IN ('Held', 'Booked')) AS tickets_sold,
            (SELECT COUNT(*) FROM movies WHERE status = 'Active') AS active_movies,
            (SELECT COUNT(*) FROM movies WHERE status = 'Coming Soon') AS coming_soon_movies,
            (SELECT COUNT(*) FROM shows WHERE status = 'Scheduled' AND start_time > NOW()) AS upcoming_shows,
            (SELECT COUNT(*) FROM theatres) AS total_theatres,
            (SELECT COUNT(*) FROM screens) AS total_screens
    """)

    occ_row = query_one("""
        SELECT
            COALESCE(SUM(sc_cap.cap), 0) AS total_capacity,
            COALESCE(SUM(sh_occ.booked), 0) AS total_booked
        FROM shows sh
        JOIN (
            SELECT screen_id, COUNT(*) AS cap
            FROM seats
            GROUP BY screen_id
        ) sc_cap ON sc_cap.screen_id = sh.screen_id
        LEFT JOIN (
            SELECT show_id, COUNT(*) AS booked
            FROM booking_seats
            WHERE allocation_status IN ('Held', 'Booked')
            GROUP BY show_id
        ) sh_occ ON sh_occ.show_id = sh.show_id
        WHERE sh.status = 'Scheduled' AND sh.start_time > NOW()
    """)
    cap = float(occ_row["total_capacity"] or 0)
    booked = float(occ_row["total_booked"] or 0)
    kpis["occupancy_pct"] = round((booked / cap) * 100, 1) if cap > 0 else 0.0

    # Daily revenue & booking trend for Chart.js
    trend_rows = query_all("""
        SELECT
            DATE(booked_at) AS day_date,
            COUNT(*) AS booking_count,
            COALESCE(SUM(CASE WHEN status = 'Confirmed' THEN total_amount ELSE 0 END), 0) AS revenue
        FROM bookings
        WHERE booked_at >= DATE_SUB(CURDATE(), INTERVAL %s DAY)
        GROUP BY DATE(booked_at)
        ORDER BY day_date ASC
    """, (days - 1,))
    trend_map = {r["day_date"].strftime("%Y-%m-%d"): r for r in trend_rows}

    trend_labels, trend_revenue, trend_bookings = [], [], []
    today = datetime.now().date()
    for offset in range(days - 1, -1, -1):
        d = today - timedelta(days=offset)
        key = d.strftime("%Y-%m-%d")
        row = trend_map.get(key)
        trend_labels.append(d.strftime("%d %b"))
        trend_revenue.append(float(row["revenue"]) if row else 0.0)
        trend_bookings.append(int(row["booking_count"]) if row else 0)

    # Movie-wise revenue & seats sold
    movie_perf = query_all("""
        SELECT
            m.movie_id,
            m.title,
            m.poster_url,
            m.rating,
            COUNT(DISTINCT CASE WHEN b.status = 'Confirmed' THEN b.booking_id END) AS bookings_count,
            COUNT(CASE WHEN bs.allocation_status IN ('Held', 'Booked') THEN bs.booking_seat_id END) AS seats_sold,
            COALESCE(SUM(CASE WHEN b.status = 'Confirmed' THEN bs.price ELSE 0 END), 0) AS revenue
        FROM movies m
        LEFT JOIN shows sh ON sh.movie_id = m.movie_id
        LEFT JOIN bookings b ON b.show_id = sh.show_id
        LEFT JOIN booking_seats bs ON bs.booking_id = b.booking_id
        WHERE m.status != 'Inactive'
        GROUP BY m.movie_id, m.title, m.poster_url, m.rating
        ORDER BY revenue DESC, seats_sold DESC, m.rating DESC
        LIMIT 8
    """)

    # Occupancy by Theatre
    theatre_occ = query_all("""
        SELECT
            th.name AS theatre_name,
            COUNT(DISTINCT sh.show_id) AS show_count,
            COALESCE(SUM(sc_cap.cap), 0) AS total_cap,
            COALESCE(SUM(sh_occ.booked), 0) AS total_occ
        FROM theatres th
        LEFT JOIN screens sc ON sc.theatre_id = th.theatre_id
        LEFT JOIN shows sh ON sh.screen_id = sc.screen_id AND sh.status = 'Scheduled' AND sh.start_time > NOW()
        LEFT JOIN (SELECT screen_id, COUNT(*) AS cap FROM seats GROUP BY screen_id) sc_cap ON sc_cap.screen_id = sc.screen_id
        LEFT JOIN (
            SELECT show_id, COUNT(*) AS booked
            FROM booking_seats
            WHERE allocation_status IN ('Held', 'Booked')
            GROUP BY show_id
        ) sh_occ ON sh_occ.show_id = sh.show_id
        GROUP BY th.theatre_id, th.name
        ORDER BY th.name
    """)
    for t in theatre_occ:
        c = float(t["total_cap"] or 0)
        o = float(t["total_occ"] or 0)
        t["occ_pct"] = round((o / c) * 100, 1) if c > 0 else 0.0

    # Recent Bookings (latest 8)
    recent_bookings = query_all("""
        SELECT
            b.booking_id,
            b.booking_reference,
            b.total_amount,
            b.status,
            b.booked_at,
            u.name AS customer_name,
            m.title AS movie_title,
            th.name AS theatre_name,
            GROUP_CONCAT(CONCAT(s.row_label, s.seat_number) ORDER BY s.row_label, s.seat_number SEPARATOR ', ') AS seat_names
        FROM bookings b
        JOIN users u ON u.user_id = b.user_id
        JOIN shows sh ON sh.show_id = b.show_id
        JOIN movies m ON m.movie_id = sh.movie_id
        JOIN screens sc ON sc.screen_id = sh.screen_id
        JOIN theatres th ON th.theatre_id = sc.theatre_id
        LEFT JOIN booking_seats bs ON bs.booking_id = b.booking_id
        LEFT JOIN seats s ON s.seat_id = bs.seat_id
        GROUP BY b.booking_id, b.booking_reference, b.total_amount, b.status, b.booked_at, u.name, m.title, th.name
        ORDER BY b.booked_at DESC
        LIMIT 8
    """)

    # Recent Activity feed from chronological real DB events (bookings, cancellations, signups)
    recent_activity = query_all("""
        (
            SELECT
                CONCAT('Booking ', b.booking_reference, ' confirmed by ', u.name, ' for ', m.title) AS message,
                'Confirmed' AS kind,
                b.booked_at AS event_time
            FROM bookings b
            JOIN users u ON u.user_id = b.user_id
            JOIN shows sh ON sh.show_id = b.show_id
            JOIN movies m ON m.movie_id = sh.movie_id
            ORDER BY b.booked_at DESC
            LIMIT 5
        )
        UNION ALL
        (
            SELECT
                CONCAT('Booking ', b.booking_reference, ' cancelled by ', u.name, ' (', m.title, ')') AS message,
                'Cancelled' AS kind,
                b.cancelled_at AS event_time
            FROM bookings b
            JOIN users u ON u.user_id = b.user_id
            JOIN shows sh ON sh.show_id = b.show_id
            JOIN movies m ON m.movie_id = sh.movie_id
            WHERE b.status = 'Cancelled' AND b.cancelled_at IS NOT NULL
            ORDER BY b.cancelled_at DESC
            LIMIT 3
        )
        UNION ALL
        (
            SELECT
                CONCAT('New customer registered: ', name, ' (', email, ')') AS message,
                'Active' AS kind,
                created_at AS event_time
            FROM users
            WHERE role = 'user'
            ORDER BY created_at DESC
            LIMIT 3
        )
        ORDER BY event_time DESC
        LIMIT 8
    """)

    charts = {
        "trend": {"labels": trend_labels, "revenue": trend_revenue, "bookings": trend_bookings},
        "movies": {
            "labels": [r["title"][:18] for r in movie_perf[:6]],
            "revenue": [float(r["revenue"]) for r in movie_perf[:6]],
            "seats": [int(r["seats_sold"]) for r in movie_perf[:6]],
        },
        "occupancy": {
            "labels": [t["theatre_name"] for t in theatre_occ],
            "pct": [t["occ_pct"] for t in theatre_occ],
        },
    }

    return render_template(
        "admin/overview.html",
        active_nav="overview",
        period=period,
        kpis=kpis,
        movie_perf=movie_perf,
        theatre_occ=theatre_occ,
        recent_bookings=recent_bookings,
        recent_activity=recent_activity,
        charts=charts,
    )


# =========================================================
# B. MOVIE MANAGEMENT
# =========================================================

@admin_bp.route("/movies")
@admin_required
def movies():
    q = request.args.get("q", "").strip()
    status_filter = request.args.get("status", "").strip()
    page = request.args.get("page", 1, type=int)

    where_clauses, params = [], []
    if q:
        where_clauses.append("(m.title LIKE %s OR m.genre LIKE %s OR m.director LIKE %s)")
        like = f"%{q}%"
        params.extend([like, like, like])
    if status_filter:
        where_clauses.append("m.status = %s")
        params.append(status_filter)

    where_sql = ("WHERE " + " AND ".join(where_clauses)) if where_clauses else ""
    total_row = query_one(f"SELECT COUNT(*) AS c FROM movies m {where_sql}", tuple(params))
    page, total_pages, offset = _paginate(total_row["c"], page)

    rows = query_all(f"""
        SELECT
            m.*,
            COALESCE(sh_agg.upcoming_shows, 0) AS upcoming_shows,
            COALESCE(sh_agg.total_shows, 0) AS total_shows,
            COALESCE(rev_agg.revenue, 0) AS revenue
        FROM movies m
        LEFT JOIN (
            SELECT
                movie_id,
                COUNT(*) AS total_shows,
                SUM(CASE WHEN status = 'Scheduled' AND start_time > NOW() THEN 1 ELSE 0 END) AS upcoming_shows
            FROM shows
            GROUP BY movie_id
        ) sh_agg ON sh_agg.movie_id = m.movie_id
        LEFT JOIN (
            SELECT sh.movie_id, SUM(b.total_amount) AS revenue
            FROM shows sh
            JOIN bookings b ON b.show_id = sh.show_id AND b.status = 'Confirmed'
            GROUP BY sh.movie_id
        ) rev_agg ON rev_agg.movie_id = m.movie_id
        {where_sql}
        ORDER BY FIELD(m.status, 'Active', 'Coming Soon', 'Inactive'), m.featured DESC, m.title ASC
        LIMIT %s OFFSET %s
    """, tuple(params + [PER_PAGE, offset]))

    return render_template(
        "admin/movies.html",
        active_nav="movies",
        movies=rows,
        q=q,
        status_filter=status_filter,
        page=page,
        total_pages=total_pages,
        total_items=total_row["c"],
    )


def _extract_movie_form(existing_poster=""):
    title = request.form.get("title", "").strip()
    genre = request.form.get("genre", "").strip()
    language = request.form.get("language", "").strip() or "English"
    duration = request.form.get("duration", type=int)
    certificate = request.form.get("certificate", "UA").strip() or "UA"
    rating = request.form.get("rating", type=float) or 8.0
    release_date_str = request.form.get("release_date", "").strip()
    release_year = request.form.get("release_year", type=int) or datetime.now().year
    director = request.form.get("director", "").strip()
    cast_summary = request.form.get("cast_summary", "").strip()
    description = request.form.get("description", "").strip()
    status = request.form.get("status", "Active").strip()
    if status not in ("Active", "Coming Soon", "Inactive"):
        status = "Active"
    featured = 1 if request.form.get("featured") else 0

    release_date = None
    if release_date_str:
        release_date = datetime.strptime(release_date_str, "%Y-%m-%d").date()
        release_year = release_date.year

    poster_url = request.form.get("poster_url", "").strip() or existing_poster
    uploaded = request.files.get("poster_file")
    if uploaded and uploaded.filename:
        upload_dir = os.path.join(current_app.static_folder, "uploads", "posters")
        poster_url = save_uploaded_poster(uploaded, upload_dir)

    rating = max(1.0, min(10.0, rating))
    return {
        "title": title, "genre": genre, "language": language, "duration": duration,
        "certificate": certificate, "rating": rating, "release_year": release_year,
        "release_date": release_date, "director": director, "cast_summary": cast_summary,
        "description": description, "poster_url": poster_url, "featured": featured, "status": status,
    }


@admin_bp.route("/movies/add", methods=["POST"])
@admin_required
def add_movie():
    try:
        data = _extract_movie_form()
        if not data["title"] or not data["duration"] or data["duration"] <= 0:
            raise ValueError("Movie title and a valid duration are required.")

        conn = get_db()
        try:
            cur = conn.cursor()
            cur.execute("""
                INSERT INTO movies (
                    title, genre, language, duration_minutes, certificate, rating,
                    release_year, release_date, director, cast_summary,
                    description, poster_url, featured, status
                )
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
            """, (
                data["title"], data["genre"], data["language"], data["duration"], data["certificate"],
                data["rating"], data["release_year"], data["release_date"], data["director"],
                data["cast_summary"], data["description"], data["poster_url"], data["featured"], data["status"],
            ))
            conn.commit()
            flash(f'Movie "{data["title"]}" added successfully.', "success")
        finally:
            conn.close()
    except (ValueError, Error) as exc:
        flash(str(exc) if isinstance(exc, ValueError) else "Could not add movie.", "danger")

    return redirect(url_for("admin_bp.movies"))


@admin_bp.route("/movies/<int:movie_id>/edit", methods=["POST"])
@admin_required
def edit_movie(movie_id):
    existing = query_one("SELECT movie_id, poster_url FROM movies WHERE movie_id = %s", (movie_id,))
    if not existing:
        flash("Movie not found.", "danger")
        return redirect(url_for("admin_bp.movies"))

    try:
        data = _extract_movie_form(existing_poster=existing["poster_url"] or "")
        if not data["title"] or not data["duration"] or data["duration"] <= 0:
            raise ValueError("Movie title and a valid duration are required.")

        conn = get_db()
        try:
            cur = conn.cursor()
            cur.execute("""
                UPDATE movies
                SET title=%s, genre=%s, language=%s, duration_minutes=%s, certificate=%s,
                    rating=%s, release_year=%s, release_date=%s, director=%s, cast_summary=%s,
                    description=%s, poster_url=%s, featured=%s, status=%s
                WHERE movie_id=%s
            """, (
                data["title"], data["genre"], data["language"], data["duration"], data["certificate"],
                data["rating"], data["release_year"], data["release_date"], data["director"],
                data["cast_summary"], data["description"], data["poster_url"], data["featured"],
                data["status"], movie_id,
            ))
            conn.commit()
            flash(f'Movie "{data["title"]}" updated.', "success")
        finally:
            conn.close()
    except (ValueError, Error) as exc:
        flash(str(exc) if isinstance(exc, ValueError) else "Could not update movie.", "danger")

    return redirect(url_for("admin_bp.movies"))


@admin_bp.route("/movies/<int:movie_id>/toggle", methods=["POST"])
@admin_required
def toggle_movie_status(movie_id):
    mv = query_one("SELECT title, status FROM movies WHERE movie_id = %s", (movie_id,))
    if not mv:
        flash("Movie not found.", "danger")
        return redirect(url_for("admin_bp.movies"))
    new_status = "Inactive" if mv["status"] == "Active" else "Active"
    conn = get_db()
    try:
        cur = conn.cursor()
        cur.execute("UPDATE movies SET status = %s WHERE movie_id = %s", (new_status, movie_id))
        conn.commit()
        flash(f'"{mv["title"]}" marked as {new_status}.', "info")
    finally:
        conn.close()
    return redirect(url_for("admin_bp.movies"))


@admin_bp.route("/movies/<int:movie_id>/featured", methods=["POST"])
@admin_required
def toggle_movie_featured(movie_id):
    mv = query_one("SELECT title, featured FROM movies WHERE movie_id = %s", (movie_id,))
    if mv:
        conn = get_db()
        try:
            cur = conn.cursor()
            cur.execute("UPDATE movies SET featured = %s WHERE movie_id = %s", (0 if mv["featured"] else 1, movie_id))
            conn.commit()
            flash(f'Spotlight updated for "{mv["title"]}".', "info")
        finally:
            conn.close()
    return redirect(url_for("admin_bp.movies"))


@admin_bp.route("/movies/<int:movie_id>/delete", methods=["POST"])
@admin_required
def delete_movie(movie_id):
    mv = query_one("SELECT title FROM movies WHERE movie_id = %s", (movie_id,))
    if not mv:
        flash("Movie not found.", "danger")
        return redirect(url_for("admin_bp.movies"))

    linked = query_one("SELECT COUNT(*) AS c FROM shows WHERE movie_id = %s", (movie_id,))
    conn = get_db()
    try:
        cur = conn.cursor()
        if linked["c"] > 0:
            # Safe archival when historical shows/bookings exist
            cur.execute("UPDATE movies SET status = 'Inactive', featured = 0 WHERE movie_id = %s", (movie_id,))
            conn.commit()
            flash(f'"{mv["title"]}" has existing show history, so it was safely deactivated instead of hard-deleted.', "warning")
        else:
            cur.execute("DELETE FROM movies WHERE movie_id = %s", (movie_id,))
            conn.commit()
            flash(f'"{mv["title"]}" permanently deleted.', "success")
    finally:
        conn.close()
    return redirect(url_for("admin_bp.movies"))


# =========================================================
# C. THEATRE & SCREEN MANAGEMENT
# =========================================================

def _create_screen_seats(cur, screen_id, num_rows=7, seats_per_row=8, reg_price=180, prem_price=240, rec_price=340):
    row_labels = [chr(ord("A") + i) for i in range(num_rows)]
    for idx, row_lbl in enumerate(row_labels):
        if idx == num_rows - 1 and num_rows >= 4:
            stype, price = "recliner", rec_price
        elif idx >= num_rows // 2:
            stype, price = "premium", prem_price
        else:
            stype, price = "regular", reg_price
        rows_data = [
            (screen_id, row_lbl, num, stype, price)
            for num in range(1, seats_per_row + 1)
        ]
        cur.executemany(
            "INSERT INTO seats (screen_id, row_label, seat_number, seat_type, price) VALUES (%s,%s,%s,%s,%s)",
            rows_data,
        )


@admin_bp.route("/theatres")
@admin_required
def theatres():
    theatres_list = query_all("""
        SELECT
            th.*,
            COUNT(DISTINCT sc.screen_id) AS screen_count,
            COALESCE(SUM(seat_agg.cap), 0) AS total_capacity
        FROM theatres th
        LEFT JOIN screens sc ON sc.theatre_id = th.theatre_id
        LEFT JOIN (
            SELECT screen_id, COUNT(*) AS cap FROM seats GROUP BY screen_id
        ) seat_agg ON seat_agg.screen_id = sc.screen_id
        GROUP BY th.theatre_id
        ORDER BY th.name
    """)

    screens_list = query_all("""
        SELECT
            sc.*,
            th.name AS theatre_name,
            th.location,
            COALESCE(seat_agg.cap, 0) AS seat_capacity,
            COALESCE(seat_agg.reg_price, 180) AS reg_price,
            COALESCE(seat_agg.prem_price, 240) AS prem_price,
            COALESCE(seat_agg.rec_price, 340) AS rec_price,
            COALESCE(sh_agg.upcoming_shows, 0) AS upcoming_shows
        FROM screens sc
        JOIN theatres th ON th.theatre_id = sc.theatre_id
        LEFT JOIN (
            SELECT
                screen_id,
                COUNT(*) AS cap,
                MAX(CASE WHEN seat_type = 'regular' THEN price END) AS reg_price,
                MAX(CASE WHEN seat_type = 'premium' THEN price END) AS prem_price,
                MAX(CASE WHEN seat_type = 'recliner' THEN price END) AS rec_price
            FROM seats
            GROUP BY screen_id
        ) seat_agg ON seat_agg.screen_id = sc.screen_id
        LEFT JOIN (
            SELECT screen_id, COUNT(*) AS upcoming_shows
            FROM shows
            WHERE status = 'Scheduled' AND start_time > NOW()
            GROUP BY screen_id
        ) sh_agg ON sh_agg.screen_id = sc.screen_id
        ORDER BY th.name, sc.screen_name
    """)

    return render_template(
        "admin/theatres.html",
        active_nav="theatres",
        theatres=theatres_list,
        screens=screens_list,
    )


@admin_bp.route("/theatres/add", methods=["POST"])
@admin_required
def add_theatre():
    name = request.form.get("name", "").strip()
    location = request.form.get("location", "").strip()
    amenities = request.form.get("amenities", "").strip() or "Dolby Atmos · M-Ticket · F&B"
    screen_name = request.form.get("screen_name", "").strip() or "Screen 1"
    screen_type = request.form.get("screen_type", "").strip() or "Standard 2D"
    num_rows = max(3, min(12, request.form.get("num_rows", 7, type=int)))
    seats_per_row = max(4, min(14, request.form.get("seats_per_row", 8, type=int)))

    if not name or not location:
        flash("Theatre name and location are required.", "danger")
        return redirect(url_for("admin_bp.theatres"))

    conn = get_db()
    try:
        conn.start_transaction()
        cur = conn.cursor()
        cur.execute("INSERT INTO theatres (name, location, amenities) VALUES (%s,%s,%s)", (name, location, amenities))
        theatre_id = cur.lastrowid
        cur.execute("INSERT INTO screens (theatre_id, screen_name, screen_type) VALUES (%s,%s,%s)", (theatre_id, screen_name, screen_type))
        screen_id = cur.lastrowid
        _create_screen_seats(cur, screen_id, num_rows=num_rows, seats_per_row=seats_per_row)
        conn.commit()
        flash(f'Theatre "{name}" and "{screen_name}" ({num_rows * seats_per_row} seats) created.', "success")
    except Error:
        conn.rollback()
        flash("Could not create theatre.", "danger")
    finally:
        conn.close()
    return redirect(url_for("admin_bp.theatres"))


@admin_bp.route("/theatres/<int:theatre_id>/edit", methods=["POST"])
@admin_required
def edit_theatre(theatre_id):
    name = request.form.get("name", "").strip()
    location = request.form.get("location", "").strip()
    amenities = request.form.get("amenities", "").strip()
    if not name or not location:
        flash("Theatre name and location are required.", "danger")
        return redirect(url_for("admin_bp.theatres"))

    conn = get_db()
    try:
        cur = conn.cursor()
        cur.execute("UPDATE theatres SET name=%s, location=%s, amenities=%s WHERE theatre_id=%s", (name, location, amenities, theatre_id))
        conn.commit()
        flash(f'Theatre "{name}" updated.', "success")
    finally:
        conn.close()
    return redirect(url_for("admin_bp.theatres"))


@admin_bp.route("/screens/add", methods=["POST"])
@admin_required
def add_screen():
    theatre_id = request.form.get("theatre_id", type=int)
    screen_name = request.form.get("screen_name", "").strip()
    screen_type = request.form.get("screen_type", "").strip() or "Standard 2D"
    num_rows = max(3, min(12, request.form.get("num_rows", 7, type=int)))
    seats_per_row = max(4, min(14, request.form.get("seats_per_row", 8, type=int)))

    if not theatre_id or not screen_name:
        flash("Theatre and screen name are required.", "danger")
        return redirect(url_for("admin_bp.theatres"))

    conn = get_db()
    try:
        conn.start_transaction()
        cur = conn.cursor()
        cur.execute("INSERT INTO screens (theatre_id, screen_name, screen_type) VALUES (%s,%s,%s)", (theatre_id, screen_name, screen_type))
        screen_id = cur.lastrowid
        _create_screen_seats(cur, screen_id, num_rows=num_rows, seats_per_row=seats_per_row)
        conn.commit()
        flash(f'Screen "{screen_name}" added with {num_rows * seats_per_row} seats.', "success")
    except Error:
        conn.rollback()
        flash("Could not add screen.", "danger")
    finally:
        conn.close()
    return redirect(url_for("admin_bp.theatres"))


@admin_bp.route("/screens/<int:screen_id>/edit", methods=["POST"])
@admin_required
def edit_screen(screen_id):
    screen_name = request.form.get("screen_name", "").strip()
    screen_type = request.form.get("screen_type", "").strip() or "Standard 2D"
    reg_price = request.form.get("reg_price", 180.0, type=float)
    prem_price = request.form.get("prem_price", 240.0, type=float)
    rec_price = request.form.get("rec_price", 340.0, type=float)

    if not screen_name or min(reg_price, prem_price, rec_price) <= 0:
        flash("Valid screen name and positive category prices are required.", "danger")
        return redirect(url_for("admin_bp.theatres"))

    conn = get_db()
    try:
        conn.start_transaction()
        cur = conn.cursor()
        cur.execute("UPDATE screens SET screen_name=%s, screen_type=%s WHERE screen_id=%s", (screen_name, screen_type, screen_id))
        cur.execute("UPDATE seats SET price=%s WHERE screen_id=%s AND seat_type='regular'", (reg_price, screen_id))
        cur.execute("UPDATE seats SET price=%s WHERE screen_id=%s AND seat_type='premium'", (prem_price, screen_id))
        cur.execute("UPDATE seats SET price=%s WHERE screen_id=%s AND seat_type='recliner'", (rec_price, screen_id))
        conn.commit()
        flash(f'Screen "{screen_name}" and seat category prices updated.', "success")
    except Error:
        conn.rollback()
        flash("Could not update screen.", "danger")
    finally:
        conn.close()
    return redirect(url_for("admin_bp.theatres"))


# =========================================================
# D. SHOWTIME MANAGEMENT
# =========================================================

@admin_bp.route("/shows")
@admin_required
def shows():
    status_filter = request.args.get("status", "upcoming").strip()
    movie_filter = request.args.get("movie_id", type=int)
    page = request.args.get("page", 1, type=int)

    where_clauses, params = [], []
    if status_filter == "upcoming":
        where_clauses.append("sh.status = 'Scheduled' AND sh.start_time > NOW()")
    elif status_filter == "past":
        where_clauses.append("sh.start_time <= NOW() AND sh.status != 'Cancelled'")
    elif status_filter == "cancelled":
        where_clauses.append("sh.status = 'Cancelled'")
    if movie_filter:
        where_clauses.append("sh.movie_id = %s")
        params.append(movie_filter)

    where_sql = ("WHERE " + " AND ".join(where_clauses)) if where_clauses else ""
    total_row = query_one(f"SELECT COUNT(*) AS c FROM shows sh {where_sql}", tuple(params))
    page, total_pages, offset = _paginate(total_row["c"], page)

    rows = query_all(f"""
        SELECT
            sh.show_id, sh.start_time, sh.end_time, sh.language, sh.format, sh.status, sh.base_price,
            m.title, th.name AS theatre_name, sc.screen_name,
            COALESCE(sc_cap.cap, 0) AS total_seats,
            COALESCE(sh_occ.booked, 0) AS booked_seats
        FROM shows sh
        JOIN movies m ON m.movie_id = sh.movie_id
        JOIN screens sc ON sc.screen_id = sh.screen_id
        JOIN theatres th ON th.theatre_id = sc.theatre_id
        LEFT JOIN (SELECT screen_id, COUNT(*) AS cap FROM seats GROUP BY screen_id) sc_cap ON sc_cap.screen_id = sc.screen_id
        LEFT JOIN (
            SELECT show_id, COUNT(*) AS booked
            FROM booking_seats
            WHERE allocation_status IN ('Held', 'Booked')
            GROUP BY show_id
        ) sh_occ ON sh_occ.show_id = sh.show_id
        {where_sql}
        ORDER BY (sh.start_time >= NOW()) DESC, sh.start_time ASC
        LIMIT %s OFFSET %s
    """, tuple(params + [PER_PAGE, offset]))

    active_movies = query_all("SELECT movie_id, title, duration_minutes, language FROM movies WHERE status IN ('Active', 'Coming Soon') ORDER BY title")
    screens = query_all("""
        SELECT sc.screen_id, sc.screen_name, sc.screen_type, th.name AS theatre_name, COUNT(s.seat_id) AS seat_capacity
        FROM screens sc
        JOIN theatres th ON th.theatre_id = sc.theatre_id
        LEFT JOIN seats s ON s.screen_id = sc.screen_id
        GROUP BY sc.screen_id, sc.screen_name, sc.screen_type, th.name
        ORDER BY th.name, sc.screen_name
    """)

    return render_template(
        "admin/shows.html",
        active_nav="shows",
        shows=rows,
        active_movies=active_movies,
        screens=screens,
        status_filter=status_filter,
        movie_filter=movie_filter,
        page=page,
        total_pages=total_pages,
        total_items=total_row["c"],
    )


@admin_bp.route("/shows/add", methods=["POST"])
@admin_required
def add_show():
    movie_id = request.form.get("movie_id", type=int)
    screen_id = request.form.get("screen_id", type=int)
    start = request.form.get("start_time", "")
    language = request.form.get("language", "").strip()
    fmt = request.form.get("format", "2D").strip() or "2D"
    base_price = request.form.get("base_price", default="200")

    try:
        if not movie_id or not screen_id or not start:
            raise ValueError("Missing required fields.")
        start_dt = datetime.fromisoformat(start)
        if start_dt <= datetime.now():
            raise ValueError("Show start time must be in the future.")
        price = Decimal(str(base_price))
        if price <= 0:
            raise ValueError("Ticket price must be greater than zero.")

        movie = query_one("SELECT duration_minutes, language, status FROM movies WHERE movie_id = %s", (movie_id,))
        if not movie or movie["status"] == "Inactive":
            raise ValueError("Selected movie is inactive or unavailable.")
        if not query_one("SELECT screen_id FROM screens WHERE screen_id = %s", (screen_id,)):
            raise ValueError("Selected screen does not exist.")

        end_dt = start_dt + timedelta(minutes=movie["duration_minutes"] + 20)
        show_lang = language or movie["language"] or "English"

        conn = get_db()
        try:
            cur = conn.cursor(dictionary=True)
            cur.execute("""
                SELECT m.title, sh.start_time, sh.end_time
                FROM shows sh
                JOIN movies m ON m.movie_id = sh.movie_id
                WHERE sh.screen_id = %s
                  AND sh.status = 'Scheduled'
                  AND NOT (sh.end_time <= %s OR sh.start_time >= %s)
                LIMIT 1
            """, (screen_id, start_dt, end_dt))
            conflict = cur.fetchone()
            if conflict:
                raise ValueError(
                    f"Screen conflict with '{conflict['title']}' "
                    f"({conflict['start_time'].strftime('%d %b %I:%M %p')} - {conflict['end_time'].strftime('%I:%M %p')})."
                )
            cur.execute("""
                INSERT INTO shows (movie_id, screen_id, start_time, end_time, language, format, base_price, status)
                VALUES (%s,%s,%s,%s,%s,%s,%s,'Scheduled')
            """, (movie_id, screen_id, start_dt, end_dt, show_lang, fmt, price))
            conn.commit()
            flash("Show scheduled successfully.", "success")
        finally:
            conn.close()
    except ValueError as exc:
        flash(str(exc), "danger")
    except (TypeError, Error):
        flash("Could not schedule show.", "danger")

    return redirect(url_for("admin_bp.shows"))


@admin_bp.route("/shows/<int:show_id>/cancel", methods=["POST"])
@admin_required
def cancel_show(show_id):
    conn = get_db()
    affected_ids = []
    try:
        conn.start_transaction()
        cur = conn.cursor(dictionary=True)
        cur.execute("SELECT show_id, status FROM shows WHERE show_id = %s FOR UPDATE", (show_id,))
        sh = cur.fetchone()
        if not sh or sh["status"] != "Scheduled":
            raise ValueError("Show cannot be cancelled.")

        cur.execute("SELECT booking_id FROM bookings WHERE show_id = %s AND status = 'Confirmed'", (show_id,))
        affected_ids = [r["booking_id"] for r in cur.fetchall()]

        cur.execute("UPDATE shows SET status = 'Cancelled' WHERE show_id = %s", (show_id,))
        cur.execute("UPDATE bookings SET status = 'Cancelled', cancelled_at = NOW() WHERE show_id = %s AND status = 'Confirmed'", (show_id,))
        cur.execute("UPDATE booking_seats SET allocation_status = 'Released' WHERE show_id = %s AND allocation_status IN ('Held', 'Booked')", (show_id,))
        cur.execute("DELETE FROM seat_allocations WHERE show_id = %s", (show_id,))
        conn.commit()
        flash("Show cancelled and all linked seats released.", "info")
    except ValueError as exc:
        conn.rollback()
        flash(str(exc), "danger")
    except Error:
        conn.rollback()
        flash("Could not cancel show.", "danger")
    finally:
        conn.close()

    for bid in affected_ids:
        notify_inapp_booking_cancelled(bid, initiated_by="admin_show")
        notify_booking_cancelled(bid, current_app.secret_key)
    return redirect(url_for("admin_bp.shows"))


# =========================================================
# E. BOOKING MANAGEMENT & CSV EXPORT
# =========================================================

def _bookings_filter_sql():
    q = request.args.get("q", "").strip()
    status = request.args.get("status", "").strip()
    date_from = request.args.get("date_from", "").strip()
    date_to = request.args.get("date_to", "").strip()

    where_clauses, params = [], []
    if q:
        where_clauses.append("(b.booking_reference LIKE %s OR u.name LIKE %s OR u.email LIKE %s OR m.title LIKE %s)")
        like = f"%{q}%"
        params.extend([like, like, like, like])
    if status in ("Confirmed", "Cancelled"):
        where_clauses.append("b.status = %s")
        params.append(status)
    if date_from:
        where_clauses.append("DATE(b.booked_at) >= %s")
        params.append(date_from)
    if date_to:
        where_clauses.append("DATE(b.booked_at) <= %s")
        params.append(date_to)

    where_sql = ("WHERE " + " AND ".join(where_clauses)) if where_clauses else ""
    return where_sql, params, {"q": q, "status": status, "date_from": date_from, "date_to": date_to}


@admin_bp.route("/bookings")
@admin_required
def bookings():
    where_sql, params, filters = _bookings_filter_sql()
    page = request.args.get("page", 1, type=int)

    total_row = query_one(f"""
        SELECT COUNT(*) AS c
        FROM bookings b
        JOIN users u ON u.user_id = b.user_id
        JOIN shows sh ON sh.show_id = b.show_id
        JOIN movies m ON m.movie_id = sh.movie_id
        {where_sql}
    """, tuple(params))
    page, total_pages, offset = _paginate(total_row["c"], page)

    rows = query_all(f"""
        SELECT
            b.booking_id, b.booking_reference, b.total_amount, b.status, b.booked_at, b.cancelled_at,
            u.name AS customer_name, u.email AS customer_email,
            m.title AS movie_title, th.name AS theatre_name, sc.screen_name,
            sh.start_time, sh.format,
            GROUP_CONCAT(CONCAT(s.row_label, s.seat_number) ORDER BY s.row_label, s.seat_number SEPARATOR ', ') AS seat_names
        FROM bookings b
        JOIN users u ON u.user_id = b.user_id
        JOIN shows sh ON sh.show_id = b.show_id
        JOIN movies m ON m.movie_id = sh.movie_id
        JOIN screens sc ON sc.screen_id = sh.screen_id
        JOIN theatres th ON th.theatre_id = sc.theatre_id
        LEFT JOIN booking_seats bs ON bs.booking_id = b.booking_id
        LEFT JOIN seats s ON s.seat_id = bs.seat_id
        {where_sql}
        GROUP BY
            b.booking_id, b.booking_reference, b.total_amount, b.status, b.booked_at, b.cancelled_at,
            u.name, u.email, m.title, th.name, sc.screen_name, sh.start_time, sh.format
        ORDER BY b.booked_at DESC
        LIMIT %s OFFSET %s
    """, tuple(params + [PER_PAGE, offset]))

    return render_template(
        "admin/bookings.html",
        active_nav="bookings",
        bookings=rows,
        filters=filters,
        page=page,
        total_pages=total_pages,
        total_items=total_row["c"],
    )


@admin_bp.route("/bookings/<int:booking_id>/json")
@admin_required
def booking_detail_json(booking_id):
    row = query_one("""
        SELECT
            b.booking_id, b.booking_reference, b.total_amount, b.status, b.booked_at, b.cancelled_at,
            u.name AS customer_name, u.email AS customer_email,
            m.title AS movie_title, th.name AS theatre_name, sc.screen_name,
            sh.start_time, sh.format, sh.language
        FROM bookings b
        JOIN users u ON u.user_id = b.user_id
        JOIN shows sh ON sh.show_id = b.show_id
        JOIN movies m ON m.movie_id = sh.movie_id
        JOIN screens sc ON sc.screen_id = sh.screen_id
        JOIN theatres th ON th.theatre_id = sc.theatre_id
        WHERE b.booking_id = %s
    """, (booking_id,))
    if not row:
        return jsonify({"error": "Not found"}), 404

    seats = query_all("""
        SELECT CONCAT(s.row_label, s.seat_number) AS label, s.seat_type, bs.price, bs.allocation_status
        FROM booking_seats bs
        JOIN seats s ON s.seat_id = bs.seat_id
        WHERE bs.booking_id = %s
        ORDER BY s.row_label, s.seat_number
    """, (booking_id,))

    food_map = fetch_food_orders_for_bookings([booking_id])
    fo = food_map.get(booking_id)

    return jsonify({
        "booking_reference": row["booking_reference"],
        "status": row["status"],
        "total_amount": f"₹{float(row['total_amount']):.2f}",
        "booked_at": row["booked_at"].strftime("%d %b %Y, %I:%M %p"),
        "cancelled_at": row["cancelled_at"].strftime("%d %b %Y, %I:%M %p") if row["cancelled_at"] else None,
        "customer": f"{row['customer_name']} ({row['customer_email']})",
        "movie": f"{row['movie_title']} ({row['format']} · {row['language']})",
        "venue": f"{row['theatre_name']} · {row['screen_name']}",
        "showtime": row["start_time"].strftime("%a, %d %b %Y · %I:%M %p"),
        "seats": [
            {"label": s["label"], "type": s["seat_type"], "price": f"₹{float(s['price']):.2f}", "status": s["allocation_status"]}
            for s in seats
        ],
        "food_order": {
            "reference": fo["food_order_reference"],
            "status": fo["status"],
            "subtotal": f"₹{float(fo['total_food_amount']):.2f}",
            "tax": f"₹{float(fo['food_tax_amount']):.2f}",
            "items": [
                {
                    "name": fi["item_name"],
                    "size": fi["selected_size"],
                    "qty": fi["quantity"],
                    "total": f"₹{float(fi['line_total']):.2f}",
                }
                for fi in fo["items"]
            ],
        } if fo else None,
    })


@admin_bp.route("/bookings/<int:booking_id>/cancel", methods=["POST"])
@admin_required
def admin_cancel_booking(booking_id):
    conn = get_db()
    cancelled_ok = False
    try:
        conn.start_transaction()
        cur = conn.cursor(dictionary=True)
        cur.execute("SELECT booking_id, status, booking_reference FROM bookings WHERE booking_id = %s FOR UPDATE", (booking_id,))
        b = cur.fetchone()
        if not b or b["status"] != "Confirmed":
            raise ValueError("Booking cannot be cancelled.")
        cur.execute("UPDATE bookings SET status = 'Cancelled', cancelled_at = NOW() WHERE booking_id = %s", (booking_id,))
        cur.execute("UPDATE booking_seats SET allocation_status = 'Released' WHERE booking_id = %s AND allocation_status IN ('Held', 'Booked')", (booking_id,))
        cur.execute("DELETE FROM seat_allocations WHERE booking_id = %s", (booking_id,))
        cur.execute("UPDATE food_orders SET status = 'Cancelled' WHERE booking_id = %s AND status != 'Collected'", (booking_id,))
        conn.commit()
        cancelled_ok = True
        flash(f'Booking {b["booking_reference"]} cancelled and seats released.', "info")
    except ValueError as exc:
        conn.rollback()
        flash(str(exc), "danger")
    except Error:
        conn.rollback()
        flash("Could not cancel booking.", "danger")
    finally:
        conn.close()

    if cancelled_ok:
        notify_inapp_booking_cancelled(booking_id, initiated_by="admin")
        notify_booking_cancelled(booking_id, current_app.secret_key)
    return redirect(url_for("admin_bp.bookings"))


@admin_bp.route("/bookings/export")
@admin_required
def export_bookings_csv():
    where_sql, params, _ = _bookings_filter_sql()
    rows = query_all(f"""
        SELECT
            b.booking_reference, b.status, b.total_amount, b.booked_at,
            u.name AS customer_name, u.email AS customer_email,
            m.title AS movie_title, th.name AS theatre_name, sc.screen_name,
            sh.start_time,
            GROUP_CONCAT(CONCAT(s.row_label, s.seat_number) ORDER BY s.row_label, s.seat_number SEPARATOR ', ') AS seat_names
        FROM bookings b
        JOIN users u ON u.user_id = b.user_id
        JOIN shows sh ON sh.show_id = b.show_id
        JOIN movies m ON m.movie_id = sh.movie_id
        JOIN screens sc ON sc.screen_id = sh.screen_id
        JOIN theatres th ON th.theatre_id = sc.theatre_id
        LEFT JOIN booking_seats bs ON bs.booking_id = b.booking_id
        LEFT JOIN seats s ON s.seat_id = bs.seat_id
        {where_sql}
        GROUP BY
            b.booking_id, b.booking_reference, b.status, b.total_amount, b.booked_at,
            u.name, u.email, m.title, th.name, sc.screen_name, sh.start_time
        ORDER BY b.booked_at DESC
    """, tuple(params))

    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["Reference", "Status", "Customer", "Email", "Movie", "Theatre", "Screen", "Showtime", "Seats", "Total (INR)", "Booked At"])
    for r in rows:
        writer.writerow([
            r["booking_reference"], r["status"], r["customer_name"], r["customer_email"],
            r["movie_title"], r["theatre_name"], r["screen_name"],
            r["start_time"].strftime("%Y-%m-%d %H:%M"), r["seat_names"] or "",
            f"{float(r['total_amount']):.2f}", r["booked_at"].strftime("%Y-%m-%d %H:%M"),
        ])

    return Response(
        out.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=cinebook_bookings_report.csv"},
    )


# =========================================================
# F. CUSTOMER MANAGEMENT
# =========================================================

@admin_bp.route("/customers")
@admin_required
def customers():
    q = request.args.get("q", "").strip()
    status_filter = request.args.get("status", "").strip()
    page = request.args.get("page", 1, type=int)

    where_clauses, params = ["u.role = 'user'"], []
    if q:
        where_clauses.append("(u.name LIKE %s OR u.email LIKE %s)")
        like = f"%{q}%"
        params.extend([like, like])
    if status_filter in ("Active", "Inactive"):
        where_clauses.append("u.status = %s")
        params.append(status_filter)

    where_sql = "WHERE " + " AND ".join(where_clauses)
    total_row = query_one(f"SELECT COUNT(*) AS c FROM users u {where_sql}", tuple(params))
    page, total_pages, offset = _paginate(total_row["c"], page)

    rows = query_all(f"""
        SELECT
            u.user_id, u.name, u.email, u.status, u.created_at,
            COUNT(b.booking_id) AS total_bookings,
            COALESCE(SUM(CASE WHEN b.status = 'Confirmed' THEN b.total_amount ELSE 0 END), 0) AS total_spent
        FROM users u
        LEFT JOIN bookings b ON b.user_id = u.user_id
        {where_sql}
        GROUP BY u.user_id, u.name, u.email, u.status, u.created_at
        ORDER BY u.created_at DESC
        LIMIT %s OFFSET %s
    """, tuple(params + [PER_PAGE, offset]))

    return render_template(
        "admin/customers.html",
        active_nav="customers",
        customers=rows,
        q=q,
        status_filter=status_filter,
        page=page,
        total_pages=total_pages,
        total_items=total_row["c"],
    )


@admin_bp.route("/customers/<int:user_id>/json")
@admin_required
def customer_history_json(user_id):
    user = query_one("SELECT user_id, name, email, status, created_at FROM users WHERE user_id = %s", (user_id,))
    if not user:
        return jsonify({"error": "Not found"}), 404

    history = query_all("""
        SELECT
            b.booking_reference, b.total_amount, b.status, b.booked_at,
            m.title AS movie_title, sh.start_time,
            GROUP_CONCAT(CONCAT(s.row_label, s.seat_number) ORDER BY s.row_label, s.seat_number SEPARATOR ', ') AS seats
        FROM bookings b
        JOIN shows sh ON sh.show_id = b.show_id
        JOIN movies m ON m.movie_id = sh.movie_id
        LEFT JOIN booking_seats bs ON bs.booking_id = b.booking_id
        LEFT JOIN seats s ON s.seat_id = bs.seat_id
        WHERE b.user_id = %s
        GROUP BY b.booking_id, b.booking_reference, b.total_amount, b.status, b.booked_at, m.title, sh.start_time
        ORDER BY b.booked_at DESC
        LIMIT 15
    """, (user_id,))

    return jsonify({
        "name": user["name"],
        "email": user["email"],
        "status": user["status"],
        "joined": user["created_at"].strftime("%d %b %Y"),
        "history": [
            {
                "ref": h["booking_reference"],
                "movie": h["movie_title"],
                "showtime": h["start_time"].strftime("%d %b %Y, %I:%M %p"),
                "seats": h["seats"] or "—",
                "amount": f"₹{float(h['total_amount']):.2f}",
                "status": h["status"],
            }
            for h in history
        ],
    })


@admin_bp.route("/customers/<int:user_id>/toggle", methods=["POST"])
@admin_required
def toggle_customer_status(user_id):
    if user_id == session.get("user_id"):
        flash("You cannot deactivate your own active administrator session.", "danger")
        return redirect(url_for("admin_bp.customers"))

    user = query_one("SELECT name, role, status FROM users WHERE user_id = %s", (user_id,))
    if not user or user["role"] == "admin":
        flash("Customer account not found.", "danger")
        return redirect(url_for("admin_bp.customers"))

    new_status = "Inactive" if user["status"] == "Active" else "Active"
    conn = get_db()
    try:
        cur = conn.cursor()
        cur.execute("UPDATE users SET status = %s WHERE user_id = %s", (new_status, user_id))
        conn.commit()
        flash(f'Customer "{user["name"]}" is now {new_status}.', "info")
    finally:
        conn.close()
    return redirect(url_for("admin_bp.customers"))


# =========================================================
# G. REPORTS & ANALYTICS
# =========================================================

@admin_bp.route("/reports")
@admin_required
def reports():
    granularity = request.args.get("granularity", "daily")
    if granularity == "monthly":
        period_expr = "DATE_FORMAT(b.booked_at, '%Y-%m')"
    elif granularity == "weekly":
        period_expr = "DATE_FORMAT(b.booked_at, '%x-W%v')"
    else:
        period_expr = "DATE_FORMAT(b.booked_at, '%Y-%m-%d')"

    revenue_series = query_all(f"""
        SELECT
            {period_expr} AS period_label,
            COUNT(*) AS total_bookings,
            SUM(CASE WHEN b.status = 'Confirmed' THEN 1 ELSE 0 END) AS confirmed_count,
            SUM(CASE WHEN b.status = 'Cancelled' THEN 1 ELSE 0 END) AS cancelled_count,
            COALESCE(SUM(CASE WHEN b.status = 'Confirmed' THEN b.total_amount ELSE 0 END), 0) AS revenue
        FROM bookings b
        GROUP BY period_label
        ORDER BY period_label DESC
        LIMIT 14
    """)
    revenue_series.reverse()

    movie_report = query_all("""
        SELECT
            m.title, m.genre, m.language,
            COUNT(DISTINCT sh.show_id) AS shows_count,
            COUNT(DISTINCT CASE WHEN b.status = 'Confirmed' THEN b.booking_id END) AS confirmed_bookings,
            COUNT(CASE WHEN bs.allocation_status IN ('Held', 'Booked') THEN bs.booking_seat_id END) AS tickets_sold,
            COALESCE(SUM(CASE WHEN b.status = 'Confirmed' THEN bs.price ELSE 0 END), 0) AS revenue
        FROM movies m
        LEFT JOIN shows sh ON sh.movie_id = m.movie_id
        LEFT JOIN bookings b ON b.show_id = sh.show_id
        LEFT JOIN booking_seats bs ON bs.booking_id = b.booking_id
        GROUP BY m.movie_id, m.title, m.genre, m.language
        ORDER BY revenue DESC, tickets_sold DESC
    """)

    theatre_report = query_all("""
        SELECT
            th.name AS theatre_name, th.location,
            COUNT(DISTINCT sc.screen_id) AS screens_count,
            COUNT(DISTINCT sh.show_id) AS shows_count,
            COUNT(DISTINCT CASE WHEN b.status = 'Confirmed' THEN b.booking_id END) AS confirmed_bookings,
            COALESCE(SUM(CASE WHEN b.status = 'Confirmed' THEN b.total_amount ELSE 0 END), 0) AS revenue
        FROM theatres th
        LEFT JOIN screens sc ON sc.theatre_id = th.theatre_id
        LEFT JOIN shows sh ON sh.screen_id = sc.screen_id
        LEFT JOIN bookings b ON b.show_id = sh.show_id
        GROUP BY th.theatre_id, th.name, th.location
        ORDER BY revenue DESC
    """)

    cancel_stats = query_one("""
        SELECT
            COUNT(*) AS total,
            SUM(CASE WHEN status = 'Confirmed' THEN 1 ELSE 0 END) AS confirmed,
            SUM(CASE WHEN status = 'Cancelled' THEN 1 ELSE 0 END) AS cancelled,
            COALESCE(SUM(CASE WHEN status = 'Cancelled' THEN total_amount ELSE 0 END), 0) AS cancelled_value
        FROM bookings
    """)

    return render_template(
        "admin/reports.html",
        active_nav="reports",
        granularity=granularity,
        revenue_series=revenue_series,
        movie_report=movie_report,
        theatre_report=theatre_report,
        cancel_stats=cancel_stats,
    )


@admin_bp.route("/reports/export")
@admin_required
def export_reports_csv():
    rows = query_all("""
        SELECT
            m.title, m.genre, m.language,
            COUNT(DISTINCT sh.show_id) AS shows_count,
            COUNT(DISTINCT CASE WHEN b.status = 'Confirmed' THEN b.booking_id END) AS confirmed_bookings,
            COUNT(CASE WHEN bs.allocation_status IN ('Held', 'Booked') THEN bs.booking_seat_id END) AS tickets_sold,
            COALESCE(SUM(CASE WHEN b.status = 'Confirmed' THEN bs.price ELSE 0 END), 0) AS revenue
        FROM movies m
        LEFT JOIN shows sh ON sh.movie_id = m.movie_id
        LEFT JOIN bookings b ON b.show_id = sh.show_id
        LEFT JOIN booking_seats bs ON bs.booking_id = b.booking_id
        GROUP BY m.movie_id, m.title, m.genre, m.language
        ORDER BY revenue DESC
    """)
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["Movie", "Genre", "Language", "Scheduled Shows", "Confirmed Bookings", "Tickets Sold", "Revenue (INR)"])
    for r in rows:
        writer.writerow([r["title"], r["genre"], r["language"], r["shows_count"], r["confirmed_bookings"], r["tickets_sold"], f"{float(r['revenue']):.2f}"])

    return Response(
        out.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=cinebook_performance_report.csv"},
    )


# =========================================================
# H. ADMIN SETTINGS & PROFILE
# =========================================================

@admin_bp.route("/settings", methods=["GET", "POST"])
@admin_required
def settings():
    if request.method == "POST":
        action = request.form.get("action", "app_settings")
        conn = get_db()
        try:
            cur = conn.cursor(dictionary=True)
            if action == "app_settings":
                site_name = request.form.get("site_name", "CineBook").strip() or "CineBook"
                default_city = request.form.get("default_city", "Hubballi").strip() or "Hubballi"
                fee_pct = max(0, min(25, request.form.get("convenience_fee_pct", 0, type=int)))
                food_tax_pct = max(0, min(28, request.form.get("food_tax_pct", 5, type=int)))
                cutoff = max(0, min(360, request.form.get("cancel_cutoff_minutes", 30, type=int)))
                support_email = request.form.get("support_email", "support@cinebook.in").strip()

                updates = [
                    ("site_name", site_name),
                    ("default_city", default_city),
                    ("convenience_fee_pct", str(fee_pct)),
                    ("food_tax_pct", str(food_tax_pct)),
                    ("cancel_cutoff_minutes", str(cutoff)),
                    ("support_email", support_email),
                ]
                cur.executemany(
                    "INSERT INTO app_settings (setting_key, setting_value) VALUES (%s,%s) "
                    "ON DUPLICATE KEY UPDATE setting_value = VALUES(setting_value)",
                    updates,
                )
                conn.commit()
                invalidate_settings_cache()
                flash("Application settings saved.", "success")

            elif action == "admin_profile":
                name = request.form.get("name", "").strip()
                current_pw = request.form.get("current_password", "")
                new_pw = request.form.get("new_password", "")

                if not name:
                    raise ValueError("Administrator name cannot be empty.")
                cur.execute("UPDATE users SET name = %s WHERE user_id = %s", (name, session["user_id"]))
                session["name"] = name

                if new_pw:
                    cur.execute("SELECT password_hash FROM users WHERE user_id = %s", (session["user_id"],))
                    u = cur.fetchone()
                    if not u or not check_password_hash(u["password_hash"], current_pw):
                        raise ValueError("Current password is incorrect.")
                    err = validate_password_strength(new_pw)
                    if err:
                        raise ValueError(err)
                    cur.execute("UPDATE users SET password_hash = %s WHERE user_id = %s", (generate_password_hash(new_pw), session["user_id"]))
                conn.commit()
                flash("Administrator profile updated.", "success")

        except ValueError as exc:
            conn.rollback()
            flash(str(exc), "danger")
        except Error:
            conn.rollback()
            flash("Could not save settings.", "danger")
        finally:
            conn.close()

        return redirect(url_for("admin_bp.settings"))

    admin_user = query_one("SELECT user_id, name, email, created_at FROM users WHERE user_id = %s", (session["user_id"],))
    return render_template(
        "admin/settings.html",
        active_nav="settings",
        settings=get_settings(force_refresh=True),
        admin_user=admin_user,
    )


# =========================================================
# I. FOOD & BEVERAGE MENU & ORDERS MANAGEMENT
# =========================================================

def _extract_food_form(existing_image=""):
    name = request.form.get("name", "").strip()
    category = request.form.get("category", "Popcorn").strip()
    if category not in FOOD_CATEGORIES:
        category = "Other Snacks"
    description = request.form.get("description", "").strip()
    has_sizes = 1 if request.form.get("has_sizes") else 0
    is_veg = 1 if str(request.form.get("is_veg", "1")).strip() == "1" else 0
    is_active = 1 if str(request.form.get("is_active", "1")).strip() == "1" else 0
    display_order = max(1, min(999, request.form.get("display_order", 10, type=int) or 10))

    price_default = request.form.get("price_default", type=float)
    price_small = request.form.get("price_small", type=float)
    price_medium = request.form.get("price_medium", type=float)
    price_large = request.form.get("price_large", type=float)

    if not name:
        raise ValueError("Food item name is required.")

    if has_sizes:
        if price_small is None and price_medium is None and price_large is None:
            raise ValueError("Enter at least one size price (Small, Medium, or Large).")
        for val in (price_small, price_medium, price_large):
            if val is not None and val <= 0:
                raise ValueError("All size prices must be greater than zero.")
        price_default = price_medium or price_small or price_large
    else:
        if price_default is None or price_default <= 0:
            raise ValueError("A positive price is required.")
        price_small = None
        price_medium = None
        price_large = None

    image_url = request.form.get("image_url", "").strip() or existing_image or "/static/food/classic-popcorn.jpg"
    uploaded = request.files.get("image_file")
    if uploaded and uploaded.filename:
        upload_dir = os.path.join(current_app.static_folder, "uploads", "food")
        image_url = save_uploaded_image(uploaded, upload_dir, "/static/uploads/food")

    return {
        "name": name,
        "category": category,
        "description": description or f"Freshly prepared {name} served at the theatre counter.",
        "image_url": image_url,
        "has_sizes": has_sizes,
        "price_default": round(float(price_default), 2),
        "price_small": round(float(price_small), 2) if price_small is not None else None,
        "price_medium": round(float(price_medium), 2) if price_medium is not None else None,
        "price_large": round(float(price_large), 2) if price_large is not None else None,
        "is_veg": is_veg,
        "is_active": is_active,
        "display_order": display_order,
    }


@admin_bp.route("/food")
@admin_required
def food_management():
    tab = request.args.get("tab", "menu").strip()
    q = request.args.get("q", "").strip()
    cat_filter = request.args.get("cat", "").strip()
    ostatus = request.args.get("ostatus", "").strip()

    menu_where, menu_params = [], []
    if q and tab == "menu":
        menu_where.append("(name LIKE %s OR description LIKE %s)")
        like = f"%{q}%"
        menu_params.extend([like, like])
    if cat_filter in FOOD_CATEGORIES:
        menu_where.append("category = %s")
        menu_params.append(cat_filter)
    m_sql = ("WHERE " + " AND ".join(menu_where)) if menu_where else ""
    menu_items = query_all(f"""
        SELECT * FROM food_items
        {m_sql}
        ORDER BY FIELD(category, 'Popcorn', 'Cold Drinks', 'Vegetarian Snacks', 'Other Snacks', 'Combo Offers'),
                 display_order ASC, food_item_id ASC
    """, tuple(menu_params))

    ord_where, ord_params = [], []
    if q and tab == "orders":
        ord_where.append("(fo.food_order_reference LIKE %s OR b.booking_reference LIKE %s OR u.name LIKE %s)")
        like = f"%{q}%"
        ord_params.extend([like, like, like])
    if ostatus in FOOD_ORDER_STATUSES:
        ord_where.append("fo.status = %s")
        ord_params.append(ostatus)
    o_sql = ("WHERE " + " AND ".join(ord_where)) if ord_where else ""

    food_orders = query_all(f"""
        SELECT
            fo.*,
            b.booking_reference, b.status AS booking_status,
            u.name AS customer_name, u.email AS customer_email,
            th.name AS theatre_name, m.title AS movie_title, sh.start_time
        FROM food_orders fo
        JOIN bookings b ON b.booking_id = fo.booking_id
        JOIN users u ON u.user_id = fo.user_id
        JOIN theatres th ON th.theatre_id = fo.theatre_id
        JOIN shows sh ON sh.show_id = fo.show_id
        JOIN movies m ON m.movie_id = sh.movie_id
        {o_sql}
        ORDER BY fo.created_at DESC
        LIMIT 80
    """, tuple(ord_params))

    items_by_order = {}
    if food_orders:
        oids = [o["food_order_id"] for o in food_orders]
        ph = ",".join(["%s"] * len(oids))
        for ln in query_all(
            f"SELECT * FROM food_order_items WHERE food_order_id IN ({ph}) ORDER BY food_order_item_id",
            tuple(oids),
        ):
            items_by_order.setdefault(ln["food_order_id"], []).append(ln)
    for o in food_orders:
        o["items"] = items_by_order.get(o["food_order_id"], [])

    stats = query_one("""
        SELECT
            (SELECT COUNT(*) FROM food_items WHERE is_active = 1) AS active_items,
            (SELECT COUNT(*) FROM food_orders WHERE status != 'Cancelled') AS total_orders,
            (SELECT COUNT(*) FROM food_orders WHERE status IN ('Pending', 'Preparing', 'Ready for Pickup')) AS open_orders,
            (SELECT COALESCE(SUM(total_food_amount + food_tax_amount), 0) FROM food_orders WHERE status != 'Cancelled') AS food_revenue
    """)

    theatres = query_all("SELECT theatre_id, name, location FROM theatres ORDER BY name ASC")

    return render_template(
        "admin/food.html",
        active_nav="food",
        tab=tab if tab in ("menu", "orders") else "menu",
        q=q,
        cat_filter=cat_filter,
        ostatus=ostatus,
        categories=FOOD_CATEGORIES,
        order_statuses=FOOD_ORDER_STATUSES,
        menu_items=menu_items,
        food_orders=food_orders,
        theatres=theatres,
        stats=stats,
    )


@admin_bp.route("/food/add", methods=["POST"])
@admin_required
def add_food_item():
    try:
        data = _extract_food_form()
        conn = get_db()
        try:
            cur = conn.cursor()
            cur.execute("""
                INSERT INTO food_items (
                    name, category, description, image_url, has_sizes,
                    price_default, price_small, price_medium, price_large,
                    is_veg, is_active, display_order
                )
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
            """, (
                data["name"], data["category"], data["description"], data["image_url"],
                data["has_sizes"], data["price_default"], data["price_small"],
                data["price_medium"], data["price_large"], data["is_veg"],
                data["is_active"], data["display_order"],
            ))
            conn.commit()
            flash(f'Food item "{data["name"]}" added to menu.', "success")
        finally:
            conn.close()
    except (ValueError, Error) as exc:
        flash(str(exc) if isinstance(exc, ValueError) else "Could not add food item (check duplicate name in category).", "danger")
    return redirect(url_for("admin_bp.food_management", tab="menu"))


@admin_bp.route("/food/<int:food_item_id>/edit", methods=["POST"])
@admin_required
def edit_food_item(food_item_id):
    existing = query_one("SELECT * FROM food_items WHERE food_item_id = %s", (food_item_id,))
    if not existing:
        flash("Food item not found.", "danger")
        return redirect(url_for("admin_bp.food_management"))
    try:
        data = _extract_food_form(existing_image=existing["image_url"])
        conn = get_db()
        try:
            cur = conn.cursor()
            cur.execute("""
                UPDATE food_items
                SET name=%s, category=%s, description=%s, image_url=%s, has_sizes=%s,
                    price_default=%s, price_small=%s, price_medium=%s, price_large=%s,
                    is_veg=%s, is_active=%s, display_order=%s
                WHERE food_item_id=%s
            """, (
                data["name"], data["category"], data["description"], data["image_url"],
                data["has_sizes"], data["price_default"], data["price_small"],
                data["price_medium"], data["price_large"], data["is_veg"],
                data["is_active"], data["display_order"], food_item_id,
            ))
            conn.commit()
            flash(f'Updated "{data["name"]}".', "success")
        finally:
            conn.close()
    except (ValueError, Error) as exc:
        flash(str(exc) if isinstance(exc, ValueError) else "Could not update food item.", "danger")
    return redirect(url_for("admin_bp.food_management", tab="menu"))


@admin_bp.route("/food/<int:food_item_id>/toggle", methods=["POST"])
@admin_required
def toggle_food_item(food_item_id):
    conn = get_db()
    try:
        cur = conn.cursor()
        cur.execute("UPDATE food_items SET is_active = IF(is_active = 1, 0, 1) WHERE food_item_id = %s", (food_item_id,))
        conn.commit()
        flash("Food item visibility updated.", "success")
    except Error:
        conn.rollback()
        flash("Could not update item status.", "danger")
    finally:
        conn.close()
    return redirect(url_for("admin_bp.food_management", tab="menu"))


@admin_bp.route("/food/<int:food_item_id>/delete", methods=["POST"])
@admin_required
def delete_food_item(food_item_id):
    conn = get_db()
    try:
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM food_order_items WHERE food_item_id = %s", (food_item_id,))
        used = cur.fetchone()[0] > 0
        if used:
            cur.execute("UPDATE food_items SET is_active = 0 WHERE food_item_id = %s", (food_item_id,))
            conn.commit()
            flash("Item has existing customer orders — disabled from customer menu instead of deleting history.", "info")
        else:
            cur.execute("DELETE FROM food_items WHERE food_item_id = %s", (food_item_id,))
            conn.commit()
            flash("Food item deleted cleanly.", "success")
    except Error:
        conn.rollback()
        flash("Could not remove food item.", "danger")
    finally:
        conn.close()
    return redirect(url_for("admin_bp.food_management", tab="menu"))


@admin_bp.route("/food/orders/<int:food_order_id>/status", methods=["POST"])
@admin_required
def update_food_order_status(food_order_id):
    new_status = request.form.get("status", "").strip()
    if new_status not in FOOD_ORDER_STATUSES:
        flash("Invalid food order status.", "danger")
        return redirect(url_for("admin_bp.food_management", tab="orders"))
    conn = get_db()
    notify_ctx = None
    try:
        cur = conn.cursor(dictionary=True)
        if new_status == "Collected":
            cur.execute(
                "UPDATE food_orders SET status = %s, prep_updated_at = NOW(), collected_at = COALESCE(collected_at, NOW()) WHERE food_order_id = %s",
                (new_status, food_order_id),
            )
        else:
            cur.execute(
                "UPDATE food_orders SET status = %s, prep_updated_at = NOW() WHERE food_order_id = %s",
                (new_status, food_order_id),
            )
        if new_status == "Ready for Pickup":
            cur.execute(
                """
                SELECT fo.user_id, fo.booking_id, fo.food_order_reference, th.name AS theatre_name
                FROM food_orders fo
                JOIN theatres th ON th.theatre_id = fo.theatre_id
                WHERE fo.food_order_id = %s
                """,
                (food_order_id,),
            )
            notify_ctx = cur.fetchone()
        conn.commit()
        flash(f'Food order updated to "{new_status}".', "success")
    except Error:
        conn.rollback()
        flash("Could not update food order status.", "danger")
    finally:
        conn.close()

    if notify_ctx:
        create_notification(
            user_id=notify_ctx["user_id"],
            title=f"Snacks Ready for Pickup: {notify_ctx['food_order_reference']}",
            message=f"Your order {notify_ctx['food_order_reference']} is ready at {notify_ctx['theatre_name']}. Present your Food Pickup QR code at the counter.",
            notification_type="account_update",
            related_booking_id=notify_ctx["booking_id"],
            event_key=f"food_ready:{food_order_id}",
        )
    return redirect(url_for("admin_bp.food_management", tab="orders"))


@admin_bp.route("/food/verify-pickup", methods=["POST"])
@admin_required
def verify_food_pickup():
    payload = request.get_json(silent=True) or {}
    qr_code = (request.form.get("qr_payload") or payload.get("qr_payload") or "").strip()
    try:
        theatre_id = request.form.get("theatre_id", type=int) or int(payload.get("theatre_id") or 0)
    except (TypeError, ValueError):
        theatre_id = 0

    ok, code, msg, details = verify_and_collect_food_order(qr_code, theatre_id, current_app.secret_key)
    is_fetch = request.headers.get("X-Requested-With") == "fetch" or request.is_json
    if is_fetch:
        return jsonify(ok=ok, message=msg, details=details), code

    flash(msg, "success" if ok else "danger")
    return redirect(url_for("admin_bp.food_management", tab="orders"))
