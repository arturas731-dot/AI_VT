
import io
import json
import os
import unittest
from unittest.mock import call, patch

import numpy as np

import src.voice_output as voice_output


class FakeWorkerProcess:
    """Simulate the TTS worker's JSON and binary audio protocol."""

    def __init__(self, chunks):
        self.stdin = io.BytesIO()
        self.stdout = io.BytesIO()
        self.set_chunks(chunks)

    def set_chunks(self, chunks):
        response = bytearray()

        for chunk in chunks:
            audio = np.asarray(chunk, dtype="<f4").reshape(-1)

            response.extend(
                json.dumps({
                    "type": "chunk",
                    "n": len(audio)
                }).encode("utf-8") + b"\n"
            )
            response.extend(audio.tobytes())

        response.extend(b'{"type":"done"}\n')
        self.stdout = io.BytesIO(response)

    def poll(self):
        # The simulated worker remains alive throughout the test.
        return None

    @property
    def commands(self):
        return [
            json.loads(line)
            for line in self.stdin.getvalue().splitlines()
        ]


class FakeOutputStream:
    def __init__(self):
        self.writes = []
        self.on_write = None
        self.abort_calls = 0

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def write(self, audio):
        self.writes.append(np.asarray(audio).copy())

        if self.on_write:
            self.on_write()

    def abort(self):
        self.abort_calls += 1


class VoiceOutputTests(unittest.TestCase):

    def setUp(self):
        self.tts_environment = patch.dict(
            os.environ,
            {"AI_VT_DISABLE_TTS": "0"}
        )
        self.tts_environment.start()
        self.addCleanup(self.tts_environment.stop)

        self.original_worker = voice_output._worker
        self.original_sample_rate = voice_output._worker_sample_rate

        self.worker = FakeWorkerProcess([
            [0.1, 0.2],
            [0.3, 0.4]
        ])

        voice_output._worker = self.worker
        voice_output._worker_sample_rate = 24000

        self.addCleanup(
            setattr,
            voice_output,
            "_worker",
            self.original_worker
        )
        self.addCleanup(
            setattr,
            voice_output,
            "_worker_sample_rate",
            self.original_sample_rate
        )

        self.output_stream = FakeOutputStream()

    @staticmethod
    def mark_listener_ready(
        stop_event,
        ready_event,
        interrupted_event,
        failed_event
    ):
        ready_event.set()

    @staticmethod
    def mark_listener_failed(
        stop_event,
        ready_event,
        interrupted_event,
        failed_event
    ):
        failed_event.set()
        ready_event.set()

    def common_patches(self, listener):
        return (
            patch("src.voice_output.initialize_voice", return_value=True),
            patch("src.voice_output.start_avatar"),
            patch("src.voice_output.set_speaking"),
            patch(
                "src.voice_output.sd.OutputStream",
                return_value=self.output_stream
            ),
            patch(
                "src.voice_output.listen_for_interrupt",
                side_effect=listener
            )
        )

    def test_successful_streaming_playback(self):
        patches = self.common_patches(self.mark_listener_ready)

        with (
            patches[0],
            patches[1],
            patches[2] as set_speaking,
            patches[3],
            patches[4]
        ):
            result = voice_output.speak("Hello Jane")

        self.assertTrue(result)
        self.assertEqual(len(self.output_stream.writes), 2)

        np.testing.assert_array_equal(
            self.output_stream.writes[0],
            np.array([0.1, 0.2], dtype=np.float32)
        )
        np.testing.assert_array_equal(
            self.output_stream.writes[1],
            np.array([0.3, 0.4], dtype=np.float32)
        )

        self.assertEqual(
            self.worker.commands,
            [{"cmd": "generate", "text": "Hello Jane"}]
        )

        set_speaking.assert_has_calls([
            call(True),
            call(False)
        ])

    def test_listener_failure_does_not_prevent_speech(self):
        patches = self.common_patches(self.mark_listener_failed)

        with (
            patches[0],
            patches[1],
            patches[2],
            patches[3],
            patches[4]
        ):
            result = voice_output.speak("Jane can still speak")

        self.assertTrue(result)
        self.assertEqual(len(self.output_stream.writes), 2)

    def test_interruption_stops_remaining_audio_chunks(self):
        interrupted = {}

        def listener(
            stop_event,
            ready_event,
            interrupted_event,
            failed_event
        ):
            interrupted["event"] = interrupted_event
            ready_event.set()

        self.worker.set_chunks([
            [0.1],
            [0.2],
            [0.3]
        ])

        self.output_stream.on_write = (
            lambda: interrupted["event"].set()
            if "event" in interrupted
            else None
        )

        patches = self.common_patches(listener)

        with (
            patches[0],
            patches[1],
            patches[2],
            patches[3],
            patches[4]
        ):
            result = voice_output.speak(
                "This speech will be interrupted"
            )

        self.assertTrue(result)
        self.assertEqual(len(self.output_stream.writes), 1)
        self.assertGreater(self.output_stream.abort_calls, 0)

        self.assertIn(
            {"cmd": "stop"},
            self.worker.commands
        )

    def test_empty_audio_generation_returns_false(self):
        self.worker.set_chunks([])

        patches = self.common_patches(self.mark_listener_ready)

        with (
            patches[0],
            patches[1],
            patches[2] as set_speaking,
            patches[3],
            patches[4]
        ):
            result = voice_output.speak("Test")

        self.assertFalse(result)
        self.assertEqual(len(self.output_stream.writes), 0)
        set_speaking.assert_called_once_with(False)

    def test_empty_text_returns_false(self):
        with patch("src.voice_output.start_avatar") as start_avatar:
            result = voice_output.speak("   ")

        self.assertFalse(result)
        start_avatar.assert_not_called()

    def test_disabled_tts_returns_false(self):
        with (
            patch.dict(os.environ, {"AI_VT_DISABLE_TTS": "1"}),
            patch("src.voice_output.start_avatar") as start_avatar
        ):
            result = voice_output.speak("Hello")

        self.assertFalse(result)
        start_avatar.assert_not_called()


if __name__ == "__main__":
    unittest.main()
