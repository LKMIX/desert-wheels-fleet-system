"""Security utilities: key management, PII encryption, CSRF, RBAC, and rate limiting."""
import os
import secrets
import time
from functools import wraps

from cryptography.fernet import Fernet
from flask import abort, current_app, redirect, request, session, url_for

from db import get_db

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Per-(IP, username) failed login timestamps; pruned automatically on check
FAILED_LOGINS: dict[tuple[str | None, str], list[float]] = {}
LOCKOUT_WINDOW_SECONDS = 300
MAX_LOGIN_ATTEMPTS = 5


def load_or_create_secret(filename: str, generator) -> bytes:
    """Load a local secret key from disk, generating it on first run."""
    path = os.path.join(BASE_DIR, filename)
    if not os.path.exists(path):
        with open(path, "wb") as handle:
            handle.write(generator())
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
    with open(path, "rb") as handle:
        return handle.read()


cipher = Fernet(load_or_create_secret(".data_key", Fernet.generate_key))


def encrypt_pii(plaintext: str) -> bytes:
    """Encrypt sensitive customer identifiers (Emirates ID, passport, licence)."""
    return cipher.encrypt(plaintext.encode("utf-8"))


def decrypt_pii(ciphertext: bytes) -> str:
    """Decrypt sensitive customer identifiers for authorised manager viewing."""
    return cipher.decrypt(ciphertext).decode("utf-8")


def prune_login_failures(now: float) -> None:
    """Remove expired lockout buckets to keep memory bounded."""
    expired = [k for k, times in FAILED_LOGINS.items() if not any(now - t < LOCKOUT_WINDOW_SECONDS for t in times)]
    for key in expired:
        FAILED_LOGINS.pop(key, None)


def is_rate_limited(remote_addr: str | None, username: str) -> bool:
    """Return True if (remote_addr, username) has reached the failed login threshold."""
    now = time.time()
    prune_login_failures(now)
    key = (remote_addr, username)
    recent = [t for t in FAILED_LOGINS.get(key, []) if now - t < LOCKOUT_WINDOW_SECONDS]
    FAILED_LOGINS[key] = recent
    return len(recent) >= MAX_LOGIN_ATTEMPTS


def record_login_failure(remote_addr: str | None, username: str) -> None:
    key = (remote_addr, username)
    FAILED_LOGINS.setdefault(key, []).append(time.time())


def clear_login_failures(remote_addr: str | None, username: str) -> None:
    FAILED_LOGINS.pop((remote_addr, username), None)


def can_access_vehicle(vehicle_id: int | str) -> bool:
    """Managers can access every vehicle; branch staff only their assigned branch."""
    vehicle = get_db().execute("SELECT branch FROM vehicles WHERE id = ?", (vehicle_id,)).fetchone()
    return bool(vehicle) and session.get("branch") in (None, vehicle["branch"])


def guard_booking(booking_id: int) -> None:
    """Abort with 403 if the booking does not exist or belongs to another branch."""
    booking = get_db().execute("SELECT vehicle_id FROM bookings WHERE id = ?", (booking_id,)).fetchone()
    if not booking or not can_access_vehicle(booking["vehicle_id"]):
        abort(403)


def verify_csrf() -> None:
    """Ensure every session has a CSRF token and validate it on all POST requests."""
    session.setdefault("csrf", secrets.token_hex(16))
    if request.method == "POST" and request.form.get("csrf") != session["csrf"]:
        abort(400)


def apply_security_headers(response):
    """Attach defence-in-depth HTTP headers to every response."""
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'"
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "same-origin"
    response.headers["Cache-Control"] = "no-store"
    return response


def login_required(role: str | None = None):
    """Decorator enforcing active-user authentication and optional role-based access."""
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            user = get_db().execute(
                "SELECT role, branch FROM users WHERE username = ? AND active = 1",
                (session.get("user"),),
            ).fetchone()
            if not user:
                session.clear()
                return redirect(url_for("auth.login"))
            session.update(role=user["role"], branch=user["branch"])
            if role and session["role"] != role:
                abort(403)
            return view(*args, **kwargs)
        return wrapped
    return decorator
