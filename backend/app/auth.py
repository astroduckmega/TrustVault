import hashlib
import secrets
import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from typing import Any

import psycopg
import pyotp
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Cookie, Depends, HTTPException, Request, Response

from app.config import get_settings
from app.db import get_db_tx

SESSION_COOKIE_NAME = "tv_session"
_ph = PasswordHasher()

# Thread-safe in-memory sliding window rate limiter for login attempts
_rate_lock = threading.Lock()
_login_failures: dict[str, deque[float]] = defaultdict(deque)
LOGIN_WINDOW_SECONDS = 60
LOGIN_MAX_FAILURES = 5


def hash_password(password: str) -> str:
    return _ph.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _ph.verify(password_hash, password)
    except VerifyMismatchError:
        return False


def hash_token(token: str) -> bytes:
    return hashlib.sha256(token.encode("utf-8")).digest()


def verify_totp(secret: str | None, code: str | None) -> bool:
    if not secret or not code:
        return False
    totp = pyotp.TOTP(secret)
    return totp.verify(code.strip(), valid_window=1)


def check_login_rate_limit(key: str) -> None:
    now = time.monotonic()
    with _rate_lock:
        q = _login_failures[key]
        while q and now - q[0] > LOGIN_WINDOW_SECONDS:
            q.popleft()
        if len(q) >= LOGIN_MAX_FAILURES:
            raise HTTPException(status_code=429, detail="Too many login attempts. Please try again later.")


def record_login_failure(key: str) -> None:
    now = time.monotonic()
    with _rate_lock:
        q = _login_failures[key]
        while q and now - q[0] > LOGIN_WINDOW_SECONDS:
            q.popleft()
        q.append(now)


def clear_login_failures(key: str) -> None:
    with _rate_lock:
        _login_failures.pop(key, None)


def create_session(
    conn: psycopg.Connection,
    user: dict[str, Any],
    totp_verified: bool = True,
) -> tuple[str, datetime]:
    settings = get_settings()
    token = secrets.token_urlsafe(32)
    token_hash = hash_token(token)
    ttl_hours = settings.admin_session_ttl_hours if user["is_admin"] else settings.session_ttl_hours
    expires_at = datetime.now(timezone.utc) + timedelta(hours=ttl_hours)

    conn.execute(
        """
        INSERT INTO sessions (token_hash, user_id, totp_verified, expires_at)
        VALUES (%s, %s, %s, %s)
        """,
        (token_hash, user["id"], totp_verified, expires_at),
    )
    return token, expires_at


def set_session_cookie(response: Response, token: str, expires_at: datetime) -> None:
    settings = get_settings()
    max_age = max(1, int((expires_at - datetime.now(timezone.utc)).total_seconds()))
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        max_age=max_age,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="strict",
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    settings = get_settings()
    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="strict",
        path="/",
    )


def verify_origin(request: Request) -> None:
    """Enforce matching Origin header on state-changing requests."""
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return
    settings = get_settings()
    origin = request.headers.get("origin")
    allowed = settings.app_origin.rstrip("/")
    if not origin or origin.rstrip("/") != allowed:
        raise HTTPException(status_code=403, detail="Origin mismatch")


def _lookup_session(
    conn: psycopg.Connection,
    tv_session: str | None,
) -> dict[str, Any] | None:
    if not tv_session:
        return None
    token_hash = hash_token(tv_session)
    row = conn.execute(
        """
        SELECT u.id, u.email, u.is_admin, u.totp_secret, s.totp_verified, s.expires_at, s.token_hash
        FROM sessions s
        JOIN users u ON u.id = s.user_id
        WHERE s.token_hash = %s AND s.expires_at > now()
        """,
        (token_hash,),
    ).fetchone()
    return row


def get_current_user(
    request: Request,
    tv_session: str | None = Cookie(default=None),
    conn: psycopg.Connection = Depends(get_db_tx),
) -> dict[str, Any]:
    verify_origin(request)
    row = _lookup_session(conn, tv_session)
    if not row:
        raise HTTPException(status_code=401, detail="Not authenticated")
    if row["is_admin"] and not row["totp_verified"]:
        raise HTTPException(status_code=401, detail="Admin TOTP verification required")
    return row


def get_pending_totp_user(
    request: Request,
    tv_session: str | None = Cookie(default=None),
    conn: psycopg.Connection = Depends(get_db_tx),
) -> dict[str, Any]:
    """Allow pending-TOTP sessions only on /auth/totp and /auth/logout."""
    verify_origin(request)
    row = _lookup_session(conn, tv_session)
    if not row:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return row
