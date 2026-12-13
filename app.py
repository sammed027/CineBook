
import os
import uuid
from datetime import datetime, timedelta
from decimal import Decimal
from functools import wraps

import mysql.connector
from mysql.connector import IntegrityError, Error

from flask import (
    Flask,
    render_template,
    request,
    redirect,
    url_for,
    session,
    flash,
    jsonify
)

from werkzeug.security import generate_password_hash, check_password_hash


# =========================================================
# APPLICATION CONFIGURATION
# =========================================================

app = Flask(__name__)

app.secret_key = os.getenv(
    "SECRET_KEY",
    "change-this-development-secret"
)

DB_CONFIG = {
    "host": "localhost",
    "user": "movie_app",
    "password": "MovieApp@2026",
    "database": "movie_booking"
}


# =========================================================
# DATABASE FUNCTIONS
# =========================================================

def get_db():
    return mysql.connector.connect(**DB_CONFIG)


def query_all(sql, params=()):
    conn = get_db()

    try:
        cur = conn.cursor(dictionary=True)
        cur.execute(sql, params)
        return cur.fetchall()

    finally:
        conn.close()


def query_one(sql, params=()):
    rows = query_all(sql, params)
    return rows[0] if rows else None


# =========================================================
# AUTHENTICATION DECORATORS
# =========================================================

def login_required(fn):

    @wraps(fn)
    def wrapper(*args, **kwargs):

        if not session.get("user_id"):
            flash("Please log in to continue.", "warning")
            return redirect(url_for("login"))

        return fn(*args, **kwargs)

    return wrapper


def admin_required(fn):

    @wraps(fn)
    def wrapper(*args, **kwargs):

        if not session.get("user_id"):
            return redirect(url_for("login"))

        if session.get("role") != "admin":
            flash(
                "Administrator access is required.",
                "danger"
            )
            return redirect(url_for("index"))

        return fn(*args, **kwargs)

    return wrapper


@app.context_processor
def inject_globals():

    return {
        "current_user": session.get("name"),
        "current_role": session.get("role")
    }


# =========================================================
# HOME PAGE
# =========================================================

@app.route("/")
def index():

    movies = query_all("""
        SELECT *
        FROM movies
        WHERE status = 'Active'
        ORDER BY movie_id DESC
    """)

    return render_template(
        "index.html",
        movies=movies
    )


# =========================================================
# MOVIE DETAILS AND SHOWTIMES
# =========================================================

@app.route("/movie/<int:movie_id>")
def movie_detail(movie_id):

    movie = query_one("""
        SELECT *
        FROM movies
        WHERE movie_id = %s
          AND status = 'Active'
    """, (movie_id,))

    if not movie:
        flash("Movie not found.", "danger")
        return redirect(url_for("index"))

    shows = query_all("""
        SELECT
            sh.show_id,
            sh.start_time,
            sh.end_time,
            sh.base_price,
            sc.screen_name,
            th.name AS theatre_name,
            th.location,

            (
                SELECT COUNT(*)
                FROM seats s
                WHERE s.screen_id = sc.screen_id
            ) AS total_seats,

            (
                SELECT COUNT(*)
                FROM booking_seats bs
                WHERE bs.show_id = sh.show_id
                  AND bs.allocation_status IN ('Held', 'Booked')
            ) AS booked_seats

        FROM shows sh

        JOIN screens sc
            ON sc.screen_id = sh.screen_id

        JOIN theatres th
            ON th.theatre_id = sc.theatre_id

        WHERE sh.movie_id = %s
          AND sh.status = 'Scheduled'
          AND sh.start_time > NOW()

        ORDER BY sh.start_time
    """, (movie_id,))

    return render_template(
        "movie.html",
        movie=movie,
        shows=shows
    )


# =========================================================
# SEAT SELECTION
# =========================================================

@app.route("/show/<int:show_id>/seats")
def seat_selection(show_id):

    show = query_one("""
        SELECT
            sh.*,
            m.title,
            m.poster_url,
            m.duration_minutes,
            sc.screen_id,
            sc.screen_name,
            th.name AS theatre_name,
            th.location

        FROM shows sh

        JOIN movies m
            ON m.movie_id = sh.movie_id

        JOIN screens sc
            ON sc.screen_id = sh.screen_id

        JOIN theatres th
            ON th.theatre_id = sc.theatre_id

        WHERE sh.show_id = %s
          AND sh.status = 'Scheduled'
    """, (show_id,))

    if not show:
        flash("Show not found.", "danger")
        return redirect(url_for("index"))

    seats = query_all("""
        SELECT
            s.seat_id,
            s.row_label,
            s.seat_number,
            s.seat_type,
            %s AS price,

            IF(bs.seat_id IS NULL, 0, 1) AS is_booked

        FROM seats s

        LEFT JOIN booking_seats bs
            ON bs.seat_id = s.seat_id
            AND bs.show_id = %s
            AND bs.allocation_status IN ('Held', 'Booked')

        WHERE s.screen_id = %s

        ORDER BY s.row_label, s.seat_number
    """, (
        show["base_price"],
        show_id,
        show["screen_id"]
    ))

    return render_template(
        "seats.html",
        show=show,
        seats=seats
    )


