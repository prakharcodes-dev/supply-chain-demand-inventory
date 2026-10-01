# Jarvius

Jarvius is a Windows desktop assistant for voice and text interaction from the terminal. It brings together local system diagnostics, application and website navigation, conversation history, and selected online information lookup. Requests are routed through a local intent classifier and deterministic rules; topic summaries come from Wikipedia rather than an LLM-based conversation engine.

## Capabilities

- **System status:** reports CPU load and core counts, RAM and swap, mounted storage, battery state when available, process usage, and temperatures when the platform exposes sensors. It flags configured CPU, memory, storage, battery, and thermal thresholds and suggests actions.
- **Windows navigation:** opens supported applications, known user folders, files and paths, and drive roots; searches for matching files in the current directory and home directory (up to ten results by default).
- **Web navigation:** opens recognized website shortcuts or syntactically valid domains in the default browser. YouTube requests can open YouTube or a search-results page for the requested phrase.
- **Information lookup:** shows the local date/time, estimates location from the public IP address, fetches news from Google News RSS, and retrieves topic summaries from Wikipedia.
- **Conversation history:** stores command, response, intent, mode, timestamp, and optional topic context in `jarvius_history.json`; displays recent entries, supports keyword search through the storage API, and can clear history after confirmation.
- **Voice interaction:** supports wake-word listening, speech capture, local speech transcription, spoken responses, and stopping speech playback.

## Example requests

Commands are natural-language phrases interpreted by the router; these examples illustrate the implemented routes and are not a closed command grammar.

| Use | Examples |
| --- | --- |
| System status | `analyze system`, `check CPU`, `how much RAM am I using`, `check battery`, `check GPU`, `check storage` |
| History | `show history`, `clear history` |
| News | `tech news`, `business news`, `news about AI` |
| Applications | `open notepad`, `open calculator`, `open chrome`, `open VS Code` |
| Folders and drives | `open downloads`, `open documents`, `open D drive` |
| File search | `find file report.pdf`, `search file jarvius.py` |
| Websites / YouTube | `open github.com`, `go to Google`, `play jazz on YouTube` |
| Knowledge | `who is Ada Lovelace`, `tell me about quantum computing` |
| Date/time and location | `what time is it`, `what is today's date`, `where am I` |
| Speech control | `stop speaking` |

Some module methods are not exposed through the main command dispatcher. In particular, URL/file analysis and history keyword search are available in their modules but are not routed from general user commands in `jarvius.py`.

## Application flow

```text
Typed CLI input ─┐
                 ├─> JarviusAssistant.process_command
Voice pipeline ──┘        │
                          ├─ NLPRouter: trained intent prediction + deterministic rules
                          ├─ ToolSafetyGate: confirmation for configured destructive actions
                          ├─ system analyzer / navigator / content / time-location modules
                          ├─ terminal response and optional spoken response
                          └─ JSON conversation history
```

The main loop runs voice listening in the background while accepting typed commands. Both input paths use the same command processor, which classifies and dispatches requests, applies confirmation checks, and records supported interactions. Terminal output is coordinated with active typing. Unsupported requests and failed lookups receive fallback responses, while the voice loop handles errors and returns to listening.

## Intent routing

`core/nlp_router.py` loads `models/intent_model/intent_classifier.pkl` with Joblib when available. The saved pipeline contains a TF-IDF vectorizer and an MLP classifier; predictions below a 0.30 confidence threshold are treated as unknown. The model covers twelve labels: battery, CPU, GPU, RAM and storage status; greeting; app and website opening; YouTube; stop; Wikipedia search; and unknown input.

Rules handle greetings, destructive history requests, drives, folders, file search, date/time, location, news, and other routes not represented by the model. Rule-based normalization extracts or aliases app and site targets. If the model cannot load, the router reports that condition once and uses its rule-based path. The training script is `train_intent_model.py`; its default dataset is `data/intent_dataset_v1.json`, and it writes model artifacts beneath `models/intent_model/`.

## Voice and text workflow

- On startup, `jarvius.py` starts voice listening alongside the terminal prompt. Type commands for text interaction; `microphones` / `mics` lists input devices. The `v` input prints a voice-mode notice but does not switch modes.
- Wake-word detection uses OpenWakeWord's `hey_jarvis` model when available, with an audio-energy trigger fallback. Voice activity detection captures microphone audio and ends recording after sustained silence or the maximum recording duration.
- Speech recognition uses the local `faster-whisper` model configured as `base.en`, attempting CUDA and falling back to CPU. `SpeechRecognition` is listed as a dependency but the current transcription path does not use it or provide Google STT fallback.
- Voice interactions follow the wake, capture, transcription, command, and response flow, with an eight-second follow-up window. Spoken output uses interruptible `pyttsx3`; typed-command responses are printed without speech. `voice/state_manager.py` defines the voice states, and `voice/microphone.py` handles device enumeration and recording.

