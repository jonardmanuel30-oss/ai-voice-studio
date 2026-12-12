"""Unit tests for backend/subtitle_builder.py."""

from __future__ import annotations

from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from subtitle_builder import SubtitleCue, build_srt, format_srt_timestamp  # noqa: E402


def test_format_srt_timestamp() -> None:
    assert format_srt_timestamp(0) == "00:00:00,000"
    assert format_srt_timestamp(1250) == "00:00:01,250"
    assert format_srt_timestamp(3_661_045) == "01:01:01,045"
    assert format_srt_timestamp(-50) == "00:00:00,000"


def test_build_srt_splits_long_cue_and_formats_speakers() -> None:
    cues = [
        SubtitleCue(
            start_ms=0,
            end_ms=4000,
            speaker="Alice",
            text="One two three four five six seven eight nine ten eleven twelve",
        ),
        SubtitleCue(
            start_ms=4320,
            end_ms=6000,
            speaker="Bob",
            text="Short reply here.",
        ),
    ]
    srt = build_srt(cues, max_words_per_cue=6, include_speaker_prefix=True)
    assert "1\n00:00:00,000 --> " in srt
    assert "Alice: One two three four five six" in srt
    assert "Alice: seven eight nine ten eleven twelve" in srt
    assert "3\n00:00:04,320 --> 00:00:06,000\nBob: Short reply here." in srt
