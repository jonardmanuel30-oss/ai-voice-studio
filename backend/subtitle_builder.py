"""Synced SubRip (.srt) subtitle builder for AI Voice Studio."""

from __future__ import annotations

from dataclasses import dataclass

DEFAULT_MAX_WORDS_PER_CUE = 10


@dataclass(frozen=True)
class SubtitleCue:
    start_ms: int
    end_ms: int
    text: str
    speaker: str | None = None


def format_srt_timestamp(ms: int) -> str:
    """Format milliseconds into strict SubRip timestamp HH:MM:SS,mmm."""
    safe_ms = max(0, int(round(ms)))
    hours, rem = divmod(safe_ms, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    seconds, millis = divmod(rem, 1_000)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d},{millis:03d}"


def split_cue_for_captions(
    cue: SubtitleCue,
    max_words: int = DEFAULT_MAX_WORDS_PER_CUE,
) -> list[SubtitleCue]:
    """Split a long spoken cue into short, video-friendly caption blocks."""
    cleaned = " ".join(cue.text.split())
    if not cleaned:
        return []

    start_ms = max(0, int(cue.start_ms))
    end_ms = max(start_ms + 100, int(cue.end_ms))

    words = cleaned.split(" ")
    if max_words <= 0 or len(words) <= max_words:
        return [
            SubtitleCue(
                start_ms=start_ms,
                end_ms=end_ms,
                text=cleaned,
                speaker=cue.speaker,
            )
        ]

    groups = [
        " ".join(words[idx : idx + max_words])
        for idx in range(0, len(words), max_words)
    ]
    total_chars = sum(len(g) for g in groups) or 1
    total_duration = end_ms - start_ms

    result: list[SubtitleCue] = []
    cursor = start_ms
    for idx, group in enumerate(groups):
        if idx == len(groups) - 1:
            part_end = end_ms
        else:
            share = max(100, int(round(total_duration * (len(group) / total_chars))))
            part_end = min(end_ms, cursor + share)
        result.append(
            SubtitleCue(
                start_ms=cursor,
                end_ms=max(cursor + 50, part_end),
                text=group,
                speaker=cue.speaker,
            )
        )
        cursor = part_end

    return result


def build_srt(
    cues: list[SubtitleCue],
    max_words_per_cue: int = DEFAULT_MAX_WORDS_PER_CUE,
    include_speaker_prefix: bool = True,
) -> str:
    """Build a valid UTF-8 SubRip (.srt) string from timed speech cues."""
    expanded: list[SubtitleCue] = []
    for cue in cues:
        expanded.extend(split_cue_for_captions(cue, max_words=max_words_per_cue))

    blocks: list[str] = []
    for idx, cue in enumerate(expanded, start=1):
        start_str = format_srt_timestamp(cue.start_ms)
        end_str = format_srt_timestamp(cue.end_ms)
        line = (
            f"{cue.speaker}: {cue.text}"
            if include_speaker_prefix and cue.speaker
            else cue.text
        )
        blocks.append(f"{idx}\n{start_str} --> {end_str}\n{line}")

    return "\n\n".join(blocks) + ("\n" if blocks else "")
