"""
CineBook Memories Domain Service (Phase 2).

Provides strict server-side logic for:
- Identifying genuinely watched movies (Confirmed, non-cancelled show, end_time <= NOW(),
  and either simulated booking or verified successful Razorpay payment).
- Aggregating My Cinema Passport stats strictly scoped to the owning user.
- Idempotent Achievement & Badge evaluation backed by UNIQUE(user_id, badge_code).
- Eligible-watch-gated Movie Reviews (1–5 stars, 1 review per user per movie).
"""
from collections import Counter

from mysql.connector import Error

from db import get_db, query_all, query_one
from notification_service import create_notification

# Shared SQL predicate guaranteeing only completed, paid/confirmed watches count.
_VERIFIED_WATCH_FROM = """
    FROM bookings b
    JOIN shows sh ON sh.show_id = b.show_id
    JOIN movies m ON m.movie_id = sh.movie_id
    JOIN screens sc ON sc.screen_id = sh.screen_id
    JOIN theatres th ON th.theatre_id = sc.theatre_id
    LEFT JOIN payments p ON p.booking_id = b.booking_id
"""

_VERIFIED_WATCH_WHERE = """
    b.user_id = %s
    AND b.status = 'Confirmed'
    AND sh.status != 'Cancelled'
    AND sh.end_time <= NOW()
    AND (p.payment_id IS NULL OR (p.status = 'Successful' AND p.verified_signature = 1))
"""

ACHIEVEMENTS_CATALOG = (
    {
        "code": "FIRST_SHOW",
        "title": "Opening Night",
        "description": "Completed your first verified cinema screening on CineBook.",
        "metric": "movies_watched",
        "target": 1,
        "points": 50,
        "icon": "film",
    },
    {
        "code": "CINEPHILE_5",
        "title": "Silver Reel",
        "description": "Watched 5 distinct films in theatres.",
        "metric": "movies_watched",
        "target": 5,
        "points": 150,
        "icon": "award",
    },
    {
        "code": "DECADE_10",
        "title": "Premiere Regular",
        "description": "Completed 10 confirmed CineBook bookings.",
        "metric": "confirmed_bookings",
        "target": 10,
        "points": 250,
        "icon": "ticket",
    },
    {
        "code": "GENRE_EXPLORER",
        "title": "Genre Explorer",
        "description": "Experienced at least 3 distinct film genres.",
        "metric": "distinct_genres",
        "target": 3,
        "points": 100,
        "icon": "compass",
    },
    {
        "code": "THEATRE_HOPPER",
        "title": "Screen Hopper",
        "description": "Visited 2 or more partner cinema venues.",
        "metric": "theatres_visited",
        "target": 2,
        "points": 100,
        "icon": "building-2",
    },
    {
        "code": "FIRST_CRITIC",
        "title": "Verified Critic",
        "description": "Shared your first verified audience rating and review.",
        "metric": "reviews_written",
        "target": 1,
        "points": 50,
        "icon": "star",
    },
    {
        "code": "SNACK_LOVER",
        "title": "Concession Connoisseur",
        "description": "Paired a theatre booking with counter snacks.",
        "metric": "food_orders_count",
        "target": 1,
        "points": 50,
        "icon": "utensils",
    },
)


class MemoryError(Exception):
    """Domain validation error carrying an HTTP status code."""

    def __init__(self, message, status_code=400):
        super().__init__(message)
        self.status_code = status_code


def _run_all(sql, params=(), cur=None):
    if cur is not None:
        cur.execute(sql, params)
        return cur.fetchall()
    return query_all(sql, params)


def _run_one(sql, params=(), cur=None):
    if cur is not None:
        cur.execute(sql, params)
        return cur.fetchone()
    return query_one(sql, params)


def _extract_genres(genre_str):
    return [g.strip() for g in str(genre_str or "").split("/") if g.strip()]


