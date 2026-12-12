"""Reusable local Kokoro-82M (ONNX) text-to-speech engine for AI Voice Studio."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
import threading
import time
import uuid

import numpy as np
import onnxruntime as ort
import soundfile as sf
from kokoro_onnx import Kokoro

from audio_processor import (
    DEFAULT_MAX_CHUNK_CHARS,
    DEFAULT_PAUSE_MS,
    concatenate_audio_segments,
    split_text_into_chunks,
)
from config import (
    PROJECT_ROOT,
    get_low_memory_mode,
    get_model_path,
    get_models_dir,
    get_onnx_num_threads,
    get_output_dir,
    get_voices_path,
)

MODELS_DIR = get_models_dir()
DEFAULT_MODEL_PATH = get_model_path()
DEFAULT_VOICES_PATH = get_voices_path()
DEFAULT_OUTPUT_DIR = get_output_dir()

MIN_SPEED = 0.5
MAX_SPEED = 2.0
MAX_TEXT_LENGTH = 25000
MAX_DIALOGUE_SEGMENTS = 200
MIN_TURN_PAUSE_MS = 0
MAX_TURN_PAUSE_MS = 1500
DEFAULT_TURN_PAUSE_MS = 320

# Mapping from Kokoro voice prefix letter to espeak-ng language code and display label.
# Japanese ('j') and Mandarin ('z') require specialized phonemizers beyond bundled espeak-ng,
# so they are omitted from the default supported list until dedicated support is added.
LANGUAGE_PREFIX_MAP: dict[str, tuple[str, str]] = {
    "a": ("en-us", "English (US)"),
    "b": ("en-gb", "English (UK)"),
    "e": ("es", "Spanish"),
    "f": ("fr-fr", "French"),
    "h": ("hi", "Hindi"),
    "i": ("it", "Italian"),
    "p": ("pt-br", "Portuguese (Brazil)"),
}

SUPPORTED_LANGUAGES: dict[str, str] = {
    code: label for code, label in LANGUAGE_PREFIX_MAP.values()
}

PREVIEW_TEXT_BY_LANG: dict[str, str] = {
    "en-us": "Hello! This is a quick preview of my voice in AI Voice Studio.",
    "en-gb": "Hello! This is a quick preview of my voice in AI Voice Studio.",
    "es": "Hola! Esta es una breve prueba de mi voz en AI Voice Studio.",
    "fr-fr": "Bonjour! Voici un court apercu de ma voix dans AI Voice Studio.",
    "hi": "Namaste! Yeh AI Voice Studio mein meri aawaz ka chhota preview hai.",
    "it": "Ciao! Questa e una breve anteprima della mia voce in AI Voice Studio.",
    "pt-br": "Ola! Esta e uma pequena previa da minha voz no AI Voice Studio.",
}


class TTSError(Exception):
    """Base error for TTS engine failures."""


class TTSValidationError(TTSError):
    """Raised when user-supplied generation parameters are invalid."""


class TTSModelNotReadyError(TTSError):
    """Raised when required local model files are missing."""


class TTSGenerationError(TTSError):
    """Raised when the underlying TTS engine fails to synthesize audio."""


@dataclass(frozen=True)
class VoiceInfo:
    id: str
    name: str
    gender: str
    language_code: str
    language_label: str


@dataclass(frozen=True)
class GenerationResult:
    id: str
    filename: str
    file_path: Path
    voice: str
    lang: str
    speed: float
    duration_seconds: float
    sample_rate: int
    file_size_bytes: int
    generation_seconds: float
    chunks_count: int


@dataclass(frozen=True)
class PreviewResult:
    voice: str
    lang: str
    filename: str
    file_path: Path
    duration_seconds: float
    sample_rate: int
    cached: bool


@dataclass(frozen=True)
class DialogueSegmentInput:
    speaker: str
    text: str
    voice: str
    lang: str | None = None
    speed: float = 1.0


class TTSEngine:
    """Thread-safe, single-instance wrapper around kokoro_onnx.Kokoro."""

    def __init__(
        self,
        model_path: Path | None = None,
        voices_path: Path | None = None,
        output_dir: Path | None = None,
        num_threads: int | None = None,
        low_memory: bool | None = None,
    ) -> None:
        self.model_path = Path(model_path) if model_path is not None else get_model_path()
        self.voices_path = Path(voices_path) if voices_path is not None else get_voices_path()
        self.output_dir = Path(output_dir) if output_dir is not None else get_output_dir()
        self.num_threads = num_threads if num_threads is not None else get_onnx_num_threads()
        self.low_memory = low_memory if low_memory is not None else get_low_memory_mode()
        self.previews_dir = self.output_dir / "previews"
        self._kokoro: Kokoro | None = None
        self._lock = threading.Lock()
        self._voices_cache: list[VoiceInfo] | None = None

    def is_model_files_present(self) -> bool:
        return self.model_path.is_file() and self.voices_path.is_file()

    def is_loaded(self) -> bool:
        return self._kokoro is not None

    def _ensure_loaded(self) -> Kokoro:
        if self._kokoro is not None:
            return self._kokoro

        with self._lock:
            if self._kokoro is not None:
                return self._kokoro

            if not self.model_path.is_file():
                raise TTSModelNotReadyError(
                    f"Missing Kokoro model file at {self.model_path}"
                )
            if not self.voices_path.is_file():
                raise TTSModelNotReadyError(
                    f"Missing Kokoro voices file at {self.voices_path}"
                )

            if self.low_memory or (self.num_threads and self.num_threads > 0):
                sess_options = ort.SessionOptions()
                if self.num_threads and self.num_threads > 0:
                    sess_options.intra_op_num_threads = self.num_threads
                    sess_options.inter_op_num_threads = 1
                if self.low_memory:
                    sess_options.enable_mem_pattern = False
                    sess_options.enable_cpu_mem_arena = False
                session = ort.InferenceSession(
                    str(self.model_path),
                    sess_options=sess_options,
                    providers=["CPUExecutionProvider"],
                )
                self._kokoro = Kokoro.from_session(session, str(self.voices_path))
            else:
                self._kokoro = Kokoro(str(self.model_path), str(self.voices_path))
            return self._kokoro

    def load(self) -> None:
        """Eagerly load the Kokoro model into memory."""
        self._ensure_loaded()

    @staticmethod
    def _parse_voice_id(voice_id: str) -> VoiceInfo | None:
        if "_" not in voice_id or len(voice_id) < 4:
            return None

        prefix, raw_name = voice_id.split("_", 1)
        if len(prefix) != 2:
            return None

        lang_letter, gender_letter = prefix[0], prefix[1]
        lang_entry = LANGUAGE_PREFIX_MAP.get(lang_letter)
        if lang_entry is None:
            return None

        gender = (
            "female"
            if gender_letter == "f"
            else "male"
            if gender_letter == "m"
            else "other"
        )
        lang_code, lang_label = lang_entry
        display_name = raw_name.replace("_", " ").title()

        return VoiceInfo(
            id=voice_id,
            name=display_name,
            gender=gender,
            language_code=lang_code,
            language_label=lang_label,
        )

    def list_voices(self) -> list[VoiceInfo]:
        """Return all supported Kokoro voices with language and gender metadata."""
        if self._voices_cache is not None:
            return list(self._voices_cache)

        kokoro = self._ensure_loaded()
        voices: list[VoiceInfo] = []
        for voice_id in kokoro.get_voices():
            parsed = self._parse_voice_id(voice_id)
            if parsed is not None:
                voices.append(parsed)

        self._voices_cache = voices
        return list(voices)

    def get_voice(self, voice_id: str) -> VoiceInfo:
        """Return VoiceInfo for a valid voice ID or raise TTSValidationError."""
        voices_by_id = {v.id: v for v in self.list_voices()}
        voice_info = voices_by_id.get(voice_id)
        if voice_info is None:
            raise TTSValidationError(f"Unsupported or unknown voice: '{voice_id}'.")
        return voice_info

    def list_languages(self) -> list[dict[str, str]]:
        """Return the supported languages available in this runtime."""
        return [
            {"code": code, "label": label}
            for code, label in SUPPORTED_LANGUAGES.items()
        ]

    def validate_request(
        self,
        text: str,
        voice: str,
        lang: str | None = None,
        speed: float = 1.0,
    ) -> tuple[str, VoiceInfo, str, float]:
        """Validate and normalize generation parameters before running inference."""
        cleaned_text = text.strip() if isinstance(text, str) else ""
        if not cleaned_text:
            raise TTSValidationError("Text must not be empty.")

        if len(cleaned_text) > MAX_TEXT_LENGTH:
            raise TTSValidationError(
                f"Text is too long ({len(cleaned_text)} characters). "
                f"Maximum allowed right now is {MAX_TEXT_LENGTH} characters."
            )

        if not (MIN_SPEED <= speed <= MAX_SPEED):
            raise TTSValidationError(
                f"Speed must be between {MIN_SPEED} and {MAX_SPEED} (got {speed})."
            )

        voice_info = self.get_voice(voice)

        resolved_lang = (
            lang.strip().lower()
            if isinstance(lang, str) and lang.strip()
            else voice_info.language_code
        )
        if resolved_lang not in SUPPORTED_LANGUAGES:
            raise TTSValidationError(
                f"Unsupported language '{resolved_lang}'. "
                f"Supported languages: {', '.join(sorted(SUPPORTED_LANGUAGES))}."
            )

        return cleaned_text, voice_info, resolved_lang, float(speed)

    def _synthesize_chunks(
        self,
        chunks: list[str],
        voice_id: str,
        lang: str,
        speed: float,
    ) -> tuple[np.ndarray, int]:
        kokoro = self._ensure_loaded()
        segments: list[np.ndarray] = []
        sample_rate = 24000

        try:
            with self._lock:
                for chunk in chunks:
                    part, sample_rate = kokoro.create(
                        chunk,
                        voice=voice_id,
                        speed=speed,
                        lang=lang,
                    )
                    if len(part) > 0:
                        segments.append(part)
        except Exception as exc:
            raise TTSGenerationError(f"Speech synthesis failed: {exc}") from exc

        combined = concatenate_audio_segments(
            segments=segments,
            sample_rate=sample_rate,
            pause_ms=DEFAULT_PAUSE_MS,
        )
        if len(combined) == 0 or not np.all(np.isfinite(combined)):
            raise TTSGenerationError("Model returned empty or invalid audio data.")

        if float(np.max(np.abs(combined))) == 0.0:
            raise TTSGenerationError("Model returned completely silent audio.")

        return combined, int(sample_rate)

    def generate_wav(
        self,
        text: str,
        voice: str = "af_heart",
        lang: str | None = None,
        speed: float = 1.0,
        max_chunk_chars: int = DEFAULT_MAX_CHUNK_CHARS,
    ) -> GenerationResult:
        """Synthesize short or long text to a local WAV file and return its metadata."""
        cleaned_text, voice_info, resolved_lang, resolved_speed = self.validate_request(
            text=text,
            voice=voice,
            lang=lang,
            speed=speed,
        )

        chunks = split_text_into_chunks(cleaned_text, max_chars=max_chunk_chars)
        if not chunks:
            raise TTSValidationError("Text must not be empty.")

        self.output_dir.mkdir(parents=True, exist_ok=True)
        gen_id = uuid.uuid4().hex[:12]
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        filename = f"tts_{timestamp}_{gen_id}.wav"
        file_path = self.output_dir / filename

        start_time = time.perf_counter()
        samples, sample_rate = self._synthesize_chunks(
            chunks=chunks,
            voice_id=voice_info.id,
            lang=resolved_lang,
            speed=resolved_speed,
        )
        gen_elapsed = time.perf_counter() - start_time

        sf.write(str(file_path), samples, sample_rate)
        info = sf.info(str(file_path))
        file_size = file_path.stat().st_size

        return GenerationResult(
            id=gen_id,
            filename=filename,
            file_path=file_path,
            voice=voice_info.id,
            lang=resolved_lang,
            speed=resolved_speed,
            duration_seconds=round(float(info.duration), 3),
            sample_rate=int(info.samplerate),
            file_size_bytes=int(file_size),
            generation_seconds=round(gen_elapsed, 3),
            chunks_count=len(chunks),
        )

    def generate_dialogue_wav(
        self,
        segments: list[DialogueSegmentInput],
        pause_ms: int = DEFAULT_TURN_PAUSE_MS,
        max_chunk_chars: int = DEFAULT_MAX_CHUNK_CHARS,
    ) -> GenerationResult:
        """Synthesize a multi-speaker dialogue script and combine turns into one WAV file."""
        if not segments:
            raise TTSValidationError("Dialogue script must contain at least one spoken line.")

        if len(segments) > MAX_DIALOGUE_SEGMENTS:
            raise TTSValidationError(
                f"Dialogue has too many lines ({len(segments)}). "
                f"Maximum allowed is {MAX_DIALOGUE_SEGMENTS}."
            )

        if not (MIN_TURN_PAUSE_MS <= pause_ms <= MAX_TURN_PAUSE_MS):
            raise TTSValidationError(
                f"Pause between speakers must be between {MIN_TURN_PAUSE_MS} and "
                f"{MAX_TURN_PAUSE_MS} ms (got {pause_ms})."
            )

        validated_turns: list[tuple[list[str], VoiceInfo, str, float]] = []
        total_chars = 0
        unique_voices: list[str] = []
        unique_langs: list[str] = []

        for idx, segment in enumerate(segments, start=1):
            speaker_label = (segment.speaker or f"Speaker {idx}").strip()
            try:
                cleaned_text, voice_info, resolved_lang, resolved_speed = (
                    self.validate_request(
                        text=segment.text,
                        voice=segment.voice,
                        lang=segment.lang,
                        speed=segment.speed,
                    )
                )
            except TTSValidationError as exc:
                raise TTSValidationError(
                    f"Line {idx} ({speaker_label}): {exc}"
                ) from exc

            total_chars += len(cleaned_text)
            if total_chars > MAX_TEXT_LENGTH:
                raise TTSValidationError(
                    f"Combined dialogue text is too long (exceeds {MAX_TEXT_LENGTH} characters)."
                )

            chunks = split_text_into_chunks(cleaned_text, max_chars=max_chunk_chars)
            if not chunks:
                raise TTSValidationError(
                    f"Line {idx} ({speaker_label}): Text must not be empty."
                )

            validated_turns.append((chunks, voice_info, resolved_lang, resolved_speed))
            if voice_info.id not in unique_voices:
                unique_voices.append(voice_info.id)
            if resolved_lang not in unique_langs:
                unique_langs.append(resolved_lang)

        self.output_dir.mkdir(parents=True, exist_ok=True)
        gen_id = uuid.uuid4().hex[:12]
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        filename = f"dialogue_{timestamp}_{gen_id}.wav"
        file_path = self.output_dir / filename

        start_time = time.perf_counter()
        turn_audio_parts: list[np.ndarray] = []
        sample_rate = 24000
        total_chunks = 0

        for chunks, voice_info, resolved_lang, resolved_speed in validated_turns:
            turn_samples, sample_rate = self._synthesize_chunks(
                chunks=chunks,
                voice_id=voice_info.id,
                lang=resolved_lang,
                speed=resolved_speed,
            )
            turn_audio_parts.append(turn_samples)
            total_chunks += len(chunks)

        combined = concatenate_audio_segments(
            segments=turn_audio_parts,
            sample_rate=sample_rate,
            pause_ms=pause_ms,
        )
        gen_elapsed = time.perf_counter() - start_time

        if len(combined) == 0 or not np.all(np.isfinite(combined)):
            raise TTSGenerationError("Combined dialogue audio is empty or invalid.")

        sf.write(str(file_path), combined, sample_rate)
        info = sf.info(str(file_path))
        file_size = file_path.stat().st_size

        if len(unique_voices) <= 3:
            voice_summary = ", ".join(unique_voices)
        else:
            voice_summary = f"{', '.join(unique_voices[:2])} +{len(unique_voices) - 2} more"

        lang_summary = unique_langs[0] if len(unique_langs) == 1 else "multi"
        avg_speed = round(
            sum(item[3] for item in validated_turns) / len(validated_turns), 2
        )

        return GenerationResult(
            id=gen_id,
            filename=filename,
            file_path=file_path,
            voice=voice_summary,
            lang=lang_summary,
            speed=avg_speed,
            duration_seconds=round(float(info.duration), 3),
            sample_rate=int(info.samplerate),
            file_size_bytes=int(file_size),
            generation_seconds=round(gen_elapsed, 3),
            chunks_count=total_chunks,
        )

    def get_preview_path(self, voice_id: str) -> Path:
        """Return the expected cache file path for a voice preview."""
        voice_info = self.get_voice(voice_id)
        return self.previews_dir / f"{voice_info.id}.wav"

    def get_or_create_voice_preview(self, voice_id: str) -> PreviewResult:
        """Return a cached short preview WAV for the given voice, generating once on demand."""
        voice_info = self.get_voice(voice_id)
        self.previews_dir.mkdir(parents=True, exist_ok=True)
        preview_path = self.previews_dir / f"{voice_info.id}.wav"

        if preview_path.is_file() and preview_path.stat().st_size > 0:
            info = sf.info(str(preview_path))
            return PreviewResult(
                voice=voice_info.id,
                lang=voice_info.language_code,
                filename=preview_path.name,
                file_path=preview_path,
                duration_seconds=round(float(info.duration), 3),
                sample_rate=int(info.samplerate),
                cached=True,
            )

        sample_text = PREVIEW_TEXT_BY_LANG.get(
            voice_info.language_code,
            PREVIEW_TEXT_BY_LANG["en-us"],
        )
        samples, sample_rate = self._synthesize_chunks(
            chunks=[sample_text],
            voice_id=voice_info.id,
            lang=voice_info.language_code,
            speed=1.0,
        )

        temp_path = self.previews_dir / f".{voice_info.id}_{uuid.uuid4().hex[:8]}.tmp.wav"
        try:
            sf.write(str(temp_path), samples, sample_rate)
            temp_path.replace(preview_path)
        finally:
            if temp_path.exists():
                temp_path.unlink(missing_ok=True)

        info = sf.info(str(preview_path))
        return PreviewResult(
            voice=voice_info.id,
            lang=voice_info.language_code,
            filename=preview_path.name,
            file_path=preview_path,
            duration_seconds=round(float(info.duration), 3),
            sample_rate=int(info.samplerate),
            cached=False,
        )
