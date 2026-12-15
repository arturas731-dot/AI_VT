# AI VT Assistant

A local Windows AI assistant built with Python, Ollama, SQLite, Faster-Whisper,
RapidOCR and controlled Windows automation. The project is designed to use
locally running models; it does not require paid APIs or subscriptions.

## Current project status

Implemented:

- Local chat through Ollama (`qwen2.5-coder:7b`).
- Persistent SQLite memories with semantic and keyword retrieval, importance
  levels, duplicate prevention and archived previous versions.
- Automatic memory extraction with validation and confirmation for uncertain
  corrections.
- Persistent conversation history, rolling summaries and conversation scopes.
- Token-aware context management and conversation restoration using adaptive,
  model-specific calibration learned from Ollama's reported token counts.
- File reading and semantic search for TXT, PDF, DOCX and Python files in the
  approved `data` and `src` folders.
- Windows system, CPU, RAM, disk, drive, battery, GPU, process and window
  information.
- Confirmed application, file, folder, window, mouse and keyboard operations.
- Primary-monitor screen capture and OCR-based text-control localization.
- English speech recognition using Faster-Whisper `small.en`.
- Local text-to-speech using Pocket TTS with the provisional Jane voice.
- Voice interruption during speech playback using dedicated stop commands.
- A transparent 2D Qt avatar with idle, talking and blinking states.
- Unit tests and Ollama integration tests.
- A PySide6 desktop chat interface with conversation history, scope selection,
  background processing and PC-action confirmation dialogs.
- Conversation creation, switching, renaming, deletion and generated titles.
- Markdown rendering, syntax-highlighted code blocks and copy controls.
- Editing the latest user message and regenerating the latest assistant response.
- Local conversation search across conversation titles and saved messages.
- An adaptive chat composer with automatic resizing and convenient keyboard shortcuts.
- Slash-command suggestions derived from the existing command reference,
  with keyboard and mouse selection.
- Send-button state that distinguishes ready and active processing.

Not yet implemented:

- Streaming responses and safe generation cancellation.
- Local file attachments and drag-and-drop support in the GUI.
- Wake-word detection.
- Phoneme-level lip synchronization.
- Advanced avatar expressions and animation.
- Expanded desktop settings and memory-management controls.
- A controlled, user-approved programming and code-change workflow.

Known current limitations:

- Voice recognition is configured for English and uses a fixed microphone ID
  in `src/voice_input.py`.
- Voice interruption recognizes a limited set of dedicated stop commands.
- The avatar switches between predefined images; it does not track actual
  speech phonemes.
- Conversation transcripts are persisted in SQLite, while model context is
  rebuilt from summaries and recent messages within the context budget.
- File access/search recursively scans supported files in the approved
  `data` and `src` directories and their subdirectories. It does not scan
  arbitrary folders throughout the PC.
- OCR localization is the active screen-control path. The Gemma-based
  `analyze_screen()` and `locate_control()` functions in `screen_vision.py`
  are not currently exposed through the normal chat command loop.
- The assistant does not automatically obtain administrator privileges.
  Windows may restrict interaction with applications running at a higher
  privilege level.
- Conversation titles are generated from the first user message and limited
  to 60 characters. Long sidebar titles are visually truncated, with the
  full title available in a tooltip.
- The GUI currently displays completed responses rather than progressively
  streaming generated text. Ollama streaming and safe generation
  cancellation are not yet implemented.
- Conversation search currently uses literal text matching rather than semantic search.
- Search results identify matching conversations but do not highlight matching messages.

## Development roadmap

Development is organized into several phases:

After completing Phase 3, Phase 7 becomes the next priority, ahead of Phases 4–6.

1. Core assistant foundation — completed.
2. Architecture stabilization and reliability — completed.
3. Advanced text chat GUI — in progress.
4. Better voice interaction — planned.
5. VTuber avatar improvements — planned.
6. Advanced desktop interface — planned.
7. Advanced programming assistant — next priority after Phase 3.

