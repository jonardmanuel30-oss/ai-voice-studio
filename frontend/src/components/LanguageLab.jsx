import { useEffect, useMemo, useState } from "react";
import { generateDialogue, generateSpeech } from "../api.js";
import { extractSpeakers, parseDialogueScript } from "../utils/dialogue.js";

const LANGUAGE_TEMPLATES = [
  {
    label: "Spanish Café",
    lang: "es",
    speed: 0.85,
    pauseMs: 640,
    script:
      "Sofia: Buenos dias! Que desea tomar hoy?\n" +
      "Carlos: Hola Sofia. Quiero un cafe con leche y un pan dulce, por favor.\n" +
      "Sofia: Perfecto, enseguida se lo traigo.",
  },
  {
    label: "French Travel",
    lang: "fr-fr",
    speed: 0.85,
    pauseMs: 640,
    script:
      "Claire: Bonjour! Est-ce que ce train va jusqu'a Lyon?\n" +
      "Claire: Oui, le depart est prevu dans dix minutes sur le quai numero trois.",
  },
  {
    label: "Italian Greeting",
    lang: "it",
    speed: 0.85,
    pauseMs: 640,
    script:
      "Sara: Ciao Nicola! Come stai oggi?\n" +
      "Nicola: Ciao Sara! Sto molto bene, grazie. Andiamo a prendere un espresso?",
  },
  {
    label: "UK English Interview",
    lang: "en-gb",
    speed: 0.9,
    pauseMs: 560,
    script:
      "Emma: Good morning, George. Thank you for coming in today.\n" +
      "George: Good morning, Emma. It is wonderful to meet you and learn about the team.",
  },
  {
    label: "Portuguese Intro",
    lang: "pt-br",
    speed: 0.85,
    pauseMs: 640,
    script:
      "Dora: Ola! Bem-vindo ao nosso curso de portugues.\n" +
      "Alex: Obrigado, Dora! Estou muito animado para praticar hoje.",
  },
];

const PACE_PRESETS = [
  { label: "Slow (0.75x)", value: 0.75 },
  { label: "Learner (0.85x)", value: 0.85 },
  { label: "Natural (1.00x)", value: 1.0 },
];

