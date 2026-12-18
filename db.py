import hashlib
import hmac
import os
import re
import threading
import time
from decimal import Decimal
from urllib.parse import unquote, urlparse

import mysql.connector
from dotenv import load_dotenv
from mysql.connector import pooling
from flask import g, has_request_context

load_dotenv(override=False)

_DEFAULT_DEV_SECRET = "cinebook-dev-secret-change-in-prod"
_PLACEHOLDER_SECRETS = {
    "",
    _DEFAULT_DEV_SECRET,
    "replace-with-a-long-random-secret",
    "replace-with-a-long-random-secret-at-least-32-chars",
    "change-this-to-a-long-random-secret",
}


def get_db_config():
    """Read MySQL configuration from env vars or optional DATABASE_URL / MYSQL_URL cleanly."""
    url_raw = (os.getenv("DATABASE_URL") or os.getenv("MYSQL_URL") or "").strip()
    host, port, user, password, database = "localhost", 3306, "root", "", "movie_booking"

    if url_raw:
        parsed = urlparse(url_raw)
        if parsed.scheme.startswith("mysql"):
            if parsed.hostname:
                host = parsed.hostname
            if parsed.port:
                port = parsed.port
            if parsed.username:
                user = unquote(parsed.username)
            if parsed.password is not None:
                password = unquote(parsed.password)
            if parsed.path and parsed.path.strip("/"):
                database = parsed.path.strip("/")
    elif os.getenv("MYSQLHOST"):
        host = os.getenv("MYSQLHOST", host).strip()
        port = int(os.getenv("MYSQLPORT", str(port)))
        user = os.getenv("MYSQLUSER", user).strip()
        password = os.getenv("MYSQLPASSWORD", password)
        database = os.getenv("MYSQLDATABASE", database).strip()

    cfg = {
        "host": os.getenv("DB_HOST", host).strip(),
        "port": int(os.getenv("DB_PORT", str(port))),
        "user": os.getenv("DB_USER", user).strip(),
        "password": os.environ["DB_PASSWORD"] if "DB_PASSWORD" in os.environ else password,
        "database": os.getenv("DB_NAME", database).strip(),
    }

    ssl_ca = os.getenv("DB_SSL_CA", "").strip()
    ssl_verify = os.getenv("DB_SSL_VERIFY", "").strip().lower() in ("1", "true", "yes")
    if ssl_ca:
        cfg["ssl_ca"] = ssl_ca
        cfg["ssl_verify_cert"] = True
    elif ssl_verify:
        cfg["ssl_verify_cert"] = True
    return cfg


def validate_runtime_config():
    """Validate required configuration on startup; enforce strict checks in production."""
    app_env = os.getenv("APP_ENV", os.getenv("FLASK_ENV", "development")).strip().lower()
    cfg = get_db_config()

    if not cfg["host"] or not cfg["user"] or not cfg["database"]:
        raise RuntimeError(
            "CineBook configuration error: DB_HOST, DB_USER, and DB_NAME must be non-empty."
        )
    if not (1 <= cfg["port"] <= 65535):
        raise RuntimeError(f"CineBook configuration error: invalid DB_PORT={cfg['port']}.")

    secret = os.getenv("SECRET_KEY", "").strip()
    if app_env == "production":
        if secret in _PLACEHOLDER_SECRETS or len(secret) < 32:
            raise RuntimeError(
                "CineBook configuration error: in APP_ENV=production, SECRET_KEY must be explicitly set "
                "to a unique random string of at least 32 characters."
            )
        if not cfg["password"] or cfg["password"] in {"your_mysql_password", "replace-with-strong-db-password"}:
            raise RuntimeError(
                "CineBook configuration error: in APP_ENV=production, DB_PASSWORD must be explicitly configured."
            )
    return {"app_env": app_env, "secret_key": secret or _DEFAULT_DEV_SECRET, "db": cfg}


DB_CONFIG = get_db_config()

_pool = None
_pool_lock = threading.Lock()
_settings_cache = {"data": None, "expires_at": 0.0}


