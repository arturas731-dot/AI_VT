
import sys

from PySide6.QtCore import Qt, Signal, QTimer
from PySide6.QtGui import QKeySequence, QShortcut, QTextCursor
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QLineEdit,
    QMainWindow,
    QPushButton,
    QPlainTextEdit,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
    QComboBox,
    QFileDialog,
    QMessageBox,
    QInputDialog,
    QMenu,
)

try:
    from .gui_worker import AssistantWorker
except ImportError:
    from gui_worker import AssistantWorker

try:
    from .gui_messages import MarkdownMessageWidget
except ImportError:
    from gui_messages import MarkdownMessageWidget

try:
    from .chat_commands import get_slash_command_suggestions
except ImportError:
    from chat_commands import get_slash_command_suggestions

try:
    from . import gui_attachments
except ImportError:
    import gui_attachments

class MessageInput(QPlainTextEdit):
    """Chat input with automatic line-by-line resizing."""

    MIN_HEIGHT = 48
    MAX_HEIGHT = 200

    send_requested = Signal()

    files_dropped = Signal(list)

    suggestion_previous_requested = Signal()
    suggestion_next_requested = Signal()
    suggestion_accept_requested = Signal()
    suggestion_enter_requested = Signal()
    suggestion_dismiss_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)

        self.setAcceptDrops(True)

        self.command_suggestions_visible = False

        self.setLineWrapMode(
            QPlainTextEdit.LineWrapMode.WidgetWidth
        )

        self.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded
        )

        self.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Fixed
        )

        self.setFixedHeight(self.MIN_HEIGHT)

        self._height_update_timer = QTimer(self)
        self._height_update_timer.setSingleShot(True)
        self._height_update_timer.timeout.connect(
            self._adjust_height
        )

        self._scroll_to_bottom_timer = QTimer(self)
        self._scroll_to_bottom_timer.setSingleShot(True)
        self._scroll_to_bottom_timer.timeout.connect(
            self._scroll_to_bottom
        )

        self.textChanged.connect(
            self._schedule_height_update
        )

    def dragEnterEvent(self, event):
        if (
            event.mimeData().hasUrls()
            and any(url.isLocalFile() for url in event.mimeData().urls())
        ):
            event.acceptProposedAction()
            return

        super().dragEnterEvent(event)


    def dragMoveEvent(self, event):
        if (
            event.mimeData().hasUrls()
            and any(url.isLocalFile() for url in event.mimeData().urls())
        ):
            event.acceptProposedAction()
            return

        super().dragMoveEvent(event)


    def dropEvent(self, event):
        paths = [
            url.toLocalFile()
            for url in event.mimeData().urls()
            if url.isLocalFile()
        ]

        if paths:
            self.files_dropped.emit(paths)
            event.acceptProposedAction()
            return

        super().dropEvent(event)

    def _schedule_height_update(self):
        if not self._height_update_timer.isActive():
            self._height_update_timer.start(0)

    def _adjust_height(self):
        # Force the document layout to update before counting lines.
        document_layout = self.document().documentLayout()
        document_layout.documentSize()

        # Count actual visual lines, including wrapped text.
        line_count = 0
        block = self.document().begin()

        while block.isValid():
            layout = block.layout()
            line_count += max(1, layout.lineCount())
            block = block.next()

        line_height = max(
            22,
            self.fontMetrics().lineSpacing()
        )

        target_height = min(
            self.MAX_HEIGHT,
            self.MIN_HEIGHT
            + (line_count - 1) * line_height
        )

        if self.height() != target_height:
            self.setFixedHeight(target_height)
        if target_height >= self.MAX_HEIGHT:
            self._scroll_to_bottom_timer.start(0)

    def _scroll_to_bottom(self):
        scrollbar = self.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())
        self.ensureCursorVisible()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._schedule_height_update()

    def set_command_suggestions_visible(self, visible):
        self.command_suggestions_visible = visible

    def keyPressEvent(self, event):
        if self.command_suggestions_visible:
            if event.key() == Qt.Key_Up:
                self.suggestion_previous_requested.emit()
                event.accept()
                return

            if event.key() == Qt.Key_Down:
                self.suggestion_next_requested.emit()
                event.accept()
                return

            if event.key() == Qt.Key_Tab:
                self.suggestion_accept_requested.emit()
                event.accept()
                return

            if event.key() == Qt.Key_Escape:
                self.suggestion_dismiss_requested.emit()
                event.accept()
                return

            if (
                event.key() in (Qt.Key_Return, Qt.Key_Enter)
                and not event.modifiers() & Qt.ShiftModifier
            ):
                self.suggestion_enter_requested.emit()
                event.accept()
                return

        if (
            event.key() in (Qt.Key_Return, Qt.Key_Enter)
            and not event.modifiers() & Qt.ShiftModifier
        ):
            self.send_requested.emit()
            event.accept()
            return

        super().keyPressEvent(event)

