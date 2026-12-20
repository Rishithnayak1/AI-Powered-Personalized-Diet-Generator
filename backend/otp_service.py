import os
import hmac
import hashlib
import secrets
import time

from pathlib import Path
from dotenv import load_dotenv
from fastapi import HTTPException
from database import get_db


load_dotenv(
    Path(__file__).resolve().parent / ".env"
)

OTP_VALIDITY = 600
RESEND_COOLDOWN = 60
MAX_ATTEMPTS = 5
MAX_SENDS_PER_HOUR = 3


def hash_otp(user_id: int, code: str) -> str:

    secret = os.getenv("EMAIL_OTP_SECRET", "")

    if not secret:
        raise RuntimeError(
            "OTP secret is not configured."
        )

    message = f"email-verification:{user_id}:{code}"

    return hmac.new(
        secret.encode(),
        message.encode(),
        hashlib.sha256
    ).hexdigest()


def generate_otp(user_id: int) -> str:

    now = int(time.time())

    with get_db() as conn:

        conn.execute("BEGIN IMMEDIATE")

        user = conn.execute("""
            SELECT email_verified
            FROM users
            WHERE id = ?
        """, (user_id,)).fetchone()

        if user is None:
            raise HTTPException(
                status_code=404,
                detail="User not found."
            )

        if user["email_verified"]:
            raise HTTPException(
                status_code=409,
                detail="Email is already verified."
            )

        previous = conn.execute("""
            SELECT *
            FROM email_verifications
            WHERE user_id = ?
        """, (user_id,)).fetchone()

        window_start = now
        send_count = 1

        if previous:

            if now - previous["last_sent_at"] < RESEND_COOLDOWN:
                raise HTTPException(
                    status_code=429,
                    detail="Please wait before requesting another OTP."
                )

            if now - previous["send_window_started_at"] < 3600:

                if previous["send_count"] >= MAX_SENDS_PER_HOUR:
                    raise HTTPException(
                        status_code=429,
                        detail="OTP request limit reached. Try again later."
                    )

                window_start = previous["send_window_started_at"]
                send_count = previous["send_count"] + 1

        code = f"{secrets.randbelow(1000000):06d}"

        code_hash = hash_otp(user_id, code)

        conn.execute("""

            INSERT INTO email_verifications (
                user_id,
                code_hash,
                expires_at,
                attempts_remaining,
                last_sent_at,
                send_window_started_at,
                send_count
            )

            VALUES (?, ?, ?, ?, ?, ?, ?)

            ON CONFLICT(user_id)
            DO UPDATE SET
                code_hash = excluded.code_hash,
                expires_at = excluded.expires_at,
                attempts_remaining = excluded.attempts_remaining,
                last_sent_at = excluded.last_sent_at,
                send_window_started_at =
                    excluded.send_window_started_at,
                send_count = excluded.send_count

        """, (
            user_id,
            code_hash,
            now + OTP_VALIDITY,
            MAX_ATTEMPTS,
            now,
            window_start,
            send_count
        ))

    return code


def verify_otp(user_id: int, code: str) -> bool:

    now = int(time.time())

    with get_db() as conn:

        conn.execute("BEGIN IMMEDIATE")

        record = conn.execute("""
            SELECT *
            FROM email_verifications
            WHERE user_id = ?
        """, (user_id,)).fetchone()

        if record is None:
            return False

        if record["expires_at"] <= now:
            return False

        if record["attempts_remaining"] <= 0:
            return False

        valid = hmac.compare_digest(
            record["code_hash"],
            hash_otp(user_id, code)
        )

        if not valid:

            conn.execute("""
                UPDATE email_verifications
                SET attempts_remaining =
                    attempts_remaining - 1
                WHERE user_id = ?
            """, (user_id,))

            return False

        conn.execute("""
            UPDATE users
            SET email_verified = 1
            WHERE id = ?
        """, (user_id,))

        conn.execute("""
            DELETE FROM email_verifications
            WHERE user_id = ?
        """, (user_id,))

        return True