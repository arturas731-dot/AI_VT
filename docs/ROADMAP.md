# AI VT Assistant — Development Roadmap

## Project vision

Build a capable, locally running AI assistant that can communicate naturally, remember useful information, understand its own software environment, assist with programming and safely operate approved parts of the Windows desktop.

The project should eventually combine:

- Local language models and persistent memory.
- A convenient desktop chat interface.
- Natural voice interaction.
- A responsive VTuber avatar.
- Controlled PC automation.
- Programming and software-maintenance assistance.

## Project constraints

- No paid APIs.
- No subscriptions.
- Prefer free, locally running software.
- User approval for consequential PC actions and code modifications.
- Protect personal data and existing project files.

---

# Phase 1 — Core assistant foundation

**Status: Completed**

The assistant's core functionality has been implemented.

### Local AI

- [x] Python application integrated with Ollama.
- [x] Local Qwen2.5-Coder chat model.
- [x] Local embedding model using Nomic Embed Text.
- [x] Persistent SQLite storage.

### Memory

- [x] Save and retrieve personal memories.
- [x] Semantic and keyword-based retrieval.
- [x] Memory importance levels.
- [x] Duplicate prevention.
- [x] Archived historical versions.
- [x] Automatic memory extraction.
- [x] Validation and confirmation of uncertain corrections.

### Conversations

- [x] Persistent conversation history.
- [x] Conversation restoration.
- [x] Rolling summaries.
- [x] Conversation scopes.
- [x] Token-aware context management.
- [x] Adaptive token calibration.
- [x] Retrieval of relevant original conversation messages.
- [x] Protection against summaries overriding original user decisions.

### Project and file understanding

- [x] Read approved TXT, PDF, DOCX and Python files.
- [x] Index supported project files.
- [x] Semantic file search.
- [x] Centralized path and access policies.

### PC awareness and control

- [x] Windows system information.
- [x] CPU, RAM, disk, drive, battery and GPU information.
- [x] Process monitoring.
- [x] Approved application launching.
- [x] File and folder operations.
- [x] Window management.
- [x] Mouse and keyboard control.
- [x] OCR-based text-control localization.
- [x] Confirmation and scope restrictions.

### Voice and avatar

- [x] Faster-Whisper speech recognition.
- [x] Pocket TTS speech synthesis.
- [x] Voice interruption.
- [x] Transparent 2D Qt avatar.
- [x] Idle, talking and blinking states.

### Engineering foundation

