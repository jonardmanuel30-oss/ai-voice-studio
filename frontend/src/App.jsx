import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  buildDownloadUrl,
  fetchHealth,
  fetchVoices,
  generateSpeech,
  requestVoicePreview,
} from "./api.js";
import "./App.css";

const DEFAULT_MAX_CHARS = 25000;
const CHUNK_ESTIMATE_CHARS = 350;

const SAMPLE_PROMPTS = [
  {
    label: "Welcome intro",
    text: "Welcome to AI Voice Studio. Everything you hear is generated locally on your computer with zero paid APIs.",
  },
  {
    label: "Story opening",
    text: "Rain tapped softly against the studio window as the evening broadcast began, carrying a calm voice across the quiet city.",
  },
  {
    label: "Multi-paragraph",
    text:
      "Building a local voice studio means your scripts stay private on your own laptop, without subscriptions or usage limits.\n\n" +
      "When you paste a longer article or story, AI Voice Studio automatically splits the text at natural sentence and paragraph breaks so your computer processes it smoothly one chunk at a time.\n\n" +
      "Once every segment is synthesized, the pieces are stitched together with gentle pauses into a single clean WAV track.",
  },
];

export default function App() {
  const [backendStatus, setBackendStatus] = useState("checking"); // checking | ready | offline
  const [maxChars, setMaxChars] = useState(DEFAULT_MAX_CHARS);
  const [voices, setVoices] = useState([]);
  const [languages, setLanguages] = useState([]);

  const [text, setText] = useState(SAMPLE_PROMPTS[0].text);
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

  const [currentClip, setCurrentClip] = useState(null);
  const [sessionClips, setSessionClips] = useState([]);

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

  const loadBackendData = useCallback(async () => {
    setBackendStatus("checking");
    setErrorMessage("");
    try {
      const health = await fetchHealth();
      if (typeof health.max_text_length === "number" && health.max_text_length > 0) {
        setMaxChars(health.max_text_length);
      }
      if (!health.model_files_present) {
        setBackendStatus("offline");
        setErrorMessage(
          "Backend is running, but Kokoro model files are missing in models/kokoro/."
        );
        return;
      }

      const data = await fetchVoices();
      const loadedVoices = data.voices || [];
      const loadedLanguages = data.languages || [];
      setVoices(loadedVoices);
      setLanguages(loadedLanguages);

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
      setBackendStatus("offline");
      setErrorMessage(err instanceof Error ? err.message : "Failed to connect to backend.");
    }
  }, []);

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
      setErrorMessage(err instanceof Error ? err.message : "Voice preview failed.");
    } finally {
      setIsPreviewLoading(false);
    }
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

      const clip = {
        ...result,
        textPreview: trimmedText,
        downloadName: customFilename.trim(),
      };
      setCurrentClip(clip);
      setSessionClips((prev) => [clip, ...prev].slice(0, 10));
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : "Audio generation failed.");
    } finally {
      setIsGenerating(false);
    }
  };

  const selectedVoiceObj = voices.find((v) => v.id === selectedVoice);

  return (
    <div className="studio-shell">
      <header className="studio-header">
        <div>
          <h1 className="brand-title">AI Voice Studio</h1>
          <p className="brand-subtitle">
            Local text-to-speech powered by Kokoro-82M (ONNX) — 100% free &amp; offline
          </p>
        </div>

        <div className="status-group">
          <span
            className={`status-pill ${
              backendStatus === "ready"
                ? "ready"
                : backendStatus === "offline"
                  ? "offline"
                  : ""
            }`}
          >
            <span className="status-dot" aria-hidden="true" />
            {backendStatus === "ready"
              ? `Connected · ${voices.length} voices`
              : backendStatus === "checking"
                ? "Connecting to backend..."
                : "Backend offline"}
          </span>

          {backendStatus === "offline" && (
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

      <form className="studio-grid" onSubmit={handleGenerate}>
        <section className="card" aria-label="Text script input">
          <div className="card-header">
            <h2 className="card-title">Script</h2>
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

          <div className="sample-chips" aria-label="Sample scripts">
            {SAMPLE_PROMPTS.map((sample) => (
              <button
                key={sample.label}
                type="button"
                className="chip-btn"
                disabled={isGenerating}
                onClick={() => setText(sample.text)}
              >
                Try: {sample.label}
              </button>
            ))}
          </div>

          <textarea
            id="script-input"
            className="script-textarea"
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder="Type or paste short or long text to convert into speech..."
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
              placeholder="e.g. welcome_intro"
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
                Generating on CPU... ({elapsedSeconds.toFixed(1)}s)
              </>
            ) : (
              `Generate Speech${selectedVoiceObj ? ` · ${selectedVoiceObj.name}` : ""}`
            )}
          </button>
        </aside>
      </form>

      {currentClip && (
        <section className="card player-card" aria-label="Generated audio player">
          <div className="card-header">
            <h2 className="card-title">Generated Audio</h2>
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
            <span className="meta-pill">Speed: {currentClip.speed.toFixed(2)}x</span>
            <span className="meta-pill">
              Duration: {currentClip.duration_seconds.toFixed(2)}s
            </span>
            {currentClip.chunks_count > 1 && (
              <span className="meta-pill">Chunks: {currentClip.chunks_count}</span>
            )}
            <span className="meta-pill">{currentClip.sample_rate} Hz WAV</span>
            <span className="meta-pill">
              Generated in {currentClip.generation_seconds.toFixed(2)}s
            </span>
          </div>

          {sessionClips.length > 1 && (
            <div>
              <div className="field-label-row">
                <span>Recent in this session ({sessionClips.length})</span>
              </div>
              <ul className="session-list">
                {sessionClips.map((clip) => (
                  <li
                    key={clip.id}
                    className={`session-item ${
                      clip.id === currentClip.id ? "active" : ""
                    }`}
                  >
                    <div>
                      <div className="session-text">{clip.textPreview}</div>
                      <div className="session-meta">
                        {clip.voice} · {clip.speed.toFixed(2)}x ·{" "}
                        {clip.duration_seconds.toFixed(1)}s
                        {clip.chunks_count > 1 ? ` · ${clip.chunks_count} chunks` : ""}
                      </div>
                    </div>
                    <button
                      type="button"
                      className="secondary-btn"
                      onClick={() => setCurrentClip(clip)}
                    >
                      Play
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </section>
      )}
    </div>
  );
}
