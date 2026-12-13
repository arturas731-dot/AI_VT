import os
import unittest
from unittest.mock import call, patch

import src.voice_output as voice_output


class FakeAudioChunk:

    def __init__(self, values):
        self.values = values

    def detach(self):
        return self

    def cpu(self):
        return self

    def numpy(self):
        return self.values


class FakeModel:

    def __init__(self, chunks):
        self.sample_rate = 24000
        self.chunks = chunks
        self.calls = []

    def generate_audio_stream(self, state, text, stop):
        self.calls.append((state, text, stop))
        return iter(self.chunks)


class FakeOutputStream:

    def __init__(self):
        self.writes = []
        self.on_write = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def write(self, audio):
        self.writes.append(audio)

        if self.on_write:
            self.on_write()


class VoiceOutputTests(unittest.TestCase):

    def setUp(self):
        self.tts_environment = patch.dict(
            os.environ,
            {"AI_VT_DISABLE_TTS": "0"}
        )
        self.tts_environment.start()
        self.addCleanup(self.tts_environment.stop)
        self.original_model = voice_output._model
        self.original_voice_state = voice_output._voice_state

        self.model = FakeModel([
            FakeAudioChunk([0.1, 0.2]),
            FakeAudioChunk([0.3, 0.4])
        ])

        self.output_stream = FakeOutputStream()

        voice_output._model = self.model
        voice_output._voice_state = object()

        self.addCleanup(
            setattr, voice_output, "_model", self.original_model
        )
        self.addCleanup(
            setattr, voice_output, "_voice_state",
            self.original_voice_state
        )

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
            patch("src.voice_output.initialize_voice"),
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
        self.assertEqual(self.model.calls[0][1], "Hello Jane")
        self.assertTrue(self.model.calls[0][2].is_set())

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

        self.output_stream.on_write = (
            lambda: interrupted["event"].set()
            if "event" in interrupted
            else None
        )

        self.model.chunks = [
            FakeAudioChunk([0.1]),
            FakeAudioChunk([0.2]),
            FakeAudioChunk([0.3])
        ]

        patches = self.common_patches(listener)

        with (
            patches[0],
            patches[1],
            patches[2],
            patches[3],
            patches[4]
        ):
            result = voice_output.speak("This speech will be interrupted")

        self.assertTrue(result)
        self.assertEqual(len(self.output_stream.writes), 1)
        self.assertTrue(self.model.calls[0][2].is_set())

    def test_empty_audio_generation_returns_false(self):
        self.model.chunks = []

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