See [docs/ROADMAP.md](docs/ROADMAP.md) for the
complete development plan.

## Architecture

The project uses a modular architecture that separates
conversation management, memory, file access, PC automation,
voice processing and avatar functionality.

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
for the architecture overview and module responsibilities.

## Requirements

- Windows 10/11 with an interactive desktop session for GUI automation.
- Python 3.11 or newer (the current development environment uses Python 3.11.18).
- Conda is recommended because the current project environment is named
  `ai_vtuber`.
- Ollama installed and running locally.
- Models:
  - `qwen2.5-coder:7b` for chat and memory extraction.
  - `nomic-embed-text` for memory and file embeddings.
  - `gemma4:12b` is used by optional legacy screen-vision functions but is
    not required for the currently integrated OCR control path.
- A working microphone for voice input.

The Python package versions used in the current development environment are
pinned in `requirements.txt`. Runtime model files and the SQLite database are
not included in source control.

## First-time setup

From the project directory, create the Conda environment:

```powershell
conda env create -f environment.yml
conda activate ai_vtuber
```

For an existing `ai_vtuber` environment, update/install dependencies with:

```powershell
python -m pip install -r requirements.txt
```

Install and start Ollama separately, then download the required local models:

```powershell
ollama pull qwen2.5-coder:7b
ollama pull nomic-embed-text
```

Optional legacy vision model:

```powershell
ollama pull gemma4:12b
```

Model downloads require an internet connection initially. Once downloaded,
the model inference is performed locally by Ollama.

## Run the assistant

Activate the Conda environment, then run the terminal version:

```powershell
.\start_assistant.ps1
```

Alternatively: run the Python module directly:

```powershell
python -m src.chat
```

The launcher uses `AI_VT_PYTHON` when set, then the active Conda environment,
then the project's conventional `ai_vtuber` environment path, then Python on
`PATH`. It does not silently request administrator privileges.

## Run the desktop GUI

The easiest way to start the desktop interface is to double-click:

start_gui.bat

Alternatively: activate the Conda environment, then run:

```powershell
python -m src.gui
```

## Commands

Start the assistant and enter `/help` for the live command reference. Current
commands include `/voice`, `/listen`, `/remember`, `/recall`, `/semantic`,
`/memories`, `/importance`, `/history`, `/forget`, `/clear`, `/files`, `/read`,
`/apps`, `/open`, `/openfolder`, `/openfile`, `/system`, `/cpu`, `/ram`, `/gpu`,
`/disk`, `/battery`, `/processes`, `/topcpu` and `/exit`.

## Tests

Run the complete compilation, unit-test and Ollama integration-test checks:

```powershell
.\run_tests.ps1
```

The script selects the interpreter in this order: `AI_VT_PYTHON`, active
`CONDA_PREFIX`, the conventional `miniconda3\envs\ai_vtuber` location, then
Python on `PATH`. Activate the correct environment first when possible.

Unit tests use Python's built-in `unittest` framework. Integration tests need a
running local Ollama service and the required models.

## Project layout

```text
AI_VT/
  config/            Local SQLite database (not committed)
  data/              User-approved documents (not committed)
  docs/
    ARCHITECTURE.md
    ROADMAP.md
  integration_tests/ Local Ollama integration tests
  logs/              Runtime logs (not committed)
  models/            Local speech/vision model files (not committed)
  src/               Assistant implementation
  tests/             Unit tests
  README.md
  requirements.txt
  environment.yml
  run_tests.ps1
  start_assistant.ps1
  start_gui.bat
  start_gui.ps1
```

## Data and privacy

The memory database is stored at `config/ai_memory.db`; the Faster-Whisper
model is cached under `models/whisper`. Both are intentionally excluded from
Git. Do not commit credentials, private documents, personal databases or
large model files. Keep backups outside the working source tree.
