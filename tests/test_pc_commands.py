
import io
import unittest
from contextlib import redirect_stdout
from unittest.mock import Mock, patch

import src.pc_commands as pc


class PCCommandTests(unittest.TestCase):

    def run_command(
        self,
        command,
        *,
        scope="personal",
        voice_mode=False,
        confirmation="yes",
        listen_once=None
    ):
        output = io.StringIO()

        with (
            patch("builtins.input", return_value=confirmation) as input_mock,
            redirect_stdout(output)
        ):
            handled = pc.handle_pc_command(
                command,
                active_conversation_scope=scope,
                voice_mode=voice_mode,
                listen_once=listen_once or Mock(return_value="yes"),
                model="test-model"
            )

        return handled, output.getvalue(), input_mock

    # NORMAL CONVERSATION AND INTENT DETECTION

    def test_normal_conversation_is_not_handled(self):
        with patch.object(
            pc, "might_be_pc_request", return_value=False
        ) as detector:
            handled, _, _ = self.run_command("Hello!")

        self.assertFalse(handled)
        detector.assert_called_once_with("Hello!")

    def test_pc_intent_uses_configured_model(self):
        with (
            patch.object(pc, "might_be_pc_request", return_value=True),
            patch.object(
                pc,
                "detect_pc_intent",
                return_value={"action": "none", "target": ""}
            ) as classify
        ):
            handled, _, _ = self.run_command("What is my CPU usage?")

        self.assertFalse(handled)
        classify.assert_called_once_with(
            "What is my CPU usage?",
            "test-model"
        )

    def test_unrecognized_intent_is_not_handled(self):
        with (
            patch.object(pc, "might_be_pc_request", return_value=True),
            patch.object(
                pc,
                "detect_pc_intent",
                return_value={"action": "unknown", "target": ""}
            )
        ):
            handled, _, _ = self.run_command("Do something unusual")

        self.assertFalse(handled)

    # EXPLICIT COMMANDS

    def test_lists_approved_applications(self):
        with patch.object(
            pc, "list_applications", return_value=["notepad", "firefox"]
        ) as list_mock:
            handled, output, _ = self.run_command("/apps")

        self.assertTrue(handled)
        list_mock.assert_called_once()
        self.assertIn("notepad", output)
        self.assertIn("firefox", output)

    def test_reports_no_approved_applications(self):
        with patch.object(pc, "list_applications", return_value=[]):
            handled, output, _ = self.run_command("/apps")

        self.assertTrue(handled)
        self.assertIn("No approved applications", output)

    def test_explicit_open_requires_application_name(self):
        with patch.object(pc, "open_application") as open_mock:
            handled, output, _ = self.run_command("/open")

        self.assertTrue(handled)
        self.assertIn("Specify an application", output)
        open_mock.assert_not_called()

    def test_explicit_open_launches_approved_application(self):
        with patch.object(
            pc, "open_application", return_value="Successfully launched notepad."
        ) as open_mock:
            handled, output, _ = self.run_command("/open notepad")

        self.assertTrue(handled)
        open_mock.assert_called_once_with("notepad")
        self.assertIn("Successfully launched notepad", output)

    def test_explicit_openfolder_requires_path(self):
        with patch.object(pc, "open_folder") as open_mock:
            handled, output, _ = self.run_command("/openfolder")

        self.assertTrue(handled)
        self.assertIn("Specify a folder", output)
        open_mock.assert_not_called()

    def test_explicit_openfile_requires_path(self):
        with patch.object(pc, "open_file") as open_mock:
            handled, output, _ = self.run_command("/openfile")

        self.assertTrue(handled)
        self.assertIn("Specify a file", output)
        open_mock.assert_not_called()

    def test_explicit_file_commands_are_blocked_in_test_scope(self):
        for command in ["/openfile data/test.txt", "/openfolder data"]:
            with self.subTest(command=command):
                handled, output, input_mock = self.run_command(
                    command,
                    scope="test"
                )

                self.assertTrue(handled)
                self.assertIn("File access is unavailable", output)
                input_mock.assert_not_called()

    def test_explicit_application_launch_is_allowed_in_test_scope(self):
        with patch.object(
            pc, "open_application", return_value="Launched."
        ) as open_mock:
            handled, _, _ = self.run_command(
                "/open notepad",
                scope="test"
            )

        self.assertTrue(handled)
        open_mock.assert_called_once_with("notepad")

    def test_direct_system_command(self):
        with patch.object(
            pc, "get_system_info", return_value="System details"
        ) as info_mock:
            handled, output, _ = self.run_command("/system")

        self.assertTrue(handled)
        info_mock.assert_called_once()
        self.assertIn("System details", output)

    def test_topcpu_uses_cpu_sorting(self):
        with patch.object(
            pc, "get_running_processes", return_value="CPU processes"
        ) as process_mock:
            handled, output, _ = self.run_command("/topcpu")

        self.assertTrue(handled)
        process_mock.assert_called_once_with(sort_by="cpu")
        self.assertIn("CPU processes", output)

    # NATURAL-LANGUAGE READ-ONLY ACTIONS

    def test_system_information_intent(self):
        with (
            patch.object(pc, "might_be_pc_request", return_value=True),
            patch.object(
                pc,
                "detect_pc_intent",
                return_value={"action": "cpu", "target": ""}
            ),
            patch.object(
                pc, "get_cpu_info", return_value="CPU information"
            ) as info_mock
        ):
            handled, output, _ = self.run_command("Show CPU usage")

        self.assertTrue(handled)
        info_mock.assert_called_once()
        self.assertIn("CPU information", output)

    def test_drive_information_validates_drive_letter(self):
        with (
            patch.object(pc, "might_be_pc_request", return_value=True),
            patch.object(
                pc,
                "detect_pc_intent",
                return_value={"action": "drive", "target": "CD"}
            ),
            patch.object(pc, "get_drive_info") as drive_mock
        ):
            handled, output, _ = self.run_command("Show drive information")

        self.assertTrue(handled)
        self.assertIn("Invalid drive letter", output)
        drive_mock.assert_not_called()

    def test_window_action_dispatch(self):
        with (
            patch.object(pc, "might_be_pc_request", return_value=True),
            patch.object(
                pc,
                "detect_pc_intent",
                return_value={
                    "action": "focus_window",
                    "target": "Firefox"
                }
            ),
            patch.object(
                pc, "focus_window", return_value="Successfully focused window"
            ) as focus_mock
        ):
            handled, output, _ = self.run_command("Focus Firefox")

        self.assertTrue(handled)
        focus_mock.assert_called_once_with("Firefox")
        self.assertIn("Successfully focused window", output)

    # ACTION CONFIRMATION

    def test_open_application_requires_confirmation(self):
        with (
            patch.object(pc, "might_be_pc_request", return_value=True),
            patch.object(
                pc,
                "detect_pc_intent",
                return_value={
                    "action": "open_application",
                    "target": "notepad"
                }
            ),
            patch.object(pc, "open_application", return_value="Launched.") as open_mock
        ):
            handled, output, input_mock = self.run_command("Open Notepad")

        self.assertTrue(handled)
        input_mock.assert_called_once()
        open_mock.assert_called_once_with("notepad")
        self.assertIn("AI wants to perform: open_application", output)

    def test_rejected_action_is_not_performed(self):
        with (
            patch.object(pc, "might_be_pc_request", return_value=True),
            patch.object(
                pc,
                "detect_pc_intent",
                return_value={
                    "action": "open_application",
                    "target": "notepad"
                }
            ),
            patch.object(pc, "open_application") as open_mock
        ):
            handled, output, input_mock = self.run_command(
                "Open Notepad",
                confirmation="no"
            )

        self.assertTrue(handled)
        input_mock.assert_called_once()
        open_mock.assert_not_called()
        self.assertIn("Action cancelled", output)

    def test_voice_confirmation_is_used(self):
        listen = Mock(return_value="yes")

        with (
            patch.object(pc, "might_be_pc_request", return_value=True),
            patch.object(
                pc,
                "detect_pc_intent",
                return_value={
                    "action": "open_application",
                    "target": "notepad"
                }
            ),
            patch.object(
                pc, "open_application", return_value="Launched."
            ) as open_mock
        ):
            handled, output, input_mock = self.run_command(
                "Open Notepad",
                voice_mode=True,
                listen_once=listen
            )

        self.assertTrue(handled)
        listen.assert_called_once()
        input_mock.assert_not_called()
        open_mock.assert_called_once_with("notepad")
        self.assertIn("Say yes to allow", output)

    def test_file_action_is_blocked_before_confirmation(self):
        with (
            patch.object(pc, "might_be_pc_request", return_value=True),
            patch.object(
                pc,
                "detect_pc_intent",
                return_value={
                    "action": "open_file",
                    "target": "data/test.txt"
                }
            ),
            patch.object(pc, "open_file") as open_mock
        ):
            handled, output, input_mock = self.run_command(
                "Open data/test.txt",
                scope="test"
            )

        self.assertTrue(handled)
        self.assertIn("File and folder access is unavailable", output)
        input_mock.assert_not_called()
        open_mock.assert_not_called()

    def test_file_action_scope_is_rechecked_after_confirmation(self):
        with (
            patch.object(pc, "might_be_pc_request", return_value=True),
            patch.object(
                pc,
                "detect_pc_intent",
                return_value={
                    "action": "open_file",
                    "target": "data/test.txt"
                }
            ),
            patch.object(
                pc, "is_file_action_blocked", side_effect=[False, True]
            ) as scope_check,
            patch.object(pc, "open_file") as open_mock
        ):
            handled, output, _ = self.run_command("Open data/test.txt")

        self.assertTrue(handled)
        self.assertEqual(scope_check.call_count, 2)
        open_mock.assert_not_called()
        self.assertIn("File and folder access is unavailable", output)

    # MOUSE AND KEYBOARD ACTIONS

    def test_mouse_movement_is_dispatched(self):
        with (
            patch.object(pc, "might_be_pc_request", return_value=True),
            patch.object(
                pc,
                "detect_pc_intent",
                return_value={
                    "action": "move_mouse",
                    "target": "",
                    "x": 500,
                    "y": 300
                }
            ),
            patch.object(
                pc, "move_mouse", return_value="Mouse moved"
            ) as move_mock
        ):
            handled, output, input_mock = self.run_command("Move the mouse")

        self.assertTrue(handled)
        move_mock.assert_called_once_with(500, 300)
        input_mock.assert_not_called()
        self.assertIn("Mouse moved", output)

    def test_mouse_click_requires_confirmation(self):
        with (
            patch.object(pc, "might_be_pc_request", return_value=True),
            patch.object(
                pc,
                "detect_pc_intent",
                return_value={
                    "action": "click_mouse",
                    "target": "Firefox",
                    "x": 500,
                    "y": 300,
                    "button": "right",
                    "clicks": 2
                }
            ),
            patch.object(
                pc, "click_mouse", return_value="Clicked"
            ) as click_mock
        ):
            handled, output, input_mock = self.run_command("Right-click Firefox")

        self.assertTrue(handled)
        input_mock.assert_called_once()
        click_mock.assert_called_once_with(
            "Firefox", 500, 300, button="right", clicks=2
        )
        self.assertIn("Coordinates: (500, 300)", output)

    def test_keyboard_input_requires_confirmation(self):
        with (
            patch.object(pc, "might_be_pc_request", return_value=True),
            patch.object(
                pc,
                "detect_pc_intent",
                return_value={
                    "action": "press_key",
                    "target": "Notepad",
                    "key": "enter"
                }
            ),
            patch.object(
                pc, "press_key", return_value="Key pressed"
            ) as key_mock
        ):
            handled, _, input_mock = self.run_command("Press Enter")

        self.assertTrue(handled)
        input_mock.assert_called_once()
        key_mock.assert_called_once_with("Notepad", "enter")

    # OCR-ASSISTED CLICKING

    def test_ocr_click_rechecks_control_after_focusing_window(self):
        preview = {
            "found": True,
            "confidence": 0.96,
            "screen_center": [400, 250]
        }
        fresh = {
            "found": True,
            "screen_center": [410, 260]
        }

        with (
            patch.object(pc, "might_be_pc_request", return_value=True),
            patch.object(
                pc,
                "detect_pc_intent",
                return_value={
                    "action": "click_text_control",
                    "target": "Notepad",
                    "control_text": "Save",
                    "occurrence": 1
                }
            ),
            patch.object(
                pc, "locate_text_control", side_effect=[preview, fresh]
            ) as locate_mock,
            patch.object(
                pc,
                "focus_window",
                return_value="Successfully focused window: Notepad"
            ) as focus_mock,
            patch.object(
                pc, "click_mouse", return_value="Clicked"
            ) as click_mock
        ):
            handled, output, input_mock = self.run_command(
                "Click Save in Notepad"
            )

        self.assertTrue(handled)
        input_mock.assert_called_once()
        self.assertEqual(locate_mock.call_count, 2)
        focus_mock.assert_called_once_with("Notepad")
        click_mock.assert_called_once_with(
            "Notepad", 410, 260, button="left", clicks=1
        )
        self.assertIn("OCR confidence: 96.00%", output)
        self.assertIn("Fresh OCR coordinates", output)

    def test_ocr_ambiguous_preview_stops_before_confirmation(self):
        with (
            patch.object(pc, "might_be_pc_request", return_value=True),
            patch.object(
                pc,
                "detect_pc_intent",
                return_value={
                    "action": "click_text_control",
                    "target": "Notepad",
                    "control_text": "Save"
                }
            ),
            patch.object(
                pc,
                "locate_text_control",
                return_value={"found": False, "ambiguous": True}
            ) as locate_mock,
            patch.object(pc, "focus_window") as focus_mock
        ):
            handled, output, input_mock = self.run_command(
                "Click Save in Notepad"
            )

        self.assertTrue(handled)
        locate_mock.assert_called_once()
        focus_mock.assert_not_called()
        input_mock.assert_not_called()
        self.assertIn("Multiple matching labels", output)

    def test_ocr_missing_preview_stops_before_confirmation(self):
        with (
            patch.object(pc, "might_be_pc_request", return_value=True),
            patch.object(
                pc,
                "detect_pc_intent",
                return_value={
                    "action": "click_text_control",
                    "target": "Notepad",
                    "control_text": "Save"
                }
            ),
            patch.object(
                pc,
                "locate_text_control",
                return_value={"found": False}
            ),
            patch.object(pc, "click_mouse") as click_mock
        ):
            handled, output, input_mock = self.run_command(
                "Click Save in Notepad"
            )

        self.assertTrue(handled)
        input_mock.assert_not_called()
        click_mock.assert_not_called()
        self.assertIn("Could not locate that text", output)

    def test_ocr_click_cancels_when_window_cannot_be_focused(self):
        preview = {
            "found": True,
            "confidence": 0.95,
            "screen_center": [400, 250]
        }

        with (
            patch.object(pc, "might_be_pc_request", return_value=True),
            patch.object(
                pc,
                "detect_pc_intent",
                return_value={
                    "action": "click_text_control",
                    "target": "Notepad",
                    "control_text": "Save"
                }
            ),
            patch.object(
                pc, "locate_text_control", return_value=preview
            ) as locate_mock,
            patch.object(
                pc, "focus_window", return_value="Window not found"
            ),
            patch.object(pc, "click_mouse") as click_mock
        ):
            handled, output, _ = self.run_command("Click Save in Notepad")

        self.assertTrue(handled)
        self.assertEqual(locate_mock.call_count, 1)
        click_mock.assert_not_called()
        self.assertIn("target could not be focused", output)


if __name__ == "__main__":
    unittest.main()
