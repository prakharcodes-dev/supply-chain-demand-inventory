# Jarvius

Jarvius is a Windows desktop assistant for voice and text interaction. Its native dashboard brings together local system diagnostics, application and website navigation, conversation history, and selected online information lookup. Requests are routed through a local intent classifier and deterministic rules; topic summaries come from Wikipedia rather than an LLM-based conversation engine. The terminal interface remains available through `python jarvius.py`.

## Capabilities

- **System status:** reports CPU load and core counts, RAM and swap, mounted storage, battery state when available, process usage, and temperatures when the platform exposes sensors. It flags configured CPU, memory, storage, battery, and thermal thresholds and suggests actions.
- **Windows navigation:** opens supported applications, known user folders, files and paths, and drive roots; searches for matching files in the current directory and home directory (up to ten results by default).
- **Dynamic app and file opening:** checks Windows app resolution and Start Menu shortcuts for installed apps; if an `open` request is not an app, searches for matching local files and opens a single match or asks you to choose among several.
- **Web navigation:** opens recognized website shortcuts or syntactically valid domains in the default browser. YouTube requests can open YouTube or a search-results page for the requested phrase.
- **Information lookup:** shows the local date/time, estimates location from the public IP address, fetches news from Google News RSS, and retrieves topic summaries from Wikipedia.
- **Conversation history:** stores command, response, intent, mode, timestamp, and optional topic context in `jarvius_history.json`; displays recent entries, supports keyword search through the storage API, and can clear history after confirmation.
- **Voice interaction:** supports wake-word listening, speech capture, local speech transcription, spoken responses, and stopping speech playback.
- **Task plans and progress:** shows a short step plan and progress for supported system checks, news lookups, file searches, and navigation commands. Ask `what are you doing` for the current task status.
- **Safer history actions:** clearing chat history requires an explicit yes/no confirmation, and the most recent clear can be reversed with `undo`.
- **Voice tuning:** prefers a locally installed deeper-sounding voice when available and avoids constructing a second set of speech and microphone engines.

## Example requests

Commands are natural-language phrases interpreted by the router; these examples illustrate the implemented routes and are not a closed command grammar.

| Use | Examples |
| --- | --- |
| System status | `analyze system`, `check CPU`, `how much RAM am I using`, `check battery`, `check GPU`, `check storage` |
| Folder counts | `how many folders are there in D drive`, `count folders on C drive` (includes subfolders) |
| History | `show history`, `clear history` |
| News | `tech news`, `business news`, `news about AI` |
| Applications | `open notepad`, `open calculator`, `open chrome`, `open VS Code` |
| Folders and drives | `open downloads`, `open documents`, `open D drive` |
| File search | `find file report.pdf`, `search file jarvius.py` |
| Open a local file | `open report.pdf`, `open report from Downloads`, `open report from D drive` |
| Find a local folder | `find the portfolio folder`, `locate folder projects` |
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
- Wake-word detection uses OpenWakeWord's `hey_jarvis` model when available, with an audio-energy trigger fallback. Voice activity detection captures microphone audio and ends recording after 0.6 seconds of sustained silence or the maximum recording duration.
- Speech recognition uses the local `faster-whisper` model configured as `base.en`, attempting CUDA and falling back to CPU. `SpeechRecognition` is listed as a dependency but the current transcription path does not use it or provide Google STT fallback.
- Voice interactions follow the wake, capture, transcription, command, and response flow, with an eight-second follow-up window. Spoken output uses interruptible `pyttsx3`; typed-command responses are printed without speech. `voice/state_manager.py` defines the voice states, and `voice/microphone.py` handles device enumeration and recording.

The Faster-Whisper model warms up in the background as the voice pipeline starts. CUDA availability is checked without running a temporary transcription, and model loading is shared safely between the warmup and command-processing threads.

At startup, Jarvius imports its voice modules and constructs `VoiceAssistant` (including the OpenWakeWord detector) before `run_cli_loop()` starts the microphone loop. `start_pipeline()` then launches Faster-Whisper warmup on a daemon thread before launching the wake loop. The Ollama integration adds no model load or network wait to construction: only the background `/api/tags` check starts after `start_listening()`. Jarvius logs measured process-module-start to first wake-listener-poll time. Ollama separately logs its background availability-check duration and the first full AI response duration, which includes cold model loading.

## Local Ollama responses

Jarvius routes general conversational questions through the local Ollama API. Deterministic actions and information commands (such as opening apps, system checks, history, date/time, and news) continue through their existing handlers. The default is `qwen2.5-coder:3b` at `http://localhost:11434`; override `OLLAMA_MODEL` and `OLLAMA_BASE_URL` in `config/settings.json`, or set `JARVIUS_OLLAMA_MODEL` and `JARVIUS_OLLAMA_URL` environment variables. Connection and response timeouts are configurable with `OLLAMA_CONNECT_TIMEOUT` / `JARVIUS_OLLAMA_CONNECT_TIMEOUT` and `OLLAMA_READ_TIMEOUT` / `JARVIUS_OLLAMA_READ_TIMEOUT`. `OLLAMA_KEEP_ALIVE` / `JARVIUS_OLLAMA_KEEP_ALIVE` defaults to `5m`.

