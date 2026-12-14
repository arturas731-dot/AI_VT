
"""ChatGPT-style Markdown and code-block rendering for the desktop GUI."""

import math
import re

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QTextBrowser,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from pygments import highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import TextLexer, get_lexer_by_name
from pygments.util import ClassNotFound


MAX_CODE_BLOCK_HEIGHT = 420

_FENCED_CODE_PATTERN = re.compile(
    r"(?m)^(?P<fence>`{3,}|~{3,})[ \t]*"
    r"(?P<info>[^\r\n]*)\r?\n"
    r"(?P<code>.*?)^(?P=fence)[ \t]*\r?$",
    re.DOTALL
)


def split_message_content(content):
    """Split Markdown text into prose and fenced code blocks."""

    if not isinstance(content, str):
        raise TypeError("Message content must be a string.")

    parts = []
    position = 0

    for match in _FENCED_CODE_PATTERN.finditer(content):
        prose = content[position:match.start()]

        if prose:
            parts.append(("markdown", prose))

        info = match.group("info").strip()
        language = info.split(maxsplit=1)[0] if info else "text"

        code = match.group("code")

        # Remove only the newline separating code from its closing fence.
        if code.endswith("\r\n"):
            code = code[:-2]
        elif code.endswith("\n"):
            code = code[:-1]

        parts.append(("code", language, code))
        position = match.end()

    remaining = content[position:]

    if remaining:
        parts.append(("markdown", remaining))

    if not parts:
        parts.append(("markdown", content))

    return parts


def _highlight_code(code, language):
    """Generate locally highlighted HTML using Pygments."""

    try:
        lexer = get_lexer_by_name(
            language,
            stripall=False,
            ensurenl=False
        )
    except ClassNotFound:
        lexer = TextLexer(
            stripall=False,
            ensurenl=False
        )

    formatter = HtmlFormatter(
        style="monokai",
        noclasses=True,
        nowrap=True
    )

    highlighted = highlight(code, lexer, formatter)

    return f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="utf-8">
        <style>
            body {{
                background-color: #171717;
                color: #f8f8f2;
                margin: 0;
                padding: 10px;
            }}

            pre {{
                font-family: Consolas, "Courier New", monospace;
                font-size: 12px;
                white-space: pre;
                margin: 0;
            }}
        </style>
    </head>
    <body>
        <pre>{highlighted}</pre>
    </body>
    </html>
    """


class MarkdownTextBrowser(QTextBrowser):
    """Display Markdown with automatic height adjustment."""

    def __init__(self, markdown, parent=None):
        super().__init__(parent)

        self._height_update_timer = QTimer(self)
        self._height_update_timer.setSingleShot(True)
        self._height_update_timer.timeout.connect(
            self._update_height
        )

        self.setReadOnly(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setOpenLinks(False)
        self.setOpenExternalLinks(False)

        self.anchorClicked.connect(self._open_external_link)

        self.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )

        self.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Fixed
        )

        self.setStyleSheet("""
            QTextBrowser {
                background-color: transparent;
                border: none;
                color: #eeeeee;
                font-size: 14px;
                font-family: "Segoe UI";
                padding: 0;
            }
        """)

        self.document().setDocumentMargin(0)

        self.document().setDefaultStyleSheet("""
            body {
                color: #eeeeee;
                font-family: "Segoe UI";
                font-size: 14px;
            }

            p {
                margin-top: 4px;
                margin-bottom: 9px;
            }

            h1, h2, h3, h4 {
                color: #ffffff;
                font-weight: bold;
                margin-top: 14px;
                margin-bottom: 8px;
            }

            a {
                color: #91b9ff;
                text-decoration: none;
            }

            blockquote {
                color: #bbbbbb;
                margin-left: 10px;
                padding-left: 8px;
            }

            table {
                border-collapse: collapse;
            }

            th, td {
                padding: 6px;
                border: 1px solid #505050;
            }

            th {
                background-color: #303030;
                font-weight: bold;
            }

            li {
                margin-bottom: 4px;
            }

            hr {
                color: #505050;
            }
        """)

        self.setMarkdown(markdown)

        self.document().contentsChanged.connect(
            self._schedule_height_update
        )

        self._schedule_height_update()

    def _open_external_link(self, url):
        """Open web links only; do not open local files or other schemes."""

        if url.scheme().lower() in {"http", "https"}:
            QDesktopServices.openUrl(url)

    def _schedule_height_update(self):
        if not self._height_update_timer.isActive():
            self._height_update_timer.start(0)

    def _update_height(self):
        width = max(1, self.viewport().width())
        self.document().setTextWidth(width)

        document_height = (
            self.document()
            .documentLayout()
            .documentSize()
            .height()
        )

        self.setFixedHeight(
            max(24, math.ceil(document_height) + 6)
        )

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._schedule_height_update()


class CodeBlockWidget(QFrame):
    """Display a syntax-highlighted code block with a copy button."""

    def __init__(self, language, code, parent=None):
        super().__init__(parent)

        self.code = code

        self.setObjectName("codeBlock")
        self.setFrameShape(QFrame.Shape.NoFrame)

        self.setStyleSheet("""
            QFrame#codeBlock {
                background-color: #171717;
                border: 1px solid #3b3b3b;
                border-radius: 9px;
            }

            QLabel#codeLanguage {
                color: #c5c5c5;
                font-size: 10px;
                font-weight: bold;
                padding: 4px;
            }

            QPushButton#copyCodeButton {
                color: #dddddd;
                background-color: #303030;
                border: 1px solid #505050;
                border-radius: 5px;
                padding: 5px 9px;
                font-size: 10px;
            }

            QPushButton#copyCodeButton:hover {
                background-color: #454545;
            }

            QTextBrowser#codeView {
                background-color: #171717;
                border: none;
                color: #f8f8f2;
                font-family: Consolas, "Courier New", monospace;
                font-size: 12px;
            }
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 7, 10, 8)
        layout.setSpacing(5)

        header = QHBoxLayout()

        language_label = QLabel(
            (language or "code").upper()
        )
        language_label.setObjectName("codeLanguage")

        self.copy_button = QPushButton("Copy code")
        self.copy_button.setObjectName("copyCodeButton")
        self.copy_button.clicked.connect(self.copy_code)

        header.addWidget(language_label)
        header.addStretch()
        header.addWidget(self.copy_button)

        layout.addLayout(header)

        self.code_view = QTextBrowser()
        self.code_view.setObjectName("codeView")
        self.code_view.setReadOnly(True)
        self.code_view.setFrameShape(QFrame.Shape.NoFrame)
        self.code_view.setOpenLinks(False)
        self.code_view.setOpenExternalLinks(False)

        self.code_view.setLineWrapMode(
            QTextEdit.LineWrapMode.NoWrap
        )

        self.code_view.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded
        )

        self.code_view.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded
        )

        self.code_view.setHtml(
            _highlight_code(code, language)
        )

        line_count = max(1, code.count("\n") + 1)

        line_height = self.code_view.fontMetrics().lineSpacing()

        desired_height = line_count * line_height + 28

        self.code_view.setFixedHeight(
            min(
                MAX_CODE_BLOCK_HEIGHT,
                max(52, desired_height)
            )
        )

        layout.addWidget(self.code_view)

    def copy_code(self):
        """Copy the original unformatted code to the clipboard."""

        QApplication.clipboard().setText(self.code)

        self.copy_button.setText("Copied!")

        QTimer.singleShot(
            1500,
            lambda: self.copy_button.setText("Copy code")
        )


