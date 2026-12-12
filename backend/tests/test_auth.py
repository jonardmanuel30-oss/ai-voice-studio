"""Unit and API tests for backend/auth.py (Google Sign-In + passcode + rate limiting)."""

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
    auth = AuthManager(password=None, google_client_id=None)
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
    assert auth.verify_session_token(token, now=5000) is False
    assert auth.verify_session_token(token + "x", now=1500) is False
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
    assert auth.is_rate_limited("5.6.7.8", now=125) is False
    assert auth.is_rate_limited("1.2.3.4", now=190) is False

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

    r_health = client.get("/api/health")
    assert r_health.status_code == 200
    assert r_health.json()["auth_enabled"] is True

    r_status = client.get("/api/auth/status")
    assert r_status.status_code == 200
    assert r_status.json()["auth_enabled"] is True
    assert r_status.json()["authenticated"] is False
    assert r_status.json()["password_enabled"] is True
    assert r_status.json()["google_enabled"] is False

    assert client.get("/api/voices").status_code == 401
    assert client.get("/api/history").status_code == 401
    assert (
        client.post("/api/generate", json={"text": "Hi", "voice": "af_heart"}).status_code
        == 401
    )
    assert client.get("/api/audio/sample.wav").status_code == 401

    assert client.post("/api/auth/login", json={"password": "bad1"}).status_code == 401
    assert client.post("/api/auth/login", json={"password": "bad2"}).status_code == 401
    assert client.post("/api/auth/login", json={"password": "my-cloud-pass"}).status_code == 429

    auth.clear_attempts("testclient")
    r_login = client.post("/api/auth/login", json={"password": "my-cloud-pass"})
    assert r_login.status_code == 200
    assert r_login.json()["authenticated"] is True

    assert client.get("/api/auth/status").json()["authenticated"] is True
    assert client.get("/api/history").status_code == 200
    assert client.get("/api/voices").status_code == 200

    r_logout = client.post("/api/auth/logout")
    assert r_logout.status_code == 200
    assert r_logout.json()["authenticated"] is False
    assert client.get("/api/history").status_code == 401


def test_google_sign_in_with_gmail_allowlist(tmp_path: Path) -> None:
    def fake_google_verifier(credential: str, client_id: str) -> dict[str, object]:
        assert client_id == "fake-client-id.apps.googleusercontent.com"
        if credential == "valid-owner-token":
            return {
                "iss": "https://accounts.google.com",
                "email": "Owner@Gmail.com",
                "email_verified": True,
                "name": "Studio Owner",
            }
        if credential == "valid-stranger-token":
            return {
                "iss": "https://accounts.google.com",
                "email": "stranger@gmail.com",
                "email_verified": True,
                "name": "Stranger",
            }
        if credential == "unverified-email-token":
            return {
                "iss": "https://accounts.google.com",
                "email": "owner@gmail.com",
                "email_verified": False,
                "name": "Owner",
            }
        raise ValueError("Invalid token signature")

    engine = TTSEngine(output_dir=tmp_path / "audio")
    db = HistoryDatabase(db_path=tmp_path / "history.db")
    auth = AuthManager(
        google_client_id="fake-client-id.apps.googleusercontent.com",
        allowed_emails={"owner@gmail.com"},
        google_verifier=fake_google_verifier,
    )
    client = TestClient(create_app(engine=engine, db=db, auth=auth))

    # Auth status exposes public client ID for Google button, keeps routes locked
    status = client.get("/api/auth/status").json()
    assert status["auth_enabled"] is True
    assert status["authenticated"] is False
    assert status["google_enabled"] is True
    assert status["google_client_id"] == "fake-client-id.apps.googleusercontent.com"
    assert status["password_enabled"] is False
    assert client.get("/api/history").status_code == 401

    # Invalid JWT -> 401
    assert (
        client.post("/api/auth/google", json={"credential": "forged-jwt-token"}).status_code
        == 401
    )

    # Unverified email -> 401
    assert (
        client.post(
            "/api/auth/google", json={"credential": "unverified-email-token"}
        ).status_code
        == 401
    )

    # Verified Gmail NOT in ALLOWED_EMAILS -> 403 Forbidden
    r_stranger = client.post(
        "/api/auth/google", json={"credential": "valid-stranger-token"}
    )
    assert r_stranger.status_code == 403
    assert "stranger@gmail.com" in r_stranger.json()["detail"]
    assert client.get("/api/history").status_code == 401

    # Allowed Gmail -> 200 OK, signed session cookie with email/name, studio unlocked
    r_owner = client.post("/api/auth/google", json={"credential": "valid-owner-token"})
    assert r_owner.status_code == 200
    body = r_owner.json()
    assert body["authenticated"] is True
    assert body["user"] == {
        "email": "owner@gmail.com",
        "name": "Studio Owner",
        "method": "google",
        "plan": "free",
    }

    assert client.get("/api/history").status_code == 200
    assert client.get("/api/auth/status").json()["user"]["email"] == "owner@gmail.com"

    # Sign out re-locks studio
    assert client.post("/api/auth/logout").status_code == 200
    assert client.get("/api/history").status_code == 401


