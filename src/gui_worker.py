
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

    def _process_message(self):
        message = (self.message or "").strip()

        if not message:
            return

        if message.startswith("/"):
            self.response_ready.emit(
                "Special commands are not available in the GUI yet. "
                "The terminal interface remains available for these."
            )
            return

        if assistant_chat.might_be_pc_request(message):
            self.response_ready.emit(
                "PC-control requests are not enabled in the GUI yet. "
                "Please use the terminal interface for these actions."
            )
            return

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
