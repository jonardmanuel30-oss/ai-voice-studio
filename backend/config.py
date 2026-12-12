"""Environment-driven configuration for local and cloud (Docker / HF Spaces) deployments."""

from __future__ import annotations

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

DEFAULT_CORS_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]


def get_data_dir() -> Path:
    raw = os.getenv("DATA_DIR", "").strip()
    return Path(raw).resolve() if raw else PROJECT_ROOT


def get_models_dir() -> Path:
    raw = os.getenv("MODELS_DIR", "").strip()
    return Path(raw).resolve() if raw else (PROJECT_ROOT / "models" / "kokoro")


def get_model_filename() -> str:
    raw = os.getenv("MODEL_FILENAME", "").strip()
    return raw if raw else "kokoro-v1.0.onnx"


def get_model_path() -> Path:
    return get_models_dir() / get_model_filename()


def get_voices_path() -> Path:
    return get_models_dir() / "voices-v1.0.bin"


def get_output_dir() -> Path:
    return get_data_dir() / "generated_audio"


def get_db_path() -> Path:
    return get_data_dir() / "ai_voice_studio.db"


def get_frontend_dist_dir() -> Path:
    raw = os.getenv("FRONTEND_DIST_DIR", "").strip()
    return Path(raw).resolve() if raw else (PROJECT_ROOT / "frontend" / "dist")


def get_cors_origins() -> list[str]:
    raw = os.getenv("CORS_ORIGINS", "").strip()
    if not raw:
        return list(DEFAULT_CORS_ORIGINS)
    origins = [item.strip().rstrip("/") for item in raw.split(",") if item.strip()]
    return origins or list(DEFAULT_CORS_ORIGINS)


def get_onnx_num_threads() -> int | None:
    raw = os.getenv("ONNX_NUM_THREADS", "").strip()
    if not raw:
        return None
    try:
        value = int(raw)
    except ValueError:
        return None
    return value if value > 0 else None


def get_low_memory_mode() -> bool:
    raw = os.getenv("LOW_MEMORY_MODE", "").strip().lower()
    return raw in {"1", "true", "yes", "on"}


def get_studio_password() -> str | None:
    raw = os.getenv("STUDIO_PASSWORD", "").strip()
    return raw if raw else None


def get_session_secret() -> str | None:
    raw = os.getenv("STUDIO_SESSION_SECRET", "").strip()
    return raw if raw else None


def get_google_client_id() -> str | None:
    raw = os.getenv("GOOGLE_CLIENT_ID", "").strip()
    return raw if raw else None


def get_allowed_emails() -> set[str]:
    raw = os.getenv("ALLOWED_EMAILS", "").strip()
    if not raw:
        return set()
    return {item.strip().lower() for item in raw.split(",") if item.strip()}


def get_email_auth_enabled() -> bool:
    raw = os.getenv("EMAIL_AUTH_ENABLED", "").strip().lower()
    return raw in {"1", "true", "yes", "on"}


def get_max_history_items() -> int:
    """Maximum saved generations to retain (0 disables auto-pruning)."""
    raw = os.getenv("MAX_HISTORY_ITEMS", "").strip()
    if not raw:
        return 100
    try:
        value = int(raw)
    except ValueError:
        return 100
    return max(0, value)


def get_free_daily_char_limit() -> int:
    """Daily character allowance for Free plan users (0 disables limit)."""
    raw = os.getenv("FREE_DAILY_CHAR_LIMIT", "").strip()
    if not raw:
        return 3000
    try:
        value = int(raw)
    except ValueError:
        return 3000
    return max(0, value)


def get_pro_daily_char_limit() -> int:
    """Daily character allowance for Pro plan users (0 disables limit)."""
    raw = os.getenv("PRO_DAILY_CHAR_LIMIT", "").strip()
    if not raw:
        return 100000
    try:
        value = int(raw)
    except ValueError:
        return 100000
    return max(0, value)


def get_admin_emails() -> set[str]:
    """Comma-separated owner/admin emails granted automatic Pro access."""
    raw = os.getenv("ADMIN_EMAILS", "").strip()
    if not raw:
        return set()
    return {item.strip().lower() for item in raw.split(",") if item.strip()}


def get_pro_checkout_url() -> str | None:
    """Optional external checkout URL (Lemon Squeezy / Paddle) for Pro upgrades."""
    raw = os.getenv("PRO_CHECKOUT_URL", "").strip()
    return raw if raw else None
