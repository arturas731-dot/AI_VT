# AI VT Assistant — Architecture

## 1. Project overview

AI VT Assistant is a local Windows desktop assistant built with Python, Ollama, SQLite, local speech models and controlled Windows automation.

The project aims to provide a conversational assistant that can remember useful information, understand conversations and approved project files, communicate through voice, operate approved parts of the desktop, and assist with programming and software maintenance.

### Design principles

1. **Local-first:** Model inference and personal data processing should remain on the user's computer.
2. **No paid APIs or subscriptions:** Prefer free tools and locally running models.
3. **Modular responsibilities:** Keep conversation, memory, voice, avatar, file access and PC automation separated.
4. **Controlled automation:** Enforce explicit permissions, input validation and user confirmation for consequential actions.
5. **Persistent context:** Preserve useful memories and conversation history across restarts.
6. **Testability:** Keep core logic independently testable wherever practical.

## 2. Application entry points

Start the assistant from the project directory with:

    .\start_assistant.ps1

Alternatively:

    python -m src.chat

The PowerShell launcher selects the Python interpreter and starts the application. The main entry point is \`src/chat.py\`, which initializes shared state, restores conversation context and routes incoming messages.

## 3. Source architecture

The \`src/\` directory is organized into the following functional areas.

### Application orchestration and command routing

| Module | Responsibility |
|---|---|
| \`chat.py\` | Main application coordinator, shared state and main input loop |
| \`assistant_startup.py\` | Database initialization and conversation restoration |
| \`chat_commands.py\` | Help text, command aliases, normalization and command recognition |
| \`conversation_commands.py\` | Conversation management and manual file commands |
| \`pc_commands.py\` | Explicit PC commands, natural-language PC actions and confirmation workflow |
| \`pc_intent.py\` | Natural-language PC request filtering, classification and validation |
| \`scope_policy.py\` | Centralized permissions for conversation scopes |

The main loop in \`chat.py\` coordinates these modules. Compatibility wrappers remain where existing callers or tests depend on the names exposed by \`chat.py\`.

### Conversation and context management

| Module | Responsibility |
|---|---|
| \`chat_history.py\` | Persistent SQLite conversation storage |
| \`conversation_context.py\` | Restore conversation messages and construct model context |
| \`conversation_analysis.py\` | Identify historical questions, original questions and unresolved conflicts |
| \`conversation_memory.py\` | Retrieve relevant memory entries for a question |
| \`conversation_persistence.py\` | Persist exchanges and refresh in-memory context |
| \`conversation_summary.py\` | Generate and update rolling conversation summaries |
| \`answer_context.py\` | Assemble relevant memories, project evidence and original conversation messages |
| \`answer_generation.py\` | Fit the prompt to the model budget, call Ollama and update token calibration |
| \`context_manager.py\` | Token estimation, context budgeting and model-specific calibration |

Original user-authored messages have priority over rolling summaries. Assistant proposals are not treated as user decisions unless the user explicitly accepts them. Unresolved conflicts should be surfaced rather than silently resolved.

### Memory management

| Module | Responsibility |
|---|---|
| \`memory.py\` | SQLite memory database, embedding generation, retrieval, updates and history |
| \`memory_validation.py\` | Validate extracted facts and potential memory corrections |
| \`automatic_memory.py\` | Model-assisted automatic memory extraction |
| \`memory_confirmation.py\` | Handle user confirmation of proposed memory corrections |
| \`vector_utils.py\` | Vector validation and cosine similarity |

The memory system supports persistent facts, importance levels, semantic and keyword retrieval, historical versions, duplicate prevention, automatic extraction, and validation of proposed corrections.

The local embedding model is \`nomic-embed-text\`.

### File access and security

| Module | Responsibility |
|---|---|
| \`file_access.py\` | Read, index and semantically search supported files |
| \`access_policy.py\` | Shared allowed directories, file extensions and path validation |

Supported file formats currently include TXT, PDF, DOCX and Python source files. File access is restricted to approved project directories, currently \`data/\` and \`src/\`, including permitted subdirectories.

The file-access implementation includes path validation and protections against external directory links and unsafe file content.

### PC awareness and automation

| Module | Responsibility |
|---|---|
| \`pc_commands.py\` | PC command dispatch, confirmation and interaction workflow |
| \`pc_intent.py\` | Natural-language action classification and validation |
| \`pc_control.py\` | Approved applications, file and folder opening, system information and window management |
| \`input_control.py\` | Mouse and keyboard control with coordinate and window safeguards |
| \`screen_vision.py\` | Screen capture, optional Gemma-based vision functions and RapidOCR text localization |

Implemented PC capabilities include system, CPU, RAM, disk, drive, battery, GPU and process information; approved application launching; window management; mouse and keyboard interaction; and OCR-based text-control localization.

Natural-language actions that can change the desktop require user confirmation. File and folder operations are subject to conversation-scope checks. Mouse and keyboard operations apply additional validation and window safeguards.

The assistant does not automatically request administrator privileges.

The RapidOCR \`locate_text_control()\` function is the active screen-control localization path. The Gemma-based \`analyze_screen()\` and \`locate_control()\` functions exist in \`screen_vision.py\` but are not currently exposed through the normal chat command workflow.

### Voice and avatar

| Module | Responsibility |
|---|---|
| \`voice_input.py\` | Microphone capture, Faster-Whisper recognition and interruption listening |
| \`voice_output.py\` | Pocket TTS initialization and speech playback |
| \`avatar.py\` | Transparent Qt avatar window and animation state |

Current voice configuration:

- Speech recognition uses Faster-Whisper \`small.en\`.
- Speech synthesis uses Pocket TTS.
- The provisional TTS voice is Jane.
- Speech playback can be interrupted using dedicated stop commands.

The 2D avatar uses a transparent PySide6 window with predefined idle, talking and blinking image states. Phoneme-level lip synchronization is not implemented.

## 4. Runtime interaction flow

A typical interaction follows this sequence:

1. \`chat.py\` obtains typed input or recognized speech.
2. Command aliases and special commands are processed.
3. Conversation, memory, file and PC commands are dispatched to their respective modules.
4. Natural-language PC requests are filtered, classified and validated when applicable.
5. For ordinary questions, \`answer_context.py\` assembles relevant memories, project evidence and original conversation messages.
6. \`answer_generation.py\` prepares the prompt and calls the local Ollama model.
7. The response is printed and persisted through the conversation persistence workflow.
8. \`voice_output.py\` can speak the response and coordinate the avatar's speaking state.

This flow describes the current command-line application. A future GUI should call shared assistant services rather than duplicate this logic or simulate terminal input.

## 5. Conversation scopes

The project currently provides three scopes.

| Scope | Personal memories | Project files |
|---|---:|---:|
| \`personal\` | Allowed | Allowed |
| \`project\` | Blocked | Allowed |
| \`test\` | Blocked | Blocked |

Scope policies are centralized in \`scope_policy.py\`. The purpose is to prevent project-only or test conversations from retrieving personal memories or accessing restricted project data.

## 6. Models and dependencies

Primary local models and components:

| Model or component | Purpose |
|---|---|
| \`qwen2.5-coder:7b\` | Conversation and memory extraction |
| \`nomic-embed-text\` | Memory and file embeddings |
| \`gemma4:12b\` | Optional legacy screen-vision functions |
| Faster-Whisper \`small.en\` | Speech recognition |
| Pocket TTS | Local speech synthesis |
| PySide6 | Transparent avatar window; planned framework for the text GUI |

Python dependencies are pinned in \`requirements.txt\`. The current development environment uses Python 3.11 on Windows.

## 7. Data and storage

Important runtime locations:

| Location | Purpose |
|---|---|
| \`config/ai_memory.db\` | Persistent memory and conversation database |
| \`config/token_calibration.json\` | Adaptive token calibration |
| \`data/\` | Approved user documents |
| \`models/whisper/\` | Cached speech recognition model |
| \`assets/avatar/\` | Avatar images and related assets |
| `logs/assistant.log` | Rotating local diagnostics log (errors and warnings only; excludes exception messages and conversation contents) |

Runtime databases, personal documents, credentials and downloaded model files must not be committed to Git.

## 8. Testing architecture

Tests are divided into:

- \`tests/\`: Unit tests for application modules and isolated behavior.
- \`integration_tests/\`: Tests that use the local Ollama service and required models.

The standard full check is:

    python -m compileall -q .\src .\tests
    .\run_tests.ps1

The test script includes the integration tests, so do not run the integration suite a second time after running it.

Changes to existing behavior should include focused tests where practical. GUI features should also receive manual interaction tests on the Windows desktop.

## 9. Current limitations

Known limitations include:

- Wake-word detection is not implemented.
- Microphone selection currently uses a fixed device configuration.
- Speech recognition is configured for English.
- Voice interruption recognizes a limited set of dedicated stop commands.
- The avatar does not have phoneme-level lip synchronization.
- A text chat GUI has not yet been implemented.
- The desktop GUI does not yet provide settings, memory management or diagnostics.
- The Gemma-based screen-analysis functions are not connected to the normal chat command workflow.
- File access is restricted to supported formats and approved project folders.
- Autonomous code modification is not implemented.

## 10. Architectural direction

Future development should preserve the current separation of responsibilities.

The planned text GUI should be a presentation layer over shared assistant logic. It should not create a second implementation of memory retrieval, conversation persistence, PC command handling or model interaction.

New features should be placed in the module responsible for that capability rather than expanding \`chat.py\` unnecessarily. Additional modules should only be introduced when they provide a meaningful separation of responsibilities.

The priority is a reliable, understandable and maintainable local assistant—not minimizing the line count of every individual file.
