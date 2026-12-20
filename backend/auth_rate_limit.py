import os
import hmac
import hashlib
import time

from pathlib import Path
from dotenv import load_dotenv
from database import get_db


load_dotenv(
    Path(__file__).resolve().parent / ".env"
)


def allow_request(
    scope: str,
    identifier: str,
    limit: int,
    window_seconds: int
) -> bool:

    secret = os.getenv("EMAIL_OTP_SECRET", "")

    if not secret:
        raise RuntimeError(
            "Rate limit secret is not configured."
        )

    rate_key = hmac.new(
        secret.encode(),
        f"rate-limit:{scope}:{identifier}".encode(),
        hashlib.sha256
    ).hexdigest()

    now = int(time.time())

    with get_db() as conn:

        conn.execute("BEGIN IMMEDIATE")

        conn.execute("""
            DELETE FROM auth_rate_limits
            WHERE expires_at <= ?
        """, (now,))

        record = conn.execute("""
            SELECT request_count, expires_at
            FROM auth_rate_limits
            WHERE rate_key = ?
        """, (rate_key,)).fetchone()

        if record:

            if record["request_count"] >= limit:
                return False

            conn.execute("""
                UPDATE auth_rate_limits
                SET request_count = request_count + 1
                WHERE rate_key = ?
            """, (rate_key,))

        else:

            conn.execute("""
                INSERT INTO auth_rate_limits (
                    rate_key,
                    request_count,
                    expires_at
                )
                VALUES (?, ?, ?)
            """, (
                rate_key,
                1,
                now + window_seconds
            ))

        return True