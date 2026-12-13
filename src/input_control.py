import ctypes
import math
import os
import time
from ctypes import wintypes

import pyautogui

try:
    from .pc_control import _find_window, focus_window
except ImportError:
    from pc_control import _find_window, focus_window

try:
    from .input_policy import (
        ALLOWED_KEYS,
        ALLOWED_MOUSE_BUTTONS
    )
except ImportError:
    from input_policy import (
        ALLOWED_KEYS,
        ALLOWED_MOUSE_BUTTONS
    )

# SAFETY SETTINGS
pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0.2

MAX_TEXT_LENGTH = 2000
MAX_MOVEMENT_DURATION = 5.0

ALLOWED_MOUSE_BUTTONS = {
    "left",
    "right",
    "middle"
}

ALLOWED_KEYS = {
    "enter",
    "esc",
    "tab",
    "backspace",
    "delete",
    "space",
    "up",
    "down",
    "left",
    "right",
    "home",
    "end",
    "pageup",
    "pagedown",
    "insert",
    *{f"f{i}" for i in range(1, 13)}
}


class RECT(ctypes.Structure):
    _fields_ = [
        ("left", wintypes.LONG),
        ("top", wintypes.LONG),
        ("right", wintypes.LONG),
        ("bottom", wintypes.LONG)
    ]

class POINT(ctypes.Structure):
    _fields_ = [
        ("x", wintypes.LONG),
        ("y", wintypes.LONG)
    ]

def _get_integrity_level(pid):
    """Return the Windows integrity RID for a process."""

    process = None
    token = None

    try:
        import win32api
        import win32con
        import win32security

        process = win32api.OpenProcess(0x1000, False, pid)

        token = win32security.OpenProcessToken(
            process,
            win32con.TOKEN_QUERY
        )

        info = win32security.GetTokenInformation(
            token,
            win32security.TokenIntegrityLevel
        )

        sid = info[0] if isinstance(info, tuple) else info
        sid_text = win32security.ConvertSidToStringSid(sid)

        return int(sid_text.rsplit("-", 1)[1]), None

    except Exception as error:
        return None, f"Integrity detection failed: {error}"

    finally:
        for handle in (token, process):
            if handle is not None:
                try:
                    handle.Close()
                except Exception:
                    pass

def _validate_number(value, name):
    """Validate a finite numeric value without accepting booleans."""

    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None, f"Error: {name} must be a number."

    if not math.isfinite(value):
        return None, f"Error: {name} must be finite."

    return float(value), None


def _validate_mouse_position(x, y):
    """Allow mouse coordinates only inside the primary monitor."""

    x, error = _validate_number(x, "X coordinate")
    if error:
        return None, None, error

    y, error = _validate_number(y, "Y coordinate")
    if error:
        return None, None, error

    width, height = pyautogui.size()

    if not (0 <= x < width and 0 <= y < height):
        return None, None, (
            f"Error: Coordinates must be inside the primary "
            f"monitor ({width}x{height})."
        )

    # Do not let automation deliberately target emergency-stop corners.
    failsafe_corners = {
        (0, 0),
        (0, height - 1),
        (width - 1, 0),
        (width - 1, height - 1)
    }

    if (x, y) in failsafe_corners:
        return None, None, (
            "Error: Mouse automation cannot target a failsafe corner."
        )

    return x, y, None