export default function LanguageLab({
  backendReady,
  voices,
  languages,
  maxChars,
  customFilename,
  onCustomFilenameChange,
  onGenerated,
  onError,
}) {
  const [selectedLang, setSelectedLang] = useState(LANGUAGE_TEMPLATES[0].lang);
  const [script, setScript] = useState(LANGUAGE_TEMPLATES[0].script);
  const [speed, setSpeed] = useState(LANGUAGE_TEMPLATES[0].speed);
  const [pauseMs, setPauseMs] = useState(LANGUAGE_TEMPLATES[0].pauseMs);
  const [selectedVoice, setSelectedVoice] = useState("");
  const [isGenerating, setIsGenerating] = useState(false);
  const [elapsedSeconds, setElapsedSeconds] = useState(0);

  const langVoices = useMemo(
    () => voices.filter((v) => v.language_code === selectedLang),
    [voices, selectedLang]
  );

  useEffect(() => {
    if (langVoices.length > 0 && !langVoices.some((v) => v.id === selectedVoice)) {
      setSelectedVoice(langVoices[0].id);
    }
  }, [langVoices, selectedVoice]);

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

  const turns = useMemo(() => parseDialogueScript(script), [script]);
  const speakers = useMemo(() => extractSpeakers(turns), [turns]);
  const isDialogue = useMemo(
    () => /^\s*[A-Za-z0-9][A-Za-z0-9 _.-]{0,39}\s*:/m.test(script),
    [script]
  );

  const charCount = script.trim().length;
  const isOverLimit = charCount > maxChars;

  const applyTemplate = (tpl) => {
    setSelectedLang(tpl.lang);
    setScript(tpl.script);
    setSpeed(tpl.speed);
    setPauseMs(tpl.pauseMs);
    onError("");
  };

  const handleSubmit = async (event) => {
    event.preventDefault();
    const cleaned = script.trim();
    if (!cleaned) {
      onError("Please enter a phrase or conversation to practice.");
      return;
    }
    if (isOverLimit) {
      onError(`Please keep scripts under ${maxChars.toLocaleString()} characters.`);
      return;
    }
    if (!langVoices.length) {
      onError("No voices available for this language.");
      return;
    }

    onError("");
    setIsGenerating(true);

    try {
      let result;
      if (isDialogue && turns.length > 0) {
        const speakerVoiceMap = {};
        speakers.forEach((speaker, idx) => {
          speakerVoiceMap[speaker] = langVoices[idx % langVoices.length].id;
        });
        const segments = turns.map((turn) => ({
          speaker: turn.speaker,
          text: turn.text,
          voice: speakerVoiceMap[turn.speaker] || langVoices[0].id,
          lang: selectedLang,
          speed: Number(speed),
        }));
        result = await generateDialogue({
          segments,
          pauseMs: Number(pauseMs),
        });
      } else {
        result = await generateSpeech({
          text: cleaned,
          voice: selectedVoice || langVoices[0].id,
          lang: selectedLang,
          speed: Number(speed),
        });
      }
      onGenerated(result);
    } catch (err) {
      onError(err instanceof Error ? err.message : "Could not generate practice audio.");
    } finally {
      setIsGenerating(false);
    }
  };

  return (
    <form className="studio-grid" onSubmit={handleSubmit}>
      <section className="card" aria-label="Language practice script">
        <div className="card-header">
          <h2 className="card-title">Practice Script</h2>
          {script.length > 0 && (
            <button
              type="button"
              className="chip-btn"
              onClick={() => setScript("")}
              disabled={isGenerating}
            >
              Clear
            </button>
          )}
        </div>

        <div className="sample-chips" aria-label="Language templates">
          {LANGUAGE_TEMPLATES.map((tpl) => (
            <button
              key={tpl.label}
              type="button"
              className="chip-btn"
              disabled={isGenerating}
              onClick={() => applyTemplate(tpl)}
            >
              {tpl.label}
            </button>
          ))}
        </div>

        <textarea
          id="language-lab-input"
          className="script-textarea"
          value={script}
          onChange={(e) => setScript(e.target.value)}
          placeholder="Paste a paragraph to listen to, or write a conversation with Speaker: line format..."
          disabled={isGenerating}
        />

        <div className="editor-footer">
          <span>
            {isDialogue
              ? `Conversation · ${turns.length} lines · ${speakers.length} ${
                  speakers.length === 1 ? "speaker" : "speakers"
                }`
              : "Reading passage · exports WAV + .srt transcript"}
          </span>
          <span className={isOverLimit ? "over-limit" : ""}>
            {charCount.toLocaleString()} / {maxChars.toLocaleString()} characters
          </span>
        </div>
      </section>

      <aside className="card" aria-label="Language practice settings">
        <div className="card-header">
          <h2 className="card-title">Practice Settings</h2>
        </div>

        <div className="field-group">
          <label className="field-label-row" htmlFor="lab-lang-select">
            <span>Target Language</span>
            <span>{langVoices.length} voices</span>
          </label>
          <select
            id="lab-lang-select"
            className="field-control"
            value={selectedLang}
            onChange={(e) => setSelectedLang(e.target.value)}
            disabled={!backendReady || isGenerating}
          >
            {languages.map((lang) => (
              <option key={lang.code} value={lang.code}>
                {lang.label}
              </option>
            ))}
          </select>
        </div>

        {!isDialogue && (
          <div className="field-group">
            <label className="field-label-row" htmlFor="lab-voice-select">
              <span>Voice</span>
            </label>
            <select
              id="lab-voice-select"
              className="field-control"
              value={selectedVoice}
              onChange={(e) => setSelectedVoice(e.target.value)}
              disabled={!backendReady || isGenerating}
            >
              {langVoices.map((voice) => (
                <option key={voice.id} value={voice.id}>
                  {voice.name} ({voice.gender})
                </option>
              ))}
            </select>
          </div>
        )}

        <div className="field-group">
          <span className="field-label-row">
            <span>Listening Pace</span>
            <span className="speed-value">{speed.toFixed(2)}x</span>
          </span>
          <div className="sample-chips" style={{ marginBottom: "6px" }}>
            {PACE_PRESETS.map((preset) => (
              <button
                key={preset.label}
                type="button"
                className={`chip-btn ${speed === preset.value ? "active-chip" : ""}`}
                onClick={() => setSpeed(preset.value)}
                disabled={isGenerating}
              >
                {preset.label}
              </button>
            ))}
          </div>
          <input
            aria-label="Listening speed"
            className="range-slider"
            type="range"
            min="0.5"
            max="1.5"
            step="0.05"
            value={speed}
            onChange={(e) => setSpeed(parseFloat(e.target.value))}
            disabled={isGenerating}
          />
        </div>

        {isDialogue && (
          <div className="field-group">
            <label className="field-label-row" htmlFor="lab-pause-slider">
              <span>Shadowing Pause Between Lines</span>
              <span className="speed-value">{pauseMs} ms</span>
            </label>
            <input
              id="lab-pause-slider"
              className="range-slider"
              type="range"
              min="200"
              max="1400"
              step="60"
              value={pauseMs}
              onChange={(e) => setPauseMs(parseInt(e.target.value, 10))}
              disabled={isGenerating}
            />
          </div>
        )}

        <div className="field-group">
          <label className="field-label-row" htmlFor="lab-filename-input">
            <span>Download Filename (optional)</span>
          </label>
          <input
            id="lab-filename-input"
            className="field-control"
            type="text"
            value={customFilename}
            onChange={(e) => onCustomFilenameChange(e.target.value)}
            placeholder="e.g. spanish_cafe_lesson"
            disabled={isGenerating}
          />
        </div>

        <button
          type="submit"
          className="primary-btn"
          disabled={!backendReady || isGenerating || !charCount || isOverLimit}
        >
          {isGenerating ? (
            <>
              <span className="spinner" aria-hidden="true" />
              Generating practice audio... ({elapsedSeconds.toFixed(1)}s)
            </>
          ) : (
            "Generate Practice Audio + Transcript"
          )}
        </button>
      </aside>
    </form>
  );
}
