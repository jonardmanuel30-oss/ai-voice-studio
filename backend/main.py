"""FastAPI cloud backend for AI Voice Studio."""

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
import re

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from auth import (
    AuthForbiddenError,
    AuthInvalidCredentialError,
    AuthManager,
    MIN_USER_PASSWORD_LENGTH,
    SESSION_COOKIE_NAME,
    SESSION_TTL_SECONDS,
    SessionUser,
    hash_password,
    normalize_and_validate_email,
    verify_password_hash,
)
from config import (
    get_admin_emails,
    get_cors_origins,
    get_free_daily_char_limit,
    get_frontend_dist_dir,
    get_max_history_items,
    get_pro_checkout_url,
    get_pro_daily_char_limit,
)
from database import HistoryDatabase, HistoryEntry
from tts_engine import (
    DEFAULT_TURN_PAUSE_MS,
    DialogueSegmentInput,
    MAX_DIALOGUE_SEGMENTS,
    MAX_SPEED,
    MAX_TEXT_LENGTH,
    MAX_TURN_PAUSE_MS,
    MIN_SPEED,
    MIN_TURN_PAUSE_MS,
    TTSEngine,
    TTSGenerationError,
    TTSModelNotReadyError,
    TTSValidationError,
)

SAFE_WAV_FILENAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*\.wav$")
SAFE_VOICE_ID_RE = re.compile(r"^[a-z]{2}_[a-z0-9_]+$")
SAFE_ENTRY_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
SAFE_DOWNLOAD_STEM_RE = re.compile(r"[^A-Za-z0-9_-]+")


class GenerateRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=MAX_TEXT_LENGTH)
    voice: str = Field(default="af_heart", min_length=1, max_length=64)
    lang: str | None = Field(default=None, max_length=16)
    speed: float = Field(default=1.0, ge=MIN_SPEED, le=MAX_SPEED)


class DialogueSegmentRequest(BaseModel):
    speaker: str = Field(default="Speaker", min_length=1, max_length=64)
    text: str = Field(..., min_length=1, max_length=MAX_TEXT_LENGTH)
    voice: str = Field(..., min_length=1, max_length=64)
    lang: str | None = Field(default=None, max_length=16)
    speed: float = Field(default=1.0, ge=MIN_SPEED, le=MAX_SPEED)


class GenerateDialogueRequest(BaseModel):
    segments: list[DialogueSegmentRequest] = Field(
        ..., min_length=1, max_length=MAX_DIALOGUE_SEGMENTS
    )
    pause_ms: int = Field(
        default=DEFAULT_TURN_PAUSE_MS,
        ge=MIN_TURN_PAUSE_MS,
        le=MAX_TURN_PAUSE_MS,
    )


class GenerateResponse(BaseModel):
    id: str
    text: str
    filename: str
    audio_url: str
    subtitles_url: str | None = None
    bundle_url: str | None = None
    voice: str
    lang: str
    speed: float
    duration_seconds: float
    sample_rate: int
    file_size_bytes: int
    generation_seconds: float
    chunks_count: int
    created_at: str


class HistoryItemResponse(GenerateResponse):
    audio_exists: bool


class HistoryListResponse(BaseModel):
    items: list[HistoryItemResponse]


class DeleteHistoryResponse(BaseModel):
    deleted: bool
    id: str
    file_deleted: bool


class PreviewResponse(BaseModel):
    voice: str
    lang: str
    audio_url: str
    duration_seconds: float
    sample_rate: int
    cached: bool


class LoginRequest(BaseModel):
    password: str = Field(..., min_length=1, max_length=256)


class EmailRegisterRequest(BaseModel):
    name: str = Field(default="", max_length=80)
    email: str = Field(..., min_length=3, max_length=254)
    password: str = Field(..., min_length=1, max_length=256)


class EmailLoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=254)
    password: str = Field(..., min_length=1, max_length=256)


