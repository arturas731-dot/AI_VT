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

Start the existing terminal assistant from the project directory with:

    .\start_assistant.ps1

Alternatively:

    python -m src.chat

Start the PySide6 desktop chat interface with:

    python -m src.gui

The PowerShell launcher selects the Python interpreter and starts the terminal application. The main entry point is `src/chat.py`, which initializes shared state, restores conversation context and routes incoming messages.

The desktop GUI is a separate presentation layer built with PySide6. Its entry point is `src/gui.py`.

Both interfaces reuse the existing assistant modules and persistent SQLite storage. The GUI must not implement an independent memory system, conversation engine, file-access system or PC-control system.

The terminal interface remains available as an alternative and must continue to work independently of the GUI.

Start the desktop GUI with:

    .\start_gui.bat

Alternatively:

    .\start_gui.ps1

Or directly:

    python -m src.gui

start_gui.bat invokes start_gui.ps1, which locates the project's Python environment and starts the PySide6 interface.

## 3. Source architecture

The \`src/\` directory is organized into the following functional areas.

### Application orchestration and command routing

| Module | Responsibility |
|---|---|
| \`chat.py\` | Main application coordinator, shared state and main input loop |
| \`assistant_startup.py\` | Database initialization and conversation restoration |
| `chat_commands.py` | Help text, command aliases, normalization, command recognition and slash-command suggestion data |
| \`conversation_commands.py\` | Conversation management and manual file commands |
| \`pc_commands.py\` | Explicit PC commands, natural-language PC actions and confirmation workflow |
| \`pc_intent.py\` | Natural-language PC request filtering, classification and validation |
| \`scope_policy.py\` | Centralized permissions for conversation scopes |
| `gui.py` | PySide6 desktop chat interface, user interaction, conversation display and GUI controls |
| `gui_worker.py` | Background assistant operations, GUI-to-backend communication and asynchronous confirmation requests |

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

### Desktop chat GUI

The desktop interface is implemented using PySide6 and separates presentation,
background processing and message rendering.

| Module | Responsibility |
|---|---|
| `gui.py` | Main window, sidebar, conversation list, message display, composer, user interaction and visual styling |
| `gui_worker.py` | Background initialization, message processing, conversation operations and communication with assistant services |
| `gui_messages.py` | Markdown rendering, syntax-highlighted code blocks and message copy controls |
| `conversation_titles.py` | Local model-assisted conversation title generation |

The GUI uses a presentation-layer design. Existing assistant modules remain
responsible for conversation processing, memory retrieval, file access,
PC automation and model interaction.

#### Current implementation

The current GUI includes:

- A ChatGPT-inspired dark interface.
- A collapsible conversation sidebar.
- New conversation creation and conversation switching.
- Personal, Project and Test scope selection.
- Conversation renaming and deletion with confirmation.
- Automatically generated conversation titles.
- Sidebar title truncation with full-title tooltips.
- User and assistant message display.
- Markdown rendering for assistant responses.
- Syntax-highlighted fenced code blocks using Pygments.
- Individual code-copy and response-copy controls.
- User-message copy controls.
- Edit action for the latest user message.
- Regenerate action for the latest assistant response.
- A text composer with Enter-to-send and Shift+Enter for new lines.
- Background operations using a PySide6 `QThread`.
- Processing and connection status indicators.
- Existing conversation, file and PC command integration.
- GUI confirmation dialogs for consequential PC actions.
- An automatically resizing message composer that grows with explicit
  line breaks and automatically wrapped text.
- A 200-pixel composer height limit with automatic scrolling to the newest text.
- Keyboard shortcuts: Ctrl+N for a new conversation, Ctrl+K for conversation
  search, and Ctrl+L for the message composer.
- A slash-command suggestion popup derived from the existing command
  reference, with prefix filtering, keyboard navigation, Tab completion
  and mouse selection.
- Suggestions are shown when a slash command is being entered at the
  beginning of the message, before arguments.
- A Send button that displays an ellipsis and becomes disabled while
  background operations are active, then returns to its normal state.

Conversation history is stored using the existing `ChatHistory` SQLite
implementation and restored when the GUI starts.

Message formatting is performed by dedicated widgets in `gui_messages.py`.
Previously stored messages remain compatible with the renderer.

#### Background processing and communication

Assistant operations must run outside the GUI event thread to keep
the application responsive.

`AssistantWorker` handles initialization, messages, new conversations,
scope changes, conversation loading, editing and response regeneration.

Results and state changes are communicated to the GUI using Qt signals.
GUI widgets must only be updated on the GUI thread.

Confirmation requests for PC actions are also communicated through Qt signals.
The worker waits for the user's response while the GUI displays a confirmation
dialog. A rejected or expired confirmation must not authorize the action.

#### Conversation management and message replacement

Conversation management uses the existing `ChatHistory` SQLite database.

Supported operations include:

- Creating and switching conversations.
- Renaming conversations.
- Deleting conversations after explicit confirmation.
- Generating conversation titles.
- Displaying long titles safely within the sidebar.

Conversation search is implemented using local SQLite queries. It searches
conversation titles and saved message contents using literal text matching.
Semantic conversation search and matching-message highlighting are not
currently implemented.

The latest complete user/assistant exchange can be edited or regenerated.
Replacement updates the existing message records rather than appending
duplicate exchanges.

The database verifies the expected message IDs before replacement.
A SQLite immediate transaction protects the verification and update,
preventing a newer exchange from being overwritten.

If generation fails before replacement, the original conversation exchange
remains unchanged. A summary containing the replaced exchange is invalidated.

#### Message rendering and safety

Assistant messages are rendered using dedicated Markdown and code-block widgets.

Supported presentation includes:

- Markdown headings and paragraphs.
- Ordered and unordered lists.
- Tables and links.
- Fenced code blocks.
- Syntax highlighting for supported programming languages.
- Individual code-copy controls.
- Complete response-copy controls.

User messages are displayed as text. Code is highlighted for presentation
and is never executed by the renderer.

External links are restricted to HTTP and HTTPS schemes.

#### Remaining generation improvements

The current answer-generation pipeline uses non-streaming Ollama responses.

Ollama streaming may be introduced in a later GUI improvement. Streaming
must remain outside the GUI event thread, with partial response updates
delivered through Qt signals.

Safe generation cancellation is not yet implemented. Cancellation must
be coordinated with the underlying model request. The GUI must not claim
generation has stopped until the backend has actually stopped or the
operation has been safely abandoned.

## 4. Runtime interaction flow

The application supports both terminal and desktop GUI interaction.

### Terminal interaction

A typical terminal interaction follows this sequence:

1. `chat.py` obtains typed input or recognized speech.
2. Command aliases and special commands are processed.
3. Conversation, memory, file and PC commands are dispatched to their respective modules.
4. Natural-language PC requests are filtered, classified and validated when applicable.
5. For ordinary questions, `answer_context.py` assembles relevant memories, project evidence and original conversation messages.
6. `answer_generation.py` prepares the prompt and calls the local Ollama model.
7. The response is displayed and persisted through the conversation persistence workflow.
8. `voice_output.py` can speak the response and coordinate the avatar's speaking state.

### Desktop GUI interaction

The GUI follows the same underlying assistant logic through a separate presentation layer.

1. `gui.py` receives user input from the message composer.
2. The GUI starts an `AssistantWorker` operation in a background `QThread`.
3. `gui_worker.py` dispatches the request to existing assistant command handlers or normal conversation processing.
4. Existing modules perform memory retrieval, context assembly, file access, PC command handling and model interaction.
5. Results are sent back to the GUI using Qt signals.
6. `gui.py` updates the conversation view and status indicators on the GUI thread.
7. Conversation history is persisted using the existing SQLite conversation storage.

For consequential PC actions, the worker sends a confirmation request to the GUI. The GUI presents a confirmation dialog and returns the user's decision to the worker before execution continues.

The GUI must not duplicate the assistant's core business logic or use simulated terminal input as a replacement for direct module integration.

Future GUI features, including streaming, file attachments and settings,
should remain presentation-layer or appropriately separated backend
enhancements.

Both interfaces should preserve the existing conversation-scope, memory and file-access policies.

## 6. Models and dependencies

Primary local models and components:

| Model or component | Purpose |
|---|---|
| \`qwen2.5-coder:7b\` | Conversation and memory extraction |
| \`nomic-embed-text\` | Memory and file embeddings |
| \`gemma4:12b\` | Optional legacy screen-vision functions |
| Faster-Whisper \`small.en\` | Speech recognition |
| Pocket TTS | Local speech synthesis |
| PySide6 | Transparent avatar window and desktop chat GUI |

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
- The GUI uses non-streaming response generation.
- Safe model-generation cancellation is not yet implemented.
- Local file attachments and drag-and-drop support are not yet implemented
  in the GUI.
- Conversation search uses literal text matching rather than semantic
  search, and matching messages are not highlighted.
- The desktop GUI does not yet provide a complete settings,
  memory-management or diagnostics interface.
- The Gemma-based screen-analysis functions are not connected to the
  normal chat command workflow.
- File access is restricted to supported formats and approved project
  folders.
- The controlled, user-approved code modification workflow planned
  for Phase 7 is not yet implemented.

## 10. Architectural direction

Future development should preserve the current separation of responsibilities.

The desktop GUI remains a presentation layer over shared assistant logic.
It must not create a second implementation of memory retrieval,
conversation persistence, PC command handling or model interaction.
Future GUI enhancements should preserve this separation.

New features should be placed in the module responsible for that capability
rather than expanding `chat.py` unnecessarily. Additional modules should
only be introduced when they provide a meaningful separation of responsibilities.

The priority is a reliable, understandable and maintainable local assistant—not minimizing the line count of every individual file.