import ctypes
import math
import unittest
import os
from unittest.mock import patch

import src.input_control as ic


class FakeFunction:
    def __init__(self, function):
        self.function = function
        self.argtypes = None
        self.restype = None

    def __call__(self, *args):
        return self.function(*args)


class FakeUser32:
    def __init__(
        self,
        rect=(100, 100, 900, 700),
        under_hwnd=88,
        root_hwnd=77,
        foreground=77,
        cursor_position=(100, 100)
    ):
        self.rect = rect
        self.under_hwnd = under_hwnd
        self.root_hwnd = root_hwnd
        self.foreground = foreground
        self.cursor_position = cursor_position

        self.GetCursorPos = FakeFunction(self.get_cursor_pos)
        self.SetCursorPos = FakeFunction(self.set_cursor_pos)
        self.GetWindowRect = FakeFunction(self.get_window_rect)
        self.GetWindowThreadProcessId = FakeFunction(
            self.get_window_thread_process_id
        )
        self.WindowFromPoint = FakeFunction(self.window_from_point)
        self.GetAncestor = FakeFunction(self.get_ancestor)
        self.GetForegroundWindow = FakeFunction(
            self.get_foreground_window
        )

    def get_cursor_pos(self, pointer):
        point = ctypes.cast(
            pointer,
            ctypes.POINTER(ic.POINT)
        ).contents

        point.x, point.y = self.cursor_position
        return True

    def set_cursor_pos(self, x, y):
        self.cursor_position = (x, y)
        return True
    def get_window_thread_process_id(self, hwnd, pid_pointer):
        pid = ctypes.cast(
            pid_pointer,
            ctypes.POINTER(ic.wintypes.DWORD)
        ).contents

        pid.value = os.getpid()
        return 1

    def get_window_rect(self, hwnd, pointer):
        rect = ctypes.cast(
            pointer,
            ctypes.POINTER(ic.RECT)
        ).contents

        rect.left, rect.top, rect.right, rect.bottom = self.rect
        return True

    def window_from_point(self, point):
        return self.under_hwnd

    def get_ancestor(self, hwnd, flag):
        return self.root_hwnd

    def get_foreground_window(self):
        return self.foreground


