"""
Idempotent database initializer and safe optional demo seed utility for CineBook 2.0.

Usage:
  python3 init_db.py                # Wait for DB + ensure schema.sql tables/seed exist safely
  python3 init_db.py --seed-demo    # Also populate sample users, Coming Soon films, and shows if empty

Safety:
  - Never drops tables or deletes/overwrites existing user, movie, show, or booking records.
  - Intended for first-time local setup and Docker container bootstrap.
"""
import argparse
import os
import sys
import time
from datetime import datetime, timedelta

import mysql.connector
from dotenv import load_dotenv
from werkzeug.security import generate_password_hash

load_dotenv(override=False)

from db import get_db_config


COMING_SOON_MOVIES = [
    (
        "Gladiator II",
        "Action / Epic",
        "English",
        148,
        "UA",
        8.2,
        2026,
        "2026-12-27",
        "Ridley Scott",
        "Paul Mescal, Pedro Pascal, Denzel Washington",
        "After his home is conquered by tyrannical emperors, Lucius enters the Colosseum to restore Rome's honor.",
        "/static/posters/gladiator-ii.jpg",
        0,
        "Coming Soon",
    ),
    (
        "Deadpool & Wolverine",
        "Action / Comedy",
        "English",
        128,
        "A",
        8.1,
        2027,
        "2027-01-03",
        "Shawn Levy",
        "Ryan Reynolds, Hugh Jackman, Emma Corrin",
        "A reluctant Wolverine teams up with a wisecracking Deadpool to protect their timeline.",
        "/static/posters/deadpool-wolverine.jpg",
        0,
        "Coming Soon",
    ),
    (
        "Wicked",
        "Fantasy / Musical",
        "English",
        160,
        "U",
        8.0,
        2027,
        "2027-01-12",
        "Jon M. Chu",
        "Cynthia Erivo, Ariana Grande, Jonathan Bailey",
        "The untold story of the witches of Oz follows an unlikely friendship before Dorothy's arrival.",
        "/static/posters/wicked.jpg",
        0,
        "Coming Soon",
    ),
]


def wait_for_db(timeout_seconds=60):
    """Wait until MySQL accepts authenticated connections."""
    cfg = get_db_config()
    deadline = time.monotonic() + timeout_seconds
    last_err = None
    while time.monotonic() < deadline:
        try:
            conn = mysql.connector.connect(**cfg)
            conn.close()
            return
        except mysql.connector.Error:
            try:
                conn = mysql.connector.connect(
                    host=cfg["host"], port=cfg["port"], user=cfg["user"], password=cfg["password"]
                )
                conn.close()
                return
            except mysql.connector.Error as exc2:
                last_err = exc2
                time.sleep(2)
    raise RuntimeError(f"MySQL did not become ready within {timeout_seconds}s: {last_err}")


def apply_schema():
    """Execute schema.sql statements idempotently if required tables do not exist yet."""
    cfg = get_db_config()
    try:
        conn = mysql.connector.connect(**cfg)
        cur = conn.cursor()
        cur.execute(
            """
            SELECT COUNT(*) FROM information_schema.tables
            WHERE table_schema = %s
              AND table_name IN ('payments', 'food_items', 'food_orders', 'food_order_items', 'movie_reviews', 'user_achievements')
            """,
            (cfg["database"],),
        )
        all_tables_exist = cur.fetchone()[0] >= 6
        if all_tables_exist:
            _ensure_additive_columns(cur, cfg["database"])
            conn.commit()
            cur.close()
            conn.close()
            return
        # Ensure new additive tables like `notifications` are created safely even on existing DBs
        cur.close()
        conn.close()
    except mysql.connector.Error:
        pass

    schema_path = os.path.join(os.path.dirname(__file__), "schema.sql")
    with open(schema_path, "r", encoding="utf-8") as f:
        sql_blob = f.read()

    conn = None
    try:
        conn = mysql.connector.connect(**cfg)
    except mysql.connector.Error:
        server_cfg = {k: v for k, v in cfg.items() if k != "database"}
        conn = mysql.connector.connect(**server_cfg)
    try:
        cur = conn.cursor()
        try:
            cur.execute(
                f"CREATE DATABASE IF NOT EXISTS `{cfg['database']}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
            )
        except mysql.connector.Error:
            pass
        cur.execute(f"USE `{cfg['database']}`")
        for stmt in [s.strip() for s in sql_blob.split(";")]:
            if not stmt:
                continue
            upper = stmt.lstrip("- \n\r\t").upper()
            if upper.startswith("CREATE DATABASE") or upper.startswith("USE "):
                continue
            cur.execute(stmt)
        _ensure_additive_columns(cur, cfg["database"])
        conn.commit()
    finally:
        conn.close()


