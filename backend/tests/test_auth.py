"""Unit tests for backend/auth.py (passcode auth, tokens, and rate limiting)."""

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


def test_disabled_auth_allows_everything() -> None:
    auth = AuthManager(password=None)
    assert auth.enabled is False
    assert auth.verify_password("anything") is True
    assert auth.verify_session_token(None) is True


def test_password_verification_and_signed_tokens() -> None:
    auth = AuthManager(password="super-secret-pass", session_ttl_seconds=3600)
    assert auth.enabled is True
    assert auth.verify_password("super-secret-pass") is True
    assert auth.verify_password("wrong-pass") is False

    token = auth.create_session_token(now=1000)
    assert auth.verify_session_token(token, now=1500) is True
    # Expired token fails
    assert auth.verify_session_token(token, now=5000) is False
    # Tampered signature fails
    assert auth.verify_session_token(token + "x", now=1500) is False
    # Missing/malformed token fails
    assert auth.verify_session_token("", now=1500) is False
    assert auth.verify_session_token("not-a-valid-token", now=1500) is False


def test_login_rate_limiting() -> None:
    auth = AuthManager(password="secret", max_attempts=3, window_seconds=60)
    assert auth.is_rate_limited("1.2.3.4", now=100) is False

    auth.record_failed_attempt("1.2.3.4", now=100)
    auth.record_failed_attempt("1.2.3.4", now=110)
    assert auth.is_rate_limited("1.2.3.4", now=115) is False

    auth.record_failed_attempt("1.2.3.4", now=120)
    assert auth.is_rate_limited("1.2.3.4", now=125) is True
    # Different IP is unaffected
    assert auth.is_rate_limited("5.6.7.8", now=125) is False
    # Window expiry resets limit
    assert auth.is_rate_limited("1.2.3.4", now=190) is False

    # Manual clear on successful login resets immediately
    auth.record_failed_attempt("1.2.3.4", now=200)
    auth.record_failed_attempt("1.2.3.4", now=201)
    auth.record_failed_attempt("1.2.3.4", now=202)
    assert auth.is_rate_limited("1.2.3.4", now=203) is True
    auth.clear_attempts("1.2.3.4")
    assert auth.is_rate_limited("1.2.3.4", now=203) is False


def test_api_passcode_lock_login_and_logout_flow(tmp_path: Path) -> None:
    engine = TTSEngine(output_dir=tmp_path / "audio")
    db = HistoryDatabase(db_path=tmp_path / "history.db")
    auth = AuthManager(password="my-cloud-pass", max_attempts=2, window_seconds=60)
    client = TestClient(create_app(engine=engine, db=db, auth=auth))

    # Health and auth status are public
    r_health = client.get("/api/health")
    assert r_health.status_code == 200
    assert r_health.json()["auth_enabled"] is True

    r_status = client.get("/api/auth/status")
    assert r_status.status_code == 200
    assert r_status.json() == {"auth_enabled": True, "authenticated": False}

    # Protected routes return 401 before unlocking
    assert client.get("/api/voices").status_code == 401
    assert client.get("/api/history").status_code == 401
    assert (
        client.post("/api/generate", json={"text": "Hi", "voice": "af_heart"}).status_code
        == 401
    )
    assert client.get("/api/audio/sample.wav").status_code == 401

    # Wrong password returns 401; exceeding max_attempts returns 429
    assert client.post("/api/auth/login", json={"password": "bad1"}).status_code == 401
    assert client.post("/api/auth/login", json={"password": "bad2"}).status_code == 401
    assert client.post("/api/auth/login", json={"password": "my-cloud-pass"}).status_code == 429

    # Clear attempts (simulating window reset) and unlock cleanly
    auth.clear_attempts("testclient")
    r_login = client.post("/api/auth/login", json={"password": "my-cloud-pass"})
    assert r_login.status_code == 200
    assert r_login.json() == {"auth_enabled": True, "authenticated": True}

    # Protected routes now succeed with the HttpOnly session cookie
    assert client.get("/api/auth/status").json() == {
        "auth_enabled": True,
        "authenticated": True,
    }
    assert client.get("/api/history").status_code == 200
    assert client.get("/api/voices").status_code == 200

    # Logout clears cookie and locks protected routes again
    r_logout = client.post("/api/auth/logout")
    assert r_logout.status_code == 200
    assert r_logout.json() == {"auth_enabled": True, "authenticated": False}
    assert client.get("/api/history").status_code == 401
