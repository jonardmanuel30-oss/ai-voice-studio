"""Tests for Free vs. Pro daily character quotas, ADMIN_EMAILS, and usage tracking."""

from __future__ import annotations

from pathlib import Path
import sys

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from auth import AuthManager  # noqa: E402
from database import HistoryDatabase  # noqa: E402
from main import create_app  # noqa: E402
from tts_engine import TTSEngine  # noqa: E402


def test_free_user_daily_quota_enforced_and_survives_history_delete(
    tmp_path: Path,
) -> None:
    engine = TTSEngine(output_dir=tmp_path / "audio")
    db = HistoryDatabase(db_path=tmp_path / "quota.db")
    auth = AuthManager(email_auth_enabled=True)
    app = create_app(
        engine=engine,
        db=db,
        auth=auth,
        free_daily_char_limit=30,
        pro_daily_char_limit=5000,
        admin_emails={"boss@gmail.com"},
        pro_checkout_url="https://example.lemonsqueezy.com/checkout",
    )

    free_client = TestClient(app)
    r_reg = free_client.post(
        "/api/auth/register",
        json={"name": "Free User", "email": "free@gmail.com", "password": "password123"},
    )
    assert r_reg.status_code == 200

    # Initial usage is 0 / 30
    usage0 = free_client.get("/api/usage").json()
    assert usage0 == {
        "plan": "free",
        "used_today": 0,
        "daily_limit": 30,
        "remaining_today": 30,
        "checkout_url": "https://example.lemonsqueezy.com/checkout",
    }

    # Generate a 20-character sentence -> succeeds
    text_20 = "Hello world testing!"  # 20 chars
    r_gen = free_client.post("/api/generate", json={"text": text_20, "voice": "af_heart"})
    assert r_gen.status_code == 200
    clip_id = r_gen.json()["id"]

    usage1 = free_client.get("/api/usage").json()
    assert usage1["used_today"] == 20
    assert usage1["remaining_today"] == 10

    # Deleting the clip from history must NOT reset daily usage!
    assert free_client.delete(f"/api/history/{clip_id}").status_code == 200
    assert free_client.get("/api/usage").json()["used_today"] == 20

    # Attempting 15 more chars exceeds 30 -> 402 Payment Required
    r_blocked = free_client.post(
        "/api/generate",
        json={"text": "Fifteen chars!!", "voice": "af_heart"},
    )
    assert r_blocked.status_code == 402
    assert "Upgrade to Pro" in r_blocked.json()["detail"]

    # Admin email automatically receives Pro plan with higher limit
    admin_client = TestClient(app)
    assert (
        admin_client.post(
            "/api/auth/register",
            json={"name": "Boss", "email": "boss@gmail.com", "password": "password123"},
        ).status_code
        == 200
    )
    admin_usage = admin_client.get("/api/usage").json()
    assert admin_usage["plan"] == "pro"
    assert admin_usage["daily_limit"] == 5000
    assert admin_usage["remaining_today"] == 5000
