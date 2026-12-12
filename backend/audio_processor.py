"""Text chunking and audio concatenation utilities for long-form local TTS."""

from __future__ import annotations

import re

import numpy as np

DEFAULT_MAX_CHUNK_CHARS = 350
DEFAULT_PAUSE_MS = 180

_PARAGRAPH_SPLIT_RE = re.compile(r"\n\s*\n+|\n+")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?।])\s+")
_CLAUSE_SPLIT_RE = re.compile(r"(?<=[,;:])\s+")


def _split_oversized_segment(segment: str, max_chars: int) -> list[str]:
    """Break a single long sentence by clauses or word boundaries to fit max_chars."""
    clauses = [c.strip() for c in _CLAUSE_SPLIT_RE.split(segment) if c.strip()]
    pieces: list[str] = []
    current = ""

    for clause in clauses:
        if len(clause) > max_chars:
            if current:
                pieces.append(current)
                current = ""
            # Fall back to word-by-word splitting
            words = clause.split()
            word_buf = ""
            for word in words:
                if len(word) > max_chars:
                    if word_buf:
                        pieces.append(word_buf)
                        word_buf = ""
                    # Hard-slice an extremely long uninterrupted token
                    for idx in range(0, len(word), max_chars):
                        pieces.append(word[idx : idx + max_chars])
                elif not word_buf:
                    word_buf = word
                elif len(word_buf) + 1 + len(word) <= max_chars:
                    word_buf = f"{word_buf} {word}"
                else:
                    pieces.append(word_buf)
                    word_buf = word
            if word_buf:
                pieces.append(word_buf)
        elif not current:
            current = clause
        elif len(current) + 1 + len(clause) <= max_chars:
            current = f"{current} {clause}"
        else:
            pieces.append(current)
            current = clause

    if current:
        pieces.append(current)

    return pieces


def split_text_into_chunks(
    text: str,
    max_chars: int = DEFAULT_MAX_CHUNK_CHARS,
) -> list[str]:
    """Split text into natural, speech-friendly chunks that fit safely under max_chars."""
    if max_chars < 20:
        raise ValueError("max_chars must be at least 20.")

    cleaned = text.strip()
    if not cleaned:
        return []

    paragraphs = [p.strip() for p in _PARAGRAPH_SPLIT_RE.split(cleaned) if p.strip()]
    chunks: list[str] = []

    for paragraph in paragraphs:
        sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(paragraph) if s.strip()]
        current_chunk = ""

        for sentence in sentences:
            if len(sentence) > max_chars:
                if current_chunk:
                    chunks.append(current_chunk)
                    current_chunk = ""
                chunks.extend(_split_oversized_segment(sentence, max_chars))
            elif not current_chunk:
                current_chunk = sentence
            elif len(current_chunk) + 1 + len(sentence) <= max_chars:
                current_chunk = f"{current_chunk} {sentence}"
            else:
                chunks.append(current_chunk)
                current_chunk = sentence

        if current_chunk:
            chunks.append(current_chunk)

    return chunks


def concatenate_audio_segments(
    segments: list[np.ndarray],
    sample_rate: int,
    pause_ms: int = DEFAULT_PAUSE_MS,
) -> np.ndarray:
    """Join synthesized audio segments with a short silence gap between chunks."""
    valid_segments = [
        np.asarray(seg, dtype=np.float32).reshape(-1)
        for seg in segments
        if seg is not None and len(seg) > 0
    ]
    if not valid_segments:
        return np.array([], dtype=np.float32)

    if len(valid_segments) == 1:
        return valid_segments[0]

    pause_samples = max(0, int(round(sample_rate * (pause_ms / 1000.0))))
    if pause_samples == 0:
        return np.concatenate(valid_segments)

    silence = np.zeros(pause_samples, dtype=np.float32)
    interleaved: list[np.ndarray] = []
    for index, seg in enumerate(valid_segments):
        if index > 0:
            interleaved.append(silence)
        interleaved.append(seg)

    return np.concatenate(interleaved)
