import io
from contextlib import redirect_stdout
from threading import Event, Lock

from PySide6.QtCore import QThread, Signal

try:
    from . import chat as assistant_chat
except ImportError:
    import chat as assistant_chat


class AssistantWorker(QThread):
    """Run assistant and conversation database operations in a worker."""

    initialized = Signal(int, str, list)
    conversation_loaded = Signal(int, str, list)
    conversations_updated = Signal(list)
    response_ready = Signal(str)
    failed = Signal(str)
    confirmation_requested = Signal(str, object)
    confirmation_expired = Signal(object)

    def __init__(
        self,
        operation,
        message=None,
        conversation_id=None,
        scope=None,
        parent=None
    ):
        super().__init__(parent)

        self.operation = operation
        self.message = message
        self.conversation_id = conversation_id
        self.scope = scope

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


    def _process_message(self):
        message = (self.message or "").strip()

        if not message:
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
            self.response_ready.emit(response[0])
            self._emit_conversation_list()
        else:
            self.failed.emit(
                "I couldn't complete that request. "
                "Please check the local model and logs."
            )