class InputControlTests(unittest.TestCase):

    def setUp(self):
        self.window = {
            "hwnd": 77,
            "title": "Test Window"
        }

    # NUMBER VALIDATION

    def test_valid_numbers(self):
        self.assertEqual(
            ic._validate_number(10, "test"),
            (10.0, None)
        )

        self.assertEqual(
            ic._validate_number(2.5, "test"),
            (2.5, None)
        )

    def test_reject_invalid_numbers(self):
        for value in (True, False, math.nan, math.inf, -math.inf, "10"):
            with self.subTest(value=value):
                number, error = ic._validate_number(value, "test")
                self.assertIsNone(number)
                self.assertIsNotNone(error)

    # PRIMARY MONITOR VALIDATION

    @patch.object(ic.pyautogui, "size", return_value=(2560, 1440))
    def test_accept_primary_monitor_coordinates(self, mock_size):
        x, y, error = ic._validate_mouse_position(1280, 720)

        self.assertEqual((x, y), (1280.0, 720.0))
        self.assertIsNone(error)

    @patch.object(ic.pyautogui, "size", return_value=(2560, 1440))
    def test_reject_outside_monitor_coordinates(self, mock_size):
        invalid_positions = [
            (-1, 500),
            (2560, 500),
            (500, -1),
            (500, 1440)
        ]

        for position in invalid_positions:
            with self.subTest(position=position):
                x, y, error = ic._validate_mouse_position(*position)
                self.assertIsNotNone(error)

    @patch.object(ic.pyautogui, "size", return_value=(2560, 1440))
    def test_reject_all_failsafe_corners(self, mock_size):
        corners = [
            (0, 0),
            (0, 1439),
            (2559, 0),
            (2559, 1439)
        ]

        for position in corners:
            with self.subTest(position=position):
                _, _, error = ic._validate_mouse_position(*position)
                self.assertIn("failsafe corner", error)

    # MOUSE MOVEMENT

    @patch.object(ic.pyautogui, "size", return_value=(2560, 1440))
    @patch.object(ic.ctypes, "WinDLL")
    def test_reject_outside_mouse_movement(self, mock_dll, mock_size):
        result = ic.move_mouse(2560, 500)

        self.assertIn("Error:", result)
        mock_dll.assert_not_called()

    @patch.object(ic.pyautogui, "size", return_value=(2560, 1440))
    @patch.object(ic.ctypes, "WinDLL")
    def test_valid_mouse_movement(self, mock_dll, mock_size):
        fake = FakeUser32(cursor_position=(100, 100))
        mock_dll.return_value = fake

        result = ic.move_mouse(1280, 720)

        self.assertIn("Mouse moved and verified", result)
        self.assertEqual(fake.cursor_position, (1280, 720))

    @patch.object(ic.pyautogui, "size", return_value=(2560, 1440))
    @patch.object(ic.ctypes, "WinDLL")
    def test_reject_excessive_movement_duration(self, mock_dll, mock_size):
        result = ic.move_mouse(1280, 720, duration=10)

        self.assertIn("Error:", result)
        mock_dll.assert_not_called()

    @patch.object(ic.pyautogui, "size", return_value=(2560, 1440))
    @patch.object(ic.ctypes, "WinDLL")
    def test_mouse_failsafe_exception(self, mock_dll, mock_size):
        fake = FakeUser32(cursor_position=(0, 0))
        mock_dll.return_value = fake

        result = ic.move_mouse(1280, 720)

        self.assertIn("Emergency mouse failsafe", result)
        self.assertEqual(fake.cursor_position, (0, 0))
    # WINDOW FOCUS

    @patch.object(ic.pyautogui, "size", return_value=(2560, 1440))
    @patch.object(ic.ctypes, "WinDLL")
    @patch.object(ic, "_find_window")
    @patch.object(ic, "focus_window")
    def test_reject_window_outside_primary_monitor(
        self, mock_focus, mock_find, mock_dll, mock_size
    ):
        mock_find.return_value = (self.window, None)
        mock_dll.return_value = FakeUser32(
            rect=(-10, 100, 900, 700)
        )

        title, error = ic._focus_primary_window("Test Window")

        self.assertIsNone(title)
        self.assertIn("primary monitor", error)
        mock_focus.assert_not_called()

    @patch.object(ic.pyautogui, "size", return_value=(2560, 1440))
    @patch.object(ic.ctypes, "WinDLL")
    @patch.object(ic, "_find_window")
    @patch.object(ic, "focus_window")
    def test_focus_valid_primary_window(
        self, mock_focus, mock_find, mock_dll, mock_size
    ):
        mock_find.return_value = (self.window, None)
        mock_focus.return_value = (
            "Successfully focused window: Test Window"
        )
        mock_dll.return_value = FakeUser32(foreground=77)

        title, error = ic._focus_primary_window("Test Window")

        self.assertEqual(title, "Test Window")
        self.assertIsNone(error)
        mock_focus.assert_called_once_with("Test Window")

    # APPLICATION-AWARE CLICKING

    @patch.object(ic.pyautogui, "size", return_value=(2560, 1440))
    @patch.object(ic, "_focus_primary_window")
    @patch.object(ic, "_find_window")
    @patch.object(ic.ctypes, "WinDLL")
    @patch.object(ic.pyautogui, "click")
    def test_valid_application_aware_click(
        self, mock_click, mock_dll, mock_find,
        mock_focus, mock_size
    ):
        mock_focus.return_value = ("Test Window", None)
        mock_find.return_value = (self.window, None)
        mock_dll.return_value = FakeUser32()

        result = ic.click_mouse("Test Window", 500, 400)

        self.assertIn("Successfully performed", result)
        mock_click.assert_called_once()

    @patch.object(ic.pyautogui, "size", return_value=(2560, 1440))
    @patch.object(ic, "_get_integrity_level")
    @patch.object(ic, "_focus_primary_window")
    @patch.object(ic, "_find_window")
    @patch.object(ic.ctypes, "WinDLL")
    @patch.object(ic.pyautogui, "click")
    def test_reject_click_on_higher_integrity_window(
        self, mock_click, mock_dll, mock_find,
        mock_focus, mock_integrity, mock_size
    ):
        mock_focus.return_value = ("Test Window", None)
        mock_find.return_value = (self.window, None)
        mock_dll.return_value = FakeUser32()

        mock_integrity.side_effect = [
            (8192, None),
            (12288, None)
        ]

        result = ic.click_mouse("Test Window", 500, 400)

        self.assertIn("higher Windows integrity level", result)
        self.assertIn("No click was performed", result)
        mock_click.assert_not_called()
    @patch.object(ic.pyautogui, "size", return_value=(2560, 1440))
    @patch.object(ic, "_focus_primary_window")
    @patch.object(ic, "_find_window")
    @patch.object(ic.ctypes, "WinDLL")
    @patch.object(ic.pyautogui, "click")
    def test_reject_click_on_another_application(
        self, mock_click, mock_dll, mock_find,
        mock_focus, mock_size
    ):
        mock_focus.return_value = ("Test Window", None)
        mock_find.return_value = (self.window, None)
        mock_dll.return_value = FakeUser32(root_hwnd=999)

        result = ic.click_mouse("Test Window", 500, 400)

        self.assertIn("Another window occupies", result)
        mock_click.assert_not_called()

    @patch.object(ic.pyautogui, "size", return_value=(2560, 1440))
    @patch.object(ic, "_focus_primary_window")
    @patch.object(ic, "_find_window")
    @patch.object(ic.ctypes, "WinDLL")
    @patch.object(ic.pyautogui, "click")
    def test_reject_click_outside_target_window(
        self, mock_click, mock_dll, mock_find,
        mock_focus, mock_size
    ):
        mock_focus.return_value = ("Test Window", None)
        mock_find.return_value = (self.window, None)
        mock_dll.return_value = FakeUser32()

        result = ic.click_mouse("Test Window", 1200, 900)

        self.assertIn("outside the target window", result)
        mock_click.assert_not_called()

    @patch.object(ic.pyautogui, "size", return_value=(2560, 1440))
    @patch.object(ic.pyautogui, "click")
    @patch.object(ic, "_focus_primary_window")
    def test_reject_invalid_click_requests(
        self, mock_focus, mock_click, mock_size
    ):
        requests = [
            ("Test Window", 2560, 500),
            ("Test Window", 0, 0),
            ("Test Window", 500, 500, "sideways"),
            ("Test Window", 500, 500, "left", 3)
        ]

        for arguments in requests:
            with self.subTest(arguments=arguments):
                result = ic.click_mouse(*arguments)
                self.assertIn("Error:", result)

        mock_focus.assert_not_called()
        mock_click.assert_not_called()

    # KEYBOARD INPUT

    @patch.object(ic, "_focus_primary_window")
    @patch.object(ic.pyautogui, "write")
    def test_valid_text_input(self, mock_write, mock_focus):
        mock_focus.return_value = ("Test Window", None)

        result = ic.type_text("Test Window", "Hello AI")

        self.assertIn("Successfully typed", result)
        mock_write.assert_called_once_with("Hello AI", interval=0.02)

    @patch.object(ic, "_focus_primary_window")
    @patch.object(ic.pyautogui, "write")
    def test_reject_invalid_text(self, mock_write, mock_focus):
        invalid_text = [
            "",
            "Hello\nWorld",
            "Hello\tWorld",
            "Hello Ã©",
            "A" * 2001
        ]

        for value in invalid_text:
            with self.subTest(value=value[:20]):
                result = ic.type_text("Test Window", value)
                self.assertIn("Error:", result)

        mock_focus.assert_not_called()
        mock_write.assert_not_called()

    @patch.object(ic, "_focus_primary_window")
    @patch.object(ic.pyautogui, "write")
    def test_reject_text_without_valid_window(self, mock_write, mock_focus):
        mock_focus.return_value = (
            None,
            "Error: Window not allowed."
        )

        result = ic.type_text("Secondary Window", "Hello")

        self.assertIn("Error:", result)
        mock_write.assert_not_called()

    @patch.object(ic, "_focus_primary_window")
    @patch.object(ic.pyautogui, "press")
    def test_valid_key_press(self, mock_press, mock_focus):
        mock_focus.return_value = ("Test Window", None)

        result = ic.press_key("Test Window", "enter")

        self.assertIn("Successfully pressed", result)
        mock_press.assert_called_once_with("enter")

    @patch.object(ic, "_focus_primary_window")
    @patch.object(ic.pyautogui, "press")
    def test_reject_unapproved_key(self, mock_press, mock_focus):
        result = ic.press_key("Test Window", "win")

        self.assertIn("not in the approved key list", result)
        mock_focus.assert_not_called()
        mock_press.assert_not_called()

    @patch.object(ic, "_focus_primary_window")
    @patch.object(ic.pyautogui, "press")
    def test_keyboard_failsafe_exception(self, mock_press, mock_focus):
        mock_focus.return_value = ("Test Window", None)
        mock_press.side_effect = ic.pyautogui.FailSafeException

        result = ic.press_key("Test Window", "enter")

        self.assertIn("Emergency mouse failsafe", result)

    # GLOBAL SAFETY

    def test_emergency_failsafe_is_enabled(self):
        self.assertTrue(ic.pyautogui.FAILSAFE)


if __name__ == "__main__":
    unittest.main()