def get_eligible_watch_booking(user_id, movie_id):
    """Return latest verified completed watch booking for (user_id, movie_id), or None."""
    if not user_id or not movie_id:
        return None
    return query_one(
        f"""
        SELECT b.booking_id, b.booking_reference, sh.show_id, sh.start_time, sh.end_time, th.name AS theatre_name
        {_VERIFIED_WATCH_FROM}
        WHERE {_VERIFIED_WATCH_WHERE}
          AND m.movie_id = %s
        ORDER BY sh.end_time DESC
        LIMIT 1
        """,
        (user_id, movie_id),
    )


def get_watched_movies(user_id, cur=None):
    """Return user's verified watched screenings newest first, joined with any authored review."""
    if not user_id:
        return []
    return _run_all(
        f"""
        SELECT
            b.booking_id, b.booking_reference, b.total_amount, b.booked_at,
            sh.show_id, sh.start_time, sh.end_time, sh.format, sh.language AS show_language,
            m.movie_id, m.title, m.genre, m.language, m.duration_minutes, m.certificate, m.poster_url, m.director,
            th.theatre_id, th.name AS theatre_name, th.location, sc.screen_name,
            r.review_id, r.rating AS user_rating, r.headline AS review_headline, r.review_text, r.updated_at AS review_updated_at
        {_VERIFIED_WATCH_FROM}
        LEFT JOIN movie_reviews r ON r.user_id = b.user_id AND r.movie_id = m.movie_id
        WHERE {_VERIFIED_WATCH_WHERE}
        ORDER BY sh.end_time DESC
        """,
        (user_id,),
        cur=cur,
    )


def _compute_metrics_from_watches(user_id, watches, cur=None):
    """Compute canonical Passport counters without trusting client state."""
    distinct_movie_ids = {w["movie_id"] for w in watches}
    distinct_theatre_ids = {w["theatre_id"] for w in watches}

    genre_counter = Counter()
    theatre_counter = Counter()
    total_runtime = 0
    for w in watches:
        total_runtime += int(w.get("duration_minutes") or 0)
        theatre_counter[w["theatre_name"]] += 1
        for g in _extract_genres(w.get("genre")):
            genre_counter[g] += 1

    # Confirmed bookings include both watched and valid upcoming paid reservations
    confirmed_row = _run_one(
        """
        SELECT COUNT(*) AS c
        FROM bookings b
        JOIN shows sh ON sh.show_id = b.show_id
        LEFT JOIN payments p ON p.booking_id = b.booking_id
        WHERE b.user_id = %s
          AND b.status = 'Confirmed'
          AND sh.status != 'Cancelled'
          AND (p.payment_id IS NULL OR (p.status = 'Successful' AND p.verified_signature = 1))
        """,
        (user_id,),
        cur=cur,
    )
    reviews_row = _run_one("SELECT COUNT(*) AS c FROM movie_reviews WHERE user_id = %s", (user_id,), cur=cur)
    food_row = _run_one(
        """
        SELECT COUNT(*) AS c
        FROM food_orders fo
        JOIN bookings b ON b.booking_id = fo.booking_id
        WHERE fo.user_id = %s AND b.status = 'Confirmed' AND fo.status != 'Cancelled'
        """,
        (user_id,),
        cur=cur,
    )

    confirmed_bookings = int((confirmed_row or {}).get("c") or 0)
    reviews_written = int((reviews_row or {}).get("c") or 0)
    food_orders_count = int((food_row or {}).get("c") or 0)

    top_genres = [name for name, _ in genre_counter.most_common(3)]
    fav_theatre = theatre_counter.most_common(1)[0][0] if theatre_counter else None

    return {
        "movies_watched": len(distinct_movie_ids),
        "completed_visits": len(watches),
        "confirmed_bookings": confirmed_bookings,
        "distinct_genres": len(genre_counter),
        "top_genres": top_genres,
        "favourite_genre": top_genres[0] if top_genres else "None yet",
        "theatres_visited": len(distinct_theatre_ids),
        "favourite_theatre": fav_theatre or "None yet",
        "total_runtime_mins": total_runtime,
        "reviews_written": reviews_written,
        "food_orders_count": food_orders_count,
    }


