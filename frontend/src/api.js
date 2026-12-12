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
    "Unable to reach AI Voice Studio right now. Please try again in a moment.",
    "Service health check failed"
  );
}

export function fetchAuthStatus() {
  return requestJson(
    "/api/auth/status",
    { method: "GET" },
    "Unable to reach AI Voice Studio right now. Please try again in a moment.",
    "Could not check sign-in status"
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
    "Unable to reach the server to sign in. Please try again.",
    "Sign-in failed"
  );
}

export function registerWithEmail({ name, email, password }) {
  return requestJson(
    "/api/auth/register",
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name, email, password }),
    },
    "Unable to reach the server to create your account. Please try again.",
    "Sign-up failed"
  );
}

export function loginWithEmail({ email, password }) {
  return requestJson(
    "/api/auth/login-email",
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password }),
    },
    "Unable to reach the server to sign in. Please try again.",
    "Sign-in failed"
  );
}

export function loginWithGoogleAccessToken(accessToken) {
  return requestJson(
    "/api/auth/google",
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ access_token: accessToken }),
    },
    "Unable to verify your Google account right now. Please try again.",
    "Google Sign-In failed"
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
    "Unable to verify your Google account right now. Please try again.",
    "Google Sign-In failed"
  );
}

export function logoutSession() {
  return requestJson(
    "/api/auth/logout",
    { method: "POST" },
    "Unable to reach the server to sign out.",
    "Sign-out failed"
  );
}

export function fetchUsage() {
  return requestJson(
    "/api/usage",
    { method: "GET" },
    "Unable to load usage quota right now.",
    "Could not load usage"
  );
}

export function fetchVoices() {
  return requestJson(
    "/api/voices",
    { method: "GET" },
    "Unable to load available voices right now.",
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
    "Connection interrupted during audio generation. Please try again.",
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
    "Connection interrupted during multi-speaker generation. Please try again.",
    "Multi-speaker generation failed"
  );
}

export function requestVoicePreview(voiceId) {
  return requestJson(
    `/api/voices/${encodeURIComponent(voiceId)}/preview`,
    { method: "POST" },
    "Unable to load voice preview right now.",
    "Voice preview failed"
  );
}

export function fetchHistory(limit = 50) {
  return requestJson(
    `/api/history?limit=${encodeURIComponent(limit)}`,
    { method: "GET" },
    "Unable to load history right now.",
    "Could not load history"
  );
}

export function deleteHistoryItem(id) {
  return requestJson(
    `/api/history/${encodeURIComponent(id)}`,
    { method: "DELETE" },
    "Unable to delete this clip right now.",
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

export function buildSidecarUrl(sidecarUrl, customFilename) {
  if (!sidecarUrl) return "";
  if (customFilename && customFilename.trim()) {
    const params = new URLSearchParams({ name: customFilename.trim() });
    return `${sidecarUrl}?${params.toString()}`;
  }
  return sidecarUrl;
}
