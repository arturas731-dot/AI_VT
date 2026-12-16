import atexit
import json
import os
import subprocess
import sys
import threading
from pathlib import Path

import numpy as np
import sounddevice as sd

try:
    from .avatar import start_avatar, set_speaking
    from .voice_input import listen_for_interrupt
except ImportError:
    from avatar import start_avatar, set_speaking
    from voice_input import listen_for_interrupt


VOICE = "jane"
INTERRUPT_STARTUP_TIMEOUT = 30

PROJECT_DIR = Path(__file__).resolve().parent.parent
WORKER_SCRIPT = Path(__file__).with_name("tts_worker.py")

WORKER_PYTHON = Path(
    os.environ.get(
        "AI_VT_TTS_PYTHON",
        r"E:\AI_VT_envs\sac_tts314\python.exe"
    )
)

_worker = None
_worker_sample_rate = None

_worker_lock = threading.RLock()
_worker_stdin_lock = threading.Lock()
_speak_lock = threading.Lock()


def _read_message(process):
    """Read one JSON message from the worker."""
    line = process.stdout.readline()

    if not line:
        raise RuntimeError(
            f"TTS worker stopped unexpectedly (exit code {process.poll()})."
        )

    return json.loads(line.decode("utf-8"))


def _read_exact(process, size):
    """Read exactly the requested number of binary audio bytes."""
    result = bytearray()

    while len(result) < size:
        part = process.stdout.read(size - len(result))

        if not part:
            raise RuntimeError("Incomplete audio data from TTS worker.")

        result.extend(part)

    return bytes(result)


def _read_audio_chunk(process, message, sample_rate):
    """Read and decode one streamed float32 audio chunk."""
    count = message.get("n")

    if not isinstance(count, int) or count < 0:
        raise RuntimeError("Invalid audio chunk size from TTS worker.")

    if count == 0:
        return np.empty(0, dtype=np.float32)

    if count > sample_rate * 10:
        raise RuntimeError("TTS worker returned an unusually large chunk.")

    audio_bytes = _read_exact(process, count * 4)
    return np.frombuffer(audio_bytes, dtype="<f4")


def _send_command(process, command):
    """Send a JSON command to the worker."""
    if process is None or process.poll() is not None:
        raise RuntimeError("TTS worker is not running.")

    payload = json.dumps(command).encode("utf-8") + b"\n"

    with _worker_stdin_lock:
        if process.poll() is not None:
            raise RuntimeError("TTS worker has exited.")

        process.stdin.write(payload)
        process.stdin.flush()


def _terminate_worker(process=None):
    """Terminate a failed worker and clear its global reference."""
    global _worker, _worker_sample_rate

    with _worker_lock:
        if process is None:
            process = _worker

        if process is _worker:
            _worker = None
            _worker_sample_rate = None

    if process is None:
        return

    if process.poll() is None:
        process.terminate()

        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)

    for pipe in (process.stdin, process.stdout):
        if pipe is not None:
            try:
                pipe.close()
            except OSError:
                pass


def _start_worker():
    """Start the persistent Python 3.14 TTS process."""
    global _worker, _worker_sample_rate

    with _worker_lock:
        if _worker is not None and _worker.poll() is None:
            return True

        if not WORKER_PYTHON.is_file():
            raise FileNotFoundError(
                f"TTS Python environment not found: {WORKER_PYTHON}"
            )

        if not WORKER_SCRIPT.is_file():
            raise FileNotFoundError(
                f"TTS worker script not found: {WORKER_SCRIPT}"
            )

        env = os.environ.copy()
        env["PATH"] = os.pathsep.join([
            str(WORKER_PYTHON.parent),
            str(WORKER_PYTHON.parent / "Library" / "bin"),
            str(WORKER_PYTHON.parent / "DLLs"),
            env.get("PATH", "")
        ])

        creationflags = (
            getattr(subprocess, "CREATE_NO_WINDOW", 0)
            if os.name == "nt"
            else 0
        )

        process = subprocess.Popen(
            [
                str(WORKER_PYTHON),
                "-u",
                str(WORKER_SCRIPT)
            ],
            cwd=str(PROJECT_DIR),
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=None,
            bufsize=0,
            creationflags=creationflags
        )

        try:
            response = _read_message(process)

            if response.get("type") != "ready":
                raise RuntimeError("TTS worker did not report readiness.")

            _worker_sample_rate = int(response["rate"])
            _worker = process

            return True

        except Exception:
            _terminate_worker(process)
            raise


def initialize_voice():
    """Start the TTS worker if it is not already running."""
    try:
        if _start_worker():
            print("Voice loaded: Jane")
            return True

    except Exception as error:
        print(
            f"[Voice warning] Unable to initialize TTS: "
            f"{type(error).__name__}"
        )

    return False


def _drain_response(process, sample_rate):
    """Discard remaining audio until the current request finishes."""
    while True:
        message = _read_message(process)
        message_type = message.get("type")

        if message_type == "chunk":
            _read_audio_chunk(process, message, sample_rate)

        elif message_type == "done":
            return

        elif message_type == "error":
            raise RuntimeError(
                f"TTS worker error: {message.get('message', 'UnknownError')}"
            )

        else:
            raise RuntimeError("Unexpected TTS worker response.")


def speak(text):
    """Generate and play speech while monitoring microphone interruptions."""
    if os.environ.get("AI_VT_DISABLE_TTS") == "1":
        return False

    if not isinstance(text, str) or not text.strip():
        return False

    # Only one request may use the worker's audio protocol at a time.
    with _speak_lock:
        return _speak_locked(text)


