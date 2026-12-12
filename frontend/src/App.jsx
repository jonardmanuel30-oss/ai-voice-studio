import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  ApiError,
  buildDownloadUrl,
  buildSidecarUrl,
  deleteHistoryItem,
  fetchAuthStatus,
  fetchHealth,
  fetchHistory,
  fetchUsage,
  fetchVoices,
  generateSpeech,
  logoutSession,
  requestVoicePreview,
} from "./api.js";
import DialogueStudio from "./components/DialogueStudio.jsx";
import HistoryPanel from "./components/HistoryPanel.jsx";
import LanguageLab from "./components/LanguageLab.jsx";
import LoginGate from "./components/LoginGate.jsx";
import PricingModal from "./components/PricingModal.jsx";
import Sidebar from "./components/Sidebar.jsx";
import { readPlainTextFile } from "./utils/dialogue.js";
import "./App.css";

const DEFAULT_MAX_CHARS = 25000;
const CHUNK_ESTIMATE_CHARS = 350;

const CREATOR_TEMPLATES = [
  {
    label: "TikTok / Shorts Hook",
    text: "Stop scrolling! Here is one tiny daily habit that saves creators three hours every single week—and almost nobody talks about it.",
  },
  {
    label: "YouTube Story",
    text: "Rain tapped softly against the studio window as the evening broadcast began, carrying a calm voice across the quiet city.",
  },
  {
    label: "Long Explainer",
    text:
      "Welcome to AI Voice Studio, your online workspace for turning written scripts into natural spoken audio.\n\n" +
      "When you paste a longer article or story, the studio automatically splits your script at natural sentence and paragraph breaks for smooth pacing.\n\n" +
      "Once every segment is synthesized, all parts are stitched together with clean pauses into a downloadable WAV track and synced SRT captions.",
  },
];

const DEFAULT_DIALOGUE_SCRIPT =
  "Narrator: Thunder rolled across the obsidian bridge as the airship descended.\n" +
  "Captain: Hold the line! Nobody crosses until the beacon is lit.\n" +
  "Scout: Captain, the gate is opening — we have thirty seconds!";

const ROOM_HEADERS = {
  creator: {
    title: "Creator Studio",
    subtitle: "Single-voice narration with synced .srt captions for YouTube, TikTok & Reels",
  },
  language: {
    title: "Language Lab",
    subtitle: "Listening & shadowing practice across 7 languages with learner pace controls",
  },
  dialogue: {
    title: "Dialogue & Game Studio",
    subtitle: "Multi-speaker scripts with per-character voices & downloadable ZIP line packs",
  },
  history: {
    title: "History Library",
    subtitle: "Replay, reuse, or export WAV, SRT subtitles, and Dialogue ZIP bundles",
  },
};

