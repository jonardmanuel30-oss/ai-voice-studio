import { useEffect, useMemo, useRef, useState } from "react";
import { generateDialogue, requestVoicePreview } from "../api.js";
import {
  extractSpeakers,
  parseDialogueScript,
  readPlainTextFile,
} from "../utils/dialogue.js";

const PREFERRED_DEFAULT_VOICES = [
  "af_heart",
  "am_michael",
  "bm_george",
  "bf_emma",
  "af_nova",
  "am_adam",
  "bf_alice",
  "am_liam",
];

const DIALOGUE_SAMPLES = [
  {
    label: "3-Character RPG Cutscene",
    script:
      "Narrator: Thunder rolled across the obsidian bridge as the airship descended.\n" +
      "Captain: Hold the line! Nobody crosses until the beacon is lit.\n" +
      "Scout: Captain, the gate is opening — we have thirty seconds!",
  },
  {
    label: "2-Speaker Podcast",
    script:
      "Alice: Welcome back to AI Voice Studio! Today we are testing multi-speaker narration.\n" +
      "Michael: Thanks Alice. Assigning a unique voice to each speaker makes podcasts and stories come alive.\n" +
      "Alice: Exactly — and every turn stitches together automatically into one clean WAV file.",
  },
  {
    label: "Narrator + Scene",
    script:
      "Narrator: Evening fog rolled over the harbor as the old lighthouse flickered to life.\n" +
      "Captain: Keep your eyes on the horizon, everyone. We dock in twenty minutes.\n" +
      "Narrator: Below deck, the crew cheered and steadied the lines for home.",
  },
];

function pickDefaultVoice(index, voices) {
  if (!voices.length) return null;
  const preferredPool = PREFERRED_DEFAULT_VOICES.map((id) =>
    voices.find((v) => v.id === id)
  ).filter(Boolean);
  const pool = preferredPool.length > 0 ? preferredPool : voices;
  return pool[index % pool.length];
}

