# AI Voice Studio — Project Plan

**Project type:** Local text-to-speech (TTS) application
**Goal:** Convert written text into audio using different AI-generated voices.
**Development approach:** Beginner-friendly, one milestone at a time.
**Budget target:** $0 for software, model use, and local development.

---

## 1. Project overview

AI Voice Studio will be an application where a user can:

1. Enter or paste text.
2. Choose an available AI voice.
3. Select a supported language.
4. Adjust speech speed and other supported voice settings.
5. Generate spoken audio.
6. Listen to the result.
7. Save the audio as a WAV file, with MP3 export as a later feature.
8. Review previous generations.

The first version will run locally on a Windows laptop. It will not require a paid online TTS API or a cloud server.

**Important:** "Free" means the software and model can be used without paying for each generation. Local generation still uses your computer's CPU, RAM, storage, and electricity. Public hosting for other users is a separate problem and is not included in the $0 first version.

---

## 2. Recommended technology

| Technology | Purpose | Cost |
| --- | --- | --- |
| React + Vite | Web user interface | Free / open source |
| Python | Backend programming | Free / open source |
| FastAPI | Connects the frontend to the TTS engine | Free / open source |
| Kokoro-82M | Text-to-speech model | Open model; check its license and model terms |
| SQLite | Stores generation history and settings | Free |
| FFmpeg | Optional audio conversion, including MP3 export | Free / open source |
| Visual Studio Code | Code editor | Free |
| Git + GitHub | Version control and code backup | Free tier |

### TTS model choice

Start by evaluating **Kokoro-82M** as the first local TTS engine.

Model information:
- Hugging Face: https://huggingface.co/hexgrad/Kokoro-82M
- LiteRT community version: https://huggingface.co/litert-community/Kokoro-82M

The model has multiple voice choices. Exact language, voice, runtime, and hardware support depend on the specific implementation. Confirm the model card, license, and installation instructions before choosing a runtime.

Do not assume every voice supports every language. Do not assume all voice settings, such as pitch control or expressive styles, are available.

---

## 3. Hardware considerations

The target development laptop has:

- Intel Core i5-1235U
- 8 GB RAM
- Windows

This is a modest setup. It may be possible to run a compact TTS model locally, but performance and memory use must be tested before building the full application.

Recommended precautions:

- Begin with short text samples.
- Use CPU inference initially.
- Avoid loading multiple models at once.
- Generate long text in smaller chunks.
- Close unnecessary applications during testing.
- Check available disk space before downloading model files.

The first milestone is a simple test that proves the chosen model can generate a playable audio file on this laptop.

---

## 4. Main application features

### Version 1 — Essential features

- Text input area
- Generate audio button
- Voice selection
- Basic language selection for supported languages
- Audio playback
- WAV download
- Clear error messages when generation fails

### Version 2 — Better user experience

- Speech speed control, if supported by the selected engine
- Voice preview
- Character or word count
- Generation progress indicator
- Custom audio filename
- Text and voice settings saved to history

### Version 3 — Audio management

- Generation history
- Replay previous audio
- Delete history entries
- Store generated audio locally
- MP3 export through FFmpeg
- Long-text handling through smaller chunks

### Version 4 — Advanced narration

- Multiple speakers in one script
- Assign a different voice to each character
- Generate each dialogue segment
- Combine segments into one audio file
- Import plain-text (`.txt`) documents

Voice cloning is **not** part of the first versions. It introduces additional technical, consent, and misuse concerns. Only consider voice cloning with clear permission from the voice owner and appropriate safeguards.

---

## 5. How the application works

```text
User enters text and selects a voice
                |
                v
       React + Vite frontend
                |
          HTTP request
                |
                v
          FastAPI backend
                |
                v
       Local TTS model (Kokoro)
                |
                v
        Generated audio file
           /          \
          v            v
     Audio player   WAV download
          |
          v
   Save generation details
       in SQLite
```

The browser interface does not call a paid TTS provider. The Python backend runs the model locally and returns the generated audio.

Keep model files and backend processing on the local machine. Do not put API keys or private credentials in frontend code.

---

## 6. Suggested project folder

```text
ai-voice-studio/
|
|-- frontend/
|   |-- src/
|   |   |-- components/
|   |   |-- pages/
|   |   |-- App.jsx
|   |   |-- main.jsx
|   |-- package.json
|
|-- backend/
|   |-- main.py
|   |-- tts_engine.py
|   |-- audio_processor.py
|   |-- database.py
|   |-- requirements.txt
|
|-- models/
|   |-- kokoro/
|
|-- generated_audio/
|
|-- README.md
```

The exact folder structure can be adjusted to match the selected Kokoro runtime and its installation requirements.

---

## 7. Development roadmap

