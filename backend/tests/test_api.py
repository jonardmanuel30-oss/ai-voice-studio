"""API integration and error-handling tests for backend/main.py."""

from __future__ import annotations

import io
from pathlib import Path
import sys

from fastapi.testclient import TestClient
import pytest
import soundfile as sf

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from main import create_app  # noqa: E402
from tts_engine import TTSEngine  # noqa: E402


@pytest.fixture(scope="module")
def api_client(tmp_path_factory: pytest.TempPathFactory) -> TestClient:
    out_dir = tmp_path_factory.mktemp("api_audio_out")
    engine = TTSEngine(output_dir=out_dir)
    app = create_app(engine=engine)
    return TestClient(app)


def test_health_endpoint(api_client: TestClient) -> None:
    response = api_client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["model_files_present"] is True


def test_voices_endpoint(api_client: TestClient) -> None:
    response = api_client.get("/api/voices")
    assert response.status_code == 200
    body = response.json()
    assert len(body["voices"]) >= 20
    assert len(body["languages"]) >= 5
    first = body["voices"][0]
    assert {"id", "name", "gender", "language_code", "language_label"} <= set(first.keys())


def test_generate_and_fetch_wav_audio(api_client: TestClient) -> None:
    response = api_client.post(
        "/api/generate",
        json={
            "text": "Hello from the FastAPI backend!",
            "voice": "af_heart",
            "lang": "en-us",
            "speed": 1.0,
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["filename"].endswith(".wav")
    assert body["audio_url"] == f"/api/audio/{body['filename']}"
    assert body["sample_rate"] == 24000
    assert body["duration_seconds"] > 0.5
    assert body["file_size_bytes"] > 1000
    assert body["chunks_count"] == 1

    # Fetch playable WAV bytes
    audio_resp = api_client.get(body["audio_url"])
    assert audio_resp.status_code == 200
    assert audio_resp.headers["content-type"].startswith("audio/wav")

    # Verify returned bytes decode as valid WAV audio
    samples, sample_rate = sf.read(io.BytesIO(audio_resp.content))
    assert sample_rate == 24000
    assert len(samples) > 0

    # Fetch as attachment with custom filename
    dl_resp = api_client.get(f"{body['audio_url']}?download=true&name=my_custom_clip")
    assert dl_resp.status_code == 200
    assert 'filename="my_custom_clip.wav"' in dl_resp.headers.get("content-disposition", "")


def test_generate_validation_errors(api_client: TestClient) -> None:
    # Whitespace-only text -> 400 from TTSEngine
    r_empty = api_client.post("/api/generate", json={"text": "   ", "voice": "af_heart"})
    assert r_empty.status_code == 400

    # Unknown voice -> 400 from TTSEngine
    r_voice = api_client.post("/api/generate", json={"text": "Hi", "voice": "fake_voice"})
    assert r_voice.status_code == 400

    # Unsupported language -> 400 from TTSEngine
    r_lang = api_client.post(
        "/api/generate", json={"text": "Hi", "voice": "af_heart", "lang": "zz-zz"}
    )
    assert r_lang.status_code == 400

    # Speed out of range -> 422 from Pydantic validation
    r_speed = api_client.post(
        "/api/generate", json={"text": "Hi", "voice": "af_heart", "speed": 5.0}
    )
    assert r_speed.status_code == 422


def test_audio_endpoint_rejects_invalid_and_missing_files(api_client: TestClient) -> None:
    r_bad = api_client.get("/api/audio/not_a_wav.txt")
    assert r_bad.status_code == 400

    r_missing = api_client.get("/api/audio/does_not_exist.wav")
    assert r_missing.status_code == 404


def test_voice_preview_endpoint_and_caching(api_client: TestClient) -> None:
    # Invalid voice ID rejected cleanly
    r_bad = api_client.post("/api/voices/BAD!!/preview")
    assert r_bad.status_code == 400

    # Unknown voice rejected cleanly
    r_unknown = api_client.post("/api/voices/af_doesnotexist/preview")
    assert r_unknown.status_code == 400

    # First preview generates and saves
    r_first = api_client.post("/api/voices/bf_emma/preview")
    assert r_first.status_code == 200
    body_first = r_first.json()
    assert body_first["voice"] == "bf_emma"
    assert body_first["lang"] == "en-gb"
    assert body_first["cached"] is False
    assert body_first["audio_url"] == "/api/voices/bf_emma/preview/audio"

    # Second preview returns cached=True immediately
    r_second = api_client.post("/api/voices/bf_emma/preview")
    assert r_second.status_code == 200
    assert r_second.json()["cached"] is True

    # Audio endpoint streams valid WAV bytes
    audio_resp = api_client.get(body_first["audio_url"])
    assert audio_resp.status_code == 200
    assert audio_resp.headers["content-type"].startswith("audio/wav")
    samples, sample_rate = sf.read(io.BytesIO(audio_resp.content))
    assert sample_rate == 24000
    assert len(samples) > 0
