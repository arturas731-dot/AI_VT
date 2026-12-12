import json
import unittest
from unittest.mock import patch

from src.chat import detect_pc_intent


class PCIntentTests(unittest.TestCase):

    def classify(self, result):
        response = {
            "message": {
                "content": json.dumps(result)
            }
        }

        with patch(
            "src.chat.ollama.chat",
            return_value=response
        ):
            return detect_pc_intent("Test PC request")

    def test_valid_cpu_request(self):
        result = self.classify({
            "action": "cpu",
            "target": ""
        })

        self.assertEqual(
            result,
            {"action": "cpu", "target": ""}
        )

    def test_valid_application_specific_request(self):
        result = self.classify({
            "action": "process_detail",
            "target": "Firefox"
        })

        self.assertEqual(
            result,
            {"action": "process_detail", "target": "Firefox"}
        )

    def test_valid_application_open_request(self):
        result = self.classify({
            "action": "open_application",
            "target": "Notepad"
        })

        self.assertEqual(
            result,
            {"action": "open_application", "target": "Notepad"}
        )

    def test_valid_window_management_actions(self):
        actions = [
            "focus_window",
            "minimize_window",
            "maximize_window",
            "restore_window",
            "close_window"
        ]

        for action in actions:
            with self.subTest(action=action):
                result = self.classify({
                    "action": action,
                    "target": "Firefox"
                })

                self.assertEqual(
                    result,
                    {"action": action, "target": "Firefox"}
                )

    def test_valid_windows_list_action(self):
        result = self.classify({
            "action": "windows",
            "target": ""
        })

        self.assertEqual(
            result,
            {"action": "windows", "target": ""}
        )

    def test_reject_unsupported_action(self):
        result = self.classify({
            "action": "delete_everything",
            "target": ""
        })

        self.assertEqual(
            result,
            {"action": "none", "target": ""}
        )

    def test_reject_non_string_action(self):
        result = self.classify({
            "action": 123,
            "target": ""
        })

        self.assertEqual(
            result,
            {"action": "none", "target": ""}
        )

    def test_reject_non_string_target(self):
        result = self.classify({
            "action": "open_application",
            "target": 123
        })

        self.assertEqual(
            result,
            {"action": "none", "target": ""}
        )

    def test_reject_target_for_cpu_action(self):
        result = self.classify({
            "action": "cpu",
            "target": "Firefox"
        })

        self.assertEqual(
            result,
            {"action": "none", "target": ""}
        )

    def test_reject_empty_process_detail_target(self):
        result = self.classify({
            "action": "process_detail",
            "target": ""
        })

        self.assertEqual(
            result,
            {"action": "none", "target": ""}
        )

    def test_reject_empty_application_target(self):
        result = self.classify({
            "action": "open_application",
            "target": ""
        })

        self.assertEqual(
            result,
            {"action": "none", "target": ""}
        )

    def test_reject_invalid_drive_target(self):
        result = self.classify({
            "action": "drive",
            "target": "C:\\"
        })

        self.assertEqual(
            result,
            {"action": "none", "target": ""}
        )

    def test_reject_excessively_long_target(self):
        result = self.classify({
            "action": "open_application",
            "target": "A" * 201
        })

        self.assertEqual(
            result,
            {"action": "none", "target": ""}
        )

    def test_malformed_json_fails_safely(self):
        response = {
            "message": {
                "content": "This is not JSON"
            }
        }

        with patch(
            "src.chat.ollama.chat",
            return_value=response
        ):
            result = detect_pc_intent("Test request")

        self.assertEqual(
            result,
            {"action": "none", "target": ""}
        )

    def test_ollama_failure_fails_safely(self):
        with patch(
            "src.chat.ollama.chat",
            side_effect=RuntimeError("Connection failed")
        ):
            result = detect_pc_intent("Test request")

        self.assertEqual(
            result,
            {"action": "none", "target": ""}
        )

    def test_valid_drive_request(self):
        result = self.classify({
            "action": "drive",
            "target": "C"
        })

        self.assertEqual(
            result,
            {"action": "drive", "target": "C"}
        )

    def test_normalizes_action_and_target(self):
        result = self.classify({
            "action": " PROCESS_DETAIL ",
            "target": " Firefox "
        })

        self.assertEqual(
            result,
            {"action": "process_detail", "target": "Firefox"}
        )

    def test_all_system_actions_reject_targets(self):
        actions = [
            "none", "system", "cpu", "gpu",
            "ram", "disk", "battery", "processes",
            "windows"
        ]

        for action in actions:
            with self.subTest(action=action):
                result = self.classify({
                    "action": action,
                    "target": "Firefox"
                })

                self.assertEqual(
                    result,
                    {"action": "none", "target": ""}
                )

    def test_all_targeted_actions_require_targets(self):
        actions = [
            "process_detail",
            "open_application",
            "open_folder",
            "open_file",
            "focus_window",
            "minimize_window",
            "maximize_window",
            "restore_window",
            "close_window"
        ]

        for action in actions:
            with self.subTest(action=action):
                result = self.classify({
                    "action": action,
                    "target": " "
                })

                self.assertEqual(
                    result,
                    {"action": "none", "target": ""}
                )

    def test_non_object_json_fails_safely(self):
        response = {
            "message": {
                "content": '["cpu", "Firefox"]'
            }
        }

        with patch(
            "src.chat.ollama.chat",
            return_value=response
        ):
            result = detect_pc_intent("Test request")

        self.assertEqual(
            result,
            {"action": "none", "target": ""}
        )


    # MOUSE AND KEYBOARD CLASSIFICATION

    def test_valid_move_mouse_request(self):
        result = self.classify({
            "action": "move_mouse",
            "target": "",
            "x": 1280,
            "y": 720
        })

        self.assertEqual(result, {
            "action": "move_mouse",
            "target": "",
            "x": 1280,
            "y": 720
        })

    def test_reject_invalid_mouse_coordinates(self):
        invalid_coordinates = [
            {"x": "1280", "y": 720},
            {"x": 1280, "y": None},
            {"x": True, "y": 720},
            {"x": 1280, "y": False},
            {"x": float("nan"), "y": 720},
            {"x": 1280, "y": float("inf")}
        ]

        for coordinates in invalid_coordinates:
            with self.subTest(coordinates=coordinates):
                result = self.classify({
                    "action": "move_mouse",
                    "target": "",
                    **coordinates
                })

                self.assertEqual(
                    result,
                    {"action": "none", "target": ""}
                )

    def test_reject_target_for_move_mouse(self):
        result = self.classify({
            "action": "move_mouse",
            "target": "Notepad",
            "x": 1280,
            "y": 720
        })

        self.assertEqual(
            result,
            {"action": "none", "target": ""}
        )

    def test_valid_click_mouse_request(self):
        result = self.classify({
            "action": "click_mouse",
            "target": "Notepad",
            "x": 500,
            "y": 400,
            "button": "LEFT",
            "clicks": 2
        })

        self.assertEqual(result, {
            "action": "click_mouse",
            "target": "Notepad",
            "x": 500,
            "y": 400,
            "button": "left",
            "clicks": 2
        })

    def test_valid_click_text_control_request(self):
        result = self.classify({
            "action": "click_text_control",
            "target": "Task Manager",
            "control_text": "Performance",
            "occurrence": None
        })

        self.assertEqual(result, {
            "action": "click_text_control",
            "target": "Task Manager",
            "control_text": "Performance",
            "occurrence": None
        })

    def test_valid_click_text_control_explicit_occurrence(self):
        result = self.classify({
            "action": "click_text_control",
            "target": "Task Manager",
            "control_text": "Processes",
            "occurrence": 2
        })

        self.assertEqual(result, {
            "action": "click_text_control",
            "target": "Task Manager",
            "control_text": "Processes",
            "occurrence": 2
        })

    def test_reject_invalid_visual_control_labels(self):
        invalid_labels = [
            "",
            " ",
            "A" * 201,
            123,
            None
        ]

        for label in invalid_labels:
            with self.subTest(label=str(label)[:20]):
                result = self.classify({
                    "action": "click_text_control",
                    "target": "Task Manager",
                    "control_text": label,
                    "occurrence": None
                })

                self.assertEqual(
                    result,
                    {"action": "none", "target": ""}
                )

    def test_reject_invalid_visual_control_occurrences(self):
        invalid_occurrences = [
            0, -1, 11, 1.5, True, "2"
        ]

        for occurrence in invalid_occurrences:
            with self.subTest(occurrence=occurrence):
                result = self.classify({
                    "action": "click_text_control",
                    "target": "Task Manager",
                    "control_text": "Processes",
                    "occurrence": occurrence
                })

                self.assertEqual(
                    result,
                    {"action": "none", "target": ""}
                )

    def test_visual_control_does_not_guess_duplicate_occurrence(self):
        result = self.classify({
            "action": "click_text_control",
            "target": "Task Manager",
            "control_text": "Processes",
            "occurrence": None
        })

        self.assertIsNone(result["occurrence"])

    def test_reject_invalid_click_options(self):
        invalid_options = [
            {"button": "sideways", "clicks": 1},
            {"button": "left", "clicks": 3},
            {"button": "right", "clicks": True},
            {"button": 123, "clicks": 1}
        ]

        for options in invalid_options:
            with self.subTest(options=options):
                result = self.classify({
                    "action": "click_mouse",
                    "target": "Notepad",
                    "x": 500,
                    "y": 400,
                    **options
                })

                self.assertEqual(
                    result,
                    {"action": "none", "target": ""}
                )

    def test_reject_click_without_coordinates(self):
        result = self.classify({
            "action": "click_mouse",
            "target": "Notepad",
            "button": "left",
            "clicks": 1
        })

        self.assertEqual(
            result,
            {"action": "none", "target": ""}
        )

    def test_valid_type_text_request(self):
        result = self.classify({
            "action": "type_text",
            "target": "Notepad",
            "text": "Hello AI"
        })

        self.assertEqual(result, {
            "action": "type_text",
            "target": "Notepad",
            "text": "Hello AI"
        })

    def test_reject_unsafe_text_requests(self):
        invalid_text = [
            "",
            "A" * 2001,
            "Hello\nWorld",
            "Hello\tWorld",
            "Hello é",
            123,
            None
        ]

        for value in invalid_text:
            with self.subTest(value=str(value)[:20]):
                result = self.classify({
                    "action": "type_text",
                    "target": "Notepad",
                    "text": value
                })

                self.assertEqual(
                    result,
                    {"action": "none", "target": ""}
                )

    def test_valid_press_key_request(self):
        result = self.classify({
            "action": "press_key",
            "target": "Notepad",
            "key": "ENTER"
        })

        self.assertEqual(result, {
            "action": "press_key",
            "target": "Notepad",
            "key": "enter"
        })

    def test_reject_unapproved_keyboard_key(self):
        invalid_keys = [
            "win",
            "alt",
            "ctrl",
            "shift",
            "command",
            "",
            123
        ]

        for key in invalid_keys:
            with self.subTest(key=key):
                result = self.classify({
                    "action": "press_key",
                    "target": "Notepad",
                    "key": key
                })

                self.assertEqual(
                    result,
                    {"action": "none", "target": ""}
                )



if __name__ == "__main__":
    unittest.main()