export default function App() {
  const [activeRoom, setActiveRoom] = useState("creator"); // creator | language | dialogue | history
  const [authEnabled, setAuthEnabled] = useState(false);
  const [authConfig, setAuthConfig] = useState({
    emailAuthEnabled: false,
    googleEnabled: false,
    googleClientId: null,
    passwordEnabled: false,
  });
  const [currentUser, setCurrentUser] = useState(null);
  const [authState, setAuthState] = useState("checking"); // checking | locked | unlocked
  const [backendStatus, setBackendStatus] = useState("checking"); // checking | ready | unavailable
  const [maxChars, setMaxChars] = useState(DEFAULT_MAX_CHARS);
  const [voices, setVoices] = useState([]);
  const [languages, setLanguages] = useState([]);

  const [text, setText] = useState(CREATOR_TEMPLATES[0].text);
  const [dialogueScript, setDialogueScript] = useState(DEFAULT_DIALOGUE_SCRIPT);
  const [selectedLang, setSelectedLang] = useState("en-us");
  const [selectedVoice, setSelectedVoice] = useState("af_heart");
  const [speed, setSpeed] = useState(1.0);
  const [customFilename, setCustomFilename] = useState("");

  const [isGenerating, setIsGenerating] = useState(false);
  const [elapsedSeconds, setElapsedSeconds] = useState(0);
  const [errorMessage, setErrorMessage] = useState("");

  const [isPreviewLoading, setIsPreviewLoading] = useState(false);
  const [isPreviewPlaying, setIsPreviewPlaying] = useState(false);
  const [previewStatusNote, setPreviewStatusNote] = useState("");
  const previewAudioRef = useRef(null);
  const singleFileInputRef = useRef(null);

  const [currentClip, setCurrentClip] = useState(null);
  const [historyItems, setHistoryItems] = useState([]);
  const [isHistoryLoading, setIsHistoryLoading] = useState(false);
  const [deletingHistoryId, setDeletingHistoryId] = useState(null);
  const [usage, setUsage] = useState(null);
  const [isPricingOpen, setIsPricingOpen] = useState(false);

  const stopPreviewPlayback = useCallback(() => {
    if (previewAudioRef.current) {
      previewAudioRef.current.pause();
      previewAudioRef.current.currentTime = 0;
      previewAudioRef.current = null;
    }
    setIsPreviewPlaying(false);
  }, []);

  useEffect(() => {
    return () => {
      if (previewAudioRef.current) {
        previewAudioRef.current.pause();
        previewAudioRef.current = null;
      }
    };
  }, []);

  const handleApiFailure = useCallback((err, fallbackMessage) => {
    if (err instanceof ApiError && err.status === 401) {
      setAuthEnabled(true);
      setAuthState("locked");
      setErrorMessage("");
      return;
    }
    if (err instanceof ApiError && err.status === 402) {
      setIsPricingOpen(true);
    }
    setErrorMessage(err instanceof Error ? err.message : fallbackMessage);
  }, []);

  const refreshUsage = useCallback(async () => {
    try {
      const data = await fetchUsage();
      setUsage(data);
    } catch {
      // Usage refresh failure is non-fatal
    }
  }, []);

  const refreshHistory = useCallback(async () => {
    setIsHistoryLoading(true);
    try {
      const data = await fetchHistory(50);
      setHistoryItems(data.items || []);
    } catch (err) {
      handleApiFailure(err, "Failed to load generation history.");
    } finally {
      setIsHistoryLoading(false);
    }
  }, [handleApiFailure]);

  const loadBackendData = useCallback(async () => {
    setBackendStatus("checking");
    setErrorMessage("");
    try {
      const [health, authStatus] = await Promise.all([
        fetchHealth(),
        fetchAuthStatus(),
      ]);
      if (typeof health.max_text_length === "number" && health.max_text_length > 0) {
        setMaxChars(health.max_text_length);
      }

      setAuthEnabled(Boolean(authStatus.auth_enabled));
      setAuthConfig({
        emailAuthEnabled: Boolean(authStatus.email_auth_enabled),
        googleEnabled: Boolean(authStatus.google_enabled),
        googleClientId: authStatus.google_client_id || null,
        passwordEnabled: Boolean(authStatus.password_enabled),
      });
      setCurrentUser(authStatus.user || null);

      if (authStatus.auth_enabled && !authStatus.authenticated) {
        setAuthState("locked");
        setBackendStatus("ready");
        return;
      }
      setAuthState("unlocked");

      if (!health.model_files_present) {
        setBackendStatus("unavailable");
        setErrorMessage(
          "The voice engine is currently unavailable. Please try again in a moment."
        );
        return;
      }

      const [voicesData, historyData, usageData] = await Promise.all([
        fetchVoices(),
        fetchHistory(50),
        fetchUsage(),
      ]);
      const loadedVoices = voicesData.voices || [];
      const loadedLanguages = voicesData.languages || [];
      setVoices(loadedVoices);
      setLanguages(loadedLanguages);
      setHistoryItems(historyData.items || []);
      setUsage(usageData);

      if (loadedVoices.length > 0) {
        const hasDefault = loadedVoices.some((v) => v.id === "af_heart");
        const initialVoice = hasDefault ? "af_heart" : loadedVoices[0].id;
        const voiceObj = loadedVoices.find((v) => v.id === initialVoice);
        setSelectedVoice(initialVoice);
        if (voiceObj?.language_code) {
          setSelectedLang(voiceObj.language_code);
        }
      }
      setBackendStatus("ready");
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        setAuthEnabled(true);
        setAuthState("locked");
        setBackendStatus("ready");
        return;
      }
      setAuthState("unlocked");
      setBackendStatus("unavailable");
      setErrorMessage(
        err instanceof Error ? err.message : "Unable to connect to AI Voice Studio."
      );
    }
  }, []);

  const handleLogout = async () => {
    stopPreviewPlayback();
    try {
      await logoutSession();
    } catch {
      // Clear state regardless of transient network error
    }
    setCurrentClip(null);
    setCurrentUser(null);
    setHistoryItems([]);
    setUsage(null);
    setIsPricingOpen(false);
    setAuthState("locked");
  };

  useEffect(() => {
    loadBackendData();
  }, [loadBackendData]);

  useEffect(() => {
    if (!isGenerating) {
      setElapsedSeconds(0);
      return;
    }
    const startedAt = Date.now();
    const timer = window.setInterval(() => {
      setElapsedSeconds((Date.now() - startedAt) / 1000);
    }, 100);
    return () => window.clearInterval(timer);
  }, [isGenerating]);

  const filteredVoices = useMemo(() => {
    return voices.filter((voice) => voice.language_code === selectedLang);
  }, [voices, selectedLang]);

  const handleLanguageChange = (newLang) => {
    stopPreviewPlayback();
    setPreviewStatusNote("");
    setSelectedLang(newLang);
    const matching = voices.filter((v) => v.language_code === newLang);
    if (matching.length > 0 && !matching.some((v) => v.id === selectedVoice)) {
      setSelectedVoice(matching[0].id);
    }
  };

  const handleVoiceChange = (newVoice) => {
    stopPreviewPlayback();
    setPreviewStatusNote("");
    setSelectedVoice(newVoice);
  };

  const handlePreviewVoice = async () => {
    if (isPreviewPlaying) {
      stopPreviewPlayback();
      return;
    }
    if (!selectedVoice || backendStatus !== "ready") {
      return;
    }

    stopPreviewPlayback();
    setErrorMessage("");
    setIsPreviewLoading(true);
    setPreviewStatusNote("Preparing sample...");

    try {
      const preview = await requestVoicePreview(selectedVoice);
      const audio = new Audio(`${preview.audio_url}?v=${Date.now()}`);
      previewAudioRef.current = audio;

      audio.onended = () => {
        setIsPreviewPlaying(false);
        previewAudioRef.current = null;
      };
      audio.onerror = () => {
        setIsPreviewPlaying(false);
        previewAudioRef.current = null;
        setErrorMessage("Could not play the voice preview audio.");
      };

      setIsPreviewPlaying(true);
      setPreviewStatusNote(
        preview.cached
          ? `Cached (${preview.duration_seconds.toFixed(1)}s)`
          : `Ready (${preview.duration_seconds.toFixed(1)}s)`
      );
      await audio.play();
    } catch (err) {
      setIsPreviewPlaying(false);
      setPreviewStatusNote("");
      handleApiFailure(err, "Voice preview failed.");
    } finally {
      setIsPreviewLoading(false);
    }
  };

  const handleSingleImportTxt = async (event) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    try {
      const { text: importedText, warning } = await readPlainTextFile(file, maxChars);
      setText(importedText);
      setErrorMessage(warning);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : "Could not read .txt file.");
    }
  };

  const handleReuseHistoryItem = (item) => {
    stopPreviewPlayback();
    const isDialogueClip =
      item.filename?.startsWith("dialogue_") || item.voice?.includes(",");

    if (isDialogueClip) {
      setActiveRoom("dialogue");
      setDialogueScript(item.text);
      return;
    }

    setActiveRoom("creator");
    setText(item.text);
    if (item.lang && item.lang !== "multi") {
      setSelectedLang(item.lang);
    }
    if (item.voice && voices.some((v) => v.id === item.voice)) {
      setSelectedVoice(item.voice);
    }
    if (typeof item.speed === "number") {
      setSpeed(item.speed);
    }
  };

  const handleDeleteHistoryItem = async (id) => {
    setErrorMessage("");
    setDeletingHistoryId(id);
    try {
      await deleteHistoryItem(id);
      setHistoryItems((prev) => prev.filter((item) => item.id !== id));
      setCurrentClip((prev) => (prev && prev.id === id ? null : prev));
    } catch (err) {
      handleApiFailure(err, "Could not delete history entry.");
    } finally {
      setDeletingHistoryId(null);
    }
  };

  const handleClipGenerated = (result) => {
    const clip = {
      ...result,
      audio_exists: true,
      downloadName: customFilename.trim(),
    };
    setCurrentClip(clip);
    setHistoryItems((prev) => [clip, ...prev.filter((item) => item.id !== clip.id)]);
    refreshUsage();
  };

  const handleChildError = (msg) => {
    if (typeof msg === "string" && msg.includes("Daily Free limit")) {
      setIsPricingOpen(true);
    }
    setErrorMessage(msg);
  };

  const trimmedText = text.trim();
  const charCount = text.length;
  const wordCount = trimmedText ? trimmedText.split(/\s+/).length : 0;
  const isOverLimit = charCount > maxChars;
  const estimatedChunks =
    charCount > CHUNK_ESTIMATE_CHARS ? Math.ceil(charCount / CHUNK_ESTIMATE_CHARS) : 1;

  const handleGenerate = async (event) => {
    event.preventDefault();
    if (!trimmedText) {
      setErrorMessage("Please enter some text before generating audio.");
      return;
    }
    if (isOverLimit) {
      setErrorMessage(`Please keep text under ${maxChars.toLocaleString()} characters.`);
      return;
    }

    stopPreviewPlayback();
    setErrorMessage("");
    setIsGenerating(true);

    try {
      const result = await generateSpeech({
        text: trimmedText,
        voice: selectedVoice,
        lang: selectedLang,
        speed: Number(speed),
      });
      handleClipGenerated(result);
    } catch (err) {
      handleApiFailure(err, "Audio generation failed.");
    } finally {
      setIsGenerating(false);
    }
  };

  const selectedVoiceObj = voices.find((v) => v.id === selectedVoice);
  const currentRoomMeta = ROOM_HEADERS[activeRoom] || ROOM_HEADERS.creator;

  if (authState === "locked") {
    return (
      <LoginGate
        emailAuthEnabled={authConfig.emailAuthEnabled}
        googleEnabled={authConfig.googleEnabled}
        googleClientId={authConfig.googleClientId}
        passwordEnabled={authConfig.passwordEnabled}
        onUnlocked={loadBackendData}
      />
    );
  }

  return (
    <div className="app-layout">
      <Sidebar
        activeRoom={activeRoom}
        onSelectRoom={(room) => {
          stopPreviewPlayback();
          setErrorMessage("");
          setActiveRoom(room);
        }}
        historyCount={historyItems.length}
        usage={usage}
        onOpenUpgrade={() => setIsPricingOpen(true)}
        authEnabled={authEnabled}
        currentUser={currentUser}
        onLogout={handleLogout}
      />

      <main className="main-workspace">
        <header className="studio-header">
          <div>
            <h1 className="brand-title">{currentRoomMeta.title}</h1>
            <p className="brand-subtitle">{currentRoomMeta.subtitle}</p>
          </div>

          <div className="status-group">
            <span
              className={`status-pill ${
                backendStatus === "ready"
                  ? "ready"
                  : backendStatus === "unavailable"
                    ? "offline"
                    : ""
              }`}
            >
              <span className="status-dot" aria-hidden="true" />
              {backendStatus === "ready"
                ? `Online · ${voices.length} voices`
                : backendStatus === "checking"
                  ? "Connecting..."
                  : "Service unavailable"}
            </span>

            {backendStatus === "unavailable" && (
              <button type="button" className="secondary-btn" onClick={loadBackendData}>
                Retry
              </button>
            )}
          </div>
        </header>

        {errorMessage && (
          <div className="alert-banner" role="alert">
            <span>{errorMessage}</span>
            <button
              type="button"
              className="secondary-btn"
              onClick={() => setErrorMessage("")}
              aria-label="Dismiss error"
            >
              Dismiss
            </button>
          </div>
        )}

        {activeRoom === "creator" && (
          <form className="studio-grid" onSubmit={handleGenerate}>
            <section className="card" aria-label="Creator script input">
              <div className="card-header">
                <h2 className="card-title">Script</h2>
                <div className="header-actions">
                  <input
                    ref={singleFileInputRef}
                    type="file"
                    accept=".txt,text/plain"
                    className="hidden-file-input"
                    onChange={handleSingleImportTxt}
                  />
                  <button
                    type="button"
                    className="chip-btn"
                    onClick={() => singleFileInputRef.current?.click()}
                    disabled={isGenerating}
                  >
                    Import .txt
                  </button>
                  {text.length > 0 && (
                    <button
                      type="button"
                      className="chip-btn"
                      onClick={() => setText("")}
                      disabled={isGenerating}
                    >
                      Clear
                    </button>
                  )}
                </div>
              </div>

              <div className="sample-chips" aria-label="Creator templates">
                {CREATOR_TEMPLATES.map((sample) => (
                  <button
                    key={sample.label}
                    type="button"
                    className="chip-btn"
                    disabled={isGenerating}
                    onClick={() => setText(sample.text)}
                  >
                    {sample.label}
                  </button>
                ))}
              </div>

              <textarea
                id="script-input"
                className="script-textarea"
                value={text}
                onChange={(e) => setText(e.target.value)}
                placeholder="Type, paste, or import a .txt script to generate WAV audio + synced .srt subtitles..."
                disabled={isGenerating}
              />

              <div className="editor-footer">
                <span>
                  {wordCount.toLocaleString()} {wordCount === 1 ? "word" : "words"}
                </span>
                {estimatedChunks > 1 && (
                  <span className="chunk-badge">
                    Long script · ~{estimatedChunks} chunks (auto-stitched)
                  </span>
                )}
                <span className={isOverLimit ? "over-limit" : ""}>
                  {charCount.toLocaleString()} / {maxChars.toLocaleString()} characters
                </span>
              </div>
            </section>

            <aside className="card" aria-label="Voice settings">
              <div className="card-header">
                <h2 className="card-title">Voice Settings</h2>
              </div>

              <div className="field-group">
                <label className="field-label-row" htmlFor="language-select">
                  <span>Language</span>
                </label>
                <select
                  id="language-select"
                  className="field-control"
                  value={selectedLang}
                  onChange={(e) => handleLanguageChange(e.target.value)}
                  disabled={backendStatus !== "ready" || isGenerating}
                >
                  {languages.map((lang) => (
                    <option key={lang.code} value={lang.code}>
                      {lang.label}
                    </option>
                  ))}
                </select>
              </div>

              <div className="field-group">
                <label className="field-label-row" htmlFor="voice-select">
                  <span>Voice</span>
                  <span>{filteredVoices.length} available</span>
                </label>
                <select
                  id="voice-select"
                  className="field-control"
                  value={selectedVoice}
                  onChange={(e) => handleVoiceChange(e.target.value)}
                  disabled={backendStatus !== "ready" || isGenerating}
                >
                  {filteredVoices.map((voice) => (
                    <option key={voice.id} value={voice.id}>
                      {voice.name} ({voice.gender}) — {voice.id}
                    </option>
                  ))}
                </select>

                <div className="voice-preview-row">
                  <button
                    type="button"
                    className="secondary-btn"
                    onClick={handlePreviewVoice}
                    disabled={backendStatus !== "ready" || isGenerating || isPreviewLoading}
                  >
                    {isPreviewLoading ? (
                      <>
                        <span className="spinner" aria-hidden="true" />
                        Previewing...
                      </>
                    ) : isPreviewPlaying ? (
                      "Stop Preview"
                    ) : (
                      "Preview Voice"
                    )}
                  </button>
                  {previewStatusNote && (
                    <span className="preview-note">{previewStatusNote}</span>
                  )}
                </div>
              </div>

              <div className="field-group">
                <label className="field-label-row" htmlFor="speed-slider">
                  <span>Speech Speed</span>
                  <span className="speed-value">{speed.toFixed(2)}x</span>
                </label>
                <input
                  id="speed-slider"
                  className="range-slider"
                  type="range"
                  min="0.5"
                  max="2.0"
                  step="0.05"
                  value={speed}
                  onChange={(e) => setSpeed(parseFloat(e.target.value))}
                  disabled={isGenerating}
                />
                {speed !== 1.0 && (
                  <button
                    type="button"
                    className="chip-btn"
                    style={{ alignSelf: "flex-start" }}
                    onClick={() => setSpeed(1.0)}
                    disabled={isGenerating}
                  >
                    Reset to 1.00x
                  </button>
                )}
              </div>

              <div className="field-group">
                <label className="field-label-row" htmlFor="filename-input">
                  <span>Download Filename (optional)</span>
                </label>
                <input
                  id="filename-input"
                  className="field-control"
                  type="text"
                  value={customFilename}
                  onChange={(e) => setCustomFilename(e.target.value)}
                  placeholder="e.g. youtube_intro"
                  disabled={isGenerating}
                />
              </div>

              <button
                type="submit"
                className="primary-btn"
                disabled={
                  backendStatus !== "ready" || isGenerating || !trimmedText || isOverLimit
                }
              >
                {isGenerating ? (
                  <>
                    <span className="spinner" aria-hidden="true" />
                    Generating audio... ({elapsedSeconds.toFixed(1)}s)
                  </>
                ) : (
                  `Generate Voiceover + SRT${
                    selectedVoiceObj ? ` · ${selectedVoiceObj.name}` : ""
                  }`
                )}
              </button>
            </aside>
          </form>
        )}

        {activeRoom === "language" && (
          <LanguageLab
            backendReady={backendStatus === "ready"}
            voices={voices}
            languages={languages}
            maxChars={maxChars}
            customFilename={customFilename}
            onCustomFilenameChange={setCustomFilename}
            onGenerated={handleClipGenerated}
            onError={handleChildError}
          />
        )}

        {activeRoom === "dialogue" && (
          <DialogueStudio
            backendReady={backendStatus === "ready"}
            voices={voices}
            maxChars={maxChars}
            script={dialogueScript}
            onScriptChange={setDialogueScript}
            customFilename={customFilename}
            onCustomFilenameChange={setCustomFilename}
            onGenerated={handleClipGenerated}
            onError={handleChildError}
          />
        )}

        {activeRoom === "history" && backendStatus === "ready" && (
          <HistoryPanel
            items={historyItems}
            activeClipId={currentClip?.id || null}
            deletingId={deletingHistoryId}
            isLoading={isHistoryLoading}
            onPlay={(item) => setCurrentClip(item)}
            onReuse={handleReuseHistoryItem}
            onDelete={handleDeleteHistoryItem}
            onRefresh={refreshHistory}
          />
        )}

        {currentClip && (
          <section className="card player-card" aria-label="Generated audio player">
            <div className="card-header">
              <h2 className="card-title">Now Playing</h2>
              <div className="header-actions">
                <a
                  className="secondary-btn"
                  href={buildDownloadUrl(
                    currentClip.audio_url,
                    customFilename || currentClip.downloadName
                  )}
                  download
                >
                  Download WAV
                </a>
                {currentClip.subtitles_url && (
                  <a
                    className="secondary-btn"
                    href={buildSidecarUrl(
                      currentClip.subtitles_url,
                      customFilename || currentClip.downloadName
                    )}
                    download
                  >
                    Download .srt
                  </a>
                )}
                {currentClip.bundle_url && (
                  <a
                    className="secondary-btn accent-outline-btn"
                    href={buildSidecarUrl(
                      currentClip.bundle_url,
                      customFilename || currentClip.downloadName
                    )}
                    download
                  >
                    Download ZIP (Lines + Master)
                  </a>
                )}
              </div>
            </div>

            <audio
              key={currentClip.audio_url}
              className="audio-element"
              controls
              src={currentClip.audio_url}
            />

            <div className="meta-row">
              <span className="meta-pill">Voice: {currentClip.voice}</span>
              <span className="meta-pill">Language: {currentClip.lang}</span>
              <span className="meta-pill">
                Speed: {Number(currentClip.speed).toFixed(2)}x
              </span>
              <span className="meta-pill">
                Duration: {Number(currentClip.duration_seconds).toFixed(2)}s
              </span>
              {currentClip.chunks_count > 1 && (
                <span className="meta-pill">Segments: {currentClip.chunks_count}</span>
              )}
              <span className="meta-pill">{currentClip.sample_rate} Hz WAV</span>
              <span className="meta-pill">
                Generated in {Number(currentClip.generation_seconds).toFixed(2)}s
              </span>
            </div>
          </section>
        )}

        <PricingModal
          isOpen={isPricingOpen}
          usage={usage}
          onClose={() => setIsPricingOpen(false)}
        />

        <footer className="studio-footer">
          <span>AI Voice Studio</span>
          <span>·</span>
          <span>Voice synthesis powered by Kokoro-82M (Apache-2.0)</span>
        </footer>
      </main>
    </div>
  );
}
