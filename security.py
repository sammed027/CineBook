import hmac
import os
import secrets
import uuid
from functools import wraps

from flask import abort, flash, redirect, request, session, url_for
from werkzeug.utils import secure_filename

from db import query_one

ALLOWED_POSTER_EXTS = {".jpg", ".jpeg", ".png", ".webp"}


def get_csrf_token():
    """Return or initialize the per-session CSRF token."""
    token = session.get("_csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        session["_csrf_token"] = token
    return token


def verify_csrf():
    """Verify CSRF token on state-changing HTTP methods."""
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        expected = session.get("_csrf_token", "")
        submitted = request.form.get("csrf_token") or request.headers.get("X-CSRF-Token", "")
        if not expected or not submitted or not hmac.compare_digest(expected, submitted):
            abort(403, description="Security validation failed (invalid or missing CSRF token).")


def _load_active_session_user():
    uid = session.get("user_id")
    if not uid:
        return None
    user = query_one("SELECT user_id, role, status FROM users WHERE user_id = %s", (uid,))
    if not user or (user.get("status") or "").lower() != "active":
        session.clear()
        return None
    if session.get("role") != user["role"]:
        session["role"] = user["role"]
    return user


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not _load_active_session_user():
            flash("Please sign in to continue.", "warning")
            return redirect(url_for("login", next=request.full_path))
        return fn(*args, **kwargs)
    return wrapper


def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        user = _load_active_session_user()
        if not user:
            flash("Please sign in with an administrator account.", "warning")
            return redirect(url_for("login", next=request.full_path))
        if user["role"] != "admin":
            flash("Administrator access is required.", "danger")
            return redirect(url_for("index"))
        return fn(*args, **kwargs)
    return wrapper


def _is_valid_image_bytes(header):
    """Verify magic bytes for JPEG, PNG, or WEBP."""
    if header.startswith(b"\xff\xd8\xff"):
        return True
    if header.startswith(b"\x89PNG\r\n\x1a\n"):
        return True
    if header[:4] == b"RIFF" and header[8:12] == b"WEBP":
        return True
    return False


def save_uploaded_image(file_storage, upload_root, url_prefix="/static/uploads/posters"):
    """Validate magic bytes and persist an uploaded image, returning its /static/... URL or None."""
    if not file_storage or not file_storage.filename:
        return None

    clean_name = secure_filename(file_storage.filename)
    _, ext = os.path.splitext(clean_name.lower())
    if ext not in ALLOWED_POSTER_EXTS:
        raise ValueError("Uploaded image must be JPG, JPEG, PNG, or WEBP.")

    header = file_storage.stream.read(16)
    file_storage.stream.seek(0)
    if not _is_valid_image_bytes(header):
        raise ValueError("Uploaded file is not a valid image.")

    os.makedirs(upload_root, exist_ok=True)
    unique_name = f"{uuid.uuid4().hex[:12]}{ext}"
    dest = os.path.join(upload_root, unique_name)
    file_storage.save(dest)
    prefix = url_prefix.rstrip("/")
    return f"{prefix}/{unique_name}"


def save_uploaded_poster(file_storage, upload_root):
    """Validate and save an uploaded movie poster, returning its /static/... URL or None."""
    return save_uploaded_image(file_storage, upload_root, "/static/uploads/posters")
