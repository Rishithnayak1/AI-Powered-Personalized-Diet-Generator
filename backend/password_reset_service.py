import os
import hmac
import hashlib
import secrets
import time

from pathlib import Path
from dotenv import load_dotenv
from database import get_db
from security import hash_password


load_dotenv(
    Path(__file__).resolve().parent / ".env"
)


RESET_VALIDITY = 600
RESEND_COOLDOWN = 60
MAX_ATTEMPTS = 5
MAX_SENDS_PER_HOUR = 3


def hash_reset_code(user_id: int, code: str) -> str:

    secret = os.getenv("EMAIL_OTP_SECRET", "")

    if not secret:
        raise RuntimeError(
            "Recovery secret is not configured."
        )

    message = f"password-reset:{user_id}:{code}"

    return hmac.new(
        secret.encode(),
        message.encode(),
        hashlib.sha256
    ).hexdigest()


def generate_reset_code(email: str):

    now = int(time.time())

    with get_db() as conn:

        conn.execute("BEGIN IMMEDIATE")

        account = conn.execute("""

            SELECT id, full_name, email
            FROM users
            WHERE email = ?
            AND email_verified = 1

        """, (email.strip().lower(),)).fetchone()

        if account is None:
            return None

        user_id = account["id"]

        previous = conn.execute("""

            SELECT *
            FROM password_resets
            WHERE user_id = ?

        """, (user_id,)).fetchone()

        window_start = now
        send_count = 1

        if previous:

            if now - previous["last_sent_at"] < RESEND_COOLDOWN:
                return None

            if now - previous["send_window_started_at"] < 3600:

                if previous["send_count"] >= MAX_SENDS_PER_HOUR:
                    return None

                window_start = previous["send_window_started_at"]
                send_count = previous["send_count"] + 1

        code = f"{secrets.randbelow(100000000):08d}"

        code_hash = hash_reset_code(
            user_id,
            code
        )

        conn.execute("""

            INSERT INTO password_resets (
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
            now + RESET_VALIDITY,
            MAX_ATTEMPTS,
            now,
            window_start,
            send_count
        ))

    return {
        "email": account["email"],
        "full_name": account["full_name"],
        "code": code
    }


def reset_password(
    email: str,
    code: str,
    new_password: str
):

    if not 8 <= len(new_password) <= 128:
        return None

    now = int(time.time())

    with get_db() as conn:

        conn.execute("BEGIN IMMEDIATE")

        account = conn.execute("""

            SELECT id, full_name, email
            FROM users
            WHERE email = ?
            AND email_verified = 1

        """, (email.strip().lower(),)).fetchone()

        if account is None:
            return None

        user_id = account["id"]

        record = conn.execute("""

            SELECT *
            FROM password_resets
            WHERE user_id = ?

        """, (user_id,)).fetchone()

        if record is None:
            return None

        if record["expires_at"] <= now:
            return None

        if record["attempts_remaining"] <= 0:
            return None

        valid = hmac.compare_digest(
            record["code_hash"],
            hash_reset_code(user_id, code)
        )

        if not valid:

            conn.execute("""

                UPDATE password_resets
                SET attempts_remaining =
                    attempts_remaining - 1
                WHERE user_id = ?

            """, (user_id,))

            return None

        new_hash = hash_password(new_password)

        conn.execute("""

            UPDATE users
            SET password_hash = ?
            WHERE id = ?

        """, (new_hash, user_id))

        # Invalidate the used recovery code.

        conn.execute("""

            DELETE FROM password_resets
            WHERE user_id = ?

        """, (user_id,))

        # Terminate all previous login sessions.

        conn.execute("""

            DELETE FROM sessions
            WHERE user_id = ?

        """, (user_id,))

        return dict(account)