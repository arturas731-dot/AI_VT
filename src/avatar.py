
import multiprocessing
import queue
import random
from pathlib import Path


# ==================================================
# CONFIGURATION
# ==================================================

PROJECT_DIR = Path(__file__).resolve().parent.parent

AVATAR_DIR = (
    PROJECT_DIR
    / "assets"
    / "avatar"
    / "rabbit_streamer"
    / "Rabbit-Hoodie"
)

AVATAR_SIZE = 480

FRAME_FILES = {
    "idle": "idle.png",
    "talking": "talking.png",
    "blink": "blink.png",
    "blink_talking": "blink-talking.png",
}

# Parent-process handles.
_avatar_process = None
_command_queue = None
_status_queue = None

def _reset_avatar_state():
    global _avatar_process
    global _command_queue
    global _status_queue

    _avatar_process = None
    _command_queue = None
    _status_queue = None

# ==================================================
# AVATAR WINDOW — RUNS IN ITS OWN PROCESS
# ==================================================

def _avatar_process_main(command_queue, status_queue, ready_event):
    """Create and manage the transparent Qt avatar window."""

    try:
        from PySide6.QtCore import Qt, QTimer
        from PySide6.QtGui import QGuiApplication, QPixmap
        from PySide6.QtWidgets import QApplication, QWidget, QLabel

        class AvatarWindow(QWidget):

            def __init__(self):
                super().__init__()

                self.speaking = False
                self.blinking = False
                self.closing = False
                self.drag_offset = None

                self.setWindowTitle("AI Assistant Avatar")

                self.setWindowFlags(
                    Qt.WindowType.FramelessWindowHint
                    | Qt.WindowType.WindowStaysOnTopHint
                    | Qt.WindowType.Tool
                )

                # Enable actual per-pixel transparency.
                self.setAttribute(
                    Qt.WidgetAttribute.WA_TranslucentBackground,
                    True
                )

                self.setAutoFillBackground(False)
                self.setFixedSize(AVATAR_SIZE, AVATAR_SIZE)

                self.label = QLabel(self)
                self.label.setGeometry(
                    0, 0, AVATAR_SIZE, AVATAR_SIZE
                )

                self.label.setAlignment(
                    Qt.AlignmentFlag.AlignCenter
                )

                self.label.setAttribute(
                    Qt.WidgetAttribute.WA_TransparentForMouseEvents,
                    True
                )

                # Load the original transparent PNG files.
                self.frames = {}

                for state, filename in FRAME_FILES.items():
                    image_path = AVATAR_DIR / filename

                    if not image_path.is_file():
                        raise FileNotFoundError(
                            f"Avatar image missing: {image_path}"
                        )

                    pixmap = QPixmap(str(image_path))

                    if pixmap.isNull():
                        raise ValueError(
                            f"Could not load avatar image: {image_path}"
                        )

                    self.frames[state] = pixmap.scaled(
                        AVATAR_SIZE,
                        AVATAR_SIZE,
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation
                    )

                # Position at the bottom-right of the primary screen.
                screen = QGuiApplication.primaryScreen()

                if screen:
                    area = screen.availableGeometry()

                    x = area.right() - AVATAR_SIZE - 20
                    y = area.bottom() - AVATAR_SIZE - 40

                    self.move(x, y)

                self.render_frame()
                self.schedule_blink()

                self.command_timer = QTimer(self)
                self.command_timer.timeout.connect(
                    self.process_commands
                )
                self.command_timer.start(30)

            def render_frame(self):
                """Display the correct avatar frame."""

                if self.speaking and self.blinking:
                    state = "blink_talking"
                elif self.speaking:
                    state = "talking"
                elif self.blinking:
                    state = "blink"
                else:
                    state = "idle"

                self.label.setPixmap(self.frames[state])

            def schedule_blink(self):
                if not self.closing:
                    delay = random.randint(2500, 5500)

                    QTimer.singleShot(
                        delay,
                        self.begin_blink
                    )

            def begin_blink(self):
                if self.closing:
                    return

                self.blinking = True
                self.render_frame()

                QTimer.singleShot(
                    140,
                    self.end_blink
                )

            def end_blink(self):
                if self.closing:
                    return

                self.blinking = False
                self.render_frame()
                self.schedule_blink()

            def process_commands(self):
                """Receive commands from the assistant process."""

                try:
                    while True:
                        command, value = command_queue.get_nowait()

                        if command == "speak":
                            self.speaking = bool(value)
                            self.render_frame()

                        elif command == "stop":
                            self.close()
                            return

                except queue.Empty:
                    pass

            def mousePressEvent(self, event):
                if event.button() == Qt.MouseButton.RightButton:
                    self.close()
                    return

                if event.button() == Qt.MouseButton.LeftButton:
                    self.drag_offset = (
                        event.globalPosition().toPoint()
                        - self.frameGeometry().topLeft()
                    )

                    event.accept()

            def mouseMoveEvent(self, event):
                if (
                    self.drag_offset is not None
                    and event.buttons() & Qt.MouseButton.LeftButton
                ):
                    self.move(
                        event.globalPosition().toPoint()
                        - self.drag_offset
                    )

                    event.accept()

            def mouseReleaseEvent(self, event):
                self.drag_offset = None

            def keyPressEvent(self, event):
                if event.key() == Qt.Key.Key_Escape:
                    self.close()
                else:
                    super().keyPressEvent(event)

            def closeEvent(self, event):
                self.closing = True
                event.accept()

        app = QApplication([])
        app.setQuitOnLastWindowClosed(True)

        window = AvatarWindow()
        window.show()

        ready_event.set()

        app.exec()

    except Exception as error:
        status_queue.put(("error", str(error)))
        ready_event.set()


