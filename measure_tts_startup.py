import time
from src.voice_output import speak

def main():
    tests = [
        ("COLD START", "This is the first voice startup test."),
        ("WARM START", "This is the second voice startup test.")
    ]

    for label, message in tests:
        print(f"\n=== {label} ===", flush=True)

        start = time.perf_counter()
        success = speak(message)
        elapsed = time.perf_counter() - start

        print(f"{label} RESULT: {success}")
        print(f"{label} TOTAL TIME: {elapsed:.2f} seconds")

if __name__ == "__main__":
    main()