class ChatWindow(QMainWindow):

    def __init__(self):
        super().__init__()

        self.sidebar_visible = True
        self.initialized = False
        self.busy = False
        self.worker = None
        self._confirmation_dialogs = {}
        self.conversation_id = None
        self.conversation_scope = None
        self._last_search_query = None
        self.attachments = []

        self.command_suggestions_data = (
            get_slash_command_suggestions()
        )

        self.setWindowTitle("AI VT Assistant")
        self.setMinimumSize(760, 560)
        self.resize(1120, 760)

        self._build_interface()

        self.new_chat_shortcut = QShortcut(
            QKeySequence("Ctrl+N"), self
        )
        self.new_chat_shortcut.activated.connect(
            self.new_chat
        )

        self.search_shortcut = QShortcut(
            QKeySequence("Ctrl+K"), self
        )
        self.search_shortcut.activated.connect(
            self._focus_conversation_search
        )

        self.composer_shortcut = QShortcut(
            QKeySequence("Ctrl+L"), self
        )
        self.composer_shortcut.activated.connect(
            self._focus_message_composer
        )

        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(350)
        self._search_timer.timeout.connect(
            self._run_conversation_search
        )

        self.search_input.textChanged.connect(
            self._on_search_text_changed
        )
        self._apply_theme()
        self._show_welcome()

        self.status_label.setText("Starting local assistant...")
        self._start_worker("initialize")

    def _build_interface(self):
        central = QWidget()
        root_layout = QHBoxLayout(central)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # SIDEBAR
        self.sidebar = QFrame()
        self.sidebar.setObjectName("sidebar")
        self.sidebar.setFixedWidth(258)

        sidebar_layout = QVBoxLayout(self.sidebar)
        sidebar_layout.setContentsMargins(14, 18, 14, 16)
        sidebar_layout.setSpacing(14)

        brand = QLabel("AI VT")
        brand.setObjectName("brand")

        brand_subtitle = QLabel("LOCAL ASSISTANT")
        brand_subtitle.setObjectName("brandSubtitle")

        brand_layout = QVBoxLayout()
        brand_layout.setSpacing(2)
        brand_layout.addWidget(brand)
        brand_layout.addWidget(brand_subtitle)
        sidebar_layout.addLayout(brand_layout)

        self.new_chat_button = QPushButton("+   New chat")
        self.new_chat_button.setObjectName("newChatButton")
        self.new_chat_button.clicked.connect(self.new_chat)
        self.new_chat_button.setEnabled(False)
        sidebar_layout.addWidget(self.new_chat_button)

        self.history_label = QLabel("RECENT CONVERSATIONS")
        self.history_label.setObjectName("sectionLabel")
        sidebar_layout.addWidget(self.history_label)

        self.search_input = QLineEdit()
        self.search_input.setObjectName("conversationSearch")
        self.search_input.setPlaceholderText(
            "Search conversations..."
        )
        self.search_input.setClearButtonEnabled(True)
        self.search_input.setEnabled(False)
        sidebar_layout.addWidget(self.search_input)

        self.history_list = QListWidget()
        self.history_list.setObjectName("historyList")
        self.history_list.setSpacing(4)
        self.history_list.setWordWrap(False)
        self.history_list.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.history_list.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.history_list.setEnabled(False)

        self.history_list.itemClicked.connect(
            self._on_conversation_selected
        )
        self.history_list.setContextMenuPolicy(
            Qt.ContextMenuPolicy.CustomContextMenu
        )

        self.history_list.customContextMenuRequested.connect(
            self._show_conversation_context_menu
        )

        sidebar_layout.addWidget(self.history_list, 1)

        sidebar_layout.addStretch()

        sidebar_divider = QFrame()
        sidebar_divider.setObjectName("sidebarDivider")
        sidebar_divider.setFixedHeight(1)
        sidebar_layout.addWidget(sidebar_divider)

        local_label = QLabel("●  Local assistant")
        local_label.setObjectName("localLabel")
        sidebar_layout.addWidget(local_label)

        # MAIN AREA
        main_area = QWidget()
        main_area.setObjectName("mainArea")

        main_layout = QVBoxLayout(main_area)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # HEADER
        header = QFrame()
        header.setObjectName("header")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(20, 12, 20, 12)

        self.sidebar_button = QPushButton("☰")
        self.sidebar_button.setObjectName("iconButton")
        self.sidebar_button.setFixedSize(38, 38)
        self.sidebar_button.clicked.connect(self.toggle_sidebar)

        header_title = QLabel("AI VT Assistant")
        header_title.setObjectName("headerTitle")

        header_layout.addWidget(self.sidebar_button)
        header_layout.addSpacing(10)
        header_layout.addWidget(header_title)
        header_layout.addStretch()

        self.scope_selector = QComboBox()
        self.scope_selector.setObjectName("scopeSelector")

        self.scope_selector.addItem("Personal", "personal")
        self.scope_selector.addItem("Project", "project")
        self.scope_selector.addItem("Test", "test")

        self.scope_selector.setEnabled(False)
        self.scope_selector.setToolTip(
            "Changing scope starts a new conversation."
        )

        self.scope_selector.currentIndexChanged.connect(
            self._on_scope_changed
        )

        self.connection_label = QLabel("● Connecting...")
        self.connection_label.setObjectName("connectionLabel")

        header_layout.addWidget(self.scope_selector)
        header_layout.addSpacing(16)
        header_layout.addWidget(self.connection_label)

        main_layout.addWidget(header)

        # CONVERSATION DISPLAY
        self.chat_scroll = QScrollArea()
        self.chat_scroll.setWidgetResizable(True)
        self.chat_scroll.setFrameShape(QFrame.NoFrame)
        self.chat_scroll.setObjectName("chatScroll")

        self.chat_content = QWidget()
        self.chat_content.setObjectName("chatContent")

        self.chat_layout = QVBoxLayout(self.chat_content)
        self.chat_layout.setContentsMargins(30, 30, 30, 30)
        self.chat_layout.setSpacing(18)

        self.chat_layout.addStretch()

        self.chat_scroll.setWidget(self.chat_content)
        main_layout.addWidget(self.chat_scroll, 1)

        # MESSAGE COMPOSER
        composer_area = QWidget()
        composer_area.setObjectName("composerArea")

        composer_layout = QVBoxLayout(composer_area)
        composer_layout.setContentsMargins(35, 10, 35, 18)
        composer_layout.setSpacing(8)

        composer = QFrame()
        composer.setObjectName("composer")

        inner_layout = QHBoxLayout(composer)
        inner_layout.setContentsMargins(16, 10, 10, 10)
        inner_layout.setSpacing(10)

        # ATTACHMENT PREVIEW
        self.attachment_panel = QWidget(composer_area)

        attachment_panel_layout = QHBoxLayout(
            self.attachment_panel
        )
        attachment_panel_layout.setContentsMargins(0, 0, 0, 0)
        attachment_panel_layout.setSpacing(8)

        self.attachment_list = QListWidget()
        self.attachment_list.setObjectName("attachmentList")
        self.attachment_list.setFixedHeight(64)

        self.attachment_list.itemSelectionChanged.connect(
            self._update_attachment_controls
        )

        self.remove_attachment_button = QPushButton("Remove")
        self.remove_attachment_button.setObjectName(
            "removeAttachmentButton"
        )
        self.remove_attachment_button.clicked.connect(
            self._remove_selected_attachment
        )

        attachment_panel_layout.addWidget(
            self.attachment_list, 1
        )
        attachment_panel_layout.addWidget(
            self.remove_attachment_button
        )

        self.attachment_panel.hide()

        self.message_input = MessageInput()
        self.attach_button = QPushButton("＋")
        self.attach_button.setObjectName("attachButton")
        self.attach_button.setFixedSize(38, 38)
        self.attach_button.setToolTip("Attach local files")
        self.attach_button.clicked.connect(
            self._choose_attachments
        )

        self.message_input.files_dropped.connect(
            self._add_attachment_paths
        )

        self.message_input.setObjectName("messageInput")
        self.message_input.setPlaceholderText(
            "Message AI VT Assistant..."
        )

        self.send_button = QPushButton("↑")
        self.send_button.setObjectName("sendButton")
        self.send_button.setFixedSize(38, 38)
        self.send_button.setEnabled(False)
        self.send_button.clicked.connect(self.send_message)

        self.message_input.send_requested.connect(
            self.send_message
        )
        self.message_input.textChanged.connect(
            self._update_send_button
        )

        self.message_input.textChanged.connect(
            self._update_command_suggestions
        )

        self.message_input.suggestion_previous_requested.connect(
            self._move_command_suggestion_up
        )
        self.message_input.suggestion_next_requested.connect(
            self._move_command_suggestion_down
        )
        self.message_input.suggestion_accept_requested.connect(
            self._accept_command_suggestion
        )
        self.message_input.suggestion_enter_requested.connect(
            self._handle_command_suggestion_enter
        )
        self.message_input.suggestion_dismiss_requested.connect(
            self._hide_command_suggestions
        )

        inner_layout.addWidget(self.attach_button)
        inner_layout.addWidget(self.message_input, 1)
        inner_layout.addWidget(self.send_button)

        self.command_suggestions = QListWidget(composer_area)
        self.command_suggestions.setObjectName("commandSuggestions")
        self.command_suggestions.setMaximumHeight(176)
        self.command_suggestions.setSpacing(2)
        self.command_suggestions.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.command_suggestions.setFocusPolicy(
            Qt.FocusPolicy.NoFocus
        )
        self.command_suggestions.setTextElideMode(
            Qt.TextElideMode.ElideRight
        )
        self.command_suggestions.hide()

        self.command_suggestions.itemClicked.connect(
            self._select_command_suggestion_item
        )

        composer_layout.addWidget(self.command_suggestions)
        composer_layout.addWidget(self.attachment_panel)
        composer_layout.addWidget(composer)

        composer_note = QLabel(
            "Local AI processing  ·  Conversations stored on your PC"
        )
        composer_note.setObjectName("composerNote")
        composer_note.setAlignment(Qt.AlignCenter)
        composer_layout.addWidget(composer_note)

        main_layout.addWidget(composer_area)

        root_layout.addWidget(self.sidebar)
        root_layout.addWidget(main_area, 1)

        self.setCentralWidget(central)

        self.status_label = QLabel(
            "Connecting to local assistant..."
        )
        self.status_label.setObjectName("statusLabel")
        self.statusBar().addWidget(self.status_label, 1)

    def _apply_theme(self):
        self.setStyleSheet("""
            QMainWindow {
                background-color: #212121;
            }

            QWidget {
                color: #ececec;
                font-family: "Segoe UI";
                font-size: 13px;
            }

            QFrame#sidebar {
                background-color: #171717;
                border-right: 1px solid #303030;
            }

            QLabel#brand {
                font-size: 24px;
                font-weight: bold;
                color: #ffffff;
            }

            QLabel#brandSubtitle {
                font-size: 9px;
                letter-spacing: 2px;
                color: #888888;
            }

            QPushButton#newChatButton {
                background-color: #262626;
                border: 1px solid #414141;
                border-radius: 9px;
                padding: 11px;
                text-align: left;
                font-weight: 600;
            }

            QPushButton#newChatButton:hover {
                background-color: #333333;
            }

            QPushButton#newChatButton:disabled {
                color: #777777;
            }

            QLabel#sectionLabel {
                color: #858585;
                font-size: 10px;
                font-weight: bold;
                padding-top: 15px;
            }

            QLabel#mutedText {
                color: #777777;
                font-size: 12px;
                padding: 6px 2px;
            }

            QFrame#sidebarDivider {
                background-color: #333333;
            }

            QLabel#localLabel {
                color: #80c99b;
                font-size: 12px;
            }

            QWidget#mainArea {
                background-color: #212121;
            }

            QFrame#header {
                background-color: #212121;
                border-bottom: 1px solid #303030;
            }

            QLabel#headerTitle {
                font-size: 15px;
                font-weight: 600;
            }

            QPushButton#iconButton {
                background-color: transparent;
                border: none;
                border-radius: 8px;
                font-size: 17px;
            }

            QPushButton#iconButton:hover {
                background-color: #333333;
            }

            QLabel#scopeLabel {
                color: #c5c5c5;
                background-color: #303030;
                border-radius: 8px;
                padding: 7px 10px;
                font-size: 11px;
            }

            QLabel#connectionLabel {
                color: #80c99b;
                font-size: 11px;
            }

            QScrollArea#chatScroll {
                background-color: #212121;
                border: none;
            }

            QWidget#chatContent {
                background-color: #212121;
            }

            QLabel#welcomeTitle {
                font-size: 30px;
                font-weight: 600;
                color: #f0f0f0;
            }

            QLabel#welcomeSubtitle {
                font-size: 14px;
                color: #999999;
            }

            QFrame#userBubble {
                background-color: #303030;
                border-radius: 16px;
            }

            QLabel#assistantMessage {
                background-color: transparent;
                color: #eeeeee;
                font-size: 14px;
                padding: 10px 0;
            }

            QLabel#messageText {
                font-size: 14px;
                color: #eeeeee;
                padding: 10px;
            }

            QFrame#composer {
                background-color: #303030;
                border: 1px solid #505050;
                border-radius: 18px;
            }

            QListWidget#commandSuggestions {
                background-color: #262626;
                border: 1px solid #444444;
                border-radius: 10px;
                padding: 5px;
                outline: none;
                color: #eeeeee;
            }

            QListWidget#commandSuggestions::item {
                padding: 4px 10px;
                border-radius: 6px;
            }

            QListWidget#commandSuggestions::item:selected {
                background-color: #424242;
                color: #ffffff;
            }

            QListWidget#commandSuggestions::item:hover {
                background-color: #383838;
            }

            QPlainTextEdit#messageInput {
                background-color: transparent;
                border: none;
                color: #ffffff;
                selection-background-color: #555555;
                font-size: 14px;
                padding-top: 10px;
            }

            QPushButton#sendButton {
                background-color: #eeeeee;
                color: #222222;
                border: none;
                border-radius: 19px;
                font-size: 21px;
                font-weight: bold;
            }

            QPushButton#sendButton:disabled {
                background-color: #454545;
                color: #888888;
            }

            QLabel#composerNote {
                color: #777777;
                font-size: 10px;
            }

            QStatusBar {
                background-color: #171717;
                color: #888888;
                border-top: 1px solid #303030;
                font-size: 11px;
            }

            QLineEdit#conversationSearch {
                background-color: #262626;
                border: 1px solid #414141;
                border-radius: 8px;
                padding: 8px 10px;
                color: #eeeeee;
                font-size: 12px;
            }

            QLineEdit#conversationSearch:focus {
                border: 1px solid #777777;
            }

            QLineEdit#conversationSearch:disabled {
                color: #777777;
            }

            QListWidget#historyList {
                background-color: transparent;
                border: none;
                outline: none;
                color: #cccccc;
                font-size: 12px;
            }

            QListWidget#historyList::item {
                padding: 10px 8px;
                border-radius: 7px;
            }

            QListWidget#historyList::item:hover {
                background-color: #292929;
            }

            QListWidget#historyList::item:selected {
                background-color: #333333;
                color: white;
            }

            QComboBox#scopeSelector {
                color: #c5c5c5;
                background-color: #303030;
                border: 1px solid #444444;
                border-radius: 8px;
                padding: 7px 10px;
                min-width: 90px;
            }

            QComboBox#scopeSelector:hover {
                background-color: #3a3a3a;
            }

            QComboBox#scopeSelector::drop-down {
                border: none;
                width: 20px;
            }

            QComboBox#scopeSelector QAbstractItemView {
                background-color: #303030;
                color: #eeeeee;
                selection-background-color: #505050;
                border: 1px solid #505050;
            }

        """)

    def _clear_chat(self):
        while self.chat_layout.count():
            item = self.chat_layout.takeAt(0)
            widget = item.widget()

            if widget is not None:
                widget.deleteLater()

        self.chat_layout.addStretch()

    def _show_welcome(self):
        welcome = QWidget()
        layout = QVBoxLayout(welcome)
        layout.setAlignment(Qt.AlignCenter)
        layout.setSpacing(12)

        layout.addStretch()

        logo = QLabel("✦")
        logo.setAlignment(Qt.AlignCenter)
        logo.setStyleSheet(
            "font-size: 42px; color: #b6a4e8;"
        )

        title = QLabel("How can I help you today?")
        title.setObjectName("welcomeTitle")
        title.setAlignment(Qt.AlignCenter)

        subtitle = QLabel(
            "Your local AI assistant, ready to work with you."
        )
        subtitle.setObjectName("welcomeSubtitle")
        subtitle.setAlignment(Qt.AlignCenter)

        layout.addWidget(logo)
        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addStretch()

        self.chat_layout.insertWidget(
            self.chat_layout.count() - 1,
            welcome,
            1
        )




    def _add_message(self, role, content, is_latest_exchange=False):
        row = QWidget()
        row.setSizePolicy(
            QSizePolicy.Expanding,
            QSizePolicy.Minimum
        )

        row_layout = QHBoxLayout(row)
        row_layout.setContentsMargins(0, 0, 0, 0)
        row_layout.setSpacing(0)

        if role == "user":
            bubble = QFrame()
            bubble.setObjectName("userBubble")
            bubble.setMaximumWidth(700)

            bubble_layout = QVBoxLayout(bubble)
            bubble_layout.setContentsMargins(8, 5, 8, 5)

            # Add a small copy button above the user message.
            header = QHBoxLayout()
            header.addStretch()

            copy_button = QPushButton("Copy")
            copy_button.setCursor(Qt.CursorShape.PointingHandCursor)
            copy_button.setStyleSheet("""
                QPushButton {
                    color: #cccccc;
                    background-color: transparent;
                    border: 1px solid #444444;
                    border-radius: 5px;
                    padding: 3px 8px;
                    font-size: 10px;
                }

                QPushButton:hover {
                    background-color: #454545;
                }
            """)

            copy_button.clicked.connect(
                lambda checked=False, text=content, button=copy_button:
                    self._copy_user_message(text, button)
            )

            if is_latest_exchange:
                edit_button = QPushButton("Edit")
                edit_button.setCursor(Qt.CursorShape.PointingHandCursor)
                edit_button.setStyleSheet(copy_button.styleSheet())
                edit_button.clicked.connect(
                    lambda checked=False, text=content:
                        self.edit_latest_message(text)
                )
                header.addWidget(edit_button)

            header.addWidget(copy_button)
            bubble_layout.addLayout(header)

            message = QLabel(content)
            message.setObjectName("messageText")
            message.setWordWrap(True)
            message.setTextFormat(Qt.TextFormat.PlainText)
            message.setTextInteractionFlags(
                Qt.TextInteractionFlag.TextSelectableByMouse
            )

            bubble_layout.addWidget(message)

            row_layout.addStretch()
            row_layout.addWidget(bubble, 0, Qt.AlignRight)

        else:
            assistant_container = QWidget()
            assistant_layout = QVBoxLayout(assistant_container)
            assistant_layout.setContentsMargins(0, 0, 0, 0)
            assistant_layout.setSpacing(5)

            if is_latest_exchange:
                action_row = QHBoxLayout()

                regenerate_button = QPushButton("Regenerate")
                regenerate_button.setCursor(
                    Qt.CursorShape.PointingHandCursor
                )
                regenerate_button.setStyleSheet("""
                    QPushButton {
                        color: #cccccc;
                        background-color: transparent;
                        border: 1px solid #444444;
                        border-radius: 5px;
                        padding: 3px 8px;
                        font-size: 10px;
                    }

                    QPushButton:hover {
                        background-color: #454545;
                    }
                """)

                regenerate_button.clicked.connect(
                    self.regenerate_latest_message
                )

                action_row.addWidget(regenerate_button)
                action_row.addStretch()
                assistant_layout.addLayout(action_row)

            message_widget = MarkdownMessageWidget(content)
            message_widget.setSizePolicy(
                QSizePolicy.Expanding,
                QSizePolicy.Minimum
            )

            assistant_layout.addWidget(message_widget)
            row_layout.addWidget(assistant_container, 1)

        self.chat_layout.insertWidget(
            self.chat_layout.count() - 1,
            row
        )

        QTimer.singleShot(
            0,
            lambda: self.chat_scroll.verticalScrollBar().setValue(
                self.chat_scroll.verticalScrollBar().maximum()
            )
        )

    def _copy_user_message(self, content, button):
        """Copy the original user message to the clipboard."""

        QApplication.clipboard().setText(content)

        button.setText("Copied!")

        QTimer.singleShot(
            1500,
            lambda: button.setText("Copy")
        )

    def edit_latest_message(self, content):
        edited_message, accepted = QInputDialog.getMultiLineText(
            self,
            "Edit message",
            "Edit your latest message:",
            content
        )

        if not accepted:
            return

        edited_message = edited_message.strip()

        if not edited_message:
            QMessageBox.warning(
                self,
                "Empty message",
                "The edited message cannot be empty."
            )
            return

        if edited_message == content:
            return

        self._start_exchange_action(
            "edit_latest",
            edited_message,
            "Updating your message..."
        )

    def regenerate_latest_message(self):
        self._start_exchange_action(
            "regenerate_latest",
            None,
            "Regenerating response..."
        )

    def _start_exchange_action(self, operation, message, status):
        if (
            not self.initialized
            or self.busy
            or self.conversation_id is None
        ):
            return

        self.busy = True
        self._update_send_button()
        self.message_input.setEnabled(False)
        self.send_button.setEnabled(False)
        self.new_chat_button.setEnabled(False)
        self.scope_selector.setEnabled(False)
        self.history_list.setEnabled(False)

        self.status_label.setText(status)

        self._start_worker(
            operation,
            message=message,
            conversation_id=self.conversation_id
        )

    def _start_worker(
        self,
        operation,
        message=None,
        conversation_id=None,
        scope=None,
        attachment_paths=None
    ):
        if self.worker is not None:
            return

        self.worker = AssistantWorker(
            operation,
            message=message,
            conversation_id=conversation_id,
            scope=scope,
            attachment_paths=attachment_paths,
            parent=self
        )

        self.worker.initialized.connect(
            self._on_initialized
        )
        self.worker.conversation_loaded.connect(
            self._on_conversation_loaded
        )
        self.worker.conversations_updated.connect(
            self._on_conversations_updated
        )
        self.worker.search_results.connect(
            self._on_search_results
        )
        self.worker.search_failed.connect(
            self._on_search_failed
        )
        self.worker.response_ready.connect(
            self._on_response_ready
        )
        self.worker.failed.connect(
            self._on_worker_failed
        )
        self.worker.finished.connect(
            self._on_worker_finished
        )
        self.worker.confirmation_requested.connect(
            self._show_confirmation_dialog
        )

        self.worker.confirmation_expired.connect(
            self._on_confirmation_expired
        )

        self.worker.conversation_renamed.connect(
            self._on_conversation_renamed
        )

        self.worker.conversation_deleted.connect(
            self._on_conversation_deleted
        )

        self.worker.start()

    def _on_initialized(self, conversation_id, scope, history):
        self._display_conversation(
            conversation_id,
            scope,
            history
        )

        self.initialized = True
        self._update_attachment_controls()
        self.connection_label.setText("● Connected")
        self.status_label.setText("Assistant ready.")
        self.search_input.setEnabled(True)
        self.new_chat_button.setEnabled(True)
        self.scope_selector.setEnabled(True)
        self.history_list.setEnabled(True)

        self._update_send_button()

    def _on_response_ready(self, response):
        self._add_message("assistant", response)
        self.status_label.setText("Ready.")

    def _on_worker_failed(self, error):
        self._add_message("assistant", error)
        self.status_label.setText("The operation failed.")

        if not self.initialized:
            self.connection_label.setText("● Connection failed")

    def _on_worker_finished(self):
        self.worker = None
        self.busy = False

        self.message_input.setEnabled(self.initialized)
        self.new_chat_button.setEnabled(self.initialized)
        self.scope_selector.setEnabled(self.initialized)
        self.history_list.setEnabled(self.initialized)

        self._update_attachment_controls()
        self._update_send_button()

        if (
            self.initialized
            and self.search_input.text().strip() != self._last_search_query
        ):
            self._search_timer.start(0)

    def _show_confirmation_dialog(self, prompt, request):
        """Display a confirmation dialog requested by the worker."""

        is_manual = request.get("allow_target_interaction", False)

        dialog = QMessageBox(self)

        dialog.setWindowTitle(
            "Manual action acknowledgement"
            if is_manual else "Confirm PC action"
        )

        dialog.setIcon(
            QMessageBox.Icon.Information
            if is_manual else QMessageBox.Icon.Warning
        )

        dialog.setText(prompt)

        dialog.setStandardButtons(
            QMessageBox.StandardButton.Yes
            | QMessageBox.StandardButton.No
        )

        yes_button = dialog.button(QMessageBox.StandardButton.Yes)
        no_button = dialog.button(QMessageBox.StandardButton.No)

        if is_manual:
            yes_button.setText("I completed the action")
            no_button.setText("Cancel")
        else:
            yes_button.setText("Allow")
            no_button.setText("Cancel")

        dialog.setDefaultButton(QMessageBox.StandardButton.No)
        dialog.setEscapeButton(QMessageBox.StandardButton.No)

        # Blocks this application, but not external applications.
        dialog.setWindowModality(Qt.ApplicationModal)

        # Keep manual acknowledgement visible while interacting
        # with another application.
        if is_manual:
            dialog.setWindowFlag(Qt.WindowStaysOnTopHint, True)

        request_id = id(request)

        self._confirmation_dialogs[request_id] = dialog

        dialog.finished.connect(
            lambda result, key=request_id, req=request:
                self._finish_confirmation(key, req, result)
        )

        dialog.show()


    def _finish_confirmation(self, request_id, request, result):
        """Return the user's decision to the waiting worker."""

        dialog = self._confirmation_dialogs.pop(
            request_id,
            None
        )

        with request["lock"]:
            if not request["expired"]:
                request["approved"] = (
                    result == int(QMessageBox.StandardButton.Yes)
                )
            else:
                request["approved"] = False

            request["event"].set()

        if dialog is not None:
            dialog.deleteLater()


    def _on_confirmation_expired(self, request):
        """Close a confirmation dialog after its timeout."""

        request_id = id(request)

        dialog = self._confirmation_dialogs.pop(
            request_id,
            None
        )

        if dialog is not None:
            dialog.blockSignals(True)
            dialog.close()
            dialog.deleteLater()

    def _update_command_suggestions(self):
        text = self.message_input.toPlainText()
        cursor_position = self.message_input.textCursor().position()

        # Suggestions are shown only for a command at the start
        # of the composer, before any arguments are entered.
        if (
            not text.startswith("/")
            or any(character.isspace() for character in text)
            or cursor_position != len(text)
        ):
            self._hide_command_suggestions()
            return

        prefix = text.lower()

        matches = [
            (command, description)
            for command, description in self.command_suggestions_data
            if command.startswith(prefix)
        ]

        self.command_suggestions.clear()

        for command, description in matches[:7]:
            item = QListWidgetItem(
                f"{command}    {description}"
            )
            item.setData(Qt.ItemDataRole.UserRole, command)
            item.setToolTip(description)
            self.command_suggestions.addItem(item)

        visible = bool(matches)

        self.command_suggestions.setVisible(visible)
        self.message_input.set_command_suggestions_visible(visible)

    def _hide_command_suggestions(self):
        self.command_suggestions.hide()
        self.command_suggestions.setCurrentRow(-1)
        self.message_input.set_command_suggestions_visible(False)

    def _move_command_suggestion_up(self):
        count = self.command_suggestions.count()

        if not count:
            return

        current = self.command_suggestions.currentRow()

        if current <= 0:
            self.command_suggestions.setCurrentRow(count - 1)
        else:
            self.command_suggestions.setCurrentRow(current - 1)

    def _move_command_suggestion_down(self):
        count = self.command_suggestions.count()

        if not count:
            return

        current = self.command_suggestions.currentRow()

        if current < 0 or current >= count - 1:
            self.command_suggestions.setCurrentRow(0)
        else:
            self.command_suggestions.setCurrentRow(current + 1)

    def _accept_command_suggestion(self, item=None):
        if item is None:
            item = self.command_suggestions.currentItem()

        if item is None and self.command_suggestions.count():
            item = self.command_suggestions.item(0)

        if item is None:
            self._hide_command_suggestions()
            return

        command = item.data(Qt.ItemDataRole.UserRole)

        self._hide_command_suggestions()
        self.message_input.setPlainText(command + " ")

        cursor = self.message_input.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        self.message_input.setTextCursor(cursor)
        self.message_input.setFocus()

    def _select_command_suggestion_item(self, item):
        self._accept_command_suggestion(item)

    def _handle_command_suggestion_enter(self):
        if self.command_suggestions.currentRow() >= 0:
            self._accept_command_suggestion()
        else:
            self._hide_command_suggestions()
            self.send_message()


    def _update_attachment_controls(self):
        allowed_scope = self.conversation_scope in {
            "personal",
            "project"
        }

        can_manage = (
            self.initialized
            and not self.busy
            and allowed_scope
        )

        self.attach_button.setEnabled(can_manage)
        self.attachment_list.setEnabled(can_manage)

        self.remove_attachment_button.setEnabled(
            can_manage
            and self.attachment_list.currentRow() >= 0
        )


    def _choose_attachments(self):
        if not self.initialized or self.busy:
            return

        if self.conversation_scope == "test":
            QMessageBox.information(
                self,
                "Attachments unavailable",
                "Attachments are disabled in Test scope."
            )
            return

        filenames, _ = QFileDialog.getOpenFileNames(
            self,
            "Attach local files",
            "",
            "Supported files (*.txt *.pdf *.docx *.py)"
        )

        if filenames:
            self._add_attachment_paths(filenames)


    def _add_attachment_paths(self, filenames):
        if not self.initialized or self.busy:
            return

        if self.conversation_scope not in {"personal", "project"}:
            QMessageBox.information(
                self,
                "Attachments unavailable",
                "Switch to Personal or Project scope to attach files."
            )
            return

        errors = []

        for filename in filenames:
            try:
                path = gui_attachments.validate_attachment(filename)

            except gui_attachments.AttachmentError as error:
                errors.append(f"{filename}: {error}")
                continue

            if path in self.attachments:
                continue

            if len(self.attachments) >= gui_attachments.MAX_ATTACHMENT_FILES:
                errors.append(
                    "A maximum of five files can be attached."
                )
                break

            self.attachments.append(path)

        self._refresh_attachment_list()

        if errors:
            QMessageBox.warning(
                self,
                "Some files could not be attached",
                "\n".join(errors)
            )


    def _refresh_attachment_list(self):
        self.attachment_list.clear()

        for path in self.attachments:
            item = QListWidgetItem(path.name)
            item.setToolTip(str(path))
            item.setData(Qt.ItemDataRole.UserRole, str(path))

            self.attachment_list.addItem(item)

        self.attachment_panel.setVisible(
            bool(self.attachments)
        )

        self._update_attachment_controls()


    def _remove_selected_attachment(self):
        row = self.attachment_list.currentRow()

        if row < 0:
            return

        self.attachments.pop(row)
        self._refresh_attachment_list()


    def _update_send_button(self):
        if self.busy:
            self.send_button.setText("…")
            self.send_button.setToolTip("AI VT is working...")
            self.send_button.setEnabled(False)
            return

        self.send_button.setText("↑")
        self.send_button.setToolTip("Send message")

        can_send = (
            self.initialized
            and bool(self.message_input.toPlainText().strip())
        )
        self.send_button.setEnabled(can_send)

    def send_message(self):
        message = self.message_input.toPlainText().strip()

        if not message or not self.initialized or self.busy:
            return

        attachment_paths = tuple(self.attachments)

        self.message_input.clear()
        self._add_message("user", message)

        self.busy = True
        self._update_send_button()
        self._update_attachment_controls()

        self.message_input.setEnabled(False)
        self.send_button.setEnabled(False)

        self.status_label.setText("AI VT is thinking...")

        self._start_worker(
            "message",
            message,
            attachment_paths=attachment_paths
        )

    def _on_conversations_updated(self, conversations):
        query = self.search_input.text().strip()

        # Keep search results visible when background operations
        # refresh the normal conversation list.
        if query:
            self._last_search_query = None
            self._search_timer.start(0)
            return

        self.history_label.setText("RECENT CONVERSATIONS")
        self._populate_conversation_list(conversations)

    def _on_search_results(self, query, conversations):
        # Ignore results from an older search.
        if query != self.search_input.text().strip():
            return

        if conversations:
            self.history_label.setText("SEARCH RESULTS")
        else:
            self.history_label.setText("NO MATCHING CONVERSATIONS")

        self._populate_conversation_list(conversations)

        self.status_label.setText(
            f"{len(conversations)} conversation(s) found."
            if query else "Recent conversations."
        )

    def _populate_conversation_list(self, conversations):
        self.history_list.blockSignals(True)

        try:
            self.history_list.clear()
            selected_item = None

            for conversation in conversations:
                title = conversation["title"] or "New conversation"

                item = QListWidgetItem(title)

                item.setData(Qt.UserRole, conversation["id"])
                item.setData(Qt.UserRole + 1, title)

                item.setToolTip(
                    f"{title}\n\n"
                    f"Conversation #{conversation['id']}\n"
                    f"Scope: {conversation['scope']}\n"
                    f"Messages: {conversation['message_count']}\n"
                    f"Updated: {conversation['updated_at']}"
                )

                self.history_list.addItem(item)

                if conversation["id"] == self.conversation_id:
                    selected_item = item

            if selected_item is not None:
                self.history_list.setCurrentItem(selected_item)

        finally:
            self.history_list.blockSignals(False)

    def _on_search_text_changed(self, text):
        self._search_timer.start()

    def _focus_conversation_search(self):
        if not self.initialized or self.busy:
            return

        self.search_input.setFocus()
        self.search_input.selectAll()

    def _focus_message_composer(self):
        if not self.initialized or self.busy:
            return

        self.message_input.setFocus()

    def _run_conversation_search(self):
        if not self.initialized or self.busy or self.worker is not None:
            return

        query = self.search_input.text().strip()

        self.busy = True
        self._update_send_button()
        self.message_input.setEnabled(False)
        self.send_button.setEnabled(False)
        self.new_chat_button.setEnabled(False)
        self.scope_selector.setEnabled(False)
        self.history_list.setEnabled(False)

        self._last_search_query = query

        if query:
            self.status_label.setText("Searching conversations...")
            operation = "search_conversations"
        else:
            self.status_label.setText("Loading recent conversations...")
            operation = "refresh_conversations"

        self._start_worker(
            operation,
            message=query
        )

    def _display_conversation(self, conversation_id, scope, history):
        self.conversation_id = conversation_id
        self.conversation_scope = scope
        self.attachments.clear()
        self._refresh_attachment_list()
        self.scope_selector.blockSignals(True)

        index = self.scope_selector.findData(scope)

        if index >= 0:
            self.scope_selector.setCurrentIndex(index)

        self.scope_selector.blockSignals(False)

        self._clear_chat()

        if history:
            latest_exchange_start = None

            if (
                len(history) >= 2
                and history[-2]["role"] == "user"
                and history[-1]["role"] == "assistant"
            ):
                latest_exchange_start = len(history) - 2

            for index, item in enumerate(history):
                if item["role"] in ("user", "assistant"):
                    self._add_message(
                        item["role"],
                        item["content"],
                        is_latest_exchange=(
                            latest_exchange_start is not None
                            and index >= latest_exchange_start
                        )
                    )
        else:
            self._show_welcome()

    def _on_conversation_selected(self, item):
        if self.busy or not self.initialized:
            return

        conversation_id = item.data(Qt.UserRole)

        if conversation_id is None or conversation_id == self.conversation_id:
            return

        self.busy = True
        self._update_send_button()
        self.message_input.setEnabled(False)
        self.history_list.setEnabled(False)
        self.new_chat_button.setEnabled(False)

        self.status_label.setText("Loading conversation...")

        self._start_worker(
            "load_conversation",
            conversation_id=conversation_id
        )

    def _on_conversation_loaded(self, conversation_id, scope, history):
        self._display_conversation(
            conversation_id,
            scope,
            history
        )

        self.status_label.setText(
            f"Conversation #{conversation_id} loaded."
        )


    def new_chat(self):
        if not self.initialized or self.busy:
            return

        self.busy = True
        self._update_send_button()
        self.message_input.setEnabled(False)
        self.history_list.setEnabled(False)
        self.new_chat_button.setEnabled(False)

        self.status_label.setText("Creating new conversation...")

        self._start_worker("new_chat")


    def _set_active_conversation_from_history(self, conversation_id, scope, history):
        self._display_conversation(
            conversation_id,
            scope,
            history
        )

    def toggle_sidebar(self):
        self.sidebar_visible = not self.sidebar_visible
        self.sidebar.setVisible(self.sidebar_visible)

    def closeEvent(self, event):
        if self.worker is not None and self.worker.isRunning():
            self.status_label.setText(
                "Please wait for the current operation to finish."
            )
            event.ignore()
            return

        event.accept()

    def _on_scope_changed(self, index):
        if not self.initialized or self.busy or index < 0:
            return

        selected_scope = self.scope_selector.currentData()

        if selected_scope == self.conversation_scope:
            return

        self.busy = True
        self._update_send_button()
        self.message_input.setEnabled(False)
        self.history_list.setEnabled(False)
        self.new_chat_button.setEnabled(False)
        self.scope_selector.setEnabled(False)

        self.status_label.setText(
            f"Starting a new {selected_scope} conversation..."
        )

        self._start_worker(
            "change_scope",
            scope=selected_scope
        )

    def _show_conversation_context_menu(self, position):
        if self.busy or not self.initialized:
            return

        item = self.history_list.itemAt(position)

        if item is None:
            return

        conversation_id = item.data(Qt.UserRole)
        title = item.data(Qt.UserRole + 1) or item.text()

        menu = QMenu(self)

        rename_action = menu.addAction("Rename")
        delete_action = menu.addAction("Delete")

        selected_action = menu.exec(
            self.history_list.mapToGlobal(position)
        )

        if selected_action == rename_action:
            self._rename_conversation_from_menu(
                conversation_id,
                title
            )

        elif selected_action == delete_action:
            self._delete_conversation_from_menu(
                conversation_id,
                title
            )

    def _rename_conversation_from_menu(self, conversation_id, old_title):
        new_title, accepted = QInputDialog.getText(
            self,
            "Rename conversation",
            "Conversation name:",
            text=old_title
        )

        if not accepted:
            return

        new_title = new_title.strip()

        if not new_title:
            QMessageBox.warning(
                self,
                "Invalid title",
                "The conversation name cannot be empty."
            )
            return

        if len(new_title) > 60:
            QMessageBox.warning(
                self,
                "Title too long",
                "Conversation names must be 60 characters or fewer."
            )
            return

        self.busy = True
        self._update_send_button()
        self.message_input.setEnabled(False)
        self.history_list.setEnabled(False)
        self.new_chat_button.setEnabled(False)
        self.status_label.setText("Renaming conversation...")

        self._start_worker(
            "rename_conversation",
            message=new_title,
            conversation_id=conversation_id
        )

    def _delete_conversation_from_menu(self, conversation_id, title):
        answer = QMessageBox.question(
            self,
            "Delete conversation",
            f"Are you sure you want to delete:\n\n{title}\n\n"
            "All messages and its saved summary will be permanently deleted.",
            QMessageBox.StandardButton.Yes
            | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )

        if answer != QMessageBox.StandardButton.Yes:
            return

        self.busy = True
        self._update_send_button()
        self.message_input.setEnabled(False)
        self.history_list.setEnabled(False)
        self.new_chat_button.setEnabled(False)
        self.status_label.setText("Deleting conversation...")

        self._start_worker(
            "delete_conversation",
            conversation_id=conversation_id
        )

    def _on_conversation_renamed(self, conversation_id, title):
        self.status_label.setText(
            f"Renamed conversation to: {title}"
        )

    def _on_conversation_deleted(self, conversation_id, was_active):
        if was_active:
            self.status_label.setText(
                "Conversation deleted. A new conversation was created."
            )
        else:
            self.status_label.setText("Conversation deleted.")

    def _on_search_failed(self, query, error):
        if query != self.search_input.text().strip():
            return

        self.history_label.setText("SEARCH FAILED")
        self.status_label.setText(error)

def main():
    app = QApplication(sys.argv)
    app.setApplicationName("AI VT Assistant")

    window = ChatWindow()
    window.show()

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
