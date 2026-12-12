"""Unit tests for backend/database.py (SQLite history persistence)."""

from __future__ import annotations

from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from database import HistoryDatabase  # noqa: E402


def test_add_list_get_and_delete_entries(tmp_path: Path) -> None:
    db_file = tmp_path / "test_history.db"
    db = HistoryDatabase(db_path=db_file)

    assert db.list_entries() == []

    first = db.add_entry(
        entry_id="clip001",
        text="First line of speech.",
        voice="af_heart",
        lang="en-us",
        speed=1.0,
        filename="tts_001.wav",
        duration_seconds=2.1,
        sample_rate=24000,
        file_size_bytes=100800,
        generation_seconds=1.5,
        chunks_count=1,
        created_at="2026-12-12T10:00:00+00:00",
    )
    second = db.add_entry(
        entry_id="clip002",
        text="Second line of speech.",
        voice="bm_george",
        lang="en-gb",
        speed=1.15,
        filename="tts_002.wav",
        duration_seconds=3.4,
        sample_rate=24000,
        file_size_bytes=163200,
        generation_seconds=2.2,
        chunks_count=2,
        created_at="2026-12-12T10:05:00+00:00",
    )

    entries = db.list_entries()
    assert [e.id for e in entries] == [second.id, first.id]

    fetched = db.get_entry("clip001")
    assert fetched is not None
    assert fetched.voice == "af_heart"
    assert fetched.filename == "tts_001.wav"

    deleted = db.delete_entry("clip001")
    assert deleted is not None
    assert deleted.id == "clip001"
    assert db.get_entry("clip001") is None
    assert db.delete_entry("nonexistent") is None
    assert [e.id for e in db.list_entries()] == ["clip002"]


def test_entries_persist_across_database_reopen(tmp_path: Path) -> None:
    db_file = tmp_path / "persist.db"
    db1 = HistoryDatabase(db_path=db_file)
    db1.add_entry(
        entry_id="restart01",
        text="Still here after restart!",
        voice="am_michael",
        lang="en-us",
        speed=1.0,
        filename="tts_restart01.wav",
        duration_seconds=1.8,
        sample_rate=24000,
        file_size_bytes=86400,
        generation_seconds=1.1,
        chunks_count=1,
    )

    # Simulate restarting the application with a brand-new HistoryDatabase instance
    db2 = HistoryDatabase(db_path=db_file)
    entries = db2.list_entries()
    assert len(entries) == 1
    assert entries[0].id == "restart01"
    assert entries[0].text == "Still here after restart!"


def test_prune_oldest_keeps_newest_and_returns_pruned(tmp_path: Path) -> None:
    db = HistoryDatabase(db_path=tmp_path / "prune.db")
    for idx in range(5):
        db.add_entry(
            entry_id=f"item{idx}",
            text=f"Line {idx}",
            voice="af_heart",
            lang="en-us",
            speed=1.0,
            filename=f"tts_{idx}.wav",
            duration_seconds=1.0,
            sample_rate=24000,
            file_size_bytes=48000,
            generation_seconds=0.5,
            created_at=f"2026-12-12T10:0{idx}:00+00:00",
        )

    pruned = db.prune_oldest(max_items=2)
    assert [e.id for e in pruned] == ["item2", "item1", "item0"]
    assert [e.id for e in db.list_entries()] == ["item4", "item3"]
    # max_items=0 disables pruning
    assert db.prune_oldest(max_items=0) == []
    assert len(db.list_entries()) == 2


def test_users_upsert_and_per_user_history_isolation(tmp_path: Path) -> None:
    db = HistoryDatabase(db_path=tmp_path / "multiuser.db")

    alice = db.upsert_user("Alice@Gmail.com", "Alice")
    assert alice.email == "alice@gmail.com"
    assert alice.plan == "free"

    bob = db.upsert_user("bob@gmail.com", "Bob")
    assert bob.email == "bob@gmail.com"

    db.add_entry(
        entry_id="a1",
        owner_email="alice@gmail.com",
        text="Alice private note",
        voice="af_heart",
        lang="en-us",
        speed=1.0,
        filename="tts_a1.wav",
        duration_seconds=1.5,
        sample_rate=24000,
        file_size_bytes=72000,
        generation_seconds=0.8,
    )
    db.add_entry(
        entry_id="b1",
        owner_email="bob@gmail.com",
        text="Bob private note",
        voice="am_michael",
        lang="en-us",
        speed=1.0,
        filename="tts_b1.wav",
        duration_seconds=1.5,
        sample_rate=24000,
        file_size_bytes=72000,
        generation_seconds=0.8,
    )

    assert [e.id for e in db.list_entries(owner_email="alice@gmail.com")] == ["a1"]
    assert [e.id for e in db.list_entries(owner_email="bob@gmail.com")] == ["b1"]
    # Bob cannot delete Alice's clip
    assert db.delete_entry("a1", owner_email="bob@gmail.com") is None
    assert db.get_entry("a1", owner_email="alice@gmail.com") is not None
    # Filename lookup exposes owner cleanly
    found = db.get_entry_by_filename("tts_a1.wav")
    assert found is not None and found.owner_email == "alice@gmail.com"
