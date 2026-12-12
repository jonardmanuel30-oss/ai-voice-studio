# AI Voice Studio

A local, free text-to-speech (TTS) application powered by open models (starting with Kokoro-82M), FastAPI, and React + Vite.

See [PROJECT_PLAN.md](PROJECT_PLAN.md) for the full architecture, rules, and milestone roadmap.

## Project Structure

- `backend/` — Python + FastAPI server and local TTS engine
- `frontend/` — React + Vite web interface
- `models/kokoro/` — Local TTS model and voice files (ignored by Git)
- `generated_audio/` — Generated WAV/MP3 output files (ignored by Git)

## Current Milestone

**Milestone 1:** Prove local speech generation (convert a short sentence into a playable WAV file locally on CPU).