def get_pool():
    """Return a lazily initialized, thread-safe MySQL connection pool."""
    global _pool
    if _pool is None:
        with _pool_lock:
            if _pool is None:
                _pool = pooling.MySQLConnectionPool(
                    pool_name="cinebook_pool",
                    pool_size=int(os.getenv("DB_POOL_SIZE", "12")),
                    pool_reset_session=True,
                    **get_db_config(),
                )
    return _pool


def get_db():
    """Acquire a fresh pooled connection (caller must close it)."""
    return get_pool().get_connection()


def get_request_db():
    """Return a single request-scoped pooled connection for read queries."""
    if not has_request_context():
        return get_db()
    conn = getattr(g, "_read_db", None)
    if conn is None or not conn.is_connected():
        conn = get_db()
        g._read_db = conn
    return conn


def close_request_db(_exc=None):
    """Return any request-scoped read connection back to the pool."""
    conn = getattr(g, "_read_db", None)
    if conn is not None:
        g._read_db = None
        try:
            conn.close()
        except Exception:
            pass


def query_all(sql, params=()):
    """Execute a read query reusing the request-scoped connection when available."""
    if has_request_context():
        conn = get_request_db()
        cur = conn.cursor(dictionary=True)
        try:
            cur.execute(sql, params)
            return cur.fetchall()
        finally:
            cur.close()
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


def get_settings(force_refresh=False):
    """Fetch application settings with a short 30-second TTL cache."""
    now = time.monotonic()
    if not force_refresh and _settings_cache["data"] is not None and now < _settings_cache["expires_at"]:
        return _settings_cache["data"]

    defaults = {
        "site_name": "CineBook",
        "default_city": "Hubballi",
        "convenience_fee_pct": "0",
        "cancel_cutoff_minutes": "30",
        "support_email": "support@cinebook.in",
    }
    try:
        rows = query_all("SELECT setting_key, setting_value FROM app_settings")
        for r in rows:
            defaults[r["setting_key"]] = r["setting_value"]
    except Exception:
        pass

    _settings_cache["data"] = defaults
    _settings_cache["expires_at"] = now + 30.0
    return defaults


def invalidate_settings_cache():
    _settings_cache["data"] = None
    _settings_cache["expires_at"] = 0.0


def compute_seat_price(show_base_price, seat_price, min_screen_price):
    """Compute final seat price = show base_price + screen category upgrade delta."""
    base = Decimal(str(show_base_price or 0))
    delta = max(Decimal("0.00"), Decimal(str(seat_price or 0)) - Decimal(str(min_screen_price or 0)))
    return (base + delta).quantize(Decimal("0.01"))


def validate_password_strength(password):
    """Require >=8 chars with uppercase, lowercase, and digit."""
    if not password or len(password) < 8:
        return "Password must be at least 8 characters long."
    if not re.search(r"[A-Z]", password):
        return "Password must include at least one uppercase letter."
    if not re.search(r"[a-z]", password):
        return "Password must include at least one lowercase letter."
    if not re.search(r"\d", password):
        return "Password must include at least one number."
    return None


def ticket_hmac_signature(booking_reference, show_id, secret_key):
    """Generate a compact HMAC verification token for digital M-Ticket QR codes."""
    msg = f"{booking_reference}:{show_id}".encode("utf-8")
    return hmac.new(secret_key.encode("utf-8"), msg, hashlib.sha256).hexdigest()[:12].upper()


def food_qr_signature(food_order_reference, show_id, secret_key):
    """Generate a 16-char HMAC-SHA256 verification token scoped to food_order_reference and show_id."""
    msg = f"FOOD:{food_order_reference}:{show_id}".encode("utf-8")
    return hmac.new(secret_key.encode("utf-8"), msg, hashlib.sha256).hexdigest()[:16].upper()


def build_food_qr_payload(food_order_reference, show_id, secret_key):
    """Build signed QR payload string CINEFOOD|<ref>|<show_id>|<hmac16>."""
    sig = food_qr_signature(food_order_reference, show_id, secret_key)
    return f"CINEFOOD|{food_order_reference}|{int(show_id)}|{sig}"