class GoogleLoginRequest(BaseModel):
    credential: str | None = Field(default=None, max_length=8192)
    access_token: str | None = Field(default=None, max_length=8192)


class AuthUserResponse(BaseModel):
    email: str | None = None
    name: str | None = None
    method: str
    plan: str = "free"


class AuthStatusResponse(BaseModel):
    auth_enabled: bool
    authenticated: bool
    email_auth_enabled: bool = False
    google_enabled: bool = False
    google_client_id: str | None = None
    password_enabled: bool = False
    user: AuthUserResponse | None = None


class UsageResponse(BaseModel):
    plan: str
    used_today: int
    daily_limit: int
    remaining_today: int | None = None
    checkout_url: str | None = None


def _is_https_request(request: Request) -> bool:
    forwarded_proto = request.headers.get("x-forwarded-proto", "").split(",")[0].strip().lower()
    if forwarded_proto:
        return forwarded_proto == "https"
    return request.url.scheme == "https"


def _client_ip(request: Request) -> str:
    forwarded_for = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    if forwarded_for:
        return forwarded_for
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def _sanitize_download_name(
    raw_name: str | None,
    fallback_filename: str,
    extension: str = ".wav",
) -> str:
    ext = extension if extension.startswith(".") else f".{extension}"
    if not raw_name or not raw_name.strip():
        return fallback_filename
    stem = raw_name.strip()
    for known in (".wav", ".srt", ".zip"):
        if stem.lower().endswith(known):
            stem = stem[: -len(known)]
            break
    cleaned = SAFE_DOWNLOAD_STEM_RE.sub("_", stem).strip("_-")
    if not cleaned:
        return fallback_filename
    return f"{cleaned[:80]}{ext}"


def _entry_to_response(entry: HistoryEntry, output_dir_resolved) -> HistoryItemResponse:
    audio_exists = False
    subtitles_url: str | None = None
    bundle_url: str | None = None
    if SAFE_WAV_FILENAME_RE.match(entry.filename) and ".." not in entry.filename:
        candidate = (output_dir_resolved / entry.filename).resolve()
        if candidate.parent == output_dir_resolved:
            audio_exists = candidate.is_file()
            stem = candidate.stem
            if (output_dir_resolved / f"{stem}.srt").is_file():
                subtitles_url = f"/api/audio/{entry.filename}/subtitles"
            if (output_dir_resolved / f"{stem}.zip").is_file():
                bundle_url = f"/api/audio/{entry.filename}/bundle"

    return HistoryItemResponse(
        id=entry.id,
        text=entry.text,
        filename=entry.filename,
        audio_url=f"/api/audio/{entry.filename}",
        subtitles_url=subtitles_url,
        bundle_url=bundle_url,
        voice=entry.voice,
        lang=entry.lang,
        speed=entry.speed,
        duration_seconds=entry.duration_seconds,
        sample_rate=entry.sample_rate,
        file_size_bytes=entry.file_size_bytes,
        generation_seconds=entry.generation_seconds,
        chunks_count=entry.chunks_count,
        created_at=entry.created_at,
        audio_exists=audio_exists,
    )