export default function DialogueStudio({
  backendReady,
  voices,
  maxChars,
  script,
  onScriptChange,
  customFilename,
  onCustomFilenameChange,
  onGenerated,
  onError,
}) {
  const [speakerSettings, setSpeakerSettings] = useState({});
  const [pauseMs, setPauseMs] = useState(320);
  const [isGenerating, setIsGenerating] = useState(false);
  const [elapsedSeconds, setElapsedSeconds] = useState(0);
  const [previewingSpeaker, setPreviewingSpeaker] = useState(null);
  const previewAudioRef = useRef(null);
  const fileInputRef = useRef(null);

  const turns = useMemo(() => parseDialogueScript(script), [script]);
  const speakers = useMemo(() => extractSpeakers(turns), [turns]);

  const speakerLineCounts = useMemo(() => {
    const counts = {};
    for (const turn of turns) {
      counts[turn.speaker] = (counts[turn.speaker] || 0) + 1;
    }
    return counts;
  }, [turns]);

  // Ensure every detected speaker has an assigned voice (preserving user choices)
  useEffect(() => {
    if (!voices.length || !speakers.length) return;
    setSpeakerSettings((prev) => {
      let changed = false;
      const next = { ...prev };
      speakers.forEach((speaker, idx) => {
        if (!next[speaker]) {
          const picked = pickDefaultVoice(idx, voices);
          if (picked) {
            next[speaker] = {
              voice: picked.id,
              lang: picked.language_code,
              speed: 1.0,
            };
            changed = true;
          }
        }
      });
      return changed ? next : prev;
    });
  }, [speakers, voices]);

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

  useEffect(() => {
    return () => {
      if (previewAudioRef.current) {
        previewAudioRef.current.pause();
        previewAudioRef.current = null;
      }
    };
  }, []);

  const stopPreview = () => {
    if (previewAudioRef.current) {
      previewAudioRef.current.pause();
      previewAudioRef.current.currentTime = 0;
      previewAudioRef.current = null;
    }
    setPreviewingSpeaker(null);
  };

  const handleVoiceSelect = (speaker, voiceId) => {
    stopPreview();
    const voiceObj = voices.find((v) => v.id === voiceId);
    setSpeakerSettings((prev) => ({
      ...prev,
      [speaker]: {
        voice: voiceId,
        lang: voiceObj?.language_code || prev[speaker]?.lang || "en-us",
        speed: prev[speaker]?.speed ?? 1.0,
      },
    }));
  };

  const handleSpeedSelect = (speaker, nextSpeed) => {
    setSpeakerSettings((prev) => ({
      ...prev,
      [speaker]: {
        ...(prev[speaker] || { voice: "af_heart", lang: "en-us" }),
        speed: nextSpeed,
      },
    }));
  };

  const handlePreviewSpeaker = async (speaker) => {
    const config = speakerSettings[speaker];
    if (!config?.voice || !backendReady) return;
    if (previewingSpeaker === speaker) {
      stopPreview();
      return;
    }

    stopPreview();
    onError("");
    setPreviewingSpeaker(speaker);
    try {
      const preview = await requestVoicePreview(config.voice);
      const audio = new Audio(`${preview.audio_url}?v=${Date.now()}`);
      previewAudioRef.current = audio;
      audio.onended = () => {
        setPreviewingSpeaker(null);
        previewAudioRef.current = null;
      };
      audio.onerror = () => {
        setPreviewingSpeaker(null);
        previewAudioRef.current = null;
        onError("Could not play speaker preview.");
      };
      await audio.play();
    } catch (err) {
      setPreviewingSpeaker(null);
      onError(err instanceof Error ? err.message : "Voice preview failed.");
    }
  };

  const handleImportTxt = async (event) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    try {
      const { text, warning } = await readPlainTextFile(file, maxChars);
      onScriptChange(text);
      onError(warning);
    } catch (err) {
      onError(err instanceof Error ? err.message : "Could not read .txt file.");
    }
  };

  const totalSpokenChars = useMemo(
    () => turns.reduce((sum, turn) => sum + turn.text.length, 0),
    [turns]
  );
  const isOverLimit = totalSpokenChars > maxChars;

  const handleSubmit = async (event) => {
    event.preventDefault();
    if (!turns.length) {
      onError(
        "Enter at least one dialogue line using the format 'Speaker: Your line here'."
      );
      return;
    }
    if (isOverLimit) {
      onError(
        `Combined dialogue text exceeds the ${maxChars.toLocaleString()}-character limit.`
      );
      return;
    }

    stopPreview();
    onError("");
    setIsGenerating(true);

    try {
      const segments = turns.map((turn, idx) => {
        const assigned =
          speakerSettings[turn.speaker] ||
          (() => {
            const fallback = pickDefaultVoice(idx, voices);
            return {
              voice: fallback?.id || "af_heart",
              lang: fallback?.language_code || "en-us",
              speed: 1.0,
            };
          })();
        return {
          speaker: turn.speaker,
          text: turn.text,
          voice: assigned.voice,
          lang: assigned.lang,
          speed: Number(assigned.speed ?? 1.0),
        };
      });

      const result = await generateDialogue({
        segments,
        pauseMs: Number(pauseMs),
      });
      onGenerated(result);
    } catch (err) {
      onError(
        err instanceof Error ? err.message : "Multi-speaker generation failed."
      );
    } finally {
      setIsGenerating(false);
    }
  };

  return (
    <form className="studio-grid" onSubmit={handleSubmit}>
      <section className="card" aria-label="Multi-speaker dialogue script">
        <div className="card-header">
          <h2 className="card-title">Dialogue Script</h2>
          <div className="header-actions">
            <input
              ref={fileInputRef}
              type="file"
              accept=".txt,text/plain"
              className="hidden-file-input"
              onChange={handleImportTxt}
            />
            <button
              type="button"
              className="chip-btn"
              onClick={() => fileInputRef.current?.click()}
              disabled={isGenerating}
            >
              Import .txt
            </button>
            {script.length > 0 && (
              <button
                type="button"
                className="chip-btn"
                onClick={() => onScriptChange("")}
                disabled={isGenerating}
              >
                Clear
              </button>
            )}
          </div>
        </div>

        <div className="sample-chips" aria-label="Dialogue samples">
          {DIALOGUE_SAMPLES.map((sample) => (
            <button
              key={sample.label}
              type="button"
              className="chip-btn"
              disabled={isGenerating}
              onClick={() => onScriptChange(sample.script)}
            >
              Try: {sample.label}
            </button>
          ))}
        </div>

        <textarea
          id="dialogue-script-input"
          className="script-textarea"
          value={script}
          onChange={(e) => onScriptChange(e.target.value)}
          placeholder={
            "Format each line as Speaker: dialogue text\n\nAlice: Welcome to our studio!\nBob: Thanks for having me."
          }
          disabled={isGenerating}
        />

        <div className="editor-footer">
          <span>
            {turns.length} {turns.length === 1 ? "line" : "lines"} · {speakers.length}{" "}
            {speakers.length === 1 ? "speaker" : "speakers"}
          </span>
          <span className={isOverLimit ? "over-limit" : ""}>
            {totalSpokenChars.toLocaleString()} / {maxChars.toLocaleString()} characters
          </span>
        </div>
      </section>

      <aside className="card" aria-label="Speaker voice assignments">
        <div className="card-header">
          <h2 className="card-title">Speaker Voices</h2>
          <span className="preview-note">{speakers.length} detected</span>
        </div>

        {speakers.length === 0 ? (
          <p className="history-empty">
            Type lines like <code>Alice: Hello!</code> or import a <code>.txt</code>{" "}
            script to assign a voice to each speaker.
          </p>
        ) : (
          <div className="speaker-list">
            {speakers.map((speaker) => {
              const cfg = speakerSettings[speaker] || {
                voice: voices[0]?.id || "af_heart",
                lang: voices[0]?.language_code || "en-us",
                speed: 1.0,
              };
              return (
                <div key={speaker} className="speaker-card">
                  <div className="speaker-card-top">
                    <span className="speaker-name">
                      {speaker}{" "}
                      <span className="preview-note">
                        ({speakerLineCounts[speaker]}{" "}
                        {speakerLineCounts[speaker] === 1 ? "line" : "lines"})
                      </span>
                    </span>
                    <button
                      type="button"
                      className="chip-btn"
                      onClick={() => handlePreviewSpeaker(speaker)}
                      disabled={!backendReady || isGenerating}
                    >
                      {previewingSpeaker === speaker ? "Stop" : "Preview"}
                    </button>
                  </div>

                  <select
                    aria-label={`Voice for ${speaker}`}
                    className="field-control"
                    value={cfg.voice}
                    onChange={(e) => handleVoiceSelect(speaker, e.target.value)}
                    disabled={!backendReady || isGenerating}
                  >
                    {voices.map((voice) => (
                      <option key={voice.id} value={voice.id}>
                        {voice.name} ({voice.language_label} · {voice.gender})
                      </option>
                    ))}
                  </select>

                  <label className="speaker-speed-row">
                    <span>Speed: {Number(cfg.speed).toFixed(2)}x</span>
                    <input
                      className="range-slider"
                      type="range"
                      min="0.5"
                      max="2.0"
                      step="0.05"
                      value={cfg.speed}
                      onChange={(e) =>
                        handleSpeedSelect(speaker, parseFloat(e.target.value))
                      }
                      disabled={isGenerating}
                    />
                  </label>
                </div>
              );
            })}
          </div>
        )}

        <div className="field-group" style={{ marginTop: "16px" }}>
          <label className="field-label-row" htmlFor="pause-slider">
            <span>Pause Between Speakers</span>
            <span className="speed-value">{pauseMs} ms</span>
          </label>
          <input
            id="pause-slider"
            className="range-slider"
            type="range"
            min="0"
            max="1000"
            step="40"
            value={pauseMs}
            onChange={(e) => setPauseMs(parseInt(e.target.value, 10))}
            disabled={isGenerating}
          />
        </div>

        <div className="field-group">
          <label className="field-label-row" htmlFor="dialogue-filename-input">
            <span>Download Filename (optional)</span>
          </label>
          <input
            id="dialogue-filename-input"
            className="field-control"
            type="text"
            value={customFilename}
            onChange={(e) => onCustomFilenameChange(e.target.value)}
            placeholder="e.g. episode1_dialogue"
            disabled={isGenerating}
          />
        </div>

        <button
          type="submit"
          className="primary-btn"
          disabled={!backendReady || isGenerating || turns.length === 0 || isOverLimit}
        >
          {isGenerating ? (
            <>
              <span className="spinner" aria-hidden="true" />
              Generating {turns.length} lines... ({elapsedSeconds.toFixed(1)}s)
            </>
          ) : (
            `Generate Multi-Speaker Audio (${speakers.length} ${
              speakers.length === 1 ? "voice" : "voices"
            })`
          )}
        </button>
      </aside>
    </form>
  );
}
