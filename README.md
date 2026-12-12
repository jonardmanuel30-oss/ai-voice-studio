---
title: AI Voice Studio
emoji: 🎙️
colorFrom: indigo
colorTo: slate
sdk: docker
app_port: 7860
short_description: Local & cloud Kokoro-82M TTS studio
---

# AI Voice Studio

A local, $0 text-to-speech (TTS) desktop web app powered by **Kokoro-82M (ONNX)**, **FastAPI**, **SQLite**, and **React + Vite**. Runs 100% locally on CPU with no paid APIs or subscriptions.

See [PROJECT_PLAN.md](PROJECT_PLAN.md) for the full roadmap and design principles.

## Features
- **Single-Voice Studio:** Type, paste, or import `.txt` scripts up to 25,000 characters with automatic long-text chunking and natural audio stitching.
- **41 Verified Voices across 7 Languages:** English (US & UK), Spanish, French, Hindi, Italian, and Portuguese (Brazil), with speech speed control (`0.50x` – `2.00x`).
- **Cached Voice Previews:** Audition any voice with one click (cached locally so re-previews are instant).
- **Multi-Speaker Dialogue:** Write or import `Speaker: line` scripts, assign a different voice and speed to each character, tune pauses between turns, and export one combined WAV track.
- **Persistent Local History (SQLite):** Replay, download (custom filename WAV), reuse settings, or delete past generations and their audio files.

## Quick Start (Windows PowerShell)

Open two terminals:

### 1. Start the FastAPI Backend
```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn main:app --reload
```

### 2. Start the React Frontend
```powershell
cd frontend
npm run dev
```

Open **http://127.0.0.1:5173** in your browser.

## Running Checkpoint Tests
```powershell
# Backend test suite (26 tests)
cd backend
.\.venv\Scripts\pytest.exe -v

# Frontend production build check
cd frontend
npm run build
```
