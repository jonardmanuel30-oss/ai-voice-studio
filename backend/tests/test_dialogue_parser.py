"""Unit tests for backend/dialogue_parser.py."""

from __future__ import annotations

from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from dialogue_parser import extract_speakers, parse_dialogue_script  # noqa: E402


def test_parse_empty_script() -> None:
    assert parse_dialogue_script("   \n\n# just a comment\n") == []


def test_parse_multi_speaker_dialogue_with_continuations() -> None:
    script = """
    # Podcast intro
    Alice: Welcome to AI Voice Studio!
    Today we are testing multi-speaker narration.

    Bob: Thanks Alice!
    Alice: Let's get started.
    """
    turns = parse_dialogue_script(script)
    assert len(turns) == 3
    assert turns[0].speaker == "Alice"
    assert turns[0].text == (
        "Welcome to AI Voice Studio! Today we are testing multi-speaker narration."
    )
    assert turns[1].speaker == "Bob"
    assert turns[1].text == "Thanks Alice!"
    assert turns[2].speaker == "Alice"
    assert turns[2].text == "Let's get started."
    assert extract_speakers(turns) == ["Alice", "Bob"]


def test_lines_without_speaker_default_to_narrator() -> None:
    script = "Once upon a time in a quiet studio.\nHero: Ready when you are!"
    turns = parse_dialogue_script(script)
    assert [(t.speaker, t.text) for t in turns] == [
        ("Narrator", "Once upon a time in a quiet studio."),
        ("Hero", "Ready when you are!"),
    ]
    assert extract_speakers(turns) == ["Narrator", "Hero"]
