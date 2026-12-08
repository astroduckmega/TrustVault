from typing import Any

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from app import audit, auth
from app.db import get_db_tx

router = APIRouter(prefix="/auth", tags=["auth"])


class SignupRequest(BaseModel):
    email: str
    password: str = Field(min_length=12, max_length=256)


class LoginRequest(BaseModel):
    email: str
    password: str


def _normalize_email(email: str) -> str:
    cleaned = email.strip().lower()
    if "@" not in cleaned or "." not in cleaned.split("@")[-1]:
        raise HTTPException(status_code=422, detail="Invalid email address")
    return cleaned


@router.post("/signup", status_code=201)
def signup(
    body: SignupRequest,
    request: Request,
    response: Response,
    conn: psycopg.Connection = Depends(get_db_tx),
) -> dict[str, Any]:
    auth.verify_origin(request)
    email = _normalize_email(body.email)
    existing = conn.execute("SELECT id FROM users WHERE email = %s", (email,)).fetchone()
    if existing:
        raise HTTPException(status_code=422, detail="An account with this email already exists")

    pw_hash = auth.hash_password(body.password)
    user = conn.execute(
        """
        INSERT INTO users (email, password_hash)
        VALUES (%s, %s)
        RETURNING id, email
        """,
        (email, pw_hash),
    ).fetchone()

    audit.record(conn, user["id"], "signup", detail={"email": email})
    token, expires_at = auth.create_session(conn, user)
    auth.set_session_cookie(response, token, expires_at)

    return {"user": {"id": str(user["id"]), "email": user["email"]}}


@router.post("/login")
def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    conn: psycopg.Connection = Depends(get_db_tx),
) -> dict[str, Any]:
    auth.verify_origin(request)
    email = body.email.strip().lower()
    client_ip = request.client.host if request.client else "unknown"

    auth.check_login_rate_limit(f"ip:{client_ip}")
    auth.check_login_rate_limit(f"email:{email}")

    user = conn.execute(
        "SELECT id, email, password_hash FROM users WHERE email = %s",
        (email,),
    ).fetchone()

    if not user or not auth.verify_password(user["password_hash"], body.password):
        auth.record_login_failure(f"ip:{client_ip}")
        auth.record_login_failure(f"email:{email}")
        audit.record_isolated(
            user["id"] if user else None,
            "login_failed",
            detail={"email": email, "ip": client_ip},
        )
        raise HTTPException(status_code=401, detail="Invalid email or password")

    auth.clear_login_failures(f"ip:{client_ip}")
    auth.clear_login_failures(f"email:{email}")

    audit.record(conn, user["id"], "login", detail={"email": email})
    token, expires_at = auth.create_session(conn, user)
    auth.set_session_cookie(response, token, expires_at)

    return {"user": {"id": str(user["id"]), "email": user["email"]}}


@router.post("/logout")
def logout(
    response: Response,
    user: dict[str, Any] = Depends(auth.get_current_user),
    conn: psycopg.Connection = Depends(get_db_tx),
) -> dict[str, str]:
    conn.execute("DELETE FROM sessions WHERE token_hash = %s", (user["token_hash"],))
    audit.record(conn, user["id"], "logout", detail={"email": user["email"]})
    auth.clear_session_cookie(response)
    return {"status": "logged_out"}


@router.get("/me")
def me(user: dict[str, Any] = Depends(auth.get_current_user)) -> dict[str, Any]:
    return {"id": str(user["id"]), "email": user["email"]}