def test_open_google_sign_in_and_multi_user_isolation(tmp_path: Path) -> None:
    def fake_verifier(credential: str, client_id: str) -> dict[str, object]:
        if credential == "alice-token-123":
            return {
                "iss": "accounts.google.com",
                "email": "alice@gmail.com",
                "email_verified": True,
                "name": "Alice",
            }
        if credential == "bob-token-456":
            return {
                "iss": "accounts.google.com",
                "email": "bob@gmail.com",
                "email_verified": True,
                "name": "Bob",
            }
        raise ValueError("Invalid token")

    engine = TTSEngine(output_dir=tmp_path / "audio")
    db = HistoryDatabase(db_path=tmp_path / "history.db")
    # Open Gmail sign-in: allowed_emails empty allows any verified Gmail user
    auth = AuthManager(
        google_client_id="fake-client-id.apps.googleusercontent.com",
        allowed_emails=set(),
        google_verifier=fake_verifier,
    )
    app = create_app(engine=engine, db=db, auth=auth)

    alice_client = TestClient(app)
    bob_client = TestClient(app)

    # Both Alice and Bob can sign in freely with Gmail
    assert (
        alice_client.post("/api/auth/google", json={"credential": "alice-token-123"}).status_code
        == 200
    )
    assert (
        bob_client.post("/api/auth/google", json={"credential": "bob-token-456"}).status_code
        == 200
    )

    # Alice generates a private clip
    gen = alice_client.post(
        "/api/generate",
        json={"text": "Alice private script.", "voice": "af_heart"},
    )
    assert gen.status_code == 200
    alice_clip = gen.json()

    # Alice sees and can play her own clip
    assert len(alice_client.get("/api/history").json()["items"]) == 1
    assert alice_client.get(alice_clip["audio_url"]).status_code == 200

    # Bob CANNOT see, play, download subtitles, or delete Alice's clip
    assert bob_client.get("/api/history").json()["items"] == []
    assert bob_client.get(alice_clip["audio_url"]).status_code == 404
    assert bob_client.get(alice_clip["subtitles_url"]).status_code == 404
    assert bob_client.delete(f"/api/history/{alice_clip['id']}").status_code == 404

    # Alice's clip is still intact
    assert alice_client.get(alice_clip["audio_url"]).status_code == 200


def test_email_and_password_register_login_and_google_access_token(tmp_path: Path) -> None:
    def fake_access_verifier(access_token: str, client_id: str) -> dict[str, object]:
        if access_token == "valid-google-access-token":
            return {
                "iss": "https://accounts.google.com",
                "email": "gmailuser@gmail.com",
                "email_verified": True,
                "name": "Gmail User",
            }
        raise ValueError("Bad token")

    engine = TTSEngine(output_dir=tmp_path / "audio")
    db = HistoryDatabase(db_path=tmp_path / "history.db")
    auth = AuthManager(
        google_client_id="fake-client-id.apps.googleusercontent.com",
        email_auth_enabled=True,
        google_access_token_verifier=fake_access_verifier,
    )
    app = create_app(engine=engine, db=db, auth=auth)
    client = TestClient(app)

    status = client.get("/api/auth/status").json()
    assert status["email_auth_enabled"] is True
    assert status["google_enabled"] is True
    assert status["authenticated"] is False

    # Short password rejected (400)
    r_short = client.post(
        "/api/auth/register",
        json={"name": "Sam", "email": "sam@example.com", "password": "short"},
    )
    assert r_short.status_code == 400

    # Valid email + password sign-up logs user in immediately
    r_reg = client.post(
        "/api/auth/register",
        json={"name": "Sam", "email": "Sam@Example.com", "password": "strongpassword123"},
    )
    assert r_reg.status_code == 200
    assert r_reg.json()["authenticated"] is True
    assert r_reg.json()["user"]["email"] == "sam@example.com"
    assert r_reg.json()["user"]["method"] == "email"

    # Duplicate email returns 409
    r_dup = client.post(
        "/api/auth/register",
        json={"name": "Sam2", "email": "sam@example.com", "password": "strongpassword123"},
    )
    assert r_dup.status_code == 409

    # Logout, verify wrong password fails (401), then valid login succeeds
    client.post("/api/auth/logout")
    assert client.get("/api/history").status_code == 401
    assert (
        client.post(
            "/api/auth/login-email",
            json={"email": "sam@example.com", "password": "wrongpassword"},
        ).status_code
        == 401
    )
    r_login = client.post(
        "/api/auth/login-email",
        json={"email": "sam@example.com", "password": "strongpassword123"},
    )
    assert r_login.status_code == 200
    assert client.get("/api/history").status_code == 200

    # Custom Google button OAuth access_token flow also works cleanly
    g_client = TestClient(app)
    r_google = g_client.post(
        "/api/auth/google",
        json={"access_token": "valid-google-access-token"},
    )
    assert r_google.status_code == 200
    assert r_google.json()["user"]["email"] == "gmailuser@gmail.com"
    assert g_client.get("/api/history").status_code == 200
