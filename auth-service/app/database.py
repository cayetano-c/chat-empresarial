"""Acceso a la base de datos SQLite: usuarios, sesiones y registro de uso."""
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta

from .clock import to_iso

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    username        TEXT PRIMARY KEY,
    display_name    TEXT NOT NULL,
    password_hash   TEXT NOT NULL,
    failed_attempts INTEGER NOT NULL DEFAULT 0,
    locked_until    TEXT,
    created_at      TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    id            TEXT PRIMARY KEY,
    username      TEXT NOT NULL REFERENCES users(username),
    started_at    TEXT NOT NULL,
    last_activity TEXT NOT NULL,
    expires_at    TEXT NOT NULL,
    ended_at      TEXT
);
CREATE TABLE IF NOT EXISTS usage_log (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    username   TEXT,
    action     TEXT NOT NULL,
    success    INTEGER NOT NULL,
    ip         TEXT,
    detail     TEXT,
    created_at TEXT NOT NULL
);
"""


class Database:
    def __init__(self, path: str):
        self.path = path
        with self._conn() as conn:
            conn.executescript(SCHEMA)

    @contextmanager
    def _conn(self):
        conn = sqlite3.connect(self.path, timeout=10)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    # ---------- usuarios ----------
    def create_user(self, username: str, display_name: str, password_hash: str, now: datetime = None):
        from .clock import utcnow
        with self._conn() as conn:
            conn.execute(
                "INSERT INTO users (username, display_name, password_hash, created_at) VALUES (?, ?, ?, ?)",
                (username, display_name, password_hash, to_iso(now or utcnow())),
            )

    def get_user(self, username: str):
        with self._conn() as conn:
            return conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()

    def user_exists(self, username: str) -> bool:
        return self.get_user(username) is not None

    def register_failed_attempt(self, username: str, max_attempts: int, lock_minutes: int, now: datetime) -> bool:
        """Suma un intento fallido. Si llega al máximo, bloquea la cuenta y devuelve True."""
        with self._conn() as conn:
            row = conn.execute("SELECT failed_attempts FROM users WHERE username = ?", (username,)).fetchone()
            if row is None:
                return False
            attempts = row["failed_attempts"] + 1
            if attempts >= max_attempts:
                locked_until = to_iso(now + timedelta(minutes=lock_minutes))
                conn.execute(
                    "UPDATE users SET failed_attempts = 0, locked_until = ? WHERE username = ?",
                    (locked_until, username),
                )
                return True
            conn.execute("UPDATE users SET failed_attempts = ? WHERE username = ?", (attempts, username))
            return False

    def reset_failed_attempts(self, username: str):
        with self._conn() as conn:
            conn.execute(
                "UPDATE users SET failed_attempts = 0, locked_until = NULL WHERE username = ?", (username,)
            )

    # ---------- sesiones ----------
    def create_session(self, session_id: str, username: str, now: datetime, expires_at: datetime):
        with self._conn() as conn:
            conn.execute(
                "INSERT INTO sessions (id, username, started_at, last_activity, expires_at) VALUES (?, ?, ?, ?, ?)",
                (session_id, username, to_iso(now), to_iso(now), to_iso(expires_at)),
            )

    def get_session(self, session_id: str):
        with self._conn() as conn:
            return conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()

    def touch_session(self, session_id: str, now: datetime):
        with self._conn() as conn:
            conn.execute("UPDATE sessions SET last_activity = ? WHERE id = ?", (to_iso(now), session_id))

    def end_session(self, session_id: str, ended_at: datetime):
        with self._conn() as conn:
            conn.execute("UPDATE sessions SET ended_at = ? WHERE id = ?", (to_iso(ended_at), session_id))

    # ---------- registro de uso (RF-05) ----------
    def log_action(self, username, action: str, success: bool, ip: str, detail: str, now: datetime):
        with self._conn() as conn:
            conn.execute(
                "INSERT INTO usage_log (username, action, success, ip, detail, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (username, action, 1 if success else 0, ip, detail, to_iso(now)),
            )