# =========================================================
# USER REGISTRATION
# =========================================================

@app.route("/register", methods=["GET", "POST"])
def register():

    if request.method == "POST":

        name = request.form.get(
            "name", ""
        ).strip()

        email = request.form.get(
            "email", ""
        ).strip().lower()

        password = request.form.get(
            "password", ""
        )

        if not name or not email or len(password) < 8:

            flash(
                "Enter your name, a valid email and a password "
                "of at least 8 characters.",
                "danger"
            )

            return render_template(
                "auth.html",
                mode="register"
            )

        conn = get_db()

        try:

            cur = conn.cursor()

            cur.execute("""
                INSERT INTO users
                    (name, email, password_hash, role)
                VALUES
                    (%s, %s, %s, 'user')
            """, (
                name,
                email,
                generate_password_hash(password)
            ))

            conn.commit()

            flash(
                "Account created. Please log in.",
                "success"
            )

            return redirect(url_for("login"))

        except IntegrityError:

            conn.rollback()

            flash(
                "An account with that email already exists.",
                "danger"
            )

        finally:
            conn.close()

    return render_template(
        "auth.html",
        mode="register"
    )


# =========================================================
# USER LOGIN
# =========================================================

@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        email = request.form.get(
            "email", ""
        ).strip().lower()

        password = request.form.get(
            "password", ""
        )

        user = query_one("""
            SELECT *
            FROM users
            WHERE email = %s
        """, (email,))

        if (
            user
            and user["status"] == "Active"
            and check_password_hash(
                user["password_hash"],
                password
            )
        ):

            session.clear()

            session.update({
                "user_id": user["user_id"],
                "name": user["name"],
                "role": user["role"]
            })

            flash(
                "Welcome back, " + user["name"] + "!",
                "success"
            )

            if user["role"] == "admin":
                return redirect(url_for("admin"))

            return redirect(url_for("index"))

        flash(
            "Incorrect email or password.",
            "danger"
        )

    return render_template(
        "auth.html",
        mode="login"
    )


# =========================================================
# LOGOUT
# =========================================================

@app.route("/logout")
def logout():

    session.clear()

    flash(
        "You have been logged out.",
        "info"
    )

    return redirect(url_for("index"))


# =========================================================
# BOOK MOVIE TICKETS
# =========================================================

@app.route("/book", methods=["POST"])
@login_required
def book():

    show_id = request.form.get(
        "show_id",
        type=int
    )

    seat_ids = request.form.getlist(
        "seat_ids",
        type=int
    )

    if not show_id or not seat_ids:

        flash(
            "Select at least one seat.",
            "warning"
        )

        return redirect(
            request.referrer or url_for("index")
        )

    seat_ids = sorted(set(seat_ids))

    conn = get_db()

    try:

        conn.start_transaction()

        cur = conn.cursor(dictionary=True)

        # Lock the show to serialize booking attempts.
        cur.execute("""
            SELECT
                show_id,
                screen_id,
                base_price

            FROM shows

            WHERE show_id = %s
              AND status = 'Scheduled'

            FOR UPDATE
        """, (show_id,))

        show = cur.fetchone()

        if not show:
            raise ValueError(
                "This show is no longer available."
            )

        placeholders = ",".join(
            ["%s"] * len(seat_ids)
        )

        # Validate that selected seats belong to this screen.
        cur.execute(f"""
            SELECT seat_id

            FROM seats

            WHERE screen_id = %s
              AND seat_id IN ({placeholders})

            ORDER BY seat_id

            FOR UPDATE
        """, tuple(
            [show["screen_id"]] + seat_ids
        ))

        selected = cur.fetchall()

        if len(selected) != len(seat_ids):

            raise ValueError(
                "One or more selected seats do not "
                "belong to this screen."
            )

        # Check existing active seat allocations.
        cur.execute(f"""
            SELECT seat_id

            FROM booking_seats

            WHERE show_id = %s
              AND seat_id IN ({placeholders})
              AND allocation_status IN ('Held', 'Booked')

            FOR UPDATE
        """, tuple(
            [show_id] + seat_ids
        ))

        occupied = cur.fetchall()

        if occupied:

            raise ValueError(
                "Sorry! One or more seats were just booked. "
                "Please select again."
            )

        price = Decimal(
            str(show["base_price"])
        )

        total = price * len(selected)

        booking_reference = (
            "CB" + uuid.uuid4().hex[:12].upper()
        )

        # Insert booking record.
        cur.execute("""
            INSERT INTO bookings
                (
                    booking_reference,
                    user_id,
                    show_id,
                    total_amount,
                    status
                )

            VALUES
                (%s, %s, %s, %s, 'Confirmed')
        """, (
            booking_reference,
            session["user_id"],
            show_id,
            total
        ))

        booking_id = cur.lastrowid

        # Allocate seats using booking_seats.
        for seat in selected:

            cur.execute("""
                INSERT INTO booking_seats
                    (
                        booking_id,
                        show_id,
                        seat_id,
                        price,
                        allocation_status
                    )

                VALUES
                    (%s, %s, %s, %s, 'Booked')
            """, (
                booking_id,
                show_id,
                seat["seat_id"],
                price
            ))

        conn.commit()

        flash(
            "Booking confirmed! Reference: "
            + booking_reference,
            "success"
        )

        return redirect(
            url_for("my_bookings")
        )

    except (ValueError, IntegrityError) as exc:

        conn.rollback()

        flash(
            str(exc) if str(exc)
            else "Those seats are no longer available.",
            "danger"
        )

        return redirect(
            url_for(
                "seat_selection",
                show_id=show_id
            )
        )

    except Error:

        conn.rollback()

        flash(
            "Booking could not be completed. "
            "Please try again.",
            "danger"
        )

        return redirect(
            url_for(
                "seat_selection",
                show_id=show_id
            )
        )

    finally:
        conn.close()