- [x] Git repository and project structure.
- [x] Modular separation of major responsibilities from \`chat.py\`.
- [x] Unit tests.
- [x] Ollama integration tests.
- [x] File-access and PC-automation security tests.

**Outcome:** A working local assistant with persistent memory, conversational context, voice, avatar and controlled PC interaction.

---

# Phase 2 — Architecture stabilization and reliability

**Status: Completed**

The existing assistant architecture and core workflows have been reviewed and tested.

### Completed tasks

- [x] Create `docs/ARCHITECTURE.md`.
- [x] Create `docs/ROADMAP.md`.
- [x] Review module dependencies and compatibility wrappers.
- [x] Review duplicate logic and circular-import risks.
- [x] Remove duplicate input policy definitions and improve module separation.
- [x] Verify startup and shutdown behavior.
- [x] Test complete typed conversations.
- [x] Test continuous voice interaction and interruption.
- [x] Test memory persistence after restarting the application.
- [x] Test PC actions and confirmation safeguards.
- [x] Review error handling and recovery behavior.
- [x] Add local rotating error and warning logging.

### Reliability improvements

- Separated shared input safety policies into `input_policy.py`.
- Improved error handling when response context retrieval fails.
- Added regression tests for context retrieval failures.
- Added `diagnostics.py` for local rotating logs.
- Verified that logs do not record exception messages or private conversation contents.

**Outcome:** The assistant has a reviewed modular architecture, tested core workflows, improved error recovery and local diagnostics.

**Completion criteria: Met.**

---

# Phase 3 — Basic text chat GUI

**Status: In progress — current development phase**

Build a simple Windows desktop chat interface so the assistant can be used without the terminal.

PySide6 is the preferred framework because it is already a project dependency and is used by the avatar window.

### First GUI version

- [ ] Create a separate GUI entry point and application window.
- [ ] Display user and assistant messages in a readable chat view.
- [ ] Provide a text input and Send button.
- [ ] Submit messages to the existing assistant logic.
- [ ] Display responses without freezing the interface.
- [ ] Show a loading or "thinking" state while the model responds.
- [ ] Handle model errors and unavailable services visibly.
- [ ] Show the active conversation and scope.
- [ ] Support starting and switching conversations.
- [ ] Preserve the existing terminal interface as an alternative.

### Integration and safety

- [ ] Reuse existing memory, context, conversation and answer-generation logic.
- [ ] Avoid duplicating assistant behavior inside the GUI.
- [ ] Run model work outside the GUI event thread.
- [ ] Keep GUI updates on the GUI thread.
- [ ] Present confirmation dialogs for PC actions.
- [ ] Preserve existing scope and file-access restrictions.
- [ ] Test closing and reopening the GUI without losing persisted conversations.

### Initial design direction

The first version should be clean and practical:

- A conversation view.
- Message bubbles or clearly separated user and assistant messages.
- A text input area.
- A Send button.
- A conversation selector or conversation list.
- A visible scope indicator.
- A clear way to see when the assistant is processing.

Avoid adding every setting and advanced control immediately. The first goal is a reliable text chat experience.

**Completion criteria:** The user can start the assistant in a desktop window, exchange messages, switch conversations and use existing assistant capabilities without relying on the terminal.

---

# Phase 4 — Better voice interaction

Make the assistant comfortable to talk to without requiring typed activation commands.

### Microphone improvements

- [ ] Detect available microphones.
- [ ] Allow microphone selection.
- [ ] Save the selected microphone configuration.
- [ ] Handle microphone disconnection and reconnection.
- [ ] Improve noise-floor calibration.
- [ ] Improve speech detection in noisy environments.

### Wake-word detection

- [ ] Research free local wake-word engines.
- [ ] Select an implementation compatible with the project's Windows and Python environment.
- [ ] Add a locally processed wake word.
- [ ] Activate speech recognition after wake-word detection.
- [ ] Support returning to a listening or idle state.
- [ ] Prevent repeated false activations.

### Speech improvements

- [ ] Tune Jane's speaking speed.
- [ ] Improve naturalness and voice consistency.
- [ ] Reduce unnatural pauses.
- [ ] Improve playback responsiveness.
- [ ] Make interruption more reliable.
- [ ] Test different speech lengths and microphone conditions.

**Completion criteria:** The assistant can be activated by voice, understand speech reliably and respond naturally without relying on paid services.

---

# Phase 5 — VTuber avatar improvements

Make the assistant feel more expressive and responsive.

### Lip synchronization

- [ ] Research local phoneme- or viseme-based lip synchronization.
- [ ] Connect audio output to avatar animation timing.
- [ ] Implement multiple mouth shapes.
- [ ] Synchronize mouth movement with synthesized speech.
- [ ] Handle interrupted speech without animation desynchronization.

### Expressions and animation

- [ ] Add happy, thinking, confused and neutral expressions.
- [ ] Add more natural blinking.
- [ ] Add idle animations.
- [ ] Add reactions to conversation events.
- [ ] Connect assistant response states to avatar expressions.

**Completion criteria:** The avatar responds naturally to speech and conversation instead of only switching between static idle and talking images.

---

# Phase 6 — Expand the desktop interface

Build on the basic text chat GUI and make it the main control center for the assistant.

### Interface features

- [ ] Microphone selection and voice controls.
- [ ] Mute and speech interruption controls.
- [ ] Avatar visibility and settings.
- [ ] Memory inspection and management.
- [ ] Current conversation scope and permissions.
- [ ] PC automation confirmation interface.
- [ ] Model and system status.
- [ ] Configuration and diagnostic settings.
- [ ] Clear error reporting and troubleshooting information.

### Design principles

- Keep the interface lightweight.
- Reuse existing assistant modules.
- Keep the GUI responsive during model inference and voice operations.
- Avoid introducing unnecessary external services.
- Keep the avatar and GUI independently manageable.

**Completion criteria:** The assistant can be used and configured through a practical Windows desktop interface.

---

# Phase 7 — Advanced programming assistant

Improve the assistant's ability to understand, analyze and maintain software projects.

### Project understanding

- [ ] Better codebase indexing.
- [ ] Understand relationships between files and functions.
- [ ] Trace application workflows across modules.
- [ ] Analyze larger projects.
- [ ] Identify dependencies and potential regressions.
- [ ] Improve code retrieval and source-grounded answers.

### Development assistance

- [ ] Analyze Python errors and tracebacks.
- [ ] Explain failed unit tests.
- [ ] Recommend code improvements.
- [ ] Generate reviewable code patches.
- [ ] Compare proposed changes with existing code.
- [ ] Run approved tests.
- [ ] Explain test results and failures.

### Controlled self-development

- [ ] Allow the assistant to propose changes to its own project.
- [ ] Show proposed changes before applying them.
- [ ] Require user approval.
- [ ] Create backups or use Git checkpoints.
- [ ] Run relevant tests after changes.
- [ ] Support rollback when changes fail.

**Completion criteria:** The assistant can help maintain and improve software projects through a controlled, reviewable workflow.

---

# Cross-phase requirements

These requirements apply throughout development.

### Privacy and local operation

- Keep model inference local.
- Do not require paid API services.
- Do not upload personal documents or conversation history to external services.
- Keep credentials, databases, private files and large model files out of Git.

### Security

- Maintain approved file and application boundaries.
- Keep confirmation requirements for consequential actions.
- Do not automatically elevate privileges.
- Validate file paths and user-controlled inputs.
- Require explicit approval for code modifications.

### Quality assurance

For each meaningful feature:

1. Define the expected behavior.
2. Implement the smallest useful change.
3. Add focused tests.
4. Run compilation and the full test suite.
5. Perform a real-world test where applicable.
6. Review the Git diff.
7. Commit the completed change.
8. Update documentation.

---

# Long-term direction

The eventual goal is a single local assistant that can:

- Talk naturally with the user.
- Provide a convenient desktop chat experience.
- Remember useful facts and past discussions.
- Understand its own codebase and other software projects.
- Assist with programming and troubleshooting.
- Operate approved parts of the PC.
- Express itself through a responsive VTuber avatar.
- Improve its own software through user-approved changes.

The project should grow incrementally. Reliability, privacy and maintainability should take precedence over adding features quickly.
