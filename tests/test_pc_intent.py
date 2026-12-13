import json
import unittest
from unittest.mock import patch

import src.chat as chat


class PCIntentTests(unittest.TestCase):

    def make_result(self, action="none", target="", **extra):
        result = {
            "action": action,
            "target": target,
            "x": None,
            "y": None,
            "control_text": "",
            "occurrence": None,
            "button": "left",
            "clicks": 1,
            "text": "",
            "key": ""
        }
        result.update(extra)
        return result

    def classify(self, payload):
        response = {
            "message": {
                "content": json.dumps(payload)
            }
        }

        with patch(
            "src.pc_intent.ollama.chat",
            return_value=response
        ) as ollama_chat:
            result = chat.detect_pc_intent("test request")

        return result, ollama_chat

    def assert_rejected(self, payload):
        result, _ = self.classify(payload)
        self.assertEqual(
            result,
            {"action": "none", "target": ""}
        )

    # Request filtering

    def test_pc_request_filter_accepts_pc_requests(self):
        for text in [
            "What is my CPU usage?",
            "Open Firefox",
            "Click the button in Notepad",
            "Move the mouse to 500, 300"
        ]:
            with self.subTest(text=text):
                self.assertTrue(chat.might_be_pc_request(text))

    def test_pc_request_filter_rejects_normal_conversation(self):
        for text in [
            "",
            "Hello, how are you?",
            "What is my favorite color?"
        ]:
            with self.subTest(text=text):
                self.assertFalse(chat.might_be_pc_request(text))

    # Basic classification and model interaction

    def test_valid_system_action(self):
        result, ollama_chat = self.classify(
            self.make_result("system")
        )

        self.assertEqual(
            result,
            {"action": "system", "target": ""}
        )

        kwargs = ollama_chat.call_args.kwargs
        self.assertEqual(kwargs["model"], chat.MODEL)
        self.assertEqual(kwargs["format"], "json")
        self.assertEqual(kwargs["options"]["temperature"], 0)

    def test_valid_process_detail_action(self):
        result, _ = self.classify(
            self.make_result("process_detail", "Firefox")
        )

        self.assertEqual(
            result,
            {
                "action": "process_detail",
                "target": "Firefox"
            }
        )

    def test_unknown_action_is_rejected(self):
        self.assert_rejected(
            self.make_result("execute_command")
        )

    def test_non_string_action_is_rejected(self):
        self.assert_rejected(
            self.make_result(123)
        )

    def test_non_string_target_is_rejected(self):
        self.assert_rejected(
            self.make_result("open_application", 123)
        )

    def test_target_longer_than_200_characters_is_rejected(self):
        self.assert_rejected(
            self.make_result("open_application", "A" * 201)
        )

    def test_required_target_cannot_be_empty(self):
        for action in [
            "process_detail",
            "open_application",
            "open_folder",
            "open_file",
            "focus_window",
            "close_window",
            "click_mouse",
            "click_text_control",
            "type_text",
            "press_key"
        ]:
            with self.subTest(action=action):
                self.assert_rejected(
                    self.make_result(action)
                )

    def test_empty_target_required_for_system_actions(self):
        self.assert_rejected(
            self.make_result("cpu", "Firefox")
        )

    # Drive validation

    def test_drive_letter_is_normalized(self):
        result, _ = self.classify(
            self.make_result("drive", "d")
        )

        self.assertEqual(
            result,
            {"action": "drive", "target": "D"}
        )

    def test_invalid_drive_target_is_rejected(self):
        for target in ["C:", "CD", "1", ""]:
            with self.subTest(target=target):
                self.assert_rejected(
                    self.make_result("drive", target)
                )

    # OCR text-control validation

    def test_valid_text_control_request(self):
        result, _ = self.classify(
            self.make_result(
                "click_text_control",
                "Settings",
                control_text="Save",
                occurrence=2
            )
        )

        self.assertEqual(
            result,
            {
                "action": "click_text_control",
                "target": "Settings",
                "control_text": "Save",
                "occurrence": 2
            }
        )

    def test_invalid_text_control_is_rejected(self):
        for control_text in ["", "A" * 201, "Save\n"]:
            with self.subTest(control_text=control_text):
                self.assert_rejected(
                    self.make_result(
                        "click_text_control",
                        "Settings",
                        control_text=control_text
                    )
                )

    def test_invalid_occurrence_is_rejected(self):
        for occurrence in [0, 11, True, "2", 1.5]:
            with self.subTest(occurrence=occurrence):
                self.assert_rejected(
                    self.make_result(
                        "click_text_control",
                        "Settings",
                        control_text="Save",
                        occurrence=occurrence
                    )
                )

    # Mouse validation

    def test_valid_mouse_movement(self):
        result, _ = self.classify(
            self.make_result(
                "move_mouse",
                x=500,
                y=300
            )
        )

        self.assertEqual(
            result,
            {
                "action": "move_mouse",
                "target": "",
                "x": 500,
                "y": 300
            }
        )

    def test_invalid_mouse_coordinates_are_rejected(self):
        invalid_coordinates = [
            (True, 300),
            (500, False),
            (float("inf"), 300),
            (500, float("nan")),
            ("500", 300),
            (None, 300)
        ]

        for x, y in invalid_coordinates:
            with self.subTest(x=x, y=y):
                self.assert_rejected(
                    self.make_result(
                        "move_mouse",
                        x=x,
                        y=y
                    )
                )

    def test_mouse_movement_rejects_target(self):
        self.assert_rejected(
            self.make_result(
                "move_mouse",
                "Firefox",
                x=500,
                y=300
            )
        )

    def test_valid_mouse_click(self):
        result, _ = self.classify(
            self.make_result(
                "click_mouse",
                "Firefox",
                x=500,
                y=300,
                button="right",
                clicks=2
            )
        )

        self.assertEqual(
            result,
            {
                "action": "click_mouse",
                "target": "Firefox",
                "x": 500,
                "y": 300,
                "button": "right",
                "clicks": 2
            }
        )

    def test_invalid_mouse_button_is_rejected(self):
        self.assert_rejected(
            self.make_result(
                "click_mouse",
                "Firefox",
                x=500,
                y=300,
                button="side"
            )
        )

    def test_invalid_click_count_is_rejected(self):
        for clicks in [0, 3, True, "2"]:
            with self.subTest(clicks=clicks):
                self.assert_rejected(
                    self.make_result(
                        "click_mouse",
                        "Firefox",
                        x=500,
                        y=300,
                        clicks=clicks
                    )
                )

    # Text and keyboard validation

    def test_valid_text_input(self):
        result, _ = self.classify(
            self.make_result(
                "type_text",
                "Notepad",
                text="Hello from my assistant!"
            )
        )

        self.assertEqual(
            result,
            {
                "action": "type_text",
                "target": "Notepad",
                "text": "Hello from my assistant!"
            }
        )

    def test_invalid_text_input_is_rejected(self):
        for text in ["", "Hello\nWorld", "Café", "A" * 2001]:
            with self.subTest(text=text):
                self.assert_rejected(
                    self.make_result(
                        "type_text",
                        "Notepad",
                        text=text
                    )
                )

    def test_valid_keyboard_key(self):
        result, _ = self.classify(
            self.make_result(
                "press_key",
                "Notepad",
                key="ENTER"
            )
        )

        self.assertEqual(
            result,
            {
                "action": "press_key",
                "target": "Notepad",
                "key": "enter"
            }
        )

    def test_unapproved_keyboard_key_is_rejected(self):
        self.assert_rejected(
            self.make_result(
                "press_key",
                "Notepad",
                key="ctrl+alt+delete"
            )
        )

    # Error handling

    def test_invalid_json_returns_none_action(self):
        with patch(
            "src.pc_intent.ollama.chat",
            return_value={
                "message": {
                    "content": "not valid JSON"
                }
            }
        ):
            result = chat.detect_pc_intent("test request")

        self.assertEqual(
            result,
            {"action": "none", "target": ""}
        )

    def test_ollama_failure_returns_none_action(self):
        with patch(
            "src.pc_intent.ollama.chat",
            side_effect=RuntimeError("Ollama unavailable")
        ):
            result = chat.detect_pc_intent("test request")

        self.assertEqual(
            result,
            {"action": "none", "target": ""}
        )


if __name__ == "__main__":
    unittest.main()