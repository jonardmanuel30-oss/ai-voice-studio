"""Authentication manager supporting Sign in with Google (Gmail) and optional passcode."""

from __future__ import annotations

import base64
from collections import deque
from dataclasses import dataclass
import hashlib
import hmac
import json
import threading
import time
from typing import Any, Callable

from google.auth.transport import requests as google_requests
from google.oauth2 import id_token as google_id_token

from config import (
    get_allowed_emails,
    get_google_client_id,
    get_session_secret,
    get_studio_password,
)

SESSION_COOKIE_NAME = "avs_session"
SESSION_TTL_SECONDS = 7 * 24 * 60 * 60  # 7 days
LOGIN_MAX_ATTEMPTS = 10
LOGIN_WINDOW_SECONDS = 300  # 5 minutes
VALID_GOOGLE_ISSUERS = {"accounts.google.com", "https://accounts.google.com"}


class AuthError(Exception):
    """Base authentication error."""


class AuthInvalidCredentialError(AuthError):
    """Raised when a Google ID token or passcode is invalid."""


class AuthForbiddenError(AuthError):
    """Raised when a verified Google account is not in ALLOWED_EMAILS."""


@dataclass(frozen=True)
class SessionUser:
    email: str | None = None
    name: str | None = None
    method: str = "passcode"


GoogleVerifierFn = Callable[[str, str], dict[str, Any]]


def _default_google_verifier(credential: str, client_id: str) -> dict[str, Any]:
    request_adapter = google_requests.Request()
    return google_id_token.verify_oauth2_token(
        credential,
        request_adapter,
        audience=client_id,
    )


class AuthManager:
    """Manages Sign in with Google (Gmail allowlist), optional passcode, and signed cookies."""

    def __init__(
        self,
        password: str | None = None,
        google_client_id: str | None = None,
        allowed_emails: set[str] | list[str] | None = None,
        session_secret: str | None = None,
        session_ttl_seconds: int = SESSION_TTL_SECONDS,
        max_attempts: int = LOGIN_MAX_ATTEMPTS,
        window_seconds: int = LOGIN_WINDOW_SECONDS,
        google_verifier: GoogleVerifierFn | None = None,
    ) -> None:
        self._password = (
            password.strip()
            if isinstance(password, str) and password.strip()
            else None
        )
        self._google_client_id = (
            google_client_id.strip()
            if isinstance(google_client_id, str) and google_client_id.strip()
            else None
        )
        self._allowed_emails = (
            {str(e).strip().lower() for e in allowed_emails if str(e).strip()}
            if allowed_emails
            else set()
        )
        self._google_verifier = google_verifier or _default_google_verifier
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
        if not self.enabled:
            self._signing_key = b""
        elif raw_secret is not None:
            self._signing_key = hashlib.sha256(raw_secret.encode("utf-8")).digest()
        else:
            # Deterministic derivation from server-only config so sessions
            # survive Hugging Face Space sleep/wake restarts cleanly.
            seed = f"ai-voice-studio-session-v2:{self._password or ''}:{self._google_client_id or ''}"
            self._signing_key = hashlib.sha256(seed.encode("utf-8")).digest()

    @classmethod
    def from_env(cls) -> AuthManager:
        return cls(
            password=get_studio_password(),
            google_client_id=get_google_client_id(),
            allowed_emails=get_allowed_emails(),
            session_secret=get_session_secret(),
        )

    @property
    def enabled(self) -> bool:
        return self._google_client_id is not None or self._password is not None

    @property
    def google_enabled(self) -> bool:
        return self._google_client_id is not None

    @property
    def google_client_id(self) -> str | None:
        return self._google_client_id

    @property
    def password_enabled(self) -> bool:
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
        if not self.enabled:
            return True
        if not self.password_enabled or self._password is None:
            return False
        if not isinstance(candidate, str):
            return False
        return hmac.compare_digest(
            candidate.encode("utf-8"), self._password.encode("utf-8")
        )

    def verify_google_credential(self, credential: str) -> SessionUser:
        if not self.google_enabled or not self._google_client_id:
            raise AuthInvalidCredentialError("Google Sign-In is not enabled on this server.")
        if not isinstance(credential, str) or not credential.strip():
            raise AuthInvalidCredentialError("Missing Google credential token.")

        try:
            claims = self._google_verifier(credential.strip(), self._google_client_id)
        except Exception as exc:
            raise AuthInvalidCredentialError(
                "Invalid or expired Google Sign-In token."
            ) from exc

        if not isinstance(claims, dict):
            raise AuthInvalidCredentialError("Invalid Google token payload.")

        issuer = str(claims.get("iss", ""))
        if issuer not in VALID_GOOGLE_ISSUERS:
            raise AuthInvalidCredentialError("Unexpected Google token issuer.")

        if claims.get("email_verified") is not True:
            raise AuthInvalidCredentialError("Your Google email address must be verified.")

        email = str(claims.get("email", "")).strip().lower()
        if not email:
            raise AuthInvalidCredentialError("Google account did not include an email address.")

        # Open Gmail sign-in by default when ALLOWED_EMAILS is unset or '*'.
        # If specific emails are configured in ALLOWED_EMAILS, enforce that allowlist.
        if (
            self._allowed_emails
            and "*" not in self._allowed_emails
            and email not in self._allowed_emails
        ):
            raise AuthForbiddenError(
                f"Access denied: {email} is not authorized to use this private studio."
            )

        display_name = str(claims.get("name") or email.split("@")[0]).strip()
        return SessionUser(email=email, name=display_name, method="google")

    def create_session_token(
        self,
        user: SessionUser | None = None,
        now: float | None = None,
    ) -> str:
        if not self.enabled:
            return ""
        issued_at = int(time.time() if now is None else now)
        expires_at = issued_at + self._session_ttl_seconds
        session_user = user or SessionUser(method="passcode")
        payload_obj = {
            "iat": issued_at,
            "exp": expires_at,
            "email": session_user.email,
            "name": session_user.name,
            "method": session_user.method,
        }
        payload_bytes = json.dumps(payload_obj, separators=(",", ":")).encode("utf-8")
        encoded_payload = base64.urlsafe_b64encode(payload_bytes).decode("ascii")
        signature = hmac.new(
            self._signing_key,
            encoded_payload.encode("ascii"),
            hashlib.sha256,
        ).hexdigest()
        return f"{encoded_payload}.{signature}"

    def parse_session_token(
        self,
        token: str | None,
        now: float | None = None,
    ) -> SessionUser | None:
        if not self.enabled:
            return SessionUser(method="none")
        if not token or "." not in token:
            return None

        parts = token.split(".", 1)
        if len(parts) != 2:
            return None
        encoded_payload, provided_sig = parts

        expected_sig = hmac.new(
            self._signing_key,
            encoded_payload.encode("ascii"),
            hashlib.sha256,
        ).hexdigest()
        if not hmac.compare_digest(provided_sig, expected_sig):
            return None

        try:
            raw = base64.urlsafe_b64decode(encoded_payload.encode("ascii")).decode("utf-8")
            data = json.loads(raw)
            issued_at = int(data["iat"])
            expires_at = int(data["exp"])
        except Exception:
            return None

        current_time = int(time.time() if now is None else now)
        if not (issued_at <= current_time + 60 and current_time < expires_at):
            return None

        return SessionUser(
            email=data.get("email"),
            name=data.get("name"),
            method=str(data.get("method") or "passcode"),
        )

    def verify_session_token(self, token: str | None, now: float | None = None) -> bool:
        return self.parse_session_token(token, now=now) is not None
