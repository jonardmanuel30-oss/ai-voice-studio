"""Tests for cloud/Docker configuration and single-server static frontend serving."""

from __future__ import annotations

from pathlib import Path
import sys

from fastapi.testclient import TestClient
import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from config import (  # noqa: E402
    get_cors_origins,
    get_data_dir,
    get_db_path,
    get_low_memory_mode,
    get_model_filename,
    get_models_dir,
    get_onnx_num_threads,
    get_output_dir,
)
from database import HistoryDatabase  # noqa: E402
from main import create_app  # noqa: E402
from tts_engine import TTSEngine  # noqa: E402


def test_env_config_overrides(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    data_dir = tmp_path / "cloud_data"
    models_dir = tmp_path / "cloud_models"

    monkeypatch.setenv("DATA_DIR", str(data_dir))
    monkeypatch.setenv("MODELS_DIR", str(models_dir))
    monkeypatch.setenv("MODEL_FILENAME", "kokoro-v1.0.int8.onnx")
    monkeypatch.setenv("LOW_MEMORY_MODE", "true")
    monkeypatch.setenv("CORS_ORIGINS", "https://example.hf.space, https://my.app/")
    monkeypatch.setenv("ONNX_NUM_THREADS", "2")

    assert get_data_dir() == data_dir.resolve()
    assert get_output_dir() == data_dir.resolve() / "generated_audio"
    assert get_db_path() == data_dir.resolve() / "ai_voice_studio.db"
    assert get_models_dir() == models_dir.resolve()
    assert get_model_filename() == "kokoro-v1.0.int8.onnx"
    assert get_low_memory_mode() is True
    assert get_cors_origins() == ["https://example.hf.space", "https://my.app"]
    assert get_onnx_num_threads() == 2


def test_single_server_serves_built_frontend_and_keeps_api_404(tmp_path: Path) -> None:
    dist_dir = tmp_path / "dist"
    assets_dir = dist_dir / "assets"
    assets_dir.mkdir(parents=True)
    (dist_dir / "index.html").write_text("<html><title>AI Voice Studio</title></html>", encoding="utf-8")
    (assets_dir / "bundle.js").write_text("console.log('ok');", encoding="utf-8")

    engine = TTSEngine(output_dir=tmp_path / "audio")
    db = HistoryDatabase(db_path=tmp_path / "history.db")
    client = TestClient(create_app(engine=engine, db=db, frontend_dist_dir=dist_dir))

    r_root = client.get("/")
    assert r_root.status_code == 200
    assert "AI Voice Studio" in r_root.text

    r_asset = client.get("/assets/bundle.js")
    assert r_asset.status_code == 200
    assert "console.log('ok');" in r_asset.text

    r_missing_api = client.get("/api/does-not-exist")
    assert r_missing_api.status_code == 404

    r_health = client.get("/api/health")
    assert r_health.status_code == 200


def test_api_root_returns_helpful_json_when_dist_missing(tmp_path: Path) -> None:
    engine = TTSEngine(output_dir=tmp_path / "audio")
    db = HistoryDatabase(db_path=tmp_path / "history.db")
    client = TestClient(
        create_app(engine=engine, db=db, frontend_dist_dir=tmp_path / "no_dist")
    )

    r_root = client.get("/")
    assert r_root.status_code == 200
    assert r_root.json()["docs"] == "/docs"


def test_auto_pruning_removes_oldest_history_and_wav_file(tmp_path: Path) -> None:
    audio_dir = tmp_path / "pruned_audio"
    engine = TTSEngine(output_dir=audio_dir)
    db = HistoryDatabase(db_path=tmp_path / "pruned_history.db")
    client = TestClient(create_app(engine=engine, db=db, max_history_items=2))

    # Generate 3 short clips when cap is 2
    first = client.post("/api/generate", json={"text": "One.", "voice": "af_heart"}).json()
    second = client.post("/api/generate", json={"text": "Two.", "voice": "af_heart"}).json()
    third = client.post("/api/generate", json={"text": "Three.", "voice": "af_heart"}).json()

    items = client.get("/api/history").json()["items"]
    assert [item["id"] for item in items] == [third["id"], second["id"]]
    # Oldest WAV file should be deleted from disk automatically
    assert not (audio_dir / first["filename"]).exists()
    assert (audio_dir / second["filename"]).is_file()
    assert (audio_dir / third["filename"]).is_file()


def test_low_memory_int8_engine_generates_audio(tmp_path: Path) -> None:
    int8_path = get_models_dir() / "kokoro-v1.0.int8.onnx"
    if not int8_path.is_file():
        pytest.skip("INT8 model not present locally")

    engine = TTSEngine(
        model_path=int8_path,
        output_dir=tmp_path / "int8_audio",
        num_threads=1,
        low_memory=True,
    )
    result = engine.generate_wav(text="Render free tier test.", voice="af_heart")
    assert result.file_path.is_file()
    assert result.duration_seconds > 0.5