def move_mouse(x, y, duration=0.2):
    """Move and verify the cursor using the native Windows API."""

    if os.name != "nt":
        return "Mouse automation is only supported on Windows."

    x, y, error = _validate_mouse_position(x, y)
    if error:
        return error

    duration, error = _validate_number(duration, "Movement duration")
    if error:
        return error

    if not 0 <= duration <= MAX_MOVEMENT_DURATION:
        return (
            f"Error: Movement duration must be between "
            f"0 and {MAX_MOVEMENT_DURATION} seconds."
        )

    try:
        user32 = ctypes.WinDLL("user32", use_last_error=True)

        user32.GetCursorPos.argtypes = [ctypes.POINTER(POINT)]
        user32.GetCursorPos.restype = wintypes.BOOL

        user32.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
        user32.SetCursorPos.restype = wintypes.BOOL

        current = POINT()

        if not user32.GetCursorPos(ctypes.byref(current)):
            return (
                "Error: Could not read the current cursor position. "
                f"Windows error: {ctypes.get_last_error()}"
            )

        width, height = pyautogui.size()

        failsafe_corners = {
            (0, 0),
            (0, height - 1),
            (width - 1, 0),
            (width - 1, height - 1)
        }

        if (current.x, current.y) in failsafe_corners:
            return "Emergency mouse failsafe activated. Automation stopped."

        start_x = current.x
        start_y = current.y
        target_x = int(round(x))
        target_y = int(round(y))

        # A cursor outside the primary monitor may have negative
        # coordinates. Do not interpolate through off-screen positions.
        cursor_outside_primary = not (
            0 <= current.x < width
            and 0 <= current.y < height
        )

        if cursor_outside_primary:
            if not user32.SetCursorPos(target_x, target_y):
                return (
                    "Mouse movement failed while returning to the primary "
                    f"monitor. Windows error: {ctypes.get_last_error()}"
                )

            final_position = POINT()

            if not user32.GetCursorPos(ctypes.byref(final_position)):
                return "Error: Could not verify cursor position."

            if (final_position.x, final_position.y) != (target_x, target_y):
                return (
                    "Error: Cursor did not reach the requested position. "
                    f"Actual: ({final_position.x}, {final_position.y})."
                )

            return (
                f"Mouse moved and verified at ({target_x}, {target_y}) "
                "on the primary monitor."
            )

        steps = max(1, min(300, int(round(duration * 60))))

        for step in range(1, steps + 1):
            progress = step / steps

            next_x = round(start_x + (target_x - start_x) * progress)
            next_y = round(start_y + (target_y - start_y) * progress)

            if not user32.SetCursorPos(next_x, next_y):
                return (
                    "Mouse movement failed. "
                    f"Windows error: {ctypes.get_last_error()}"
                )

            if duration > 0:
                time.sleep(duration / steps)

        final_position = POINT()

        if not user32.GetCursorPos(ctypes.byref(final_position)):
            return "Error: Could not verify the final cursor position."

        if (
            final_position.x != target_x
            or final_position.y != target_y
        ):
            return (
                "Error: Windows cursor did not reach the requested "
                f"position. Actual: ({final_position.x}, "
                f"{final_position.y})."
            )

        return (
            f"Mouse moved and verified at ({target_x}, {target_y}) "
            "on the primary monitor."
        )

    except pyautogui.FailSafeException:
        return "Emergency mouse failsafe activated. Automation stopped."

    except (OSError, pyautogui.PyAutoGUIException, ValueError, TypeError) as error:
        return f"Mouse movement failed: {error}"

def click_mouse(target, x, y, button="left", clicks=1):
    """Click only inside a uniquely selected primary-monitor window."""

    if os.name != "nt":
        return "Mouse automation is only supported on Windows."

    x, y, error = _validate_mouse_position(x, y)
    if error:
        return error

    if not x.is_integer() or not y.is_integer():
        return "Error: Click coordinates must be whole numbers."

    if not isinstance(button, str) or button.casefold() not in ALLOWED_MOUSE_BUTTONS:
        return "Error: Mouse button must be left, right, or middle."

    if isinstance(clicks, bool) or not isinstance(clicks, int):
        return "Error: Click count must be an integer."

    if clicks not in (1, 2):
        return "Error: Only single and double clicks are allowed."

    title, error = _focus_primary_window(target)
    if error:
        return error

    selected, error = _find_window(target)
    if error:
        return error

    try:
        hwnd_value = int(selected["hwnd"])
        hwnd = wintypes.HWND(hwnd_value)

        rect = RECT()

        user32 = ctypes.WinDLL("user32", use_last_error=True)

        # Check whether Windows permits input across integrity levels.
        target_pid = wintypes.DWORD()

        user32.GetWindowThreadProcessId.argtypes = [
            wintypes.HWND,
            ctypes.POINTER(wintypes.DWORD)
        ]
        user32.GetWindowThreadProcessId.restype = wintypes.DWORD

        thread_id = user32.GetWindowThreadProcessId(
            hwnd,
            ctypes.byref(target_pid)
        )

        if not thread_id or not target_pid.value:
            return "Error: Could not identify the target process."

        assistant_integrity, assistant_error = _get_integrity_level(
            os.getpid()
        )

        target_integrity, target_error = _get_integrity_level(
            target_pid.value
        )

        if assistant_error or target_error:
            return "Error: Could not verify process security levels. No click performed."

        if target_integrity > assistant_integrity:
            return (
                f"Error: Click blocked because '{title}' runs at a higher "
                f"Windows integrity level. Assistant: {assistant_integrity}, "
                f"target: {target_integrity}. No click was performed."
            )

        user32.GetWindowRect.argtypes = [
            wintypes.HWND,
            ctypes.POINTER(RECT)
        ]
        user32.GetWindowRect.restype = wintypes.BOOL

        if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            return "Error: Could not verify target window position."

        width, height = pyautogui.size()

        fully_inside_primary = (
            rect.left >= 0
            and rect.top >= 0
            and rect.right <= width
            and rect.bottom <= height
        )

        if not fully_inside_primary:
            return "Error: Target window is not entirely inside the primary monitor."

        click_x = int(x)
        click_y = int(y)

        if not (
            rect.left <= click_x < rect.right
            and rect.top <= click_y < rect.bottom
        ):
            return "Error: Click coordinates are outside the target window."

        user32.WindowFromPoint.argtypes = [POINT]
        user32.WindowFromPoint.restype = wintypes.HWND

        user32.GetAncestor.argtypes = [
            wintypes.HWND,
            wintypes.UINT
        ]
        user32.GetAncestor.restype = wintypes.HWND

        point = POINT(click_x, click_y)
        under_cursor = user32.WindowFromPoint(point)
        under_value = getattr(under_cursor, "value", under_cursor)

        if not under_value:
            return "Error: No application window found at the click position."

        root = user32.GetAncestor(wintypes.HWND(under_value), 2)
        root_value = getattr(root, "value", root)

        if int(root_value or 0) != hwnd_value:
            return "Error: Another window occupies the requested click position."

        user32.GetForegroundWindow.restype = wintypes.HWND
        foreground = user32.GetForegroundWindow()
        foreground_value = getattr(foreground, "value", foreground)

        if foreground_value != hwnd_value:
            return "Error: Target window lost focus. No click was performed."

        button = button.casefold()

        pyautogui.click(
            x=click_x,
            y=click_y,
            clicks=clicks,
            interval=0.1,
            button=button
        )

        return (
            f"Successfully performed {clicks} {button} click(s) "
            f"in window: {title}"
        )

    except pyautogui.FailSafeException:
        return "Emergency mouse failsafe activated. Automation stopped."

    except (OSError, pyautogui.PyAutoGUIException, ValueError, TypeError) as error:
        return f"Mouse click failed: {error}"


