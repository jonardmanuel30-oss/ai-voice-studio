/**
 * Client-side helpers for multi-speaker dialogue parsing and .txt file import.
 */

const SPEAKER_LINE_RE = /^\s*([A-Za-z0-9][A-Za-z0-9 _.-]{0,39})\s*:\s*(.*)$/;
const MAX_TXT_FILE_BYTES = 1024 * 1024; // 1 MB safety guard for plain text scripts

export function parseDialogueScript(script) {
  if (!script || !script.trim()) {
    return [];
  }

  const turns = [];
  let currentSpeaker = null;
  let currentLines = [];

  const flush = () => {
    if (currentSpeaker !== null) {
      const combined = currentLines.filter(Boolean).join(" ").trim();
      if (combined) {
        turns.push({ speaker: currentSpeaker, text: combined });
      }
    }
    currentLines = [];
  };

  for (const rawLine of script.split(/\r?\n/)) {
    const stripped = rawLine.trim();
    if (!stripped || stripped.startsWith("#")) {
      continue;
    }

    const match = rawLine.match(SPEAKER_LINE_RE);
    if (match) {
      flush();
      currentSpeaker = match[1].replace(/\s+/g, " ").trim();
      const utterance = match[2].trim();
      if (utterance) {
        currentLines.push(utterance);
      }
    } else {
      if (currentSpeaker === null) {
        currentSpeaker = "Narrator";
      }
      currentLines.push(stripped);
    }
  }

  flush();
  return turns;
}

export function extractSpeakers(turns) {
  const seen = new Set();
  const ordered = [];
  for (const turn of turns) {
    if (!seen.has(turn.speaker)) {
      seen.add(turn.speaker);
      ordered.push(turn.speaker);
    }
  }
  return ordered;
}

export async function readPlainTextFile(file, maxChars = 25000) {
  if (!file) {
    throw new Error("No file selected.");
  }
  const lowerName = file.name.toLowerCase();
  if (!lowerName.endsWith(".txt") && file.type && !file.type.startsWith("text/")) {
    throw new Error("Please select a plain-text (.txt) file.");
  }
  if (file.size > MAX_TXT_FILE_BYTES) {
    throw new Error("File is too large. Please keep .txt files under 1 MB.");
  }
  const content = await file.text();
  if (!content.trim()) {
    throw new Error("The selected .txt file is empty.");
  }
  if (content.length > maxChars) {
    return {
      text: content,
      warning: `Imported ${content.length.toLocaleString()} characters (over the ${maxChars.toLocaleString()}-character limit; please trim before generating).`,
    };
  }
  return { text: content, warning: "" };
}