def evaluate_and_unlock_achievements(user_id):
    """
    Evaluate all milestones against verified database state and idempotently unlock
    new badges via INSERT IGNORE + UNIQUE(user_id, badge_code).
    Returns newly unlocked badge dicts.
    """
    if not user_id:
        return []

    newly_unlocked = []
    # Use a fresh pooled connection (never request-scoped g._read_db) so writes committed earlier
    # in the same HTTP request (bookings, food orders, reviews) are always visible.
    conn = get_db()
    try:
        cur = conn.cursor(dictionary=True)
        watches = get_watched_movies(user_id, cur=cur)
        metrics = _compute_metrics_from_watches(user_id, watches, cur=cur)

        eligible = [
            badge for badge in ACHIEVEMENTS_CATALOG
            if metrics.get(badge["metric"], 0) >= badge["target"]
        ]
        if not eligible:
            return []

        for badge in eligible:
            cur.execute(
                """
                INSERT IGNORE INTO user_achievements
                    (user_id, badge_code, badge_title, badge_description, points)
                VALUES (%s, %s, %s, %s, %s)
                """,
                (user_id, badge["code"], badge["title"], badge["description"], badge["points"]),
            )
            if cur.rowcount > 0:
                newly_unlocked.append(badge)
        conn.commit()
    except Error:
        conn.rollback()
        return []
    finally:
        conn.close()

    for badge in newly_unlocked:
        create_notification(
            user_id=user_id,
            title=f"Achievement Unlocked: {badge['title']}",
            message=f"{badge['description']} (+{badge['points']} CinePoints)",
            notification_type="account_update",
            event_key=f"achievement:{user_id}:{badge['code']}",
        )

    return newly_unlocked


def get_cinema_passport(user_id):
    """Assemble full personal Cinema Passport dashboard strictly scoped to user_id."""
    if not user_id:
        return None

    # Keep unlocked badges synchronized without risking duplicate awards
    evaluate_and_unlock_achievements(user_id)

    conn = get_db()
    try:
        cur = conn.cursor(dictionary=True)
        watches = get_watched_movies(user_id, cur=cur)
        metrics = _compute_metrics_from_watches(user_id, watches, cur=cur)
        unlocked_rows = _run_all(
            """
            SELECT badge_code, badge_title, badge_description, points, unlocked_at
            FROM user_achievements
            WHERE user_id = %s
            ORDER BY unlocked_at DESC
            """,
            (user_id,),
            cur=cur,
        )
    finally:
        conn.close()
    unlocked_map = {r["badge_code"]: dict(r) for r in unlocked_rows}
    total_points = sum(int(r["points"] or 0) for r in unlocked_rows)

    tier = "Cinema Explorer"
    if total_points >= 450:
        tier = "Premiere Legend"
    elif total_points >= 200:
        tier = "Cinephile"

    badges = []
    for spec in ACHIEVEMENTS_CATALOG:
        earned = unlocked_map.get(spec["code"])
        cur_val = min(spec["target"], int(metrics.get(spec["metric"], 0)))
        pct = int(round((cur_val / spec["target"]) * 100)) if spec["target"] else 100
        badges.append({
            **spec,
            "unlocked": bool(earned),
            "unlocked_at": earned["unlocked_at"] if earned else None,
            "progress_current": cur_val,
            "progress_pct": pct,
        })

    # Build deduplicated Memory Cards list (one entry per distinct watched movie, preserving latest screening)
    seen_movies = set()
    unique_memories = []
    for w in watches:
        if w["movie_id"] in seen_movies:
            continue
        seen_movies.add(w["movie_id"])
        unique_memories.append(w)

    metrics["points"] = total_points
    metrics["tier"] = tier
    metrics["unlocked_count"] = len(unlocked_rows)
    metrics["total_badges"] = len(ACHIEVEMENTS_CATALOG)

    return {
        "stats": metrics,
        "watches": watches,
        "unique_memories": unique_memories,
        "badges": badges,
    }


