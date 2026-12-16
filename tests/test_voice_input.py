
import unittest
from unittest.mock import patch, Mock
from types import SimpleNamespace

import numpy as np

import src.voice_input as voice_input


class FakeInputStream:

    def __init__(self, blocks=None, interrupt_after_blocks=False):
        self.blocks = list(blocks or [])
        self.interrupt_after_blocks = interrupt_after_blocks
        self.read_count = 0

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def read(self, frames):
        self.read_count += 1

        if (
            self.interrupt_after_blocks
            and not self.blocks
        ):
            raise KeyboardInterrupt

        if self.blocks:
            return self.blocks.pop(0), False

        return np.zeros((frames, 1), dtype=np.float32), False

class StopAfterCalibrationStream(FakeInputStream):

    def __init__(self, stop_event):
        super().__init__()
        self.stop_event = stop_event

    def read(self, frames):
        result = super().read(frames)

        # Ten reads calibrate the microphone.
        # Stop on the first read after calibration.
        if self.read_count >= 11:
            self.stop_event.set()

        return result

class VoiceInputTests(unittest.TestCase):

    def setUp(self):
        self.original_model = voice_input._model
        voice_input._model = None

        self.addCleanup(
            setattr,
            voice_input,
            "_model",
            self.original_model
        )

    def silent_blocks(self, count):
        return [
            np.zeros(
                (voice_input.BLOCK_SIZE, 1),
                dtype=np.float32
            )
            for _ in range(count)
        ]

    def speech_blocks(self):
        speech = np.ones(
            (voice_input.BLOCK_SIZE, 1),
            dtype=np.float32
        ) * 0.1

        return (
            self.silent_blocks(10)
            + [speech]
            + self.silent_blocks(35)
        )

    def test_voice_model_loads_only_once(self):
        mock_model = Mock()

        with patch(
            "src.voice_input.WhisperModel",
            return_value=mock_model
        ) as whisper:
            first = voice_input.load_voice_model()
            second = voice_input.load_voice_model()

        self.assertIs(first, mock_model)
        self.assertIs(second, mock_model)
        whisper.assert_called_once()

    def test_no_speech_returns_empty_text(self):
        fake_stream = FakeInputStream(
            self.silent_blocks(10)
        )

        with (
            patch("src.voice_input.load_voice_model", return_value=Mock()),
            patch(
                "src.voice_input.sd.InputStream",
                return_value=fake_stream
            ),
            patch(
                "src.voice_input.time.time",
                side_effect=[100.0, 131.0]
            )
        ):
            result = voice_input.listen_once()

        self.assertEqual(result, "")

    def test_successful_speech_transcription(self):
        fake_stream = FakeInputStream(
            self.speech_blocks()
        )

        model = Mock()

        model.transcribe.return_value = (
            [
                SimpleNamespace(text=" Open Firefox "),
                SimpleNamespace(text=" please ")
            ],
            None
        )

        with (
            patch("src.voice_input.load_voice_model", return_value=model),
            patch(
                "src.voice_input.sd.InputStream",
                return_value=fake_stream
            )
        ):
            result = voice_input.listen_once()

        self.assertEqual(result, "Open Firefox please")

        model.transcribe.assert_called_once()

    def test_empty_transcription_returns_empty_text(self):
        fake_stream = FakeInputStream(
            self.speech_blocks()
        )

        model = Mock()
        model.transcribe.return_value = ([], None)

        with (
            patch("src.voice_input.load_voice_model", return_value=model),
            patch(
                "src.voice_input.sd.InputStream",
                return_value=fake_stream
            )
        ):
            result = voice_input.listen_once()

        self.assertEqual(result, "")

    def test_microphone_error_is_handled(self):
        with (
            patch("src.voice_input.load_voice_model", return_value=Mock()),
            patch(
                "src.voice_input.sd.InputStream",
                side_effect=RuntimeError("Microphone unavailable")
            )
        ):
            result = voice_input.listen_once()

        self.assertEqual(result, "")

    def test_keyboard_interrupt_returns_empty_text(self):
        fake_stream = FakeInputStream(
            self.silent_blocks(10),
            interrupt_after_blocks=True
        )

        with (
            patch("src.voice_input.load_voice_model", return_value=Mock()),
            patch(
                "src.voice_input.sd.InputStream",
                return_value=fake_stream
            )
        ):
            result = voice_input.listen_once()

        self.assertEqual(result, "")

    def test_transcription_error_is_handled(self):
        fake_stream = FakeInputStream(
            self.speech_blocks()
        )

        model = Mock()
        model.transcribe.side_effect = RuntimeError(
            "Whisper transcription failed"
        )

        with (
            patch("src.voice_input.load_voice_model", return_value=model),
            patch(
                "src.voice_input.sd.InputStream",
                return_value=fake_stream
            )
        ):
            result = voice_input.listen_once()

        self.assertEqual(result, "")

    def test_model_loading_error_is_handled(self):
        with patch(
            "src.voice_input.load_voice_model",
            side_effect=RuntimeError("Whisper model unavailable")
        ):
            result = voice_input.listen_once()

        self.assertEqual(result, "")

    def test_interrupt_listener_microphone_error_sets_failure(self):
        stop_event = __import__("threading").Event()
        ready_event = __import__("threading").Event()
        interrupted_event = __import__("threading").Event()
        failed_event = __import__("threading").Event()

        with (
            patch("src.voice_input.load_interrupt_model", return_value=Mock()),
            patch(
                "src.voice_input.sd.InputStream",
                side_effect=RuntimeError("Microphone unavailable")
            )
        ):
            voice_input.listen_for_interrupt(
                stop_event,
                ready_event,
                interrupted_event,
                failed_event
            )

        self.assertTrue(failed_event.is_set())
        self.assertTrue(ready_event.is_set())
        self.assertFalse(interrupted_event.is_set())

    def test_interrupt_listener_starts_and_stops_cleanly(self):
        import threading

        stop_event = threading.Event()
        ready_event = threading.Event()
        interrupted_event = threading.Event()
        failed_event = threading.Event()

        fake_stream = StopAfterCalibrationStream(stop_event)

        with (
            patch("src.voice_input.load_interrupt_model", return_value=Mock()),
            patch(
                "src.voice_input.sd.InputStream",
                return_value=fake_stream
            )
        ):
            voice_input.listen_for_interrupt(
                stop_event,
                ready_event,
                interrupted_event,
                failed_event
            )

        self.assertTrue(ready_event.is_set())
        self.assertTrue(stop_event.is_set())
        self.assertFalse(failed_event.is_set())
        self.assertFalse(interrupted_event.is_set())

    def test_interrupt_listener_recognizes_stop_command(self):
        import threading

        stop_event = threading.Event()
        ready_event = threading.Event()
        interrupted_event = threading.Event()
        failed_event = threading.Event()

        speech = np.ones(
            (voice_input.BLOCK_SIZE, 1),
            dtype=np.float32
        ) * 0.1

        fake_stream = FakeInputStream(
            self.silent_blocks(10)
            + [speech]
            + self.silent_blocks(13)
        )

        model = Mock()
        model.transcribe.return_value = (
            [SimpleNamespace(text=" stop ")],
            None
        )

        with (
            patch("src.voice_input.load_interrupt_model", return_value=model),
            patch(
                "src.voice_input.sd.InputStream",
                return_value=fake_stream
            ),
            patch("src.voice_input.sd.stop"),
            patch("src.voice_input.time.monotonic", return_value=1.0)
        ):
            voice_input.listen_for_interrupt(
                stop_event,
                ready_event,
                interrupted_event,
                failed_event
            )

        self.assertTrue(ready_event.is_set())
        self.assertTrue(interrupted_event.is_set())
        self.assertTrue(stop_event.is_set())
        self.assertFalse(failed_event.is_set())
        model.transcribe.assert_called_once()

if __name__ == "__main__":
    unittest.main()