# ==================================================
# PUBLIC FUNCTIONS
# ==================================================

def start_avatar():
    """Start the avatar in a separate process."""

    global _avatar_process
    global _command_queue
    global _status_queue

    if _avatar_process is not None:
        if _avatar_process.is_alive():
            return True

        # Clear references left by an earlier stopped process.
        _reset_avatar_state()

    context = multiprocessing.get_context("spawn")
    _command_queue = context.Queue()
    _status_queue = context.Queue()
    ready_event = context.Event()

    _avatar_process = context.Process(
        target=_avatar_process_main,
        args=(
            _command_queue,
            _status_queue,
            ready_event
        ),
        name="AIAvatar",
        daemon=True
    )

    try:
        _avatar_process.start()

    except Exception as error:
        print(f"[Avatar] Could not start: {error}")
        _reset_avatar_state()
        return False

    if not ready_event.wait(timeout=15):
        print("[Avatar] Startup timed out.")

        if _avatar_process.is_alive():
            _avatar_process.terminate()
            _avatar_process.join(timeout=3)

        _reset_avatar_state()
        return False

    try:
        status, message = _status_queue.get_nowait()

        if status == "error":
            print(f"[Avatar] Startup error: {message}")

            _avatar_process.join(timeout=3)

            if _avatar_process.is_alive():
                _avatar_process.terminate()
                _avatar_process.join(timeout=2)

            _reset_avatar_state()
            return False

    except queue.Empty:
        pass

    if not _avatar_process.is_alive():
        print("[Avatar] Process exited unexpectedly.")
        _reset_avatar_state()
        return False

    print("[Avatar] Window started.")
    return True

def set_speaking(value):
    """Switch between idle and talking states."""

    if (
        _avatar_process is not None
        and _avatar_process.is_alive()
        and _command_queue is not None
    ):
        _command_queue.put(("speak", bool(value)))


def stop_avatar():
    """Close the avatar process."""

    global _avatar_process

    if (
        _avatar_process is not None
        and _avatar_process.is_alive()
    ):
        _command_queue.put(("stop", None))
        _avatar_process.join(timeout=3)

        if _avatar_process.is_alive():
            _avatar_process.terminate()
            _avatar_process.join(timeout=2)

    _avatar_process = None


# ==================================================
# STANDALONE TEST
# ==================================================

if __name__ == "__main__":

    multiprocessing.freeze_support()

    if start_avatar():
        print("Avatar running. Press Escape or right-click to close.")

        try:
            while (
                _avatar_process is not None
                and _avatar_process.is_alive()
            ):
                _avatar_process.join(timeout=0.5)

        except KeyboardInterrupt:
            stop_avatar()
