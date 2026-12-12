"""FastAPI local backend for AI Voice Studio."""

from __future__ import annotations

from dataclasses import asdict
import re

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from tts_engine import (
    MAX_SPEED,
    MAX_TEXT_LENGTH,
    MIN_SPEED,
    TTSEngine,
    TTSGenerationError,
    TTSModelNotReadyError,
    TTSValidationError,
)

SAFE_WAV_FILENAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*\.wav$")
SAFE_VOICE_ID_RE = re.compile(r"^[a-z]{2}_[a-z0-9_]+$")
SAFE_DOWNLOAD_STEM_RE = re.compile(r"[^A-Za-z0-9_-]+")


class GenerateRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=MAX_TEXT_LENGTH)
    voice: str = Field(default="af_heart", min_length=1, max_length=64)
    lang: str | None = Field(default=None, max_length=16)
    speed: float = Field(default=1.0, ge=MIN_SPEED, le=MAX_SPEED)


class GenerateResponse(BaseModel):
    id: str
    filename: str
    audio_url: str
    voice: str
    lang: str
    speed: float
    duration_seconds: float
    sample_rate: int
    file_size_bytes: int
    generation_seconds: float
    chunks_count: int


class PreviewResponse(BaseModel):
    voice: str
    lang: str
    audio_url: str
    duration_seconds: float
    sample_rate: int
    cached: bool


def _sanitize_download_name(raw_name: str | None, fallback_filename: str) -> str:
    if not raw_name or not raw_name.strip():
        return fallback_filename
    stem = raw_name.strip()
    if stem.lower().endswith(".wav"):
        stem = stem[:-4]
    cleaned = SAFE_DOWNLOAD_STEM_RE.sub("_", stem).strip("_-")
    if not cleaned:
        return fallback_filename
    return f"{cleaned[:80]}.wav"


def create_app(engine: TTSEngine | None = None) -> FastAPI:
    tts_engine = engine or TTSEngine()

    api = FastAPI(
        title="AI Voice Studio API",
        version="0.2.0",
        description="Local, free text-to-speech API powered by Kokoro-82M (ONNX).",
    )

    api.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:5173",
            "http://127.0.0.1:5173",
        ],
        allow_credentials=False,
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )

    @api.get("/api/health")
    def health() -> dict[str, object]:
        return {
            "status": "ok",
            "model_files_present": tts_engine.is_model_files_present(),
            "model_loaded": tts_engine.is_loaded(),
            "max_text_length": MAX_TEXT_LENGTH,
        }

    @api.get("/api/voices")
    def list_voices() -> dict[str, object]:
        try:
            voices = [asdict(v) for v in tts_engine.list_voices()]
        except TTSModelNotReadyError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        return {
            "voices": voices,
            "languages": tts_engine.list_languages(),
        }

    @api.post("/api/voices/{voice_id}/preview", response_model=PreviewResponse)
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

    @api.get("/api/voices/{voice_id}/preview/audio")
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

    @api.post("/api/generate", response_model=GenerateResponse)
    def generate_audio(payload: GenerateRequest) -> GenerateResponse:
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

        return GenerateResponse(
            id=result.id,
            filename=result.filename,
            audio_url=f"/api/audio/{result.filename}",
            voice=result.voice,
            lang=result.lang,
            speed=result.speed,
            duration_seconds=result.duration_seconds,
            sample_rate=result.sample_rate,
            file_size_bytes=result.file_size_bytes,
            generation_seconds=result.generation_seconds,
            chunks_count=result.chunks_count,
        )

    @api.get("/api/audio/{filename}")
    def get_audio(
        filename: str,
        download: bool = Query(default=False),
        name: str | None = Query(default=None),
    ) -> FileResponse:
        if not SAFE_WAV_FILENAME_RE.match(filename) or ".." in filename:
            raise HTTPException(status_code=400, detail="Invalid audio filename.")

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

    return api


app = create_app()
