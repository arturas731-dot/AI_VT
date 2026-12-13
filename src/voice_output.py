import os
import sounddevice as sd
import threading
from pocket_tts import TTSModel

try:
    from .avatar import start_avatar, set_speaking
    from .voice_input import listen_for_interrupt
except ImportError:
    from avatar import start_avatar, set_speaking
    from voice_input import listen_for_interrupt


VOICE = "jane"
INTERRUPT_STARTUP_TIMEOUT = 30

_model = None
_voice_state = None


def initialize_voice():
    """Load Pocket TTS and the selected voice."""
    global _model, _voice_state

    if _model is None:
        print("Loading Pocket TTS...")
        _model = TTSModel.load_model()
        _voice_state = _model.get_state_for_audio_prompt(VOICE)
        print(f"Voice loaded: {VOICE.capitalize()}")

    return True


def speak(text):
    """Stream generated speech while monitoring for interruptions."""

    if os.environ.get("AI_VT_DISABLE_TTS") == "1":
        return False

    if not isinstance(text, str) or not text.strip():
        return False

    listener_stop_event = threading.Event()
    generation_stop_event = threading.Event()
    ready_event = threading.Event()
    interrupted_event = threading.Event()
    failed_event = threading.Event()

    monitor_thread = None
    audio_chunks = None

    try:
        # Ensure the avatar window is running.
        start_avatar()

        initialize_voice()

        # Start microphone monitoring in parallel with audio generation.
        monitor_thread = threading.Thread(
            target=listen_for_interrupt,
            args=(
                listener_stop_event,
                ready_event,
                interrupted_event,
                failed_event
            ),
            name="VoiceInterruptListener",
            daemon=True
        )

        monitor_thread.start()

        # Start streaming audio generation.
        audio_chunks = _model.generate_audio_stream(
            _voice_state,
            text.strip(),
            stop=generation_stop_event
        )

        # Generate the first chunk while the microphone initializes.
        first_chunk = next(audio_chunks, None)

        if first_chunk is None:
            print("[Voice warning] No audio was generated.")
            return False

        # Wait until the interruption listener is ready.
        if not ready_event.wait(timeout=INTERRUPT_STARTUP_TIMEOUT):
            print(
                "[Voice warning] Interrupt listener startup timed out. "
                "Speaking without interruption for this response."
            )
            listener_stop_event.set()

        elif failed_event.is_set():
            print(
                "[Voice warning] Interrupt listener failed to initialize. "
                "Speaking without interruption for this response."
            )

        if interrupted_event.is_set():
            generation_stop_event.set()
            print("[Voice] Speech interrupted.")
            return True

        set_speaking(True)

        # Play each audio chunk as soon as it becomes available.
        with sd.OutputStream(
            samplerate=_model.sample_rate,
            channels=1,
            dtype="float32"
        ) as output_stream:

            output_stream.write(
                first_chunk.detach().cpu().numpy()
            )

            for chunk in audio_chunks:

                if interrupted_event.is_set():
                    generation_stop_event.set()
                    break

                output_stream.write(
                    chunk.detach().cpu().numpy()
                )

        if interrupted_event.is_set():
            print("[Voice] Speech interrupted.")

        return True

    except Exception as error:
        print(f"Voice output error: {error}")
        return False

    finally:
        listener_stop_event.set()
        generation_stop_event.set()

        if audio_chunks is not None:
            close_stream = getattr(audio_chunks, "close", None)

            if close_stream is not None:
                close_stream()

        if monitor_thread is not None:
            monitor_thread.join(timeout=1)

        set_speaking(False)