# =========================================================
# MY BOOKINGS
# =========================================================

@app.route("/my-bookings")
@login_required
def my_bookings():

    bookings = query_all("""
        SELECT
            b.booking_id,
            b.booking_reference,
            b.total_amount,
            b.status,
            b.booked_at,

            m.title,
            sh.start_time,

            th.name AS theatre_name,
            sc.screen_name,

            GROUP_CONCAT(
                CONCAT(s.row_label, s.seat_number)
                ORDER BY s.row_label, s.seat_number
                SEPARATOR ', '
            ) AS seat_names

        FROM bookings b

        JOIN shows sh
            ON sh.show_id = b.show_id

        JOIN movies m
            ON m.movie_id = sh.movie_id

        JOIN screens sc
            ON sc.screen_id = sh.screen_id

        JOIN theatres th
            ON th.theatre_id = sc.theatre_id

        LEFT JOIN booking_seats bs
            ON bs.booking_id = b.booking_id

        LEFT JOIN seats s
            ON s.seat_id = bs.seat_id

        WHERE b.user_id = %s

        GROUP BY
            b.booking_id,
            b.booking_reference,
            b.total_amount,
            b.status,
            b.booked_at,
            m.title,
            sh.start_time,
            th.name,
            sc.screen_name

        ORDER BY b.booked_at DESC
    """, (session["user_id"],))

    return render_template(
        "bookings.html",
        bookings=bookings
    )


# =========================================================
# CANCEL BOOKING
# =========================================================

@app.route("/cancel/<int:booking_id>", methods=["POST"])
@login_required
def cancel(booking_id):

    conn = get_db()

    try:

        conn.start_transaction()

        cur = conn.cursor(dictionary=True)

        cur.execute("""
            SELECT *

            FROM bookings

            WHERE booking_id = %s
              AND user_id = %s

            FOR UPDATE
        """, (
            booking_id,
            session["user_id"]
        ))

        booking = cur.fetchone()

        if (
            not booking
            or booking["status"] != "Confirmed"
        ):

            raise ValueError(
                "This booking cannot be cancelled."
            )

        # Update booking status.
        cur.execute("""
            UPDATE bookings

            SET status = 'Cancelled',
                cancelled_at = NOW()

            WHERE booking_id = %s
        """, (booking_id,))

        # Release seats but preserve booking history.
        cur.execute("""
            UPDATE booking_seats

            SET allocation_status = 'Released'

            WHERE booking_id = %s
              AND allocation_status IN ('Held', 'Booked')
        """, (booking_id,))

        conn.commit()

        flash(
            "Booking cancelled. The seats are available again.",
            "success"
        )

    except ValueError as exc:

        conn.rollback()

        flash(
            str(exc),
            "danger"
        )

    except Error:

        conn.rollback()

        flash(
            "Cancellation failed. Please try again.",
            "danger"
        )

    finally:
        conn.close()

    return redirect(
        url_for("my_bookings")
    )


# =========================================================
# ADMIN DASHBOARD
# =========================================================

