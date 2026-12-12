"""Unit tests for screenshot capture, vision localization and OCR.

These tests mock desktop/window APIs, screenshots, OCR and Ollama. They never
click, type into, or otherwise interact with the real desktop.
"""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from src import screen_vision


class FakeImage:
    """Small in-memory image double with PIL-compatible operations."""

    def __init__(self, size=(1920, 1080)):
        self.size = size
        self.width, self.height = size
        self.closed = False
        self.crop_box = None
        self.crop_image = None
        self.saved_paths = []

    def save(self, path):
        path = Path(path)
        path.write_bytes(b"fake image data")
        self.saved_paths.append(path)

    def crop(self, box):
        self.crop_box = box
        left, top, right, bottom = box
        self.crop_image = FakeImage((right - left, bottom - top))
        return self.crop_image

    def close(self):
        self.closed = True


def make_window(title="Task Manager", bounds=(100, 200, 500, 600),
                visible=True):
    left, top, right, bottom = bounds
    window = Mock()
    window.is_visible.return_value = visible
    window.window_text.return_value = title
    window.rectangle.return_value = SimpleNamespace(
        left=left, top=top, right=right, bottom=bottom
    )
    return window


class ScreenVisionTests(unittest.TestCase):

    def setUp(self):
        self.screenshot = FakeImage()
        self.screenshot_patch = patch.object(
            screen_vision.pyautogui,
            "screenshot",
            return_value=self.screenshot
        )
        self.size_patch = patch.object(
            screen_vision.pyautogui,
            "size",
            return_value=(1920, 1080)
        )
        self.screenshot_patch.start()
        self.size_patch.start()
        self.addCleanup(self.screenshot_patch.stop)
        self.addCleanup(self.size_patch.stop)

        self.temp_paths = []
        self.real_named_temporary_file = tempfile.NamedTemporaryFile

    def track_temporary_files(self):
        def create_temp_file(*args, **kwargs):
            handle = self.real_named_temporary_file(*args, **kwargs)
            self.temp_paths.append(Path(handle.name))
            return handle

        patcher = patch.object(
            screen_vision.tempfile,
            "NamedTemporaryFile",
            side_effect=create_temp_file
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def configure_windows(self, windows):
        desktop = Mock()
        desktop.windows.return_value = windows
        patcher = patch("pywinauto.Desktop", return_value=desktop)
        patcher.start()
        self.addCleanup(patcher.stop)
        return desktop

    def configure_ocr(self, entries):
        engine = Mock(return_value=entries)
        patcher = patch.object(
            screen_vision, "get_ocr_engine", return_value=engine
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        return engine

    @staticmethod
    def ocr_result(texts, boxes, scores):
        return SimpleNamespace(txts=texts, boxes=boxes, scores=scores)

    # Primary screenshot capture

    def test_capture_primary_screen_returns_matching_screenshot(self):
        result = screen_vision.capture_primary_screen()

        self.assertIs(result, self.screenshot)
        self.assertFalse(self.screenshot.closed)

    def test_capture_primary_screen_rejects_dimension_mismatch(self):
        mismatched = FakeImage((1280, 720))
        with patch.object(
            screen_vision.pyautogui,
            "screenshot",
            return_value=mismatched
        ):
            result = screen_vision.capture_primary_screen()

        self.assertIsNone(result)
        self.assertTrue(
            mismatched.closed,
            "A rejected screenshot must be closed to release image resources."
        )

    def test_capture_primary_screen_handles_capture_exception(self):
        with patch.object(
            screen_vision.pyautogui,
            "screenshot",
            side_effect=RuntimeError("capture unavailable")
        ):
            result = screen_vision.capture_primary_screen()

        self.assertIsNone(result)

    # General screen analysis

    def test_analyze_screen_rejects_invalid_questions(self):
        invalid_questions = [None, "", "   ", "x" * 2001]

        for question in invalid_questions:
            with self.subTest(question_type=type(question).__name__):
                result = screen_vision.analyze_screen(question)
                self.assertTrue(result.startswith("Error:"))

    def test_analyze_screen_handles_capture_failure(self):
        with patch.object(
            screen_vision,
            "capture_primary_screen",
            return_value=None
        ):
            result = screen_vision.analyze_screen("Describe the screen")

        self.assertIn("Could not capture", result)

    def test_analyze_screen_returns_model_response_and_cleans_up(self):
        self.track_temporary_files()
        response = {"message": {"content": "  A settings window is open.  "}}

        with patch.object(
            screen_vision.ollama,
            "chat",
            return_value=response
        ) as chat:
            result = screen_vision.analyze_screen("What is on screen?")

        self.assertEqual(result, "A settings window is open.")
        chat.assert_called_once()
        self.assertEqual(chat.call_args.kwargs["model"], screen_vision.VISION_MODEL)
        self.assertTrue(self.screenshot.closed)
        self.assertEqual(len(self.temp_paths), 1)
        self.assertFalse(self.temp_paths[0].exists())

    def test_analyze_screen_rejects_empty_model_response(self):
        with patch.object(
            screen_vision.ollama,
            "chat",
            return_value={"message": {"content": "  "}}
        ):
            result = screen_vision.analyze_screen("Describe the screen")

        self.assertIn("empty response", result)
        self.assertTrue(self.screenshot.closed)

    def test_analyze_screen_handles_model_exception_and_cleans_up(self):
        self.track_temporary_files()

        with patch.object(
            screen_vision.ollama,
            "chat",
            side_effect=RuntimeError("Ollama unavailable")
        ):
            result = screen_vision.analyze_screen("Describe the screen")

        self.assertIn("Ollama unavailable", result)
        self.assertTrue(self.screenshot.closed)
        self.assertEqual(len(self.temp_paths), 1)
        self.assertFalse(self.temp_paths[0].exists())

    # Gemma-based control localization

    def test_locate_control_validates_arguments(self):
        self.assertIn(
            "window title",
            screen_vision.locate_control("", "Save")["error"]
        )
        self.assertIn(
            "control description",
            screen_vision.locate_control("Task Manager", "")["error"]
        )
        self.assertIn(
            "too long",
            screen_vision.locate_control("Task Manager", "x" * 201)["error"]
        )

    def test_locate_control_rejects_missing_window(self):
        self.configure_windows([])
        result = screen_vision.locate_control("Task Manager", "Performance")

        self.assertEqual(result["matches"], 0)
        self.assertIn("not found or ambiguous", result["error"])

    def test_locate_control_rejects_ambiguous_window(self):
        self.configure_windows([
            make_window(),
            make_window()
        ])
        result = screen_vision.locate_control("Task Manager", "Performance")

        self.assertEqual(result["matches"], 2)

    def test_locate_control_rejects_window_outside_primary_monitor(self):
        self.configure_windows([
            make_window(bounds=(-10, 20, 200, 300))
        ])
        result = screen_vision.locate_control("Task Manager", "Performance")

        self.assertIn("outside the primary monitor", result["error"])

    def test_locate_control_handles_screenshot_failure(self):
        self.configure_windows([make_window()])
        with patch.object(
            screen_vision,
            "capture_primary_screen",
            return_value=None
        ):
            result = screen_vision.locate_control(
                "Task Manager", "Performance"
            )

        self.assertIn("Could not capture", result["error"])

    def test_locate_control_converts_crop_coordinates_to_screen_coordinates(self):
        self.configure_windows([make_window()])
        self.track_temporary_files()

        content = (
            '```json\n'
            '{"label":"Performance","bounding_box":[10,20,110,120],'
            '"confidence":0.93}\n'
            '```'
        )

        with patch.object(
            screen_vision.ollama,
            "chat",
            return_value={"message": {"content": content}}
        ):
            result = screen_vision.locate_control(
                "Task Manager", "Performance"
            )

        self.assertTrue(result["found"])
        self.assertEqual(result["relative_bounding_box"], [10, 20, 110, 120])
        self.assertEqual(result["screen_bounding_box"], [110, 220, 210, 320])
        self.assertEqual(result["screen_center"], [160, 270])
        self.assertEqual(result["crop_size"], [400, 400])
        self.assertEqual(result["confidence"], 0.93)
        self.assertFalse(result["verified"])
        self.assertTrue(self.screenshot.closed)
        self.assertTrue(self.screenshot.crop_image.closed)
        self.assertEqual(len(self.temp_paths), 1)
        self.assertFalse(self.temp_paths[0].exists())

    def test_locate_control_reports_control_not_found(self):
        self.configure_windows([make_window()])

        with patch.object(
            screen_vision.ollama,
            "chat",
            return_value={
                "message": {
                    "content": '{"label":"Missing","bounding_box":null}'
                }
            }
        ):
            result = screen_vision.locate_control(
                "Task Manager", "Missing"
            )

        self.assertFalse(result["found"])
        self.assertEqual(result["label"], "Missing")
        self.assertTrue(self.screenshot.closed)
        self.assertTrue(self.screenshot.crop_image.closed)

    def test_locate_control_rejects_invalid_json(self):
        self.configure_windows([make_window()])

        with patch.object(
            screen_vision.ollama,
            "chat",
            return_value={"message": {"content": "not valid json"}}
        ):
            result = screen_vision.locate_control(
                "Task Manager", "Performance"
            )

        self.assertIn("Invalid JSON", result["error"])

    def test_locate_control_rejects_multiple_json_results(self):
        self.configure_windows([make_window()])

        with patch.object(
            screen_vision.ollama,
            "chat",
            return_value={
                "message": {
                    "content": (
                        '[{"bounding_box":[1,1,10,10]},'
                        '{"bounding_box":[2,2,20,20]}]'
                    )
                }
            }
        ):
            result = screen_vision.locate_control(
                "Task Manager", "Performance"
            )

        self.assertIn("exactly one", result["error"])

    def test_locate_control_rejects_invalid_bounding_box_values(self):
        self.configure_windows([make_window()])
        invalid_boxes = [
            [1, 2, 3],
            [True, 2, 30, 40],
            [1, 2, float("nan"), 40],
            ["1", 2, 30, 40],
            [20, 20, 10, 30],
            [-1, 2, 30, 40],
            [1, 2, 500, 40],
        ]

        for bbox in invalid_boxes:
            with self.subTest(bbox=bbox):
                with patch.object(
                    screen_vision.ollama,
                    "chat",
                    return_value={
                        "message": {
                            "content": (
                                '{"bounding_box":'
                                + __import__("json").dumps(
                                    bbox,
                                    allow_nan=True
                                )
                                + '}'
                            )
                        }
                    }
                ):
                    result = screen_vision.locate_control(
                        "Task Manager", "Performance"
                    )

                self.assertIn("error", result)

    def test_locate_control_normalizes_invalid_confidence_to_none(self):
        self.configure_windows([make_window()])

        with patch.object(
            screen_vision.ollama,
            "chat",
            return_value={
                "message": {
                    "content": (
                        '{"bounding_box":[10,10,50,50],'
                        '"confidence":true}'
                    )
                }
            }
        ):
            result = screen_vision.locate_control(
                "Task Manager", "Performance"
            )

        self.assertTrue(result["found"])
        self.assertIsNone(result["confidence"])

    # RapidOCR control localization

    def test_locate_text_control_validates_arguments(self):
        invalid_calls = [
            ("", "Save", None, 0.75),
            ("Task Manager", "", None, 0.75),
            ("Task Manager", "x" * 201, None, 0.75),
            ("Task Manager", "Save", True, 0.75),
            ("Task Manager", "Save", 0, 0.75),
            ("Task Manager", "Save", 11, 0.75),
            ("Task Manager", "Save", None, -0.1),
            ("Task Manager", "Save", None, 1.1),
            ("Task Manager", "Save", None, True),
        ]

        for args in invalid_calls:
            with self.subTest(args=args):
                result = screen_vision.locate_text_control(*args)
                self.assertIn("error", result)

    def test_locate_text_control_rejects_missing_or_ambiguous_window(self):
        self.configure_windows([])
        result = screen_vision.locate_text_control(
            "Task Manager", "Performance"
        )
        self.assertEqual(result["matches"], 0)

        self.configure_windows([make_window(), make_window()])
        result = screen_vision.locate_text_control(
            "Task Manager", "Performance"
        )
        self.assertEqual(result["matches"], 2)

    def test_locate_text_control_rejects_window_outside_primary_monitor(self):
        self.configure_windows([
            make_window(bounds=(0, 0, 2000, 300))
        ])
        result = screen_vision.locate_text_control(
            "Task Manager", "Performance"
        )
        self.assertIn("outside primary monitor", result["error"])

    def test_locate_text_control_handles_screenshot_failure(self):
        self.configure_windows([make_window()])
        with patch.object(
            screen_vision,
            "capture_primary_screen",
            return_value=None
        ):
            result = screen_vision.locate_text_control(
                "Task Manager", "Performance"
            )

        self.assertIn("Screenshot capture failed", result["error"])

    def test_locate_text_control_handles_empty_ocr_result(self):
        self.configure_windows([make_window()])
        self.configure_ocr(None)

        result = screen_vision.locate_text_control(
            "Task Manager", "Performance"
        )

        self.assertIn("no usable results", result["error"])
        self.assertTrue(self.screenshot.closed)
        self.assertTrue(self.screenshot.crop_image.closed)

    def test_locate_text_control_ignores_low_confidence_and_nonmatching_text(self):
        self.configure_windows([make_window()])
        entries = self.ocr_result(
            ["Performance", "Other"],
            [
                [(10, 10), (50, 10), (50, 30), (10, 30)],
                [(10, 40), (50, 40), (50, 60), (10, 60)],
            ],
            [0.50, 0.99]
        )
        self.configure_ocr(entries)

        result = screen_vision.locate_text_control(
            "Task Manager", "Performance"
        )

        self.assertFalse(result["found"])
        self.assertEqual(result["occurrences_found"], 0)

    def test_locate_text_control_returns_screen_coordinates(self):
        self.configure_windows([make_window()])
        self.track_temporary_files()

        entries = self.ocr_result(
            ["Performance"],
            [[(20, 30), (80, 30), (80, 50), (20, 50)]],
            [0.99]
        )
        engine = self.configure_ocr(entries)

        result = screen_vision.locate_text_control(
            "Task Manager", "performance"
        )

        self.assertTrue(result["found"])
        self.assertEqual(result["method"], "RapidOCR")
        self.assertEqual(result["relative_bounding_box"], [20, 30, 80, 50])
        self.assertEqual(result["screen_bounding_box"], [120, 230, 180, 250])
        self.assertEqual(result["screen_center"], [150, 240])
        self.assertEqual(result["confidence"], 0.99)
        self.assertEqual(result["occurrence"], 1)
        engine.assert_called_once()
        self.assertTrue(self.screenshot.closed)
        self.assertTrue(self.screenshot.crop_image.closed)
        self.assertEqual(len(self.temp_paths), 1)
        self.assertFalse(self.temp_paths[0].exists())

    def test_locate_text_control_reports_duplicate_labels_as_ambiguous(self):
        self.configure_windows([make_window()])
        entries = self.ocr_result(
            ["Performance", "Performance"],
            [
                [(20, 80), (80, 80), (80, 100), (20, 100)],
                [(20, 20), (80, 20), (80, 40), (20, 40)],
            ],
            [0.99, 0.98]
        )
        self.configure_ocr(entries)

        result = screen_vision.locate_text_control(
            "Task Manager", "Performance"
        )

        self.assertFalse(result["found"])
        self.assertTrue(result["ambiguous"])
        self.assertEqual(result["occurrences_found"], 2)
        self.assertEqual(
            result["matches"][0]["relative_bounding_box"],
            [20, 20, 80, 40]
        )

    def test_locate_text_control_selects_requested_occurrence(self):
        self.configure_windows([make_window()])
        entries = self.ocr_result(
            ["Performance", "Performance"],
            [
                [(20, 80), (80, 80), (80, 100), (20, 100)],
                [(20, 20), (80, 20), (80, 40), (20, 40)],
            ],
            [0.99, 0.98]
        )
        self.configure_ocr(entries)

        result = screen_vision.locate_text_control(
            "Task Manager", "Performance", occurrence=2
        )

        self.assertTrue(result["found"])
        self.assertEqual(result["occurrence"], 2)
        self.assertEqual(
            result["relative_bounding_box"],
            [20, 80, 80, 100]
        )

    def test_locate_text_control_rejects_unavailable_occurrence(self):
        self.configure_windows([make_window()])
        entries = self.ocr_result(
            ["Performance"],
            [[(20, 20), (80, 20), (80, 40), (20, 40)]],
            [0.99]
        )
        self.configure_ocr(entries)

        result = screen_vision.locate_text_control(
            "Task Manager", "Performance", occurrence=2
        )

        self.assertFalse(result["found"])
        self.assertEqual(result["occurrences_found"], 1)
        self.assertEqual(result["requested_occurrence"], 2)

    def test_locate_text_control_ignores_malformed_boxes(self):
        self.configure_windows([make_window()])
        entries = self.ocr_result(
            ["Performance", "Performance"],
            [
                [(20, 20), (80, 20), (80, 40)],  # Wrong number of points.
                [(20, 20), (80, 20), (80, 40), (20, 40)],
            ],
            [0.99, 0.99]
        )
        self.configure_ocr(entries)

        result = screen_vision.locate_text_control(
            "Task Manager", "Performance"
        )

        self.assertTrue(result["found"])
        self.assertEqual(result["occurrences_found"], 1)


if __name__ == "__main__":
    unittest.main()
