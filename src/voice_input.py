
import sounddevice as sd
import numpy as np
from faster_whisper import WhisperModel
import time
from pathlib import Path

MODEL_SIZE = "small.en"
PROJECT_DIR = Path(__file__).resolve().parent.parent
MODEL_PATH = str(PROJECT_DIR / "models" / "whisper")

MICROPHONE_ID = 1
SAMPLE_RATE = 16000
MAX_LISTEN_SECONDS = 30
SILENCE_SECONDS = 2.0
BLOCK_SIZE = 1024
PRE_ROLL_BLOCKS = 5

_model = None


def load_voice_model():
    global _model

    if _model is None:
        print("AI: Loading Whisper speech recognition...")
        _model = WhisperModel(
            MODEL_SIZE,
            device="cpu",
            compute_type="int8",
            download_root=MODEL_PATH
        )

    return _model



def listen_once():
    print("AI: Listening... Speak now.")

    try:
        model = load_voice_model()

        print("AI: Waiting for speech...")

        recorded_blocks = []
        pre_roll = []

        speech_started = False
        silence_duration = 0

        with sd.InputStream(
            samplerate=SAMPLE_RATE,
            channels=1,
            dtype="float32",
            device=MICROPHONE_ID,
            blocksize=BLOCK_SIZE
        ) as stream:

            print("AI: Calibrating microphone... Please stay quiet.")

            noise_levels = []

            for _ in range(10):
                block, overflowed = stream.read(BLOCK_SIZE)

                if overflowed:
                    print("AI: Microphone input overflow during calibration.")

                volume = float(np.sqrt(np.mean(block ** 2)))
                noise_levels.append(volume)

            noise_floor = float(np.median(noise_levels))
            adaptive_threshold = max(noise_floor * 3.0, 0.003)

            print("AI: Microphone ready.")

            start_time = time.time()

            while time.time() - start_time < MAX_LISTEN_SECONDS:

                block, overflowed = stream.read(BLOCK_SIZE)
                if overflowed:
                    print("AI: Microphone input overflow during recording.")

                block = block.copy()

                volume = float(np.sqrt(np.mean(block ** 2)))

                if not speech_started:

                    pre_roll.append(block)

                    if len(pre_roll) > PRE_ROLL_BLOCKS:
                        pre_roll.pop(0)

                    if volume >= adaptive_threshold:

                        speech_started = True
                        recorded_blocks.extend(pre_roll)

                        print("AI: Speech detected.")

                else:

                    recorded_blocks.append(block)

                    if volume < adaptive_threshold:
                        silence_duration += BLOCK_SIZE / SAMPLE_RATE
                    else:
                        silence_duration = 0

                    if silence_duration >= SILENCE_SECONDS:
                        break
            else:
                if speech_started:
                    print("AI: Maximum recording time reached.")

        if not speech_started:
            print("AI: No speech detected.")
            return ""

        audio = np.concatenate(recorded_blocks, axis=0).squeeze()

        print("AI: Recognizing speech...")

        segments, info = model.transcribe(
            audio,
            language="en",
            beam_size=5,
            vad_filter=True
        )

        text = " ".join(
            segment.text.strip()
            for segment in segments
        ).strip()

        if text:
            print("You (voice):", text)
            return text

        print("AI: No speech recognized.")
        return ""

    except KeyboardInterrupt:
        print("\nAI: Voice input cancelled.")
        return ""

    except Exception as error:
        print(f"AI: Voice input error: {error}")
        return ""