def _ensure_additive_columns(cur, db_name):
    """Apply safe additive column migrations on existing databases without data loss."""
    additions = [
        ("bookings", "ticket_amount", "ALTER TABLE bookings ADD COLUMN ticket_amount DECIMAL(10,2) NULL AFTER status"),
        ("bookings", "food_amount", "ALTER TABLE bookings ADD COLUMN food_amount DECIMAL(10,2) NOT NULL DEFAULT 0.00 AFTER ticket_amount"),
        ("bookings", "tax_amount", "ALTER TABLE bookings ADD COLUMN tax_amount DECIMAL(10,2) NOT NULL DEFAULT 0.00 AFTER food_amount"),
        ("payments", "food_payload_json", "ALTER TABLE payments ADD COLUMN food_payload_json TEXT NULL AFTER failure_reason"),
        ("food_orders", "prep_updated_at", "ALTER TABLE food_orders ADD COLUMN prep_updated_at DATETIME NULL AFTER status"),
        ("food_orders", "collected_at", "ALTER TABLE food_orders ADD COLUMN collected_at DATETIME NULL AFTER prep_updated_at"),
    ]
    for tbl, col, ddl in additions:
        cur.execute(
            """
            SELECT COUNT(*) FROM information_schema.columns
            WHERE table_schema = %s AND table_name = %s AND column_name = %s
            """,
            (db_name, tbl, col),
        )
        if cur.fetchone()[0] == 0:
            cur.execute(ddl)
    cur.execute(
        "INSERT IGNORE INTO app_settings (setting_key, setting_value) VALUES ('food_tax_pct', '5')"
    )


INITIAL_FOOD_MENU = [
    # A. POPCORN
    ("Small Popcorn", "Popcorn", "Lightly salted golden theatre kernels served fresh in a handy solo tub.", "/static/food/classic-popcorn.jpg", 0, 120.00, None, None, None, 1, 10),
    ("Medium Popcorn", "Popcorn", "Crisp cinema-popped kernels — ideal portion for an interval snack.", "/static/food/classic-popcorn.jpg", 0, 170.00, None, None, None, 1, 20),
    ("Large Popcorn", "Popcorn", "Jumbo theatre tub overflowing with crunchy fresh-popped corn.", "/static/food/classic-popcorn.jpg", 0, 220.00, None, None, None, 1, 30),
    ("Butter Popcorn", "Popcorn", "Warm cinema popcorn drizzled with rich golden theatre butter.", "/static/food/butter-popcorn.jpg", 1, 210.00, 150.00, 210.00, 270.00, 1, 40),
    ("Salted Popcorn", "Popcorn", "Classic sea-salted gourmet popcorn popped hot before your show.", "/static/food/classic-popcorn.jpg", 1, 180.00, 130.00, 180.00, 230.00, 1, 50),
    # B. COLD DRINKS
    ("Chilled Soft Drink", "Cold Drinks", "Ice-cold fizzy cola served in a tall cinema cup with lid and straw.", "/static/food/cold-drink.jpg", 1, 130.00, 90.00, 130.00, 170.00, 1, 10),
    ("Iced Peach Tea", "Cold Drinks", "Refreshing brewed tea infused with ripe peach over crystal ice.", "/static/food/iced-cooler.jpg", 1, 140.00, 110.00, 140.00, 170.00, 1, 20),
    ("Sparkling Mint Cooler", "Cold Drinks", "Zesty lime fizz muddled with garden-fresh mint leaves.", "/static/food/iced-cooler.jpg", 1, 150.00, 120.00, 150.00, 190.00, 1, 30),
    # C. VEGETARIAN SNACKS
    ("Veg Puff", "Vegetarian Snacks", "Flaky golden puff pastry filled with spiced mixed vegetables.", "/static/food/veg-puff.jpg", 0, 80.00, None, None, None, 1, 10),
    ("Paneer Puff", "Vegetarian Snacks", "Crispy baked puff stuffed with soft masala paneer cubes.", "/static/food/veg-puff.jpg", 0, 110.00, None, None, None, 1, 20),
    ("Veg Sandwich", "Vegetarian Snacks", "Toasted multigrain sandwich layered with grilled veggies and melted cheese.", "/static/food/veg-sandwich.jpg", 0, 140.00, None, None, None, 1, 30),
    ("Samosa", "Vegetarian Snacks", "Two crispy golden Punjabi samosas served warm with mint chutney.", "/static/food/samosa.jpg", 0, 90.00, None, None, None, 1, 40),
    # D. OTHER SNACKS
    ("Nachos with Cheese", "Other Snacks", "Crunchy tortilla chips topped with warm cheddar dip and jalapenos.", "/static/food/nachos-cheese.jpg", 0, 190.00, None, None, None, 1, 10),
    ("French Fries", "Other Snacks", "Crisp golden shoestring fries dusted with classic theatre seasoning.", "/static/food/french-fries.jpg", 1, 140.00, 110.00, 140.00, 180.00, 1, 20),
    # E. COMBO OFFERS
    ("Popcorn + Cold Drink", "Combo Offers", "Any classic salted popcorn tub paired with an ice-cold fountain drink.", "/static/food/combo-classic.jpg", 1, 260.00, 190.00, 260.00, 330.00, 1, 10),
    ("Large Popcorn + Two Drinks", "Combo Offers", "Sharing feast: one jumbo butter popcorn tub with two chilled medium drinks.", "/static/food/combo-classic.jpg", 0, 390.00, None, None, None, 1, 20),
    ("Friends Combo", "Combo Offers", "The squad pack: two medium popcorns, two cold drinks, and cheesy nachos.", "/static/food/combo-friends.jpg", 0, 590.00, None, None, None, 1, 30),
]