## Navigation, validation, and safety

`system_navigator.py` opens supported applications, known folders, files, paths, and drive roots. It reports an error when an application cannot be resolved. File search uses the current working directory and user home directory by default, and returns at most ten results.

Website targets are normalized from known aliases or accepted when they match a domain/URL form; invalid targets return an error. Validation does not assess website content. YouTube requests open YouTube or search results; they do not control media playback.

`ToolSafetyGate` is configured for `clear_history`, `delete_file`, and `shutdown_pc`. In the current main command flow, history clearing is the implemented gated action. The router marks clear-history requests for confirmation, and the action executes only after an affirmative response; a negative or other response cancels the pending request. File deletion and PC shutdown are not implemented as dispatched commands.

## System analysis

`system_analyzer.py` uses `psutil` and platform information to report CPU, RAM/swap, mounted disks, battery, processes, OS, and available sensor data. The health report applies thresholds (default CPU/RAM 85%, disk free space 10 GB or usage above 90%, battery 20%, temperature above 85°C) and provides issue explanations and suggestions. Battery and thermal data depend on platform support. GPU intent phrases route to the general health report; GPU telemetry is not implemented.

## Online data and privacy

Wikipedia topic lookup and Google News RSS retrieval require an internet connection. Geolocation uses the public IP address through `ip-api.com`, with `ipapi.co` as a fallback, and provides an approximate location rather than GPS positioning. Speech recognition and intent classification run locally when their models and dependencies are installed. Conversation history is stored locally as plain JSON in `jarvius_history.json`.

## Technology stack

- Python, Rich for terminal presentation, and `psutil` for system metrics.
- scikit-learn TF-IDF and MLP components with Joblib serialization for the intent model.
- `faster-whisper` for local speech recognition; OpenWakeWord for wake-word detection; SoundDevice, NumPy, and SciPy for microphone audio and signal processing; `pyttsx3` for speech output.
- Python HTTP/network libraries for Wikipedia, Google News RSS, and IP geolocation lookups.

## Project structure

```text
Jarvius/
├── jarvius.py                         # Main CLI loop, orchestration, command dispatch
├── voice_engine.py                    # Compatibility wrapper around voice modules
├── system_analyzer.py                 # Resource collection and health diagnostics
├── system_navigator.py                # Windows app, path, drive, file and website navigation
├── content_analyzer.py                # Google News, Wikipedia, URL and local-file analysis methods
├── location_service.py                # Date/time and IP geolocation
├── db_manager.py                      # JSON conversation history persistence
├── core/
│   ├── nlp_router.py                  # Intent classification and target normalization
│   ├── console_io.py                  # Thread-coordinated CLI input and Rich output
│   ├── tool_safety.py                 # Confirmation state for sensitive actions
│   └── response_manager.py            # Voice response formatting helpers
├── voice/
│   ├── voice_assistant.py             # Background voice orchestration
│   ├── microphone.py                  # Microphone enumeration and recording
│   ├── vad.py                         # Voice activity detection and audio preparation
│   ├── speech_to_text.py              # Faster-Whisper transcription
│   ├── wake_word.py                   # OpenWakeWord detection and energy fallback
│   ├── state_manager.py               # Voice state definitions/transitions
│   └── text_to_speech.py              # Interruptible pyttsx3 speech output
├── config/settings.py                # Voice and application defaults
├── data/                              # Intent datasets
├── models/intent_model/               # Serialized intent model and metadata
├── train_intent_model.py              # Offline intent-model training pipeline
├── requirements.txt                   # Declared Python dependencies
└── jarvius_history.json               # Runtime conversation log (created if absent)
```

The project root also contains microphone diagnostic scripts and sample audio, which are not needed for the normal application flow.

## Setup and run

The repository provides a `requirements.txt` manifest and starts through `jarvius.py`. Use Python on Windows, where the application launcher uses Windows-specific APIs such as the registry and `os.startfile`.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python jarvius.py
```

Microphone input requires a working input device and the audio dependencies in the manifest. Speech transcription requires the configured Faster-Whisper model to be available locally or downloadable by its runtime. CUDA is optional; transcription falls back to CPU when CUDA is unavailable. Online news, Wikipedia, and geolocation features require network access. The checked-in intent model is loaded only when its Python runtime dependencies are present; if unavailable, routing falls back to rules. The requirements file does not explicitly list every transitive/runtime package imported by the trainer and serialized classifier, so a clean installation may need `scikit-learn` and `joblib` installed for model-backed classification or retraining.