@app.route("/admin")
@admin_required
def admin():

    movies = query_all("""
        SELECT *
        FROM movies
        ORDER BY title
    """)

    theatres = query_all("""
        SELECT
            sc.screen_id,
            sc.screen_name,
            th.name

        FROM screens sc

        JOIN theatres th
            ON th.theatre_id = sc.theatre_id

        ORDER BY th.name, sc.screen_name
    """)

    shows = query_all("""
        SELECT
            sh.show_id,
            m.title,
            th.name AS theatre_name,
            sc.screen_name,
            sh.start_time,
            sh.status,
            sh.base_price

        FROM shows sh

        JOIN movies m
            ON m.movie_id = sh.movie_id

        JOIN screens sc
            ON sc.screen_id = sh.screen_id

        JOIN theatres th
            ON th.theatre_id = sc.theatre_id

        ORDER BY sh.start_time DESC

        LIMIT 30
    """)

    return render_template(
        "admin.html",
        movies=movies,
        theatres=theatres,
        shows=shows
    )


# =========================================================
# ADMIN: ADD MOVIE
# =========================================================

@app.route("/admin/movie", methods=["POST"])
@admin_required
def add_movie():

    title = request.form.get(
        "title", ""
    ).strip()

    genre = request.form.get(
        "genre", ""
    ).strip()

    language = request.form.get(
        "language", ""
    ).strip()

    duration = request.form.get(
        "duration",
        type=int
    )

    description = request.form.get(
        "description", ""
    ).strip()

    poster = request.form.get(
        "poster_url", ""
    ).strip()

    if not title or not duration or duration <= 0:

        flash(
            "Movie title and a valid duration are required.",
            "danger"
        )

        return redirect(url_for("admin"))

    conn = get_db()

    try:

        cur = conn.cursor()

        cur.execute("""
            INSERT INTO movies
                (
                    title,
                    genre,
                    language,
                    duration_minutes,
                    description,
                    poster_url,
                    status
                )

            VALUES
                (%s, %s, %s, %s, %s, %s, 'Active')
        """, (
            title,
            genre,
            language,
            duration,
            description,
            poster
        ))

        conn.commit()

        flash(
            "Movie added successfully.",
            "success"
        )

    except Error:

        conn.rollback()

        flash(
            "Could not add movie.",
            "danger"
        )

    finally:
        conn.close()

    return redirect(
        url_for("admin")
    )


# =========================================================
# ADMIN: SCHEDULE SHOW
# =========================================================

@app.route("/admin/show", methods=["POST"])
@admin_required
def add_show():

    movie_id = request.form.get(
        "movie_id",
        type=int
    )

    screen_id = request.form.get(
        "screen_id",
        type=int
    )

    start = request.form.get(
        "start_time",
        ""
    )

    # Uses 200 as the default if the admin form
    # does not yet contain a price field.
    base_price = request.form.get(
        "base_price",
        default="200"
    )

    try:

        if not movie_id or not screen_id:
            raise ValueError()

        start_dt = datetime.fromisoformat(start)

        price = Decimal(str(base_price))

        if price < 0:
            raise ValueError()

        movie = query_one("""
            SELECT duration_minutes

            FROM movies

            WHERE movie_id = %s
              AND status = 'Active'
        """, (movie_id,))

        if not movie:
            raise ValueError()

        screen = query_one("""
            SELECT screen_id

            FROM screens

            WHERE screen_id = %s
        """, (screen_id,))

        if not screen:
            raise ValueError()

        end_dt = start_dt + timedelta(
            minutes=movie["duration_minutes"] + 20
        )

        conn = get_db()

        try:

            cur = conn.cursor()

            # Actual shows table has no language or format columns.
            cur.execute("""
                INSERT INTO shows
                    (
                        movie_id,
                        screen_id,
                        start_time,
                        end_time,
                        status,
                        base_price
                    )

                VALUES
                    (%s, %s, %s, %s, 'Scheduled', %s)
            """, (
                movie_id,
                screen_id,
                start_dt,
                end_dt,
                price
            ))

            conn.commit()

            flash(
                "Show scheduled successfully.",
                "success"
            )

        finally:
            conn.close()

    except (ValueError, TypeError, Error):

        flash(
            "Could not schedule show. Check the movie, "
            "screen, date/time and ticket price.",
            "danger"
        )

    return redirect(
        url_for("admin")
    )


# =========================================================
# HEALTH CHECK
# =========================================================

@app.route("/health")
def health():

    try:

        query_one("SELECT 1 AS ok")

        return jsonify(
            status="ok",
            database="connected"
        )

    except Exception:

        return jsonify(
            status="error",
            database="unavailable"
        ), 503


# =========================================================
# RUN APPLICATION
# =========================================================

if __name__ == "__main__":

    app.run(
        debug=True
    )
