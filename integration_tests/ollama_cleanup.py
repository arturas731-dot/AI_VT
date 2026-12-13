"""Clean up the shared Ollama HTTP client after integration tests."""

import atexit
import ollama


def close_ollama_client():
    """Close the shared Ollama HTTP client at process shutdown."""

    client = getattr(ollama, "_client", None)

    if client is not None:
        close = getattr(client, "close", None)

        if callable(close):
            close()


atexit.register(close_ollama_client)