def seed_food_menu():
    """Seed initial configurable theatre food menu ONLY when food_items table is empty."""
    cfg = get_db_config()
    conn = mysql.connector.connect(**cfg)
    try:
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM food_items")
        if cur.fetchone()[0] == 0:
            cur.executemany(
                """
                INSERT INTO food_items (
                    name, category, description, image_url, has_sizes,
                    price_default, price_small, price_medium, price_large,
                    is_veg, is_active, display_order
                )
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,1,%s)
                """,
                INITIAL_FOOD_MENU,
            )
            conn.commit()
            print(f"[init_db] Seeded {len(INITIAL_FOOD_MENU)} configurable food & beverage items.")
    finally:
        conn.close()


def seed_demo_data():
    """Safely seed demo accounts, Coming Soon titles, and upcoming showtimes ONLY when absent."""
    cfg = get_db_config()
    conn = mysql.connector.connect(**cfg)
    try:
        cur = conn.cursor(dictionary=True)

        # 1. Seed demo accounts only if users table is empty (or specific emails missing? Only if 0 users!)
        cur.execute("SELECT COUNT(*) AS c FROM users")
        if cur.fetchone()["c"] == 0:
            cur.executemany(
                "INSERT INTO users (name, email, password_hash, role, status) VALUES (%s,%s,%s,%s,'Active')",
                [
                    ("Admin User", "admin@cinebook.in", generate_password_hash("Admin@123"), "admin"),
                    ("Aarav Sharma", "demo@cinebook.in", generate_password_hash("User@123"), "user"),
                ],
            )
            print("[init_db] Seeded default admin & demo customer accounts.")

        # 2. Seed Coming Soon titles only if missing by title
        for mv in COMING_SOON_MOVIES:
            cur.execute("SELECT 1 FROM movies WHERE title = %s", (mv[0],))
            if not cur.fetchone():
                cur.execute(
                    """
                    INSERT INTO movies (
                        title, genre, language, duration_minutes, certificate, rating,
                        release_year, release_date, director, cast_summary, description,
                        poster_url, featured, status
                    )
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                    """,
                    mv,
                )

        # 3. Seed upcoming showtimes ONLY if there are currently 0 upcoming scheduled shows
        cur.execute("SELECT COUNT(*) AS c FROM shows WHERE status = 'Scheduled' AND start_time > NOW()")
        if cur.fetchone()["c"] == 0:
            cur.execute("SELECT movie_id, duration_minutes, language FROM movies WHERE status = 'Active' ORDER BY movie_id LIMIT 14")
            active_movies = cur.fetchall()
            cur.execute("SELECT screen_id FROM screens ORDER BY screen_id")
            screen_ids = [r["screen_id"] for r in cur.fetchall()]

            if active_movies and screen_ids:
                base_day = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
                slots = [(10, 15), (14, 0), (18, 0), (21, 30)]
                formats = ["IMAX", "2D", "3D", "2D"]
                prices = [240.00, 190.00, 210.00, 220.00]
                inserts = []
                idx = 0
                for day_offset in range(3):
                    for sc_id in screen_ids:
                        for slot_i, (hr, mn) in enumerate(slots):
                            mv = active_movies[idx % len(active_movies)]
                            start_dt = base_day + timedelta(days=day_offset, hours=hr, minutes=mn)
                            end_dt = start_dt + timedelta(minutes=int(mv["duration_minutes"]) + 20)
                            inserts.append((
                                mv["movie_id"],
                                sc_id,
                                start_dt,
                                end_dt,
                                mv["language"] or "English",
                                formats[(slot_i + sc_id) % len(formats)],
                                prices[slot_i],
                            ))
                            idx += 1
                cur.executemany(
                    """
                    INSERT INTO shows (movie_id, screen_id, start_time, end_time, language, format, base_price, status)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,'Scheduled')
                    """,
                    inserts,
                )
                print(f"[init_db] Seeded {len(inserts)} upcoming showtimes across {len(screen_ids)} screens.")

        # 4. Seed starter notification for demo customer if notifications table is empty
        cur.execute("SELECT COUNT(*) AS c FROM notifications")
        if cur.fetchone()["c"] == 0:
            cur.execute("SELECT user_id, name FROM users WHERE email = %s LIMIT 1", ("demo@cinebook.in",))
            demo_u = cur.fetchone()
            if demo_u:
                cur.execute(
                    """
                    INSERT IGNORE INTO notifications (user_id, title, message, notification_type, event_key, is_read)
                    VALUES (%s, %s, %s, 'account_update', %s, 0)
                    """,
                    (
                        demo_u["user_id"],
                        "Welcome to CineBook",
                        f"Hi {demo_u['name']}, your account is active. Browse showtimes and access digital M-Tickets anytime.",
                        f"welcome:{demo_u['user_id']}",
                    ),
                )
                cur.execute(
                    """
                    SELECT b.booking_id, b.booking_reference, m.title
                    FROM bookings b
                    JOIN shows sh ON sh.show_id = b.show_id
                    JOIN movies m ON m.movie_id = sh.movie_id
                    WHERE b.user_id = %s AND b.status = 'Confirmed' AND sh.start_time > NOW()
                    ORDER BY b.booking_id DESC LIMIT 1
                    """,
                    (demo_u["user_id"],),
                )
                up_b = cur.fetchone()
                if up_b:
                    cur.execute(
                        """
                        INSERT IGNORE INTO notifications
                            (user_id, title, message, notification_type, related_booking_id, event_key, is_read)
                        VALUES (%s, %s, %s, 'booking_confirmed', %s, %s, 0)
                        """,
                        (
                            demo_u["user_id"],
                            f"Booking Confirmed: {up_b['title']}",
                            f"Ref {up_b['booking_reference']} is active in My Tickets with your QR M-Ticket pass.",
                            up_b["booking_id"],
                            f"booking_confirmed:{up_b['booking_id']}",
                        ),
                    )
                print("[init_db] Seeded starter notifications for demo customer.")

        conn.commit()
    finally:
        conn.close()


def main():
    parser = argparse.ArgumentParser(description="Initialize CineBook MySQL schema and optional demo data.")
    parser.add_argument("--seed-demo", action="store_true", help="Seed sample users/shows when database is empty")
    parser.add_argument("--wait-seconds", type=int, default=60, help="Max seconds to wait for MySQL readiness")
    args = parser.parse_args()

    wait_for_db(timeout_seconds=args.wait_seconds)
    apply_schema()
    seed_food_menu()
    if args.seed_demo or os.getenv("SEED_DEMO_DATA", "0") == "1":
        seed_demo_data()
    print("[init_db] Database ready.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"[init_db] ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