def _speak_locked(text):
    listener_stop_event = threading.Event()
    interrupted_event = threading.Event()
    ready_event = threading.Event()
    failed_event = threading.Event()

    stop_sent_event = threading.Event()
    stop_send_lock = threading.Lock()

    output_stream_ref = [None]
    output_stream_lock = threading.Lock()

    monitor_thread = None
    interrupt_thread = None

    process = None
    sample_rate = None
    request_started = False
    response_complete = False

    def send_stop_once():
        with stop_send_lock:
            if stop_sent_event.is_set():
                return

            stop_sent_event.set()

        try:
            _send_command(process, {"cmd": "stop"})
        except Exception:
            pass

    def abort_playback():
        with output_stream_lock:
            stream = output_stream_ref[0]

        if stream is not None:
            try:
                stream.abort()
            except Exception:
                pass

    def watch_for_interrupt():
        while not listener_stop_event.wait(0.01):
            if interrupted_event.is_set():
                send_stop_once()
                abort_playback()
                return

        # The listener can set both events almost simultaneously.
        if interrupted_event.is_set():
            send_stop_once()
            abort_playback()

    try:
        start_avatar()

        if not initialize_voice():
            return False

        with _worker_lock:
            process = _worker
            sample_rate = _worker_sample_rate

        if process is None or sample_rate is None:
            return False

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

        interrupt_thread = threading.Thread(
            target=watch_for_interrupt,
            name="VoiceInterruptWatcher",
            daemon=True
        )
        interrupt_thread.start()

        _send_command(
            process,
            {
                "cmd": "generate",
                "text": text.strip()
            }
        )
        request_started = True

        # Read the first chunk before waiting for microphone readiness.
        message = _read_message(process)
        message_type = message.get("type")

        if message_type == "done":
            response_complete = True
            return interrupted_event.is_set()

        if message_type == "error":
            response_complete = True
            raise RuntimeError(
                f"TTS worker error: {message.get('message', 'UnknownError')}"
            )

        if message_type != "chunk":
            raise RuntimeError("Unexpected TTS worker response.")

        first_chunk = _read_audio_chunk(
            process,
            message,
            sample_rate
        )

        if not ready_event.wait(timeout=INTERRUPT_STARTUP_TIMEOUT):
            print(
                "[Voice warning] Interrupt listener did not become ready. "
                "Speaking without interruption for this response."
            )
            listener_stop_event.set()

        elif failed_event.is_set():
            print(
                "[Voice warning] Interrupt listener failed to initialize. "
                "Speaking without interruption for this response."
            )

        if interrupted_event.is_set():
            send_stop_once()
            _drain_response(process, sample_rate)
            response_complete = True
            print("[Voice] Speech interrupted.")
            return True

        set_speaking(True)

        with sd.OutputStream(
            samplerate=sample_rate,
            channels=1,
            dtype="float32"
        ) as output_stream:

            with output_stream_lock:
                output_stream_ref[0] = output_stream

            try:
                if interrupted_event.is_set():
                    send_stop_once()
                    output_stream.abort()
                else:
                    try:
                        output_stream.write(first_chunk)
                    except Exception:
                        if not interrupted_event.is_set():
                            raise

                        send_stop_once()
                        output_stream.abort()

                while True:
                    message = _read_message(process)
                    message_type = message.get("type")

                    if message_type == "chunk":
                        samples = _read_audio_chunk(
                            process,
                            message,
                            sample_rate
                        )

                        if interrupted_event.is_set():
                            send_stop_once()
                            output_stream.abort()
                            continue

                        try:
                            output_stream.write(samples)
                        except Exception:
                            if not interrupted_event.is_set():
                                raise

                            send_stop_once()
                            output_stream.abort()

                        if interrupted_event.is_set():
                            send_stop_once()
                            output_stream.abort()

                    elif message_type == "done":
                        response_complete = True
                        break

                    elif message_type == "error":
                        response_complete = True
                        raise RuntimeError(
                            f"TTS worker error: "
                            f"{message.get('message', 'UnknownError')}"
                        )

                    else:
                        raise RuntimeError(
                            "Unexpected TTS worker response."
                        )

            finally:
                with output_stream_lock:
                    output_stream_ref[0] = None

        if interrupted_event.is_set():
            print("[Voice] Speech interrupted.")

        return True

    except Exception as error:
        if interrupted_event.is_set():
            send_stop_once()

            if request_started and not response_complete:
                try:
                    _drain_response(process, sample_rate)
                    response_complete = True
                except Exception:
                    _terminate_worker(process)

            print("[Voice] Speech interrupted.")
            return True

        print(
            f"[Voice warning] Speech failed: {type(error).__name__}"
        )

        if request_started and not response_complete:
            _terminate_worker(process)

        return False

    finally:
        listener_stop_event.set()

        if request_started and not response_complete:
            send_stop_once()
            _terminate_worker(process)

        if monitor_thread is not None:
            monitor_thread.join(timeout=1)

        if interrupt_thread is not None:
            interrupt_thread.join(timeout=1)

        try:
            set_speaking(False)
        except Exception:
            pass


def shutdown_voice_worker():
    """Ask the persistent TTS process to exit cleanly."""
    global _worker, _worker_sample_rate

    with _worker_lock:
        process = _worker
        _worker = None
        _worker_sample_rate = None

    if process is None:
        return

    try:
        if process.poll() is None:
            _send_command(process, {"cmd": "shutdown"})

            response = _read_message(process)

            if response.get("type") != "closed":
                raise RuntimeError("Unexpected TTS shutdown response.")

            process.wait(timeout=10)

    except Exception:
        if process.poll() is None:
            process.terminate()

            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)

    finally:
        for pipe in (process.stdin, process.stdout):
            if pipe is not None:
                try:
                    pipe.close()
                except OSError:
                    pass


atexit.register(shutdown_voice_worker)