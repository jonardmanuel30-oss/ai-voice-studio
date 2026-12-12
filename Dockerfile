# Stage 1: Build the React + Vite frontend into static assets
FROM node:22-slim AS frontend-builder

WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci

COPY frontend/ ./
RUN npm run build


# Stage 2: Compact Python + Kokoro-82M INT8 (ONNX) + FastAPI single-server runtime
# Tuned to run comfortably within 512 MB RAM on $0 free Docker tiers (Render, Koyeb, etc.)
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DATA_DIR=/app/data \
    MODELS_DIR=/app/models/kokoro \
    MODEL_FILENAME=kokoro-v1.0.int8.onnx \
    FRONTEND_DIST_DIR=/app/frontend/dist \
    EMAIL_AUTH_ENABLED=true \
    LOW_MEMORY_MODE=true \
    ONNX_NUM_THREADS=1 \
    MAX_HISTORY_ITEMS=50 \
    PORT=10000

# System libraries required by soundfile (libsndfile1), phonemizer (espeak-ng), and model fetch (curl)
RUN apt-get update && apt-get install -y --no-install-recommends \
    libsndfile1 \
    espeak-ng \
    curl \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Non-root user for secure cloud container execution
RUN useradd -m -u 1000 user

WORKDIR /app

# Install Python dependencies first for better Docker layer caching
COPY backend/requirements.txt ./backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt

# Pre-bake compact Kokoro-82M INT8 model (88 MB) and voices (27 MB) for fast cold starts
RUN mkdir -p /app/models/kokoro /app/data/generated_audio \
    && curl -fL --output /app/models/kokoro/kokoro-v1.0.int8.onnx \
       https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.int8.onnx \
    && curl -fL --output /app/models/kokoro/voices-v1.0.bin \
       https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin

# Copy backend code and compiled frontend bundle
COPY backend/ ./backend/
COPY --from=frontend-builder /build/frontend/dist ./frontend/dist

RUN chown -R user:user /app

USER user
WORKDIR /app/backend

EXPOSE 10000

CMD ["sh", "-c", "uvicorn main:app --host 0.0.0.0 --port ${PORT:-10000}"]