class MarkdownMessageWidget(QWidget):
    """Render a complete assistant response with Markdown and code blocks."""

    def __init__(self, content, parent=None):
        super().__init__(parent)

        if not isinstance(content, str):
            raise TypeError("Message content must be a string.")

        self.content = content

        self.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Minimum
        )

        self.setStyleSheet("""
            QPushButton#copyResponseButton {
                color: #cccccc;
                background-color: transparent;
                border: 1px solid #444444;
                border-radius: 6px;
                padding: 5px 9px;
                font-size: 10px;
            }

            QPushButton#copyResponseButton:hover {
                background-color: #333333;
            }
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(9)

        header = QHBoxLayout()

        assistant_label = QLabel("AI VT")
        assistant_label.setStyleSheet("""
            color: #c5c5c5;
            font-size: 11px;
            font-weight: bold;
        """)

        self.copy_response_button = QPushButton("Copy response")
        self.copy_response_button.setObjectName(
            "copyResponseButton"
        )

        self.copy_response_button.clicked.connect(
            self.copy_response
        )

        header.addWidget(assistant_label)
        header.addStretch()
        header.addWidget(self.copy_response_button)

        layout.addLayout(header)

        parts = split_message_content(content)

        for part in parts:
            if part[0] == "markdown":
                markdown = part[1]

                if markdown.strip():
                    layout.addWidget(
                        MarkdownTextBrowser(markdown)
                    )

            elif part[0] == "code":
                language = part[1]
                code = part[2]

                layout.addWidget(
                    CodeBlockWidget(language, code)
                )

    def copy_response(self):
        """Copy the complete original response, including Markdown syntax."""

        QApplication.clipboard().setText(self.content)

        self.copy_response_button.setText("Copied!")

        QTimer.singleShot(
            1500,
            lambda: self.copy_response_button.setText(
                "Copy response"
            )
        )
