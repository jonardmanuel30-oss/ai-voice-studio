/**
 * Client helpers for talking to the AI Voice Studio FastAPI backend.
 * Requests go to /api/... (proxied by Vite in dev, or served directly in single-server mode).
 */

export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function parseErrorMessage(response, fallbackMessage) {
  try {
    const data = await response.json();
    if (typeof data?.detail === "string" && data.detail.trim()) {
      return data.detail;
    }
    if (Array.isArray(data?.detail) && data.detail.length > 0) {
      return data.detail
        .map((item) => item?.msg || JSON.stringify(item))
        .join("; ");
    }
  } catch {
    // Response was not JSON; fall through to fallback message.
  }
  return fallbackMessage;
}

async function requestJson(url, options, networkError, fallbackError) {
  let response;
  try {
    response = await fetch(url, {
      credentials: "same-origin",
      ...options,
    });
  } catch {
    throw new ApiError(networkError, 0);
  }
  if (!response.ok) {
    const message = await parseErrorMessage(
      response,
      `${fallbackError} (${response.status}).`
    );
    throw new ApiError(message, response.status);
  }
  return response.json();
}

export function fetchHealth() {
  return requestJson(
    "/api/health",
    { method: "GET" },
    "Cannot reach the AI Voice Studio backend. Make sure the server is running and click Retry.",
    "Backend health check failed"
  );
}

export function fetchAuthStatus() {
  return requestJson(
    "/api/auth/status",
    { method: "GET" },
    "Cannot reach the AI Voice Studio backend. Make sure the server is running.",
    "Could not check login status"
  );
}

export function loginWithPasscode(password) {
  return requestJson(
    "/api/auth/login",
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ password }),
    },
    "Cannot reach the backend to unlock. Please try again.",
    "Unlock failed"
  );
}

export function loginWithGoogleCredential(credential) {
  return requestJson(
    "/api/auth/google",
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ credential }),
    },
    "Cannot reach the backend to verify your Google account. Please try again.",
    "Google Sign-In failed"
  );
}

export function logoutSession() {
  return requestJson(
    "/api/auth/logout",
    { method: "POST" },
    "Cannot reach the backend to lock session.",
    "Logout failed"
  );
}

export function fetchVoices() {
  return requestJson(
    "/api/voices",
    { method: "GET" },
    "Cannot reach the backend to load voices.",
    "Could not load voices"
  );
}

export function generateSpeech({ text, voice, lang, speed }) {
  return requestJson(
    "/api/generate",
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, voice, lang, speed }),
    },
    "Lost connection to the backend during generation.",
    "Speech generation failed"
  );
}

export function generateDialogue({ segments, pauseMs = 320 }) {
  return requestJson(
    "/api/generate-dialogue",
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        segments,
        pause_ms: pauseMs,
      }),
    },
    "Lost connection to the backend during multi-speaker generation.",
    "Multi-speaker generation failed"
  );
}

export function requestVoicePreview(voiceId) {
  return requestJson(
    `/api/voices/${encodeURIComponent(voiceId)}/preview`,
    { method: "POST" },
    "Cannot reach the backend to preview this voice.",
    "Voice preview failed"
  );
}

export function fetchHistory(limit = 50) {
  return requestJson(
    `/api/history?limit=${encodeURIComponent(limit)}`,
    { method: "GET" },
    "Cannot reach the backend to load history.",
    "Could not load history"
  );
}

export function deleteHistoryItem(id) {
  return requestJson(
    `/api/history/${encodeURIComponent(id)}`,
    { method: "DELETE" },
    "Cannot reach the backend to delete history item.",
    "Could not delete history entry"
  );
}

export function buildDownloadUrl(audioUrl, customFilename) {
  const params = new URLSearchParams({ download: "true" });
  if (customFilename && customFilename.trim()) {
    params.set("name", customFilename.trim());
  }
  return `${audioUrl}?${params.toString()}`;
}
