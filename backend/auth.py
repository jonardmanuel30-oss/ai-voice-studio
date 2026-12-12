"""Lightweight optional passcode authentication for online deployments."""

from __future__ import annotations

import base64
from collections import deque
import hashlib
import hmac
import threading
import time

from config import get_session_secret, get_studio_password

SESSION_COOKIE_NAME = "avs_session"
SESSION_TTL_SECONDS = 7 * 24 * 60 * 60  # 7 days
LOGIN_MAX_ATTEMPTS = 10
LOGIN_WINDOW_SECONDS = 300  # 5 minutes


class AuthManager:
    """Manages optional passcode verification, signed session tokens, and login rate limits."""

    def __init__(
        self,
        password: str | None = None,
        session_secret: str | None = None,
        session_ttl_seconds: int = SESSION_TTL_SECONDS,
        max_attempts: int = LOGIN_MAX_ATTEMPTS,
        window_seconds: int = LOGIN_WINDOW_SECONDS,
    ) -> None:
        self._password = (
            password.strip()
            if isinstance(password, str) and password.strip()
            else None
        )
        self._session_ttl_seconds = max(60, int(session_ttl_seconds))
        self._max_attempts = max(1, int(max_attempts))
        self._window_seconds = max(10, int(window_seconds))
        self._attempts: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

        raw_secret = (
            session_secret.strip()
            if isinstance(session_secret, str) and session_secret.strip()
            else None
        )
        if self._password is None:
            self._signing_key = b""
        elif raw_secret is not None:
            self._signing_key = hashlib.sha256(raw_secret.encode("utf-8")).digest()
        else:
            # Deterministic derivation from the server-only password so sessions
            # survive Hugging Face Space sleep/wake restarts cleanly.
            self._signing_key = hashlib.sha256(
                f"ai-voice-studio-session-v1:{self._password}".encode("utf-8")
            ).digest()

    @classmethod
    def from_env(cls) -> AuthManager:
        return cls(
            password=get_studio_password(),
            session_secret=get_session_secret(),
        )

    @property
    def enabled(self) -> bool:
        return self._password is not None

    def _prune_attempts_locked(self, client_key: str, now: float) -> deque[float]:
        bucket = self._attempts.setdefault(client_key, deque())
        cutoff = now - self._window_seconds
        while bucket and bucket[0] < cutoff:
            bucket.popleft()
        return bucket

    def is_rate_limited(self, client_key: str, now: float | None = None) -> bool:
        current_time = time.time() if now is None else now
        with self._lock:
            bucket = self._prune_attempts_locked(client_key, current_time)
            return len(bucket) >= self._max_attempts

    def record_failed_attempt(self, client_key: str, now: float | None = None) -> None:
        current_time = time.time() if now is None else now
        with self._lock:
            bucket = self._prune_attempts_locked(client_key, current_time)
            bucket.append(current_time)

    def clear_attempts(self, client_key: str) -> None:
        with self._lock:
            self._attempts.pop(client_key, None)

    def verify_password(self, candidate: str) -> bool:
        if not self.enabled or self._password is None:
            return True
        if not isinstance(candidate, str):
            return False
        return hmac.compare_digest(candidate.encode("utf-8"), self._password.encode("utf-8"))

    def create_session_token(self, now: float | None = None) -> str:
        if not self.enabled:
            return ""
        issued_at = int(time.time() if now is None else now)
        expires_at = issued_at + self._session_ttl_seconds
        payload = f"{issued_at}:{expires_at}".encode("ascii")
        encoded_payload = base64.urlsafe_b64encode(payload).decode("ascii")
        signature = hmac.new(
            self._signing_key,
            encoded_payload.encode("ascii"),
            hashlib.sha256,
        ).hexdigest()
        return f"{encoded_payload}.{signature}"

    def verify_session_token(self, token: str | None, now: float | None = None) -> bool:
        if not self.enabled:
            return True
        if not token or "." not in token:
            return False

        parts = token.split(".", 1)
        if len(parts) != 2:
            return False
        encoded_payload, provided_sig = parts

        expected_sig = hmac.new(
            self._signing_key,
            encoded_payload.encode("ascii"),
            hashlib.sha256,
        ).hexdigest()
        if not hmac.compare_digest(provided_sig, expected_sig):
            return False

        try:
            decoded = base64.urlsafe_b64decode(encoded_payload.encode("ascii")).decode("ascii")
            issued_str, expires_str = decoded.split(":", 1)
            issued_at = int(issued_str)
            expires_at = int(expires_str)
        except Exception:
            return False

        current_time = int(time.time() if now is None else now)
        return issued_at <= current_time + 60 and current_time < expires_at