### Milestone 1 — Prove local speech generation

**Goal:** Convert a short text sample into a playable audio file without building the full interface.

Tasks:

1. Install Python and Git.
2. Create the project folder.
3. Create a Python virtual environment.
4. Install the selected TTS runtime and dependencies.
5. Download the model and required voice files.
6. Run a short test sentence.
7. Save the result as WAV.
8. Play the file and check quality and generation speed.

**Completion test:** A short text sample successfully becomes a playable WAV file on the laptop.

Do not proceed until this works reliably.

### Milestone 2 — Build the backend

**Goal:** Make the TTS engine accessible through a local API.

Tasks:

1. Create a FastAPI application.
2. Add an endpoint that accepts text and a voice selection.
3. Validate the input.
4. Generate audio using the local model.
5. Return the generated audio or a local audio-file reference.
6. Handle invalid input and generation errors.

**Completion test:** A test request to the local backend produces playable audio.

### Milestone 3 — Build the frontend

**Goal:** Create a simple, usable browser interface.

Tasks:

1. Set up React with Vite.
2. Create the main text input.
3. Add a voice selector populated from supported voices.
4. Add a Generate button.
5. Connect the interface to FastAPI.
6. Display generation progress and errors.
7. Add an audio player.

**Completion test:** Text can be entered in the browser and played after local generation.

### Milestone 4 — Add downloads and settings

Tasks:

1. Add WAV download.
2. Add a custom filename.
3. Add speed control if supported.
4. Add language selection for languages supported by the model.
5. Add voice preview where practical.
6. Test longer text and chunking.

**Completion test:** Users can generate, listen to, and save audio with their selected settings.

### Milestone 5 — Add local history

Tasks:

1. Set up SQLite.
2. Store the text, voice, date, and audio-file location.
3. Display previous generations.
4. Allow replay.
5. Allow deletion of history and associated files.

**Completion test:** Previous generations remain available after restarting the application.

### Milestone 6 — Advanced narration

Only after the basic application is stable:

1. Support scripts with multiple speakers.
2. Assign a supported voice to each speaker.
3. Generate dialogue segments separately.
4. Combine the segments into a single audio track.
5. Add TXT import.
6. Improve long-form narration handling.

**Completion test:** A short dialogue script can be generated with different voices and combined into one audio file.

---

## 8. Free development resources

- Visual Studio Code: https://code.visualstudio.com/
- Python: https://www.python.org/downloads/
- Node.js: https://nodejs.org/
- Git: https://git-scm.com/
- GitHub: https://github.com/
- FastAPI documentation: https://fastapi.tiangolo.com/
- React documentation: https://react.dev/
- Vite documentation: https://vite.dev/
- SQLite: https://www.sqlite.org/
- FFmpeg: https://ffmpeg.org/
- Kokoro model: https://huggingface.co/hexgrad/Kokoro-82M

All of these tools have free options. Some third-party services may offer paid features, but they are not required for the local first version.

---

## 9. Budget and limits

| Item | First-version plan |
| --- | --- |
| Code editor | Free |
| Frontend framework | Free |
| Backend framework | Free |
| TTS model | Local model; verify license |
| TTS API credits | None required |
| Database | Local SQLite |
| Audio storage | Laptop storage |
| Hosting | Localhost; no hosting bill |
| Internet | Needed for initial downloads and setup; not necessarily for generation after setup |

There is no promise of unlimited performance: local generation is limited by laptop speed, RAM, storage, and the model's capabilities. A public multi-user service would need suitable hosting and hardware, so it is outside this initial free plan.

Before distributing the application or using it commercially, review the license for the exact model, runtime, and voice files. Also review any restrictions on generated audio and voice use.

---

## 10. Project rules

1. Do not use paid APIs.
2. Do not depend on subscription services.
3. Do not depend on expiring API credits.
4. Prefer open-source software and locally run models.
5. Build one milestone at a time.
6. Test each feature before adding another.
7. Keep source code backed up in GitHub.
8. Do not expose secrets in frontend code.
9. Check model and voice licenses before commercial use.
10. Keep the first version small and reliable.

---

## 11. First action checklist

- [ ] Install or update Visual Studio Code.
- [ ] Check the installed Python version.
- [ ] Check the installed Node.js version.
- [ ] Install Git.
- [ ] Check free disk space.
- [ ] Create the `ai-voice-studio` folder.
- [ ] Choose and verify the Kokoro runtime and model license.
- [ ] Test local speech generation before building the UI.

### Definition of success for the first milestone

The first milestone is complete when the laptop can take a short English sentence, generate speech locally using a selected voice, save a WAV file, and play it successfully — without a paid API or subscription.

**Build the working audio engine first. Build the attractive application around it second.**