def upsert_movie_review(user_id, movie_id, rating, headline="", review_text=""):
    """
    Create or update a verified-watch movie review.
    Enforces: valid 1..5 star rating, eligible completed booking, 1 review per (user, movie).
    """
    if not user_id:
        raise MemoryError("Sign in to submit a movie review.", 401)
    if not movie_id:
        raise MemoryError("Invalid movie selection.", 400)

    try:
        stars = int(rating)
    except (TypeError, ValueError):
        raise MemoryError("Rating must be a whole number from 1 to 5 stars.", 400)
    if not (1 <= stars <= 5):
        raise MemoryError("Rating must be between 1 and 5 stars.", 400)

    clean_headline = str(headline or "").strip()[:120]
    clean_body = str(review_text or "").strip()[:1000]

    eligible = get_eligible_watch_booking(user_id, movie_id)
    if not eligible:
        raise MemoryError(
            "Only customers with a completed confirmed showtime for this movie can rate or review it.",
            403,
        )

    conn = get_db()
    saved = None
    try:
        cur = conn.cursor(dictionary=True)
        cur.execute(
            """
            INSERT INTO movie_reviews
                (user_id, movie_id, booking_id, rating, headline, review_text, is_verified_watch)
            VALUES (%s, %s, %s, %s, %s, %s, 1)
            ON DUPLICATE KEY UPDATE
                booking_id = VALUES(booking_id),
                rating = VALUES(rating),
                headline = VALUES(headline),
                review_text = VALUES(review_text)
            """,
            (user_id, movie_id, eligible["booking_id"], stars, clean_headline, clean_body),
        )
        conn.commit()
        cur.execute(
            "SELECT * FROM movie_reviews WHERE user_id = %s AND movie_id = %s",
            (user_id, movie_id),
        )
        saved = cur.fetchone()
    except Error:
        conn.rollback()
        raise MemoryError("Could not save your movie review.", 500)
    finally:
        conn.close()

    evaluate_and_unlock_achievements(user_id)
    return saved


def delete_movie_review(user_id, review_id):
    """Delete a review strictly owned by user_id; returns True if deleted."""
    if not user_id or not review_id:
        return False
    conn = get_db()
    try:
        cur = conn.cursor()
        cur.execute(
            "DELETE FROM movie_reviews WHERE review_id = %s AND user_id = %s",
            (review_id, user_id),
        )
        deleted = cur.rowcount > 0
        conn.commit()
        return deleted
    except Error:
        conn.rollback()
        return False
    finally:
        conn.close()


def get_movie_public_reviews(movie_id, viewer_user_id=None):
    """Fetch public verified-watch reviews for movie_id without exposing private booking/user info."""
    rows = query_all(
        """
        SELECT
            r.review_id, r.user_id, r.rating, r.headline, r.review_text,
            r.is_verified_watch, r.created_at, r.updated_at,
            u.name AS reviewer_name
        FROM movie_reviews r
        JOIN users u ON u.user_id = r.user_id
        WHERE r.movie_id = %s
          AND u.status = 'Active'
        ORDER BY r.updated_at DESC, r.review_id DESC
        """,
        (movie_id,),
    )
    reviews = []
    total_stars = 0
    for row in rows:
        item = dict(row)
        item["is_owner"] = bool(viewer_user_id and int(item["user_id"]) == int(viewer_user_id))
        total_stars += int(item["rating"])
        reviews.append(item)

    count = len(reviews)
    avg_rating = round(total_stars / count, 1) if count else None
    return {
        "reviews": reviews,
        "review_count": count,
        "average_rating": avg_rating,
    }