def _focus_primary_window(target):
    """Focus a uniquely matched window only if it fits inside DISPLAY1."""

    if os.name != "nt":
        return None, "Keyboard automation is only supported on Windows."

    try:
        selected, error = _find_window(target)

        if error:
            return None, error

        hwnd_value = int(selected["hwnd"])
        if not hwnd_value:
            return None, "Error: Invalid application window handle."

        user32 = ctypes.WinDLL("user32", use_last_error=True)

        user32.GetWindowRect.argtypes = [
            wintypes.HWND,
            ctypes.POINTER(RECT)
        ]
        user32.GetWindowRect.restype = wintypes.BOOL

        hwnd = wintypes.HWND(hwnd_value)
        bounds = RECT()

        if not user32.GetWindowRect(hwnd, ctypes.byref(bounds)):
            return None, "Error: Could not read application window position."

        width, height = pyautogui.size()

        fully_inside_primary = (
            bounds.left >= 0
            and bounds.top >= 0
            and bounds.right <= width
            and bounds.bottom <= height
            and bounds.right > bounds.left
            and bounds.bottom > bounds.top
        )

        if not fully_inside_primary:
            return None, (
                "Error: Keyboard automation is restricted to windows "
                "entirely inside the primary monitor."
            )

        result = focus_window(target)

        if not isinstance(result, str) or not result.startswith(
            "Successfully focused window:"
        ):
            return None, result

        user32.GetForegroundWindow.argtypes = []
        user32.GetForegroundWindow.restype = wintypes.HWND

        # Windows may need a short time to complete the focus change.
        deadline = time.monotonic() + 1.0
        foreground_value = 0

        while time.monotonic() < deadline:
            foreground = user32.GetForegroundWindow()
            foreground_value = getattr(foreground, "value", foreground)

            if foreground_value == hwnd_value:
                break

            time.sleep(0.05)

        if foreground_value != hwnd_value:
            return None, (
                "Error: The requested window did not become the "
                "foreground window. No keyboard input was sent."
            )

        return selected.get("title", target), None

    except (OSError, KeyError, TypeError, ValueError) as error:
        return None, f"Window selection failed: {error}"


def type_text(target, text, interval=0.02):
    """Type printable ASCII text into a uniquely selected primary window."""

    if not isinstance(text, str) or not text:
        return "Error: Text must be a non-empty string."

    if len(text) > MAX_TEXT_LENGTH:
        return f"Error: Text cannot exceed {MAX_TEXT_LENGTH} characters."

    if not text.isascii() or not text.isprintable():
        return (
            "Error: Only printable ASCII text is currently supported. "
            "Use press_key for Enter and Tab."
        )

    interval, error = _validate_number(interval, "Typing interval")
    if error:
        return error

    if not 0 <= interval <= 0.2:
        return "Error: Typing interval must be between 0 and 0.2 seconds."

    title, error = _focus_primary_window(target)
    if error:
        return error

    try:
        pyautogui.write(text, interval=interval)
        return f"Successfully typed text into: {title}"

    except pyautogui.FailSafeException:
        return "Emergency mouse failsafe activated. Keyboard input stopped."

    except (OSError, pyautogui.PyAutoGUIException, ValueError) as error:
        return f"Typing failed: {error}"


def press_key(target, key):
    """Press one approved key in a uniquely selected primary window."""

    if not isinstance(key, str):
        return "Error: Key must be a string."

    key = key.casefold()

    if key not in ALLOWED_KEYS:
        return f"Error: Key '{key}' is not in the approved key list."

    title, error = _focus_primary_window(target)
    if error:
        return error

    try:
        pyautogui.press(key)
        return f"Successfully pressed '{key}' in: {title}"

    except pyautogui.FailSafeException:
        return "Emergency mouse failsafe activated. Keyboard input stopped."

    except (OSError, pyautogui.PyAutoGUIException, ValueError) as error:
        return f"Key press failed: {error}"
