"""SQLite persistence layer for AI Voice Studio generation history."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
import threading

from config import get_db_path

DEFAULT_DB_PATH = get_db_path()


@dataclass(frozen=True)
class HistoryEntry:
    id: str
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
    """Thread-safe local SQLite store for generated audio history."""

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
        """Create the generations table if it does not exist yet."""
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS generations (
                    id TEXT PRIMARY KEY,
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
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_generations_created_at
                ON generations (created_at DESC)
                """
            )

    @staticmethod
    def _row_to_entry(row: sqlite3.Row) -> HistoryEntry:
        return HistoryEntry(
            id=str(row["id"]),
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
        created_at: str | None = None,
    ) -> HistoryEntry:
        timestamp = created_at or datetime.now(timezone.utc).isoformat()
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO generations (
                    id, text, voice, lang, speed, filename,
                    duration_seconds, sample_rate, file_size_bytes,
                    generation_seconds, chunks_count, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    entry_id,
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

    def list_entries(self, limit: int = 100) -> list[HistoryEntry]:
        safe_limit = max(1, min(int(limit), 500))
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM generations
                ORDER BY created_at DESC, rowid DESC
                LIMIT ?
                """,
                (safe_limit,),
            ).fetchall()
        return [self._row_to_entry(row) for row in rows]

    def get_entry(self, entry_id: str) -> HistoryEntry | None:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM generations WHERE id = ?",
                (entry_id,),
            ).fetchone()
        return self._row_to_entry(row) if row is not None else None

    def delete_entry(self, entry_id: str) -> HistoryEntry | None:
        """Delete a generation row by ID and return the deleted entry (or None)."""
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM generations WHERE id = ?",
                (entry_id,),
            ).fetchone()
            if row is None:
                return None
            conn.execute("DELETE FROM generations WHERE id = ?", (entry_id,))
        return self._row_to_entry(row)

    def prune_oldest(self, max_items: int) -> list[HistoryEntry]:
        """Keep at most max_items newest entries; delete and return any pruned entries."""
        if max_items <= 0:
            return []
        with self._lock, self._connect() as conn:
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
