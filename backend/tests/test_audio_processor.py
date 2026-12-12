"""Unit tests for backend/audio_processor.py."""

from __future__ import annotations

from pathlib import Path
import sys

import numpy as np
import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from audio_processor import (  # noqa: E402
    concatenate_audio_segments,
    split_text_into_chunks,
)


def test_empty_text_returns_no_chunks() -> None:
    assert split_text_into_chunks("   \n\t  ") == []


def test_short_text_stays_single_chunk() -> None:
    text = "Hello! This is a short test sentence."
    assert split_text_into_chunks(text, max_chars=200) == [text]


def test_splits_long_paragraphs_on_sentence_boundaries() -> None:
    text = (
        "First sentence is short. Second sentence adds more context to the story. "
        "Third sentence should roll onto a new chunk cleanly.\n\n"
        "A new paragraph always starts cleanly too."
    )
    chunks = split_text_into_chunks(text, max_chars=80)
    assert len(chunks) >= 3
    assert all(len(c) <= 80 for c in chunks)
    assert chunks[-1] == "A new paragraph always starts cleanly too."


def test_splits_very_long_single_sentence_without_dropping_words() -> None:
    words = [f"word{i}" for i in range(60)]
    text = " ".join(words)
    chunks = split_text_into_chunks(text, max_chars=60)
    assert len(chunks) > 1
    assert all(len(c) <= 60 for c in chunks)
    assert " ".join(chunks) == text


def test_invalid_max_chars_raises() -> None:
    with pytest.raises(ValueError):
        split_text_into_chunks("Hello", max_chars=5)


def test_concatenate_audio_segments_adds_pause() -> None:
    seg1 = np.ones(1000, dtype=np.float32) * 0.5
    seg2 = np.ones(1500, dtype=np.float32) * -0.5

    combined = concatenate_audio_segments([seg1, seg2], sample_rate=24000, pause_ms=100)
    # 100 ms at 24000 Hz = 2400 zero samples
    assert len(combined) == 1000 + 2400 + 1500
    assert np.all(combined[1000:3400] == 0.0)
    assert combined[0] == pytest.approx(0.5)
    assert combined[-1] == pytest.approx(-0.5)


def test_concatenate_single_segment_has_no_extra_pause() -> None:
    seg = np.ones(500, dtype=np.float32)
    combined = concatenate_audio_segments([seg], sample_rate=24000, pause_ms=200)
    assert len(combined) == 500
