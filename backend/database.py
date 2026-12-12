"""SQLite persistence layer for AI Voice Studio users and per-user generation history."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
import threading

from config import get_db_path

DEFAULT_DB_PATH = get_db_path()


@dataclass(frozen=True)
class UserRecord:
    email: str
    name: str
    plan: str
    password_hash: str
    created_at: str
    last_login_at: str


@dataclass(frozen=True)
class HistoryEntry:
    id: str
    owner_email: str
    text: str
    voice: str
    lang: str
    speed: float
    filename: str
    duration_seconds: float
    sample_rate: int
    file_size_bytes: int
    generation_seconds: float
    chunks_count: int
    created_at: str


class HistoryDatabase:
    """Thread-safe SQLite store for user accounts and per-user generated audio history."""

    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = Path(db_path) if db_path is not None else get_db_path()
        self._lock = threading.Lock()
        self.initialize()

    def _connect(self) -> sqlite3.Connection:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def initialize(self) -> None:
        """Create tables and safely migrate older schemas without losing data."""
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    email TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    plan TEXT NOT NULL DEFAULT 'free',
                    password_hash TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    last_login_at TEXT NOT NULL
                )
                """
            )
            user_columns = {
                str(row["name"])
                for row in conn.execute("PRAGMA table_info(users)").fetchall()
            }
            if "password_hash" not in user_columns:
                conn.execute(
                    "ALTER TABLE users ADD COLUMN password_hash TEXT NOT NULL DEFAULT ''"
                )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS generations (
                    id TEXT PRIMARY KEY,
                    owner_email TEXT NOT NULL DEFAULT '',
                    text TEXT NOT NULL,
                    voice TEXT NOT NULL,
                    lang TEXT NOT NULL,
                    speed REAL NOT NULL,
                    filename TEXT NOT NULL,
                    duration_seconds REAL NOT NULL,
                    sample_rate INTEGER NOT NULL,
                    file_size_bytes INTEGER NOT NULL,
                    generation_seconds REAL NOT NULL,
                    chunks_count INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL
                )
                """
            )
            # Safe migration for pre-multi-user databases
            columns = {
                str(row["name"])
                for row in conn.execute("PRAGMA table_info(generations)").fetchall()
            }
            if "owner_email" not in columns:
                conn.execute(
                    "ALTER TABLE generations ADD COLUMN owner_email TEXT NOT NULL DEFAULT ''"
                )

            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_generations_created_at
                ON generations (created_at DESC)
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_generations_owner_created
                ON generations (owner_email, created_at DESC)
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_generations_filename
                ON generations (filename)
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS usage_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    owner_email TEXT NOT NULL,
                    chars_used INTEGER NOT NULL,
                    usage_date TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_usage_owner_date
                ON usage_logs (owner_email, usage_date)
                """
            )

    @staticmethod
    def _row_to_user(row: sqlite3.Row) -> UserRecord:
        return UserRecord(
            email=str(row["email"]),
            name=str(row["name"]),
            plan=str(row["plan"]),
            password_hash=str(row["password_hash"]),
            created_at=str(row["created_at"]),
            last_login_at=str(row["last_login_at"]),
        )

    @staticmethod
    def _row_to_entry(row: sqlite3.Row) -> HistoryEntry:
        return HistoryEntry(
            id=str(row["id"]),
            owner_email=str(row["owner_email"]),
            text=str(row["text"]),
            voice=str(row["voice"]),
            lang=str(row["lang"]),
            speed=float(row["speed"]),
            filename=str(row["filename"]),
            duration_seconds=float(row["duration_seconds"]),
            sample_rate=int(row["sample_rate"]),
            file_size_bytes=int(row["file_size_bytes"]),
            generation_seconds=float(row["generation_seconds"]),
            chunks_count=int(row["chunks_count"]),
            created_at=str(row["created_at"]),
        )

    def upsert_user(self, email: str, name: str, default_plan: str = "free") -> UserRecord:
        """Create a user on first sign-in or update their name and last_login_at."""
        normalized_email = email.strip().lower()
        clean_name = name.strip() or normalized_email.split("@")[0]
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._lock, self._connect() as conn:
            existing = conn.execute(
                "SELECT * FROM users WHERE email = ?",
                (normalized_email,),
            ).fetchone()
            if existing is None:
                conn.execute(
                    """
                    INSERT INTO users (email, name, plan, password_hash, created_at, last_login_at)
                    VALUES (?, ?, ?, '', ?, ?)
                    """,
                    (normalized_email, clean_name, default_plan, now_iso, now_iso),
                )
            else:
                conn.execute(
                    """
                    UPDATE users
                    SET name = ?, last_login_at = ?
                    WHERE email = ?
                    """,
                    (clean_name, now_iso, normalized_email),
                )
            row = conn.execute(
                "SELECT * FROM users WHERE email = ?",
                (normalized_email,),
            ).fetchone()
        assert row is not None
        return self._row_to_user(row)

    def create_email_user(
        self,
        email: str,
        name: str,
        password_hash: str,
        default_plan: str = "free",
    ) -> UserRecord | None:
        """Create a new email+password user; returns None if email already exists."""
        normalized_email = email.strip().lower()
        clean_name = name.strip() or normalized_email.split("@")[0]
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._lock, self._connect() as conn:
            existing = conn.execute(
                "SELECT email FROM users WHERE email = ?",
                (normalized_email,),
            ).fetchone()
            if existing is not None:
                return None
            conn.execute(
                """
                INSERT INTO users (email, name, plan, password_hash, created_at, last_login_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (normalized_email, clean_name, default_plan, password_hash, now_iso, now_iso),
            )
            row = conn.execute(
                "SELECT * FROM users WHERE email = ?",
                (normalized_email,),
            ).fetchone()
        return self._row_to_user(row) if row is not None else None

    def touch_user_login(self, email: str) -> None:
        normalized_email = email.strip().lower()
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._lock, self._connect() as conn:
            conn.execute(
                "UPDATE users SET last_login_at = ? WHERE email = ?",
                (now_iso, normalized_email),
            )

    def set_user_plan(self, email: str, plan: str) -> None:
        normalized_email = email.strip().lower()
        clean_plan = plan.strip().lower() or "free"
        with self._lock, self._connect() as conn:
            conn.execute(
                "UPDATE users SET plan = ? WHERE email = ?",
                (clean_plan, normalized_email),
            )

    def record_usage(
        self,
        owner_email: str,
        chars_used: int,
        usage_date: str | None = None,
    ) -> None:
        """Append immutable daily character usage so deleting clips cannot bypass quotas."""
        normalized_owner = owner_email.strip().lower()
        if not normalized_owner or chars_used <= 0:
            return
        now = datetime.now(timezone.utc)
        day_str = usage_date or now.strftime("%Y-%m-%d")
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO usage_logs (owner_email, chars_used, usage_date, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (normalized_owner, int(chars_used), day_str, now.isoformat()),
            )

    def get_daily_usage(
        self,
        owner_email: str,
        usage_date: str | None = None,
    ) -> int:
        normalized_owner = owner_email.strip().lower()
        if not normalized_owner:
            return 0
        day_str = usage_date or datetime.now(timezone.utc).strftime("%Y-%m-%d")
        with self._lock, self._connect() as conn:
            row = conn.execute(
                """
                SELECT COALESCE(SUM(chars_used), 0) AS total
                FROM usage_logs
                WHERE owner_email = ? AND usage_date = ?
                """,
                (normalized_owner, day_str),
            ).fetchone()
        return int(row["total"]) if row is not None else 0

    def get_user(self, email: str) -> UserRecord | None:
        normalized_email = email.strip().lower()
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM users WHERE email = ?",
                (normalized_email,),
            ).fetchone()
        return self._row_to_user(row) if row is not None else None

    def add_entry(
        self,
        *,
        entry_id: str,
        text: str,
        voice: str,
        lang: str,
        speed: float,
        filename: str,
        duration_seconds: float,
        sample_rate: int,
        file_size_bytes: int,
        generation_seconds: float,
        chunks_count: int = 1,
        owner_email: str = "",
        created_at: str | None = None,
    ) -> HistoryEntry:
        normalized_owner = owner_email.strip().lower()
        timestamp = created_at or datetime.now(timezone.utc).isoformat()
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO generations (
                    id, owner_email, text, voice, lang, speed, filename,
                    duration_seconds, sample_rate, file_size_bytes,
                    generation_seconds, chunks_count, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    entry_id,
                    normalized_owner,
                    text,
                    voice,
                    lang,
                    float(speed),
                    filename,
                    float(duration_seconds),
                    int(sample_rate),
                    int(file_size_bytes),
                    float(generation_seconds),
                    int(chunks_count),
                    timestamp,
                ),
            )
        return HistoryEntry(
            id=entry_id,
            owner_email=normalized_owner,
            text=text,
            voice=voice,
            lang=lang,
            speed=float(speed),
            filename=filename,
            duration_seconds=float(duration_seconds),
            sample_rate=int(sample_rate),
            file_size_bytes=int(file_size_bytes),
            generation_seconds=float(generation_seconds),
            chunks_count=int(chunks_count),
            created_at=timestamp,
        )

    def list_entries(
        self,
        limit: int = 100,
        owner_email: str | None = None,
    ) -> list[HistoryEntry]:
        safe_limit = max(1, min(int(limit), 500))
        with self._lock, self._connect() as conn:
            if owner_email is not None:
                rows = conn.execute(
                    """
                    SELECT * FROM generations
                    WHERE owner_email = ?
                    ORDER BY created_at DESC, rowid DESC
                    LIMIT ?
                    """,
                    (owner_email.strip().lower(), safe_limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT * FROM generations
                    ORDER BY created_at DESC, rowid DESC
                    LIMIT ?
                    """,
                    (safe_limit,),
                ).fetchall()
        return [self._row_to_entry(row) for row in rows]

    def get_entry(
        self,
        entry_id: str,
        owner_email: str | None = None,
    ) -> HistoryEntry | None:
        with self._lock, self._connect() as conn:
            if owner_email is not None:
                row = conn.execute(
                    "SELECT * FROM generations WHERE id = ? AND owner_email = ?",
                    (entry_id, owner_email.strip().lower()),
                ).fetchone()
            else:
                row = conn.execute(
                    "SELECT * FROM generations WHERE id = ?",
                    (entry_id,),
                ).fetchone()
        return self._row_to_entry(row) if row is not None else None

    def get_entry_by_filename(self, filename: str) -> HistoryEntry | None:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM generations WHERE filename = ? LIMIT 1",
                (filename,),
            ).fetchone()
        return self._row_to_entry(row) if row is not None else None

    def delete_entry(
        self,
        entry_id: str,
        owner_email: str | None = None,
    ) -> HistoryEntry | None:
        """Delete a generation row by ID (scoped to owner_email when provided)."""
        with self._lock, self._connect() as conn:
            if owner_email is not None:
                normalized_owner = owner_email.strip().lower()
                row = conn.execute(
                    "SELECT * FROM generations WHERE id = ? AND owner_email = ?",
                    (entry_id, normalized_owner),
                ).fetchone()
                if row is None:
                    return None
                conn.execute(
                    "DELETE FROM generations WHERE id = ? AND owner_email = ?",
                    (entry_id, normalized_owner),
                )
            else:
                row = conn.execute(
                    "SELECT * FROM generations WHERE id = ?",
                    (entry_id,),
                ).fetchone()
                if row is None:
                    return None
                conn.execute("DELETE FROM generations WHERE id = ?", (entry_id,))
        return self._row_to_entry(row)

    def prune_oldest(
        self,
        max_items: int,
        owner_email: str | None = None,
    ) -> list[HistoryEntry]:
        """Keep at most max_items newest entries; delete and return any pruned entries."""
        if max_items <= 0:
            return []
        with self._lock, self._connect() as conn:
            if owner_email is not None:
                stale_rows = conn.execute(
                    """
                    SELECT * FROM generations
                    WHERE owner_email = ?
                    ORDER BY created_at DESC, rowid DESC
                    LIMIT -1 OFFSET ?
                    """,
                    (owner_email.strip().lower(), int(max_items)),
                ).fetchall()
            else:
                stale_rows = conn.execute(
                    """
                    SELECT * FROM generations
                    ORDER BY created_at DESC, rowid DESC
                    LIMIT -1 OFFSET ?
                    """,
                    (int(max_items),),
                ).fetchall()
            if not stale_rows:
                return []
            stale_ids = [(str(row["id"]),) for row in stale_rows]
            conn.executemany("DELETE FROM generations WHERE id = ?", stale_ids)
        return [self._row_to_entry(row) for row in stale_rows]
