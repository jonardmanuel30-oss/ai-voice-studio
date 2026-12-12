"""Unit and integration tests for backend/tts_engine.py."""

from __future__ import annotations

from pathlib import Path
import sys

import pytest
import soundfile as sf

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from tts_engine import (  # noqa: E402
    MAX_TEXT_LENGTH,
    TTSEngine,
    TTSModelNotReadyError,
    TTSValidationError,
)


@pytest.fixture(scope="module")
def shared_engine(tmp_path_factory: pytest.TempPathFactory) -> TTSEngine:
    out_dir = tmp_path_factory.mktemp("tts_engine_out")
    engine = TTSEngine(output_dir=out_dir)
    engine.load()
    return engine


def test_missing_model_files_raises_not_ready(tmp_path: Path) -> None:
    engine = TTSEngine(
        model_path=tmp_path / "missing.onnx",
        voices_path=tmp_path / "missing.bin",
        output_dir=tmp_path,
    )
    assert not engine.is_model_files_present()
    with pytest.raises(TTSModelNotReadyError):
        engine.load()


def test_list_voices_and_languages(shared_engine: TTSEngine) -> None:
    voices = shared_engine.list_voices()
    assert len(voices) >= 20
    voice_ids = {v.id for v in voices}
    assert "af_heart" in voice_ids
    assert "am_michael" in voice_ids
    assert "bm_george" in voice_ids
    # Japanese/Mandarin prefixes intentionally omitted until dedicated phonemizers exist
    assert not any(v.id.startswith(("jf_", "jm_", "zf_", "zm_")) for v in voices)

    languages = shared_engine.list_languages()
    lang_codes = {item["code"] for item in languages}
    assert {"en-us", "en-gb", "es", "fr-fr", "hi", "it", "pt-br"}.issubset(lang_codes)


def test_validation_rejects_bad_inputs(shared_engine: TTSEngine) -> None:
    with pytest.raises(TTSValidationError, match="empty"):
        shared_engine.validate_request("   ", voice="af_heart")

    with pytest.raises(TTSValidationError, match="too long"):
        shared_engine.validate_request("a" * (MAX_TEXT_LENGTH + 1), voice="af_heart")

    with pytest.raises(TTSValidationError, match="Speed"):
        shared_engine.validate_request("Hello", voice="af_heart", speed=3.0)

    with pytest.raises(TTSValidationError, match="voice"):
        shared_engine.validate_request("Hello", voice="nonexistent_voice")

    with pytest.raises(TTSValidationError, match="language"):
        shared_engine.validate_request("Hello", voice="af_heart", lang="xx-zz")


def test_generate_wav_produces_valid_audio(shared_engine: TTSEngine) -> None:
    result = shared_engine.generate_wav(
        text="Checkpoint test passed.",
        voice="af_heart",
        speed=1.0,
    )

    assert result.file_path.is_file()
    assert result.filename.endswith(".wav")
    assert result.lang == "en-us"
    assert result.sample_rate == 24000
    assert result.duration_seconds > 0.5
    assert result.file_size_bytes > 1000

    info = sf.info(str(result.file_path))
    assert info.samplerate == 24000
    assert info.channels == 1
    assert info.duration > 0.5
    assert result.chunks_count == 1


def test_generate_wav_chunks_long_text(shared_engine: TTSEngine) -> None:
    long_text = (
        "This is the first paragraph of our longer narration test. "
        "It checks that AI Voice Studio splits scripts cleanly.\n\n"
        "This is the second paragraph. It should become a second chunk and stitch smoothly."
    )
    result = shared_engine.generate_wav(
        text=long_text,
        voice="af_heart",
        speed=1.0,
        max_chunk_chars=90,
    )

    assert result.file_path.is_file()
    assert result.chunks_count >= 2
    assert result.duration_seconds > 2.0


def test_voice_preview_caches_on_second_call(shared_engine: TTSEngine) -> None:
    first = shared_engine.get_or_create_voice_preview("am_michael")
    assert first.cached is False
    assert first.file_path.is_file()
    assert first.duration_seconds > 0.5

    second = shared_engine.get_or_create_voice_preview("am_michael")
    assert second.cached is True
    assert second.file_path == first.file_path
