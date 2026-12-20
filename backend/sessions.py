import secrets
import hashlib
import time
import os

from fastapi import Request, HTTPException
from database import get_db

COOKIE_NAME = "poshika_session"
SESSION_DURATION = 8 * 60 * 60

SECURE_COOKIE = os.getenv(
    "POSHIKA_SECURE_COOKIE", "false"
).lower() == "true"


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_session(user_id: int) -> str:

    token = secrets.token_urlsafe(32)
    session_hash = hash_token(token)
    expires_at = int(time.time()) + SESSION_DURATION

    with get_db() as conn:
        conn.execute(
            "DELETE FROM sessions WHERE expires_at <= ?",
            (int(time.time()),)
        )

        conn.execute("""
            INSERT INTO sessions
            (session_hash, user_id, expires_at)
            VALUES (?, ?, ?)
        """, (session_hash, user_id, expires_at))

    return token


def get_current_user(request: Request):

    token = request.cookies.get(COOKIE_NAME)

    if not token:
        raise HTTPException(
            status_code=401,
            detail="Authentication required"
        )

    with get_db() as conn:
        user = conn.execute("""
            SELECT users.id, users.full_name, users.email
            FROM sessions
            JOIN users ON sessions.user_id = users.id
            WHERE sessions.session_hash = ?
            AND sessions.expires_at > ?
            AND users.email_verified = 1
        """, (
            hash_token(token),
            int(time.time())
        )).fetchone()

    if user is None:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired session"
        )

    return dict(user)


def delete_session(token: str):

    with get_db() as conn:
        conn.execute("""
            DELETE FROM sessions
            WHERE session_hash = ?
        """, (hash_token(token),))