Install Ollama separately, then download the model once from PowerShell:

```powershell
ollama pull qwen2.5-coder:3b
ollama list
```

Start the Ollama desktop app (or `ollama serve`) before Jarvius. Jarvius starts its microphone and wake-word pipeline first, then checks Ollama `/api/tags` in a background thread. That check does not load or download a model. Ollama loads the selected model only when a general question is sent; the first response can take longer while the model loads. If Ollama is missing or stopped, Jarvius reports how to start it and continues running. Voice AI requests run off the wake-word loop and enqueue their result for the existing speech output.

The API client only accepts loopback HTTP endpoints and sends the current user question alone; it does not attach saved conversation history or credentials. The local `jarvius_history.json` contains personal data and is excluded from Git; this change removes the existing history file from the repository index while preserving the local copy.

## Navigation, validation, and safety

## SIM calls through Windows Phone Link

Jarvius recognizes call requests before the Ollama fallback. A complete number (7–15 digits, optionally prefixed with `+`) can be confirmed in the Jarvius desktop window. Names can only be resolved from an explicitly configured local contact source; the current Jarvius architecture has no verified supported interface to read contacts stored in Phone Link. It does not scrape Phone Link's private data. If a name cannot be verified, Jarvius refuses to prepare a call and suggests opening Phone Link to search manually or providing the number. Contact-list queries do not claim access to Phone Link contacts.

Say `Open Phone Link` to open its supported interface. For a number-confirmed request, Jarvius asks for GUI confirmation, then opens Phone Link. You must select **Calls**, enter or select the number, and press **Dial** yourself. Microsoft's supported calling instructions describe this user-driven flow; this review found no documented public API available to Jarvius for reading Phone Link contacts or programmatically dialing arbitrary SIM numbers. Jarvius cannot reliably detect whether the paired phone is connected or whether a call connected. It reports an app handoff only and never claims a call was placed or connected. Call targets are not sent to Ollama or saved to conversation history. Voice confirmation is disabled because the speech recognizer does not expose a reliable confidence signal for a short confirmation phrase.

Install and pair Phone Link using [Microsoft's setup instructions](https://support.microsoft.com/en-us/windows/apps/phonelink/setting-up-calls-in-the-phone-link), then start Jarvius normally. If Phone Link is unavailable or fails to open, Jarvius reports the failure and no call is placed. You can also enter a complete number directly in Jarvius; no contacts file is required for that path.

`system_navigator.py` opens supported applications, known folders, files, paths, and drive roots. It reports an error when an application cannot be resolved. File search uses the current working directory and user home directory by default, and returns at most ten results.

Website targets are normalized from known aliases or accepted when they match a domain/URL form; invalid targets return an error. Validation does not assess website content. YouTube requests open YouTube or search results; they do not control media playback.

Application opening checks Windows executable resolution and refreshes a Start Menu shortcut index every few seconds. If no app matches, an `open` request searches the current directory and the user's home / OneDrive folders for files; a unique match opens with its default Windows app, while multiple matches are listed for a numbered choice. You can include `from Downloads`, `from Documents`, or `from D drive` to narrow the search.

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
├── jarvius.py                         # Assistant orchestration, command dispatch, CLI loop
├── jarvius_gui.py                     # Native Tkinter desktop dashboard
├── voice_engine.py                    # Compatibility wrapper around voice modules
├── system_analyzer.py                 # Resource collection and health diagnostics
├── system_navigator.py                # Windows app, path, drive, file and website navigation
├── content_analyzer.py                # Google News, Wikipedia, URL and local-file analysis methods
├── location_service.py                # Date/time and IP geolocation
├── db_manager.py                      # JSON conversation history persistence
├── core/
│   ├── nlp_router.py                  # Intent classification and target normalization
│   ├── console_io.py                  # Thread-coordinated CLI input and Rich output
│   ├── ollama_client.py               # On-demand loopback Ollama API client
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

On Windows, double-click `Run_Jarvius.bat`. It creates a project virtual environment when needed, installs or updates the packages from `requirements.txt`, and starts the desktop dashboard. Install Python first; the launcher detects either `python` or the Windows `py` launcher. The first run needs an internet connection to install dependencies and may also download the Faster-Whisper speech model. Voice listening follows the saved startup preference and can be started or paused from the dashboard.

To run it manually from PowerShell in the project directory:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python jarvius_gui.py
```

To use the original terminal interface, run `python jarvius.py` instead. The dashboard's settings are stored in `config/settings.json`; it only exposes microphone selection and voice startup behavior, which the existing configuration loader supports.

Microphone input requires a working input device. CUDA is optional; transcription falls back to CPU when CUDA is unavailable. Online news, Wikipedia, and geolocation features require network access. If the intent model or its runtime dependencies cannot be loaded, routing falls back to rules.

