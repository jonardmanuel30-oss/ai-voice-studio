"""Unit tests for backend/auth.py (passcode auth, tokens, and rate limiting)."""

from __future__ import annotations

from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from auth import AuthManager  # noqa: E402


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
