"""API integration, history persistence, and error-handling tests for backend/main.py."""

from __future__ import annotations

import io
from pathlib import Path
import sys
import zipfile

from fastapi.testclient import TestClient
import pytest
import soundfile as sf

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from database import HistoryDatabase  # noqa: E402
from main import create_app  # noqa: E402
from tts_engine import TTSEngine  # noqa: E402


@pytest.fixture(scope="module")
def shared_engine_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return tmp_path_factory.mktemp("api_audio_out")


@pytest.fixture(scope="module")
def shared_engine(shared_engine_dir: Path) -> TTSEngine:
    engine = TTSEngine(output_dir=shared_engine_dir)
    engine.load()
    return engine


@pytest.fixture(scope="module")
def api_client(
    shared_engine: TTSEngine,
    tmp_path_factory: pytest.TempPathFactory,
) -> TestClient:
    db_path = tmp_path_factory.mktemp("api_db") / "test_history.db"
    db = HistoryDatabase(db_path=db_path)
    app = create_app(engine=shared_engine, db=db)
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
    assert body["text"] == "Hello from the FastAPI backend!"
    assert body["created_at"]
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

    # Synced .srt subtitles are automatically generated and downloadable
    assert body["subtitles_url"] == f"/api/audio/{body['filename']}/subtitles"
    srt_resp = api_client.get(f"{body['subtitles_url']}?name=my_custom_clip")
    assert srt_resp.status_code == 200
    assert "00:00:00,000 -->" in srt_resp.text
    assert "Hello from the FastAPI backend!" in srt_resp.text
    assert 'filename="my_custom_clip.srt"' in srt_resp.headers.get("content-disposition", "")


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


def test_history_persists_across_app_restart_and_deletes_audio_file(
    shared_engine: TTSEngine,
    tmp_path: Path,
) -> None:
    db_file = tmp_path / "restart_history.db"

    # App instance 1: generate a clip
    client1 = TestClient(
        create_app(engine=shared_engine, db=HistoryDatabase(db_path=db_file))
    )
    gen_resp = client1.post(
        "/api/generate",
        json={"text": "Saved permanently in SQLite.", "voice": "af_heart", "speed": 1.0},
    )
    assert gen_resp.status_code == 200
    created = gen_resp.json()

    # App instance 2 (simulating full backend restart): history + audio still present
    client2 = TestClient(
        create_app(engine=shared_engine, db=HistoryDatabase(db_path=db_file))
    )
    hist_resp = client2.get("/api/history")
    assert hist_resp.status_code == 200
    items = hist_resp.json()["items"]
    assert len(items) == 1
    assert items[0]["id"] == created["id"]
    assert items[0]["text"] == "Saved permanently in SQLite."
    assert items[0]["audio_exists"] is True

    replay_resp = client2.get(items[0]["audio_url"])
    assert replay_resp.status_code == 200

    # Delete entry -> removes DB row AND underlying WAV file
    del_resp = client2.delete(f"/api/history/{created['id']}")
    assert del_resp.status_code == 200
    assert del_resp.json() == {
        "deleted": True,
        "id": created["id"],
        "file_deleted": True,
    }

    # Verify DB row and WAV file are both gone
    assert client2.get("/api/history").json()["items"] == []
    assert client2.get(created["audio_url"]).status_code == 404
    assert client2.delete(f"/api/history/{created['id']}").status_code == 404
    assert client2.delete("/api/history/bad!!id").status_code == 400


def test_generate_multi_speaker_dialogue_endpoint(
    shared_engine: TTSEngine,
    tmp_path: Path,
) -> None:
    db_file = tmp_path / "dialogue_history.db"
    client = TestClient(
        create_app(engine=shared_engine, db=HistoryDatabase(db_path=db_file))
    )

    # Validation checks
    r_empty = client.post("/api/generate-dialogue", json={"segments": []})
    assert r_empty.status_code == 422

    r_bad_voice = client.post(
        "/api/generate-dialogue",
        json={
            "segments": [
                {"speaker": "Alice", "text": "Hi!", "voice": "af_heart"},
                {"speaker": "Bob", "text": "Hello!", "voice": "not_a_real_voice"},
            ]
        },
    )
    assert r_bad_voice.status_code == 400
    assert "Bob" in r_bad_voice.json()["detail"]

    # Valid multi-speaker dialogue combining US and UK voices
    resp = client.post(
        "/api/generate-dialogue",
        json={
            "segments": [
                {
                    "speaker": "Alice",
                    "text": "Welcome to our local studio!",
                    "voice": "af_heart",
                    "lang": "en-us",
                    "speed": 1.0,
                },
                {
                    "speaker": "George",
                    "text": "Brilliant to be here today.",
                    "voice": "bm_george",
                    "lang": "en-gb",
                    "speed": 1.0,
                },
            ],
            "pause_ms": 300,
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["filename"].startswith("dialogue_")
    assert body["voice"] == "af_heart, bm_george"
    assert body["lang"] == "multi"
    assert body["chunks_count"] >= 2
    assert body["duration_seconds"] > 2.0

    # Audio stream decodes as valid WAV
    audio_resp = client.get(body["audio_url"])
    assert audio_resp.status_code == 200
    samples, sample_rate = sf.read(io.BytesIO(audio_resp.content))
    assert sample_rate == 24000
    assert len(samples) > 0

    # Synced .srt subtitles and per-speaker .zip bundle are both downloadable
    assert body["subtitles_url"] == f"/api/audio/{body['filename']}/subtitles"
    assert body["bundle_url"] == f"/api/audio/{body['filename']}/bundle"
    srt_resp = client.get(body["subtitles_url"])
    assert srt_resp.status_code == 200
    assert "Alice: Welcome to our local studio!" in srt_resp.text
    assert "George: Brilliant to be here today." in srt_resp.text

    zip_resp = client.get(f"{body['bundle_url']}?name=podcast_ep1")
    assert zip_resp.status_code == 200
    assert 'filename="podcast_ep1.zip"' in zip_resp.headers.get("content-disposition", "")
    with zipfile.ZipFile(io.BytesIO(zip_resp.content)) as zf:
        names = set(zf.namelist())
        assert {
            "00_full_dialogue.wav",
            "01_Alice.wav",
            "02_George.wav",
            "subtitles.srt",
            "script.txt",
        }.issubset(names)

    # Saved cleanly in SQLite history
    history = client.get("/api/history").json()["items"]
    assert len(history) == 1
    assert history[0]["subtitles_url"] == body["subtitles_url"]
    assert history[0]["bundle_url"] == body["bundle_url"]
    assert "Alice: Welcome to our local studio!" in history[0]["text"]
    assert "George: Brilliant to be here today." in history[0]["text"]

    # Deleting history removes WAV, SRT, and ZIP cleanly
    assert client.delete(f"/api/history/{body['id']}").status_code == 200
    assert client.get(body["audio_url"]).status_code == 404
    assert client.get(body["subtitles_url"]).status_code == 404
    assert client.get(body["bundle_url"]).status_code == 404