def create_app(
    engine: TTSEngine | None = None,
    db: HistoryDatabase | None = None,
    frontend_dist_dir: Path | None = None,
    auth: AuthManager | None = None,
    max_history_items: int | None = None,
    free_daily_char_limit: int | None = None,
    pro_daily_char_limit: int | None = None,
    admin_emails: set[str] | None = None,
    pro_checkout_url: str | None = None,
) -> FastAPI:
    tts_engine = engine or TTSEngine()
    history_db = db or HistoryDatabase()
    auth_manager = auth if auth is not None else AuthManager.from_env()
    retention_limit = (
        max(0, int(max_history_items))
        if max_history_items is not None
        else get_max_history_items()
    )
    free_limit = (
        max(0, int(free_daily_char_limit))
        if free_daily_char_limit is not None
        else get_free_daily_char_limit()
    )
    pro_limit = (
        max(0, int(pro_daily_char_limit))
        if pro_daily_char_limit is not None
        else get_pro_daily_char_limit()
    )
    admins = (
        {e.strip().lower() for e in admin_emails if e.strip()}
        if admin_emails is not None
        else get_admin_emails()
    )
    checkout_url = (
        pro_checkout_url if pro_checkout_url is not None else get_pro_checkout_url()
    )
    dist_dir = (
        Path(frontend_dist_dir).resolve()
        if frontend_dist_dir is not None
        else get_frontend_dist_dir().resolve()
    )

    api = FastAPI(
        title="AI Voice Studio API",
        version="1.0.0",
        description="Online AI text-to-speech studio API powered by Kokoro-82M (ONNX).",
    )

    api.add_middleware(
        CORSMiddleware,
        allow_origins=get_cors_origins(),
        allow_credentials=True,
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )

    def require_auth(request: Request) -> SessionUser:
        if not auth_manager.enabled:
            return SessionUser(method="none")
        token = request.cookies.get(SESSION_COOKIE_NAME)
        user = auth_manager.parse_session_token(token)
        if user is None:
            raise HTTPException(
                status_code=401,
                detail="Authentication required. Please sign in to AI Voice Studio.",
            )
        return user

    def _delete_audio_file_if_present(filename: str) -> bool:
        if not SAFE_WAV_FILENAME_RE.match(filename) or ".." in filename:
            return False
        output_root = tts_engine.output_dir.resolve()
        candidate = (output_root / filename).resolve()
        if candidate.parent != output_root:
            return False
        deleted_main = False
        if candidate.is_file():
            candidate.unlink()
            deleted_main = True
        stem = candidate.stem
        for sidecar_ext in (".srt", ".zip"):
            sidecar = (output_root / f"{stem}{sidecar_ext}").resolve()
            if sidecar.parent == output_root and sidecar.is_file():
                sidecar.unlink()
        return deleted_main

    def _prune_excess_history() -> None:
        if retention_limit <= 0:
            return
        pruned_entries = history_db.prune_oldest(max_items=retention_limit)
        for entry in pruned_entries:
            _delete_audio_file_if_present(entry.filename)

    @api.get("/api/health")
    def health() -> dict[str, object]:
        return {
            "status": "ok",
            "model_files_present": tts_engine.is_model_files_present(),
            "model_loaded": tts_engine.is_loaded(),
            "max_text_length": MAX_TEXT_LENGTH,
            "max_history_items": retention_limit,
            "auth_enabled": auth_manager.enabled,
        }

    def _resolve_user_plan(user: SessionUser) -> str:
        if not user.email:
            return "pro"
        normalized = user.email.strip().lower()
        if normalized in admins:
            return "pro"
        db_user = history_db.get_user(normalized)
        return db_user.plan if db_user is not None else "free"

    def _get_usage_summary(user: SessionUser) -> UsageResponse:
        plan = _resolve_user_plan(user)
        if not user.email:
            return UsageResponse(
                plan="pro",
                used_today=0,
                daily_limit=0,
                remaining_today=None,
                checkout_url=checkout_url,
            )
        limit = pro_limit if plan == "pro" else free_limit
        used = history_db.get_daily_usage(user.email)
        remaining = max(0, limit - used) if limit > 0 else None
        return UsageResponse(
            plan=plan,
            used_today=used,
            daily_limit=limit,
            remaining_today=remaining,
            checkout_url=checkout_url,
        )

    def _enforce_quota(user: SessionUser, requested_chars: int) -> None:
        if not user.email or requested_chars <= 0:
            return
        summary = _get_usage_summary(user)
        if summary.daily_limit > 0 and (summary.used_today + requested_chars) > summary.daily_limit:
            remaining = summary.remaining_today or 0
            if summary.plan == "free":
                detail = (
                    f"Daily Free limit reached ({summary.used_today:,} / {summary.daily_limit:,} characters used today; "
                    f"{remaining:,} remaining). Upgrade to Pro for {pro_limit:,} characters/day or try again tomorrow."
                )
            else:
                detail = (
                    f"Daily Pro limit reached ({summary.used_today:,} / {summary.daily_limit:,} characters used today). "
                    f"Your quota resets at 00:00 UTC."
                )
            raise HTTPException(status_code=402, detail=detail)

    def _build_auth_status(
        authenticated: bool,
        user: SessionUser | None = None,
    ) -> AuthStatusResponse:
        user_payload = None
        if authenticated and user is not None and user.method != "none":
            plan = _resolve_user_plan(user)
            user_payload = AuthUserResponse(
                email=user.email,
                name=user.name,
                method=user.method,
                plan=plan,
            )
        return AuthStatusResponse(
            auth_enabled=auth_manager.enabled,
            authenticated=authenticated,
            email_auth_enabled=auth_manager.email_auth_enabled,
            google_enabled=auth_manager.google_enabled,
            google_client_id=auth_manager.google_client_id,
            password_enabled=auth_manager.password_enabled,
            user=user_payload,
        )

    def _set_session_cookie(request: Request, response: Response, user: SessionUser) -> None:
        token = auth_manager.create_session_token(user=user)
        https = _is_https_request(request)
        response.set_cookie(
            key=SESSION_COOKIE_NAME,
            value=token,
            max_age=SESSION_TTL_SECONDS,
            httponly=True,
            secure=https,
            samesite="none" if https else "lax",
            path="/",
        )

    @api.get("/api/auth/status", response_model=AuthStatusResponse)
    def auth_status(request: Request) -> AuthStatusResponse:
        if not auth_manager.enabled:
            return _build_auth_status(authenticated=True)
        token = request.cookies.get(SESSION_COOKIE_NAME)
        user = auth_manager.parse_session_token(token)
        return _build_auth_status(authenticated=user is not None, user=user)

    @api.post("/api/auth/register", response_model=AuthStatusResponse)
    def auth_register_email(
        payload: EmailRegisterRequest,
        request: Request,
        response: Response,
    ) -> AuthStatusResponse:
        if not auth_manager.email_auth_enabled:
            raise HTTPException(
                status_code=400,
                detail="Email sign-up is not enabled on this server.",
            )

        client_key = _client_ip(request)
        if auth_manager.is_rate_limited(client_key):
            raise HTTPException(
                status_code=429,
                detail="Too many attempts. Please wait a few minutes and try again.",
            )

        try:
            email = normalize_and_validate_email(payload.email)
            auth_manager.check_email_allowed(email)
        except AuthForbiddenError as exc:
            auth_manager.record_failed_attempt(client_key)
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except AuthInvalidCredentialError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        if len(payload.password) < MIN_USER_PASSWORD_LENGTH:
            raise HTTPException(
                status_code=400,
                detail=f"Password must be at least {MIN_USER_PASSWORD_LENGTH} characters long.",
            )

        pw_hash = hash_password(payload.password)
        display_name = payload.name.strip() or email.split("@")[0]
        created = history_db.create_email_user(
            email=email,
            name=display_name,
            password_hash=pw_hash,
        )
        if created is None:
            raise HTTPException(
                status_code=409,
                detail="An account with this email already exists. Please sign in instead.",
            )

        auth_manager.clear_attempts(client_key)
        user = SessionUser(email=created.email, name=created.name, method="email")
        _set_session_cookie(request, response, user)
        return _build_auth_status(authenticated=True, user=user)

    @api.post("/api/auth/login-email", response_model=AuthStatusResponse)
    def auth_login_email(
        payload: EmailLoginRequest,
        request: Request,
        response: Response,
    ) -> AuthStatusResponse:
        if not auth_manager.email_auth_enabled:
            raise HTTPException(
                status_code=400,
                detail="Email login is not enabled on this server.",
            )

        client_key = _client_ip(request)
        if auth_manager.is_rate_limited(client_key):
            raise HTTPException(
                status_code=429,
                detail="Too many failed sign-in attempts. Please wait a few minutes and try again.",
            )

        try:
            email = normalize_and_validate_email(payload.email)
        except AuthInvalidCredentialError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        db_user = history_db.get_user(email)
        if db_user is None:
            auth_manager.record_failed_attempt(client_key)
            raise HTTPException(status_code=401, detail="Invalid email or password.")

        if not db_user.password_hash:
            raise HTTPException(
                status_code=401,
                detail="This email was registered with Google. Click 'Continue with Google' to sign in.",
            )

        if not verify_password_hash(payload.password, db_user.password_hash):
            auth_manager.record_failed_attempt(client_key)
            raise HTTPException(status_code=401, detail="Invalid email or password.")

        try:
            auth_manager.check_email_allowed(db_user.email)
        except AuthForbiddenError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc

        history_db.touch_user_login(db_user.email)
        auth_manager.clear_attempts(client_key)
        user = SessionUser(email=db_user.email, name=db_user.name, method="email")
        _set_session_cookie(request, response, user)
        return _build_auth_status(authenticated=True, user=user)

    @api.post("/api/auth/google", response_model=AuthStatusResponse)
    def auth_google_login(
        payload: GoogleLoginRequest,
        request: Request,
        response: Response,
    ) -> AuthStatusResponse:
        if not auth_manager.google_enabled:
            raise HTTPException(
                status_code=400,
                detail="Sign in with Google is not configured on this server.",
            )

        client_key = _client_ip(request)
        if auth_manager.is_rate_limited(client_key):
            raise HTTPException(
                status_code=429,
                detail="Too many failed sign-in attempts. Please wait a few minutes and try again.",
            )

        try:
            if payload.access_token and payload.access_token.strip():
                user = auth_manager.verify_google_access_token(payload.access_token)
            elif payload.credential and payload.credential.strip():
                user = auth_manager.verify_google_credential(payload.credential)
            else:
                raise AuthInvalidCredentialError("Missing Google sign-in token.")
        except AuthForbiddenError as exc:
            auth_manager.record_failed_attempt(client_key)
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except AuthInvalidCredentialError as exc:
            auth_manager.record_failed_attempt(client_key)
            raise HTTPException(status_code=401, detail=str(exc)) from exc

        auth_manager.clear_attempts(client_key)
        if user.email:
            history_db.upsert_user(user.email, user.name or user.email)
        _set_session_cookie(request, response, user)
        return _build_auth_status(authenticated=True, user=user)

    @api.post("/api/auth/login", response_model=AuthStatusResponse)
    def auth_login(
        payload: LoginRequest,
        request: Request,
        response: Response,
    ) -> AuthStatusResponse:
        if not auth_manager.enabled:
            return _build_auth_status(authenticated=True)
        if not auth_manager.password_enabled:
            raise HTTPException(
                status_code=400,
                detail="Passcode login is disabled. Please use Sign in with Google.",
            )

        client_key = _client_ip(request)
        if auth_manager.is_rate_limited(client_key):
            raise HTTPException(
                status_code=429,
                detail="Too many failed passcode attempts. Please wait a few minutes and try again.",
            )

        if not auth_manager.verify_password(payload.password):
            auth_manager.record_failed_attempt(client_key)
            raise HTTPException(status_code=401, detail="Incorrect passcode.")

        auth_manager.clear_attempts(client_key)
        user = SessionUser(method="passcode")
        _set_session_cookie(request, response, user)
        return _build_auth_status(authenticated=True, user=user)

    @api.post("/api/auth/logout", response_model=AuthStatusResponse)
    def auth_logout(request: Request, response: Response) -> AuthStatusResponse:
        https = _is_https_request(request)
        response.delete_cookie(
            key=SESSION_COOKIE_NAME,
            path="/",
            secure=https,
            samesite="none" if https else "lax",
        )
        return _build_auth_status(authenticated=not auth_manager.enabled)

    @api.get("/api/usage", response_model=UsageResponse)
    def get_usage(
        current_user: SessionUser = Depends(require_auth),
    ) -> UsageResponse:
        return _get_usage_summary(current_user)

    @api.get("/api/voices", dependencies=[Depends(require_auth)])
    def list_voices() -> dict[str, object]:
        try:
            voices = [asdict(v) for v in tts_engine.list_voices()]
        except TTSModelNotReadyError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        return {
            "voices": voices,
            "languages": tts_engine.list_languages(),
        }

    @api.post(
        "/api/voices/{voice_id}/preview",
        response_model=PreviewResponse,
        dependencies=[Depends(require_auth)],
    )
    def create_voice_preview(voice_id: str) -> PreviewResponse:
        if not SAFE_VOICE_ID_RE.match(voice_id):
            raise HTTPException(status_code=400, detail="Invalid voice ID.")
        try:
            preview = tts_engine.get_or_create_voice_preview(voice_id)
        except TTSValidationError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except TTSModelNotReadyError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except TTSGenerationError as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc

        return PreviewResponse(
            voice=preview.voice,
            lang=preview.lang,
            audio_url=f"/api/voices/{preview.voice}/preview/audio",
            duration_seconds=preview.duration_seconds,
            sample_rate=preview.sample_rate,
            cached=preview.cached,
        )

    @api.get("/api/voices/{voice_id}/preview/audio", dependencies=[Depends(require_auth)])
    def get_voice_preview_audio(voice_id: str) -> FileResponse:
        if not SAFE_VOICE_ID_RE.match(voice_id):
            raise HTTPException(status_code=400, detail="Invalid voice ID.")
        try:
            preview_path = tts_engine.get_preview_path(voice_id)
        except TTSValidationError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except TTSModelNotReadyError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

        if not preview_path.is_file():
            raise HTTPException(status_code=404, detail="Voice preview not generated yet.")

        return FileResponse(path=str(preview_path), media_type="audio/wav")

    @api.post(
        "/api/generate",
        response_model=GenerateResponse,
    )
    def generate_audio(
        payload: GenerateRequest,
        current_user: SessionUser = Depends(require_auth),
    ) -> GenerateResponse:
        cleaned_chars = len(payload.text.strip())
        _enforce_quota(current_user, cleaned_chars)
        try:
            result = tts_engine.generate_wav(
                text=payload.text,
                voice=payload.voice,
                lang=payload.lang,
                speed=payload.speed,
            )
        except TTSValidationError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except TTSModelNotReadyError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except TTSGenerationError as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc

        if current_user.email:
            history_db.record_usage(current_user.email, cleaned_chars)

        saved = history_db.add_entry(
            entry_id=result.id,
            owner_email=current_user.email or "",
            text=payload.text.strip(),
            voice=result.voice,
            lang=result.lang,
            speed=result.speed,
            filename=result.filename,
            duration_seconds=result.duration_seconds,
            sample_rate=result.sample_rate,
            file_size_bytes=result.file_size_bytes,
            generation_seconds=result.generation_seconds,
            chunks_count=result.chunks_count,
        )
        _prune_excess_history()

        return GenerateResponse(
            id=saved.id,
            text=saved.text,
            filename=saved.filename,
            audio_url=f"/api/audio/{saved.filename}",
            subtitles_url=(
                f"/api/audio/{saved.filename}/subtitles" if result.srt_filename else None
            ),
            bundle_url=(
                f"/api/audio/{saved.filename}/bundle" if result.bundle_filename else None
            ),
            voice=saved.voice,
            lang=saved.lang,
            speed=saved.speed,
            duration_seconds=saved.duration_seconds,
            sample_rate=saved.sample_rate,
            file_size_bytes=saved.file_size_bytes,
            generation_seconds=saved.generation_seconds,
            chunks_count=saved.chunks_count,
            created_at=saved.created_at,
        )

    @api.post(
        "/api/generate-dialogue",
        response_model=GenerateResponse,
    )
    def generate_dialogue_audio(
        payload: GenerateDialogueRequest,
        current_user: SessionUser = Depends(require_auth),
    ) -> GenerateResponse:
        total_chars = sum(len(seg.text.strip()) for seg in payload.segments)
        _enforce_quota(current_user, total_chars)
        engine_segments = [
            DialogueSegmentInput(
                speaker=seg.speaker.strip(),
                text=seg.text,
                voice=seg.voice,
                lang=seg.lang,
                speed=seg.speed,
            )
            for seg in payload.segments
        ]
        try:
            result = tts_engine.generate_dialogue_wav(
                segments=engine_segments,
                pause_ms=payload.pause_ms,
            )
        except TTSValidationError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except TTSModelNotReadyError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except TTSGenerationError as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc

        if current_user.email:
            history_db.record_usage(current_user.email, total_chars)

        formatted_script = "\n".join(
            f"{seg.speaker.strip()}: {seg.text.strip()}" for seg in payload.segments
        )
        saved = history_db.add_entry(
            entry_id=result.id,
            owner_email=current_user.email or "",
            text=formatted_script,
            voice=result.voice,
            lang=result.lang,
            speed=result.speed,
            filename=result.filename,
            duration_seconds=result.duration_seconds,
            sample_rate=result.sample_rate,
            file_size_bytes=result.file_size_bytes,
            generation_seconds=result.generation_seconds,
            chunks_count=result.chunks_count,
        )
        _prune_excess_history()

        return GenerateResponse(
            id=saved.id,
            text=saved.text,
            filename=saved.filename,
            audio_url=f"/api/audio/{saved.filename}",
            subtitles_url=(
                f"/api/audio/{saved.filename}/subtitles" if result.srt_filename else None
            ),
            bundle_url=(
                f"/api/audio/{saved.filename}/bundle" if result.bundle_filename else None
            ),
            voice=saved.voice,
            lang=saved.lang,
            speed=saved.speed,
            duration_seconds=saved.duration_seconds,
            sample_rate=saved.sample_rate,
            file_size_bytes=saved.file_size_bytes,
            generation_seconds=saved.generation_seconds,
            chunks_count=saved.chunks_count,
            created_at=saved.created_at,
        )

    @api.get(
        "/api/history",
        response_model=HistoryListResponse,
    )
    def get_history(
        limit: int = Query(default=100, ge=1, le=500),
        current_user: SessionUser = Depends(require_auth),
    ) -> HistoryListResponse:
        owner_filter = current_user.email if current_user.email else None
        entries = history_db.list_entries(limit=limit, owner_email=owner_filter)
        output_root = tts_engine.output_dir.resolve()
        return HistoryListResponse(
            items=[_entry_to_response(entry, output_root) for entry in entries]
        )

    @api.delete(
        "/api/history/{generation_id}",
        response_model=DeleteHistoryResponse,
    )
    def delete_history_entry(
        generation_id: str,
        current_user: SessionUser = Depends(require_auth),
    ) -> DeleteHistoryResponse:
        if not SAFE_ENTRY_ID_RE.match(generation_id):
            raise HTTPException(status_code=400, detail="Invalid history ID.")

        owner_filter = current_user.email if current_user.email else None
        deleted_entry = history_db.delete_entry(generation_id, owner_email=owner_filter)
        if deleted_entry is None:
            raise HTTPException(status_code=404, detail="History entry not found.")

        file_deleted = _delete_audio_file_if_present(deleted_entry.filename)

        return DeleteHistoryResponse(
            deleted=True,
            id=generation_id,
            file_deleted=file_deleted,
        )

    @api.get("/api/audio/{filename}")
    def get_audio(
        filename: str,
        download: bool = Query(default=False),
        name: str | None = Query(default=None),
        current_user: SessionUser = Depends(require_auth),
    ) -> FileResponse:
        if not SAFE_WAV_FILENAME_RE.match(filename) or ".." in filename:
            raise HTTPException(status_code=400, detail="Invalid audio filename.")

        if current_user.email:
            record = history_db.get_entry_by_filename(filename)
            if (
                record is not None
                and record.owner_email
                and record.owner_email != current_user.email
            ):
                raise HTTPException(status_code=404, detail="Audio file not found.")

        output_root = tts_engine.output_dir.resolve()
        candidate = (output_root / filename).resolve()
        if candidate.parent != output_root or not candidate.is_file():
            raise HTTPException(status_code=404, detail="Audio file not found.")

        if download:
            download_name = _sanitize_download_name(name, filename)
            return FileResponse(
                path=str(candidate),
                media_type="audio/wav",
                filename=download_name,
            )

        return FileResponse(
            path=str(candidate),
            media_type="audio/wav",
        )

    def _resolve_owned_sidecar(
        filename: str,
        sidecar_ext: str,
        current_user: SessionUser,
    ) -> Path:
        if not SAFE_WAV_FILENAME_RE.match(filename) or ".." in filename:
            raise HTTPException(status_code=400, detail="Invalid audio filename.")

        if current_user.email:
            record = history_db.get_entry_by_filename(filename)
            if (
                record is not None
                and record.owner_email
                and record.owner_email != current_user.email
            ):
                raise HTTPException(status_code=404, detail="File not found.")

        output_root = tts_engine.output_dir.resolve()
        wav_path = (output_root / filename).resolve()
        sidecar = (output_root / f"{wav_path.stem}{sidecar_ext}").resolve()
        if sidecar.parent != output_root or not sidecar.is_file():
            raise HTTPException(status_code=404, detail="Export file not found.")
        return sidecar

    @api.get("/api/audio/{filename}/subtitles")
    def get_audio_subtitles(
        filename: str,
        name: str | None = Query(default=None),
        current_user: SessionUser = Depends(require_auth),
    ) -> FileResponse:
        srt_path = _resolve_owned_sidecar(filename, ".srt", current_user)
        download_name = _sanitize_download_name(name, srt_path.name, extension=".srt")
        return FileResponse(
            path=str(srt_path),
            media_type="text/plain; charset=utf-8",
            filename=download_name,
        )

    @api.get("/api/audio/{filename}/bundle")
    def get_audio_bundle(
        filename: str,
        name: str | None = Query(default=None),
        current_user: SessionUser = Depends(require_auth),
    ) -> FileResponse:
        zip_path = _resolve_owned_sidecar(filename, ".zip", current_user)
        download_name = _sanitize_download_name(name, zip_path.name, extension=".zip")
        return FileResponse(
            path=str(zip_path),
            media_type="application/zip",
            filename=download_name,
        )

    index_html = dist_dir / "index.html"
    assets_dir = dist_dir / "assets"
    if index_html.is_file():
        if assets_dir.is_dir():
            api.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

        @api.get("/", include_in_schema=False)
        def serve_spa_root() -> FileResponse:
            return FileResponse(str(index_html))

        @api.get("/{full_path:path}", include_in_schema=False)
        def serve_spa_fallback(full_path: str) -> FileResponse:
            if full_path.startswith("api/") or full_path == "api":
                raise HTTPException(status_code=404, detail="API endpoint not found.")
            candidate = (dist_dir / full_path).resolve()
            if candidate.is_file() and dist_dir in candidate.parents:
                return FileResponse(str(candidate))
            return FileResponse(str(index_html))
    else:
        @api.get("/", include_in_schema=False)
        def api_root() -> dict[str, str]:
            return {
                "app": "AI Voice Studio API",
                "status": "ok",
                "docs": "/docs",
                "health": "/api/health",
            }

    return api


app = create_app()
