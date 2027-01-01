import sqlite3

from pathlib import Path
from contextlib import contextmanager


DB_PATH = Path(__file__).resolve().parent / "poshika.db"


@contextmanager
def get_db():

    conn = sqlite3.connect(DB_PATH)

    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")

    try:
        with conn:
            yield conn

    finally:
        conn.close()


def init_db():

    with get_db() as conn:

        conn.executescript("""

            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                email TEXT NOT NULL COLLATE NOCASE UNIQUE,
                password_hash TEXT NOT NULL,
                email_verified INTEGER NOT NULL DEFAULT 0,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS sessions (
                session_hash TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                expires_at INTEGER NOT NULL,

                FOREIGN KEY (user_id)
                    REFERENCES users(id)
                    ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_sessions_user
            ON sessions(user_id);

            CREATE TABLE IF NOT EXISTS user_profiles (
                user_id INTEGER PRIMARY KEY,
                profile_json TEXT NOT NULL,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP,

                FOREIGN KEY (user_id)
                    REFERENCES users(id)
                    ON DELETE CASCADE
            );

            -- Meal Plan History

            CREATE TABLE IF NOT EXISTS meal_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                created TEXT NOT NULL,
                payload TEXT NOT NULL,

                FOREIGN KEY (user_id)
                    REFERENCES users(id)
                    ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS intake (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                day TEXT NOT NULL, food_id TEXT NOT NULL, name TEXT NOT NULL,
                grams REAL NOT NULL CHECK(grams > 0), nutrients TEXT NOT NULL,
                snapshot TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS intake_owner_day ON intake(user_id, day);

            CREATE INDEX IF NOT EXISTS history_owner
            ON meal_history(user_id, id);

            -- Authenticated chatbot context. One row per user keeps memory
            -- durable across workers and restarts without sharing context.
            CREATE TABLE IF NOT EXISTS chat_memory (
                user_id INTEGER PRIMARY KEY,
                payload TEXT NOT NULL,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,

                FOREIGN KEY (user_id)
                    REFERENCES users(id)
                    ON DELETE CASCADE
            );

        """)

        # Upgrade existing user accounts safely.

        columns = {
            row["name"]
            for row in conn.execute(
                "PRAGMA table_info(users)"
            )
        }

        if "email_verified" not in columns:

            conn.execute("""
                ALTER TABLE users
                ADD COLUMN email_verified
                INTEGER NOT NULL DEFAULT 0
            """)

        # Email verification OTP storage.

        conn.execute("""

            CREATE TABLE IF NOT EXISTS email_verifications (
                user_id INTEGER PRIMARY KEY,
                code_hash TEXT NOT NULL,
                expires_at INTEGER NOT NULL,
                attempts_remaining INTEGER NOT NULL DEFAULT 5,
                last_sent_at INTEGER NOT NULL,
                send_window_started_at INTEGER NOT NULL,
                send_count INTEGER NOT NULL DEFAULT 1,

                FOREIGN KEY (user_id)
                    REFERENCES users(id)
                    ON DELETE CASCADE
            )

        """)

        # Password reset OTP storage.

        conn.execute("""

            CREATE TABLE IF NOT EXISTS password_resets (
                user_id INTEGER PRIMARY KEY,
                code_hash TEXT NOT NULL,
                expires_at INTEGER NOT NULL,
                attempts_remaining INTEGER NOT NULL DEFAULT 5,
                last_sent_at INTEGER NOT NULL,
                send_window_started_at INTEGER NOT NULL,
                send_count INTEGER NOT NULL DEFAULT 1,

                FOREIGN KEY (user_id)
                    REFERENCES users(id)
                    ON DELETE CASCADE
            )

        """)

        # Authentication rate limit storage.

        conn.execute("""

            CREATE TABLE IF NOT EXISTS auth_rate_limits (
                rate_key TEXT PRIMARY KEY,
                request_count INTEGER NOT NULL,
                expires_at INTEGER NOT NULL
            )

        """)
