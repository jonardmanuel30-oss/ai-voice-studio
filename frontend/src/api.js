/**
 * Client helpers for talking to the local AI Voice Studio FastAPI backend.
 * Requests go to /api/... and are proxied to http://127.0.0.1:8000 by Vite in dev.
 */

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

export async function fetchHealth() {
  let response;
  try {
    response = await fetch("/api/health");
  } catch {
    throw new Error(
      "Cannot reach the local backend. Start FastAPI on port 8000 and click Retry."
    );
  }
  if (!response.ok) {
    throw new Error(
      await parseErrorMessage(response, `Backend health check failed (${response.status}).`)
    );
  }
  return response.json();
}

export async function fetchVoices() {
  let response;
  try {
    response = await fetch("/api/voices");
  } catch {
    throw new Error(
      "Cannot reach the local backend at http://127.0.0.1:8000. Make sure Uvicorn is running."
    );
  }
  if (!response.ok) {
    throw new Error(
      await parseErrorMessage(response, `Could not load voices (${response.status}).`)
    );
  }
  return response.json();
}

export async function generateSpeech({ text, voice, lang, speed }) {
  let response;
  try {
    response = await fetch("/api/generate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, voice, lang, speed }),
    });
  } catch {
    throw new Error(
      "Lost connection to the local backend. Check that Uvicorn is still running."
    );
  }
  if (!response.ok) {
    throw new Error(
      await parseErrorMessage(response, `Speech generation failed (${response.status}).`)
    );
  }
  return response.json();
}

export async function generateDialogue({ segments, pauseMs = 320 }) {
  let response;
  try {
    response = await fetch("/api/generate-dialogue", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        segments,
        pause_ms: pauseMs,
      }),
    });
  } catch {
    throw new Error(
      "Lost connection to the local backend. Check that Uvicorn is still running."
    );
  }
  if (!response.ok) {
    throw new Error(
      await parseErrorMessage(
        response,
        `Multi-speaker generation failed (${response.status}).`
      )
    );
  }
  return response.json();
}

export async function requestVoicePreview(voiceId) {
  let response;
  try {
    response = await fetch(`/api/voices/${encodeURIComponent(voiceId)}/preview`, {
      method: "POST",
    });
  } catch {
    throw new Error(
      "Cannot reach the local backend to preview this voice. Check that Uvicorn is running."
    );
  }
  if (!response.ok) {
    throw new Error(
      await parseErrorMessage(response, `Voice preview failed (${response.status}).`)
    );
  }
  return response.json();
}

export async function fetchHistory(limit = 50) {
  let response;
  try {
    response = await fetch(`/api/history?limit=${encodeURIComponent(limit)}`);
  } catch {
    throw new Error(
      "Cannot reach the local backend to load history. Check that Uvicorn is running."
    );
  }
  if (!response.ok) {
    throw new Error(
      await parseErrorMessage(response, `Could not load history (${response.status}).`)
    );
  }
  return response.json();
}

export async function deleteHistoryItem(id) {
  let response;
  try {
    response = await fetch(`/api/history/${encodeURIComponent(id)}`, {
      method: "DELETE",
    });
  } catch {
    throw new Error(
      "Cannot reach the local backend to delete history item. Check that Uvicorn is running."
    );
  }
  if (!response.ok) {
    throw new Error(
      await parseErrorMessage(response, `Could not delete history entry (${response.status}).`)
    );
  }
  return response.json();
}

export function buildDownloadUrl(audioUrl, customFilename) {
  const params = new URLSearchParams({ download: "true" });
  if (customFilename && customFilename.trim()) {
    params.set("name", customFilename.trim());
  }
  return `${audioUrl}?${params.toString()}`;
}
