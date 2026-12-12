"""Reusable local Kokoro-82M (ONNX) text-to-speech engine for AI Voice Studio."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
import threading
import time
import uuid

import numpy as np
import soundfile as sf
from kokoro_onnx import Kokoro

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MODELS_DIR = PROJECT_ROOT / "models" / "kokoro"
DEFAULT_MODEL_PATH = MODELS_DIR / "kokoro-v1.0.onnx"
DEFAULT_VOICES_PATH = MODELS_DIR / "voices-v1.0.bin"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "generated_audio"

MIN_SPEED = 0.5
MAX_SPEED = 2.0
MAX_TEXT_LENGTH = 5000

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


class TTSEngine:
    """Thread-safe, single-instance wrapper around kokoro_onnx.Kokoro."""

    def __init__(
        self,
        model_path: Path = DEFAULT_MODEL_PATH,
        voices_path: Path = DEFAULT_VOICES_PATH,
        output_dir: Path = DEFAULT_OUTPUT_DIR,
    ) -> None:
        self.model_path = Path(model_path)
        self.voices_path = Path(voices_path)
        self.output_dir = Path(output_dir)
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

        gender = "female" if gender_letter == "f" else "male" if gender_letter == "m" else "other"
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

        voices_by_id = {v.id: v for v in self.list_voices()}
        voice_info = voices_by_id.get(voice)
        if voice_info is None:
            raise TTSValidationError(f"Unsupported or unknown voice: '{voice}'.")

        resolved_lang = lang.strip().lower() if isinstance(lang, str) and lang.strip() else voice_info.language_code
        if resolved_lang not in SUPPORTED_LANGUAGES:
            raise TTSValidationError(
                f"Unsupported language '{resolved_lang}'. "
                f"Supported languages: {', '.join(sorted(SUPPORTED_LANGUAGES))}."
            )

        return cleaned_text, voice_info, resolved_lang, float(speed)

    def generate_wav(
        self,
        text: str,
        voice: str = "af_heart",
        lang: str | None = None,
        speed: float = 1.0,
    ) -> GenerationResult:
        """Synthesize text to a local WAV file and return its metadata."""
        cleaned_text, voice_info, resolved_lang, resolved_speed = self.validate_request(
            text=text,
            voice=voice,
            lang=lang,
            speed=speed,
        )

        kokoro = self._ensure_loaded()
        self.output_dir.mkdir(parents=True, exist_ok=True)

        gen_id = uuid.uuid4().hex[:12]
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        filename = f"tts_{timestamp}_{gen_id}.wav"
        file_path = self.output_dir / filename

        start_time = time.perf_counter()
        try:
            with self._lock:
                samples, sample_rate = kokoro.create(
                    cleaned_text,
                    voice=voice_info.id,
                    speed=resolved_speed,
                    lang=resolved_lang,
                )
        except Exception as exc:
            raise TTSGenerationError(f"Speech synthesis failed: {exc}") from exc

        gen_elapsed = time.perf_counter() - start_time

        if len(samples) == 0 or not np.all(np.isfinite(samples)):
            raise TTSGenerationError("Model returned empty or invalid audio data.")

        if float(np.max(np.abs(samples))) == 0.0:
            raise TTSGenerationError("Model returned completely silent audio.")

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
        )
