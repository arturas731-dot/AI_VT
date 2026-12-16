
import contextlib
import json
import queue
import sys
import threading

import numpy as np
from pocket_tts import TTSModel


# Keep the binary protocol separate from diagnostic output.
protocol = sys.stdout.buffer

commands = queue.Queue()
send_lock = threading.Lock()
state_lock = threading.Lock()
active_stop_event = None
shutdown_requested = threading.Event()


def send_message(message, audio_bytes=None):
    """Send one JSON header, optionally followed by binary audio."""
    header = json.dumps(message).encode("utf-8") + b"\n"

    with send_lock:
        protocol.write(header)

        if audio_bytes:
            protocol.write(audio_bytes)

        protocol.flush()

def request_shutdown():
    """Stop active speech and discard queued requests before exiting."""
    shutdown_requested.set()

    with state_lock:
        if active_stop_event is not None:
            active_stop_event.set()

    # Do not process queued speech after shutdown is requested.
    while True:
        try:
            commands.get_nowait()
        except queue.Empty:
            break

    commands.put(None)

def read_commands():
    """Receive commands while the TTS model is generating audio."""
    for line in sys.stdin.buffer:
        try:
            command = json.loads(line)
        except (json.JSONDecodeError, UnicodeDecodeError):
            continue

        cmd = command.get("cmd")

        if cmd == "stop":
            with state_lock:
                if active_stop_event is not None:
                    active_stop_event.set()

        elif cmd == "generate":
            if not shutdown_requested.is_set():
                commands.put(command)

        elif cmd == "shutdown":
            request_shutdown()
            return

    # Also shut down cleanly if the parent closes its input pipe.
    request_shutdown()


def main():
    global active_stop_event

    with contextlib.redirect_stdout(sys.stderr):
        model = TTSModel.load_model()
        voice = model.get_state_for_audio_prompt("jane")

    send_message({
        "type": "ready",
        "rate": model.sample_rate
    })

    threading.Thread(
        target=read_commands,
        name="TTSCommandReader",
        daemon=True
    ).start()

    while True:
        request = commands.get()

        if request is None:
            send_message({"type": "closed"})
            break

        if shutdown_requested.is_set():
            send_message({"type": "done"})
            continue

        text = request.get("text", "")

        if not isinstance(text, str) or not text.strip():
            send_message({"type": "done"})
            continue

        stop_event = threading.Event()

        with state_lock:
            active_stop_event = stop_event

            if shutdown_requested.is_set():
                stop_event.set()

        try:
            with contextlib.redirect_stdout(sys.stderr):
                stream = model.generate_audio_stream(
                    voice,
                    text.strip(),
                    stop=stop_event
                )

                for chunk in stream:
                    if stop_event.is_set():
                        break

                    samples = np.asarray(
                        chunk.detach().cpu().numpy(),
                        dtype="<f4"
                    ).reshape(-1)

                    send_message(
                        {
                            "type": "chunk",
                            "n": len(samples)
                        },
                        samples.tobytes()
                    )

                close_stream = getattr(stream, "close", None)
                if close_stream is not None:
                    close_stream()

            send_message({"type": "done"})

        except Exception as error:
            send_message({
                "type": "error",
                "message": type(error).__name__
            })

        finally:
            with state_lock:
                active_stop_event = None


if __name__ == "__main__":
    main()
