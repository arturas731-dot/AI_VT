import io
from contextlib import redirect_stdout
from threading import Event, Lock

from PySide6.QtCore import QThread, Signal

try:
    from . import chat as assistant_chat
except ImportError:
    import chat as assistant_chat

try:
    from .conversation_titles import generate_conversation_title
except ImportError:
    from conversation_titles import generate_conversation_title

try:
    from . import gui_attachments
    from .scope_policy import should_search_project_files
except ImportError:
    import gui_attachments
    from scope_policy import should_search_project_files

class AssistantWorker(QThread):
    """Run assistant and conversation database operations in a worker."""

    initialized = Signal(int, str, list)
    conversation_loaded = Signal(int, str, list)
    conversations_updated = Signal(list)
    response_ready = Signal(str)
    failed = Signal(str)
    confirmation_requested = Signal(str, object)
    confirmation_expired = Signal(object)
    conversation_renamed = Signal(int, str)
    conversation_deleted = Signal(int, bool)
    search_results = Signal(str, list)
    search_failed = Signal(str, str)

    def __init__(
        self,
        operation,
        message=None,
        conversation_id=None,
        scope=None,
        attachment_paths=None,
        parent=None
    ):
        super().__init__(parent)

        self.operation = operation
        self.message = message
        self.conversation_id = conversation_id
        self.scope = scope
        self.attachment_paths = tuple(attachment_paths or ())

    def run(self):
        try:
            if self.operation == "initialize":
                self._initialize_assistant()

            elif self.operation == "message":
                self._process_message()

            elif self.operation == "new_chat":
                self._create_conversation()

            elif self.operation == "change_scope":
                self._create_conversation(scope=self.scope)

            elif self.operation == "load_conversation":
                self._load_conversation()

            elif self.operation == "search_conversations":
                self._search_conversations()

            elif self.operation == "refresh_conversations":
                self._emit_conversation_list()

            elif self.operation == "rename_conversation":
                self._rename_conversation()

            elif self.operation == "delete_conversation":
                self._delete_conversation()

            elif self.operation == "edit_latest":
                self._edit_latest_exchange()

            elif self.operation == "regenerate_latest":
                self._regenerate_latest_exchange()

            else:
                self.failed.emit("Unknown assistant operation.")

        except Exception as error:
            assistant_chat.log_error("GUI worker", error)

            self.failed.emit(
                "The operation failed. "
                "Check logs/assistant.log for diagnostics."
            )

    def _emit_conversation_list(self):
        conversations = (
            assistant_chat.conversation_store.list_conversations(
                limit=30
            )
        )
        self.conversations_updated.emit(conversations)

    def _search_conversations(self):
        """Search conversations without blocking the GUI thread."""

        query = (self.message or "").strip()

        try:
            results = (
                assistant_chat.conversation_store.search_conversations(
                    query,
                    limit=30
                )
            )

            self.search_results.emit(query, results)

        except Exception as error:
            assistant_chat.log_error("conversation search", error)

            self.search_failed.emit(
                query,
                "Conversation search failed. Check logs/assistant.log."
            )

    def _update_generated_conversation_title(self):
        """Generate a short topic title from the first two user messages."""

        conversation_id = assistant_chat.active_conversation_id

        if conversation_id is None:
            return

        history = assistant_chat.conversation_store.load_messages(
            conversation_id
        )

        user_messages = [
            item["content"]
            for item in history
            if item["role"] == "user"
        ]

        # Generate after the first exchange and refine after the second.
        if len(user_messages) not in (1, 2):
            return

        try:
            title = generate_conversation_title(
                user_messages,
                ollama_chat=assistant_chat.ollama.chat,
                model=assistant_chat.MODEL
            )

            assistant_chat.conversation_store.update_conversation_title(
                conversation_id,
                title
            )

        except Exception as error:
            assistant_chat.log_error(
                "conversation title update",
                error
            )

    def _emit_active_conversation(self, initialized=False):
        conversation_id = assistant_chat.active_conversation_id
        scope = assistant_chat.active_conversation_scope

        if conversation_id is None:
            raise RuntimeError("No active conversation.")

        history = assistant_chat.conversation_store.load_messages(
            conversation_id,
            limit=100
        )

        if initialized:
            self.initialized.emit(conversation_id, scope, history)
        else:
            self.conversation_loaded.emit(
                conversation_id,
                scope,
                history
            )

        self._emit_conversation_list()

    def _initialize_assistant(self):
        assistant_chat.configure_logging()
        assistant_chat.initialize_assistant()

        self._emit_active_conversation(initialized=True)

    def _create_conversation(self, scope=None):
        if scope is None:
            scope = assistant_chat.active_conversation_scope

        if scope not in assistant_chat.CONVERSATION_SCOPES:
            raise ValueError("Invalid conversation scope.")

        conversation_id = (
            assistant_chat.conversation_store.create_conversation(
                scope=scope
            )
        )

        assistant_chat.active_conversation_id = conversation_id
        assistant_chat.active_conversation_scope = scope
        assistant_chat.pending_memory_update = None

        assistant_chat.messages[:] = (
            assistant_chat.build_conversation_messages(
                conversation_id
            )
        )

        self._emit_active_conversation()

    def _load_conversation(self):
        conversation_id = self.conversation_id

        if conversation_id is None:
            raise ValueError("No conversation ID was provided.")

        conversation = (
            assistant_chat.conversation_store.get_conversation(
                conversation_id
            )
        )

        if conversation is None:
            raise ValueError("Conversation no longer exists.")

        restored_messages = (
            assistant_chat.build_conversation_messages(
                conversation_id
            )
        )

        assistant_chat.active_conversation_id = conversation_id
        assistant_chat.active_conversation_scope = conversation["scope"]
        assistant_chat.pending_memory_update = None
        assistant_chat.messages[:] = restored_messages

        self._emit_active_conversation()

    def _rename_conversation(self):
        if self.conversation_id is None:
            raise ValueError("No conversation ID was provided.")

        title = assistant_chat.conversation_store.update_conversation_title(
            self.conversation_id,
            self.message
        )

        self.conversation_renamed.emit(
            self.conversation_id,
            title
        )

        self._emit_conversation_list()

    def _delete_conversation(self):
        conversation_id = self.conversation_id

        if conversation_id is None:
            raise ValueError("No conversation ID was provided.")

        conversation = (
            assistant_chat.conversation_store.get_conversation(
                conversation_id
            )
        )

        if conversation is None:
            raise ValueError("Conversation no longer exists.")

        was_active = (
            assistant_chat.active_conversation_id == conversation_id
        )

        scope = conversation["scope"]

        assistant_chat.conversation_store.delete_conversation(
            conversation_id
        )

        if was_active:
            new_id = assistant_chat.conversation_store.create_conversation(
                scope=scope
            )

            assistant_chat.active_conversation_id = new_id
            assistant_chat.active_conversation_scope = scope
            assistant_chat.pending_memory_update = None

            assistant_chat.messages[:] = (
                assistant_chat.build_conversation_messages(new_id)
            )

            self._emit_active_conversation()

        else:
            self._emit_conversation_list()

        self.conversation_deleted.emit(
            conversation_id,
            was_active
        )

    def _request_gui_confirmation(
        self,
        prompt,
        allow_target_interaction=False
    ):
        """Request confirmation from the GUI thread."""

        event = Event()
        lock = Lock()

        request = {
            "event": event,
            "lock": lock,
            "approved": False,
            "expired": False,
            "allow_target_interaction": allow_target_interaction
        }

        self.confirmation_requested.emit(prompt, request)

        if not event.wait(timeout=300):
            with lock:
                # Handle a response arriving at the timeout boundary.
                if event.is_set():
                    return "yes" if request["approved"] else "no"

                request["expired"] = True
                request["approved"] = False

            self.confirmation_expired.emit(request)
            return "no"

        with lock:
            return "yes" if request["approved"] else "no"


    def _process_attached_message(self, message):
        """Process a normal chat request with temporary file attachments."""

        scope = assistant_chat.active_conversation_scope

        if not should_search_project_files(scope):
            self.response_ready.emit(
                "File attachments are unavailable in Test scope. "
                "Switch to Personal or Project scope."
            )
            return

        if message.startswith("/"):
            self.response_ready.emit(
                "Remove attachments before using slash commands."
            )
            return

        try:
            attached_context = gui_attachments.read_attachments(
                self.attachment_paths
            )

        except gui_attachments.AttachmentError as error:
            self.response_ready.emit(str(error))
            return

        response = []

        success = assistant_chat.answer_question(
            message,
            print_response=False,
            speak_response=False,
            on_response=response.append,
            attached_file_context=attached_context
        )

        if success and response:
            self._emit_active_conversation()
            self._update_generated_conversation_title()
            self._emit_conversation_list()

        else:
            self.failed.emit(
                "I couldn't process the attached files. "
                "Please check the local model and logs."
            )


    def _process_message(self):
        message = (self.message or "").strip()

        if not message:
            return

        if self.attachment_paths:
            self._process_attached_message(message)
            return

        # HELP
        if message == "/help":
            self.response_ready.emit(
                assistant_chat.get_help_text()
            )
            return

        # SHOW CURRENT SCOPE
        if message == "/scope":
            self.response_ready.emit(
                f"Current conversation scope: "
                f"{assistant_chat.active_conversation_scope}\n\n"
                "Available scopes:\n"
                "- personal: Personal memories and project files\n"
                "- project: Project files, without personal memories\n"
                "- test: No personal memories or project files"
            )
            return

        # CHANGE SCOPE
        if message.startswith("/scope "):
            requested_scope = message[7:].strip().lower()

            if requested_scope not in assistant_chat.CONVERSATION_SCOPES:
                self.response_ready.emit(
                    "Invalid scope. Choose personal, project or test."
                )
                return

            if requested_scope == assistant_chat.active_conversation_scope:
                self.response_ready.emit(
                    f"Already using the {requested_scope} scope."
                )
                return

            self._create_conversation(scope=requested_scope)

            self.response_ready.emit(
                f"Started a new conversation using the "
                f"{requested_scope} scope."
            )
            return

        # REUSE EXISTING CONVERSATION COMMANDS
        previous_conversation_id = (
            assistant_chat.active_conversation_id
        )

        output = io.StringIO()

        with redirect_stdout(output):
            handled = assistant_chat.handle_conversation_command(
                message
            )

        if handled:
            if (
                assistant_chat.active_conversation_id
                != previous_conversation_id
            ):
                self._emit_active_conversation()

            result = output.getvalue().strip()

            self.response_ready.emit(
                result or "Conversation command completed."
            )
            return

        # REUSE EXISTING FILE COMMANDS
        output = io.StringIO()

        with redirect_stdout(output):
            handled = assistant_chat.handle_file_command(message)

        if handled:
            result = output.getvalue().strip()

            self.response_ready.emit(
                result or "File command completed."
            )
            return

        # PC COMMANDS AND NATURAL-LANGUAGE PC CONTROL
        pc_output = io.StringIO()

        with redirect_stdout(pc_output):
            handled = assistant_chat.handle_pc_command(
                message,
                active_conversation_scope=(
                    assistant_chat.active_conversation_scope
                ),
                voice_mode=False,
                listen_once=lambda: "",
                model=assistant_chat.MODEL,
                confirmation_callback=self._request_gui_confirmation,
                manual_ack_callback=lambda prompt: (
                    self._request_gui_confirmation(
                        prompt,
                        allow_target_interaction=True
                    )
                )
            )

        if handled:
            result = pc_output.getvalue().strip()

            self.response_ready.emit(
                result or "PC command completed."
            )

            self._emit_conversation_list()
            return

        # NORMAL CONVERSATION
        response = []

        success = assistant_chat.answer_question(
            message,
            print_response=False,
            speak_response=False,
            on_response=response.append
        )

        if success and response:
            self._emit_active_conversation()

            self._update_generated_conversation_title()
            self._emit_conversation_list()
        else:
            self.failed.emit(
                "I couldn't complete that request. "
                "Please check the local model and logs."
            )

    def _edit_latest_exchange(self):
        """Replace the latest user message and regenerate its answer."""

        self._replace_latest_exchange(self.message)

    def _regenerate_latest_exchange(self):
        """Regenerate the answer to the latest user message."""

        if self.conversation_id is None:
            raise ValueError("No conversation ID was provided.")

        exchange = assistant_chat.conversation_store.get_latest_exchange(
            self.conversation_id
        )

        if exchange is None:
            raise ValueError("No complete exchange is available.")

        self._replace_latest_exchange(
            exchange["user"]["content"]
        )

    def _replace_latest_exchange(self, user_message):
        """Generate and save a replacement for the latest exchange."""

        if (
            self.conversation_id is None
            or self.conversation_id != assistant_chat.active_conversation_id
        ):
            raise ValueError("The active conversation has changed.")

        if not isinstance(user_message, str) or not user_message.strip():
            raise ValueError("The edited message cannot be empty.")

        response = []

        success = assistant_chat.answer_question(
            user_message.strip(),
            print_response=False,
            speak_response=False,
            on_response=response.append,
            replace_latest_exchange=True
        )

        if not success or not response:
            self.failed.emit(
                "Could not replace the latest exchange. "
                "The original conversation has been preserved."
            )
            return

        self._update_generated_conversation_title()
        self._emit_active_conversation()
