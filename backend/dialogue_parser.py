"""Parser for multi-speaker dialogue scripts (`Speaker: dialogue text`)."""

from __future__ import annotations

from dataclasses import dataclass
import re

_SPEAKER_LINE_RE = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9 _.-]{0,39})\s*:\s*(.*)$")


@dataclass(frozen=True)
class ParsedDialogueLine:
    speaker: str
    text: str


def parse_dialogue_script(script: str) -> list[ParsedDialogueLine]:
    """Parse a multi-speaker script into ordered (speaker, text) turns.

    Expected format:
        Alice: Hello there!
        Bob: Hi Alice, great to meet you.

    Blank lines and lines starting with '#' are ignored. Lines without a
    'Speaker:' prefix continue the previous speaker's line, or default to
    'Narrator' if no speaker has been introduced yet.
    """
    if not script or not script.strip():
        return []

    turns: list[ParsedDialogueLine] = []
    current_speaker: str | None = None
    current_lines: list[str] = []

    def flush() -> None:
        nonlocal current_speaker, current_lines
        if current_speaker is not None:
            combined = " ".join(part for part in current_lines if part).strip()
            if combined:
                turns.append(ParsedDialogueLine(speaker=current_speaker, text=combined))
        current_lines = []

    for raw_line in script.splitlines():
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue

        match = _SPEAKER_LINE_RE.match(raw_line)
        if match:
            flush()
            speaker = " ".join(match.group(1).split())
            utterance = match.group(2).strip()
            current_speaker = speaker
            if utterance:
                current_lines.append(utterance)
        else:
            if current_speaker is None:
                current_speaker = "Narrator"
            current_lines.append(stripped)

    flush()
    return turns


def extract_speakers(turns: list[ParsedDialogueLine]) -> list[str]:
    """Return unique speaker names in order of first appearance."""
    seen: set[str] = set()
    ordered: list[str] = []
    for turn in turns:
        if turn.speaker not in seen:
            seen.add(turn.speaker)
            ordered.append(turn.speaker)
    return ordered
