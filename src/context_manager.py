"""Token-budget-aware conversation context management."""

import math
import math
import json
from pathlib import Path

DEFAULT_CHARS_PER_TOKEN = 3.0
DEFAULT_MESSAGE_OVERHEAD = 8

TRUNCATION_MARKER = (
    "[Earlier content omitted to fit the model context budget.]\n"
)

TOKEN_CALIBRATION_PATH = (
    Path(__file__).resolve().parent.parent
    / "config"
    / "token_calibration.json"
)

TOKEN_CALIBRATION_SAFETY_FACTOR = 0.90
TOKEN_CALIBRATION_SMOOTHING = 0.35

MIN_CHARS_PER_TOKEN = 2.0
MAX_CHARS_PER_TOKEN = 8.0


def estimate_tokens(text, chars_per_token=DEFAULT_CHARS_PER_TOKEN):
    """Estimate token usage conservatively from character count."""

    if not isinstance(text, str):
        raise TypeError("Text must be a string.")

    if (
        not isinstance(chars_per_token, (int, float))
        or isinstance(chars_per_token, bool)
        or chars_per_token <= 0
    ):
        raise ValueError("chars_per_token must be positive.")

    return math.ceil(len(text) / chars_per_token)


def estimate_message_tokens(
    message,
    chars_per_token=DEFAULT_CHARS_PER_TOKEN,
    message_overhead=DEFAULT_MESSAGE_OVERHEAD
):
    """Estimate message content and formatting overhead."""

    if not isinstance(message, dict):
        raise TypeError("Each message must be a dictionary.")

    content = message.get("content")

    if not isinstance(content, str):
        raise ValueError("Message content must be a string.")

    return (
        estimate_tokens(content, chars_per_token)
        + message_overhead
    )

def load_token_calibration(model_name, fallback):
    """Load the saved token calibration for a model."""

    if not isinstance(model_name, str) or not model_name.strip():
        return fallback

    try:
        data = json.loads(
            TOKEN_CALIBRATION_PATH.read_text(encoding="utf-8")
        )

        value = data.get(model_name, {}).get("chars_per_token")

        if (
            isinstance(value, (int, float))
            and not isinstance(value, bool)
            and MIN_CHARS_PER_TOKEN <= value <= MAX_CHARS_PER_TOKEN
        ):
            return float(value)

    except (OSError, ValueError, TypeError):
        pass

    return float(fallback)


def update_token_calibration(
    messages,
    actual_prompt_tokens,
    model_name,
    current_chars_per_token
):
    """Calibrate the estimator using Ollama's actual prompt token count."""

    if not isinstance(messages, list):
        return current_chars_per_token

    if (
        isinstance(actual_prompt_tokens, bool)
        or not isinstance(actual_prompt_tokens, int)
        or actual_prompt_tokens <= 0
    ):
        return current_chars_per_token

    estimated_tokens = sum(
        estimate_message_tokens(
            message,
            chars_per_token=current_chars_per_token
        )
        for message in messages
    )

    if estimated_tokens <= 0:
        return current_chars_per_token

    # Calculate the observed ratio and retain a conservative margin.
    observed_chars_per_token = (
        current_chars_per_token
        * estimated_tokens
        / actual_prompt_tokens
    )

    target = (
        observed_chars_per_token
        * TOKEN_CALIBRATION_SAFETY_FACTOR
    )

    target = max(
        MIN_CHARS_PER_TOKEN,
        min(MAX_CHARS_PER_TOKEN, target)
    )

    try:
        data = json.loads(
            TOKEN_CALIBRATION_PATH.read_text(encoding="utf-8")
        )
    except (OSError, ValueError, TypeError):
        data = {}

    previous = data.get(model_name, {})

    samples = previous.get("samples", 0)

    if not isinstance(samples, int) or isinstance(samples, bool):
        samples = 0

    previous_value = previous.get("chars_per_token")

    if samples == 0:
        calibrated = target
    else:
        if (
            not isinstance(previous_value, (int, float))
            or isinstance(previous_value, bool)
            or not MIN_CHARS_PER_TOKEN <= previous_value <= MAX_CHARS_PER_TOKEN
        ):
            previous_value = current_chars_per_token

        calibrated = (
            previous_value * (1 - TOKEN_CALIBRATION_SMOOTHING)
            + target * TOKEN_CALIBRATION_SMOOTHING
        )

    calibrated = max(
        MIN_CHARS_PER_TOKEN,
        min(MAX_CHARS_PER_TOKEN, calibrated)
    )

    data[model_name] = {
        "chars_per_token": round(calibrated, 3),
        "samples": samples + 1,
        "last_estimated_tokens": estimated_tokens,
        "last_actual_tokens": actual_prompt_tokens
    }

    try:
        TOKEN_CALIBRATION_PATH.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        temporary_path = TOKEN_CALIBRATION_PATH.with_suffix(".tmp")

        temporary_path.write_text(
            json.dumps(data, indent=4),
            encoding="utf-8"
        )

        temporary_path.replace(TOKEN_CALIBRATION_PATH)

    except OSError as error:
        print(f"[Token calibration warning] {error}")

    return calibrated

def _truncate_latest_message(
    message,
    available_tokens,
    chars_per_token,
    message_overhead
):
    """Preserve the end of an oversized latest message."""

    available_content_tokens = available_tokens - message_overhead

    if available_content_tokens < 1:
        raise ValueError(
            "Insufficient context budget to preserve the latest message."
        )

    max_chars = int(
        available_content_tokens * chars_per_token
    ) - len(TRUNCATION_MARKER)

    if max_chars < 1:
        raise ValueError(
            "Insufficient context budget to truncate the latest message."
        )

    content = message["content"]

    truncated = dict(message)
    truncated["content"] = (
        TRUNCATION_MARKER + content[-max_chars:]
    )

    return truncated


def fit_messages_to_budget(
    messages,
    max_prompt_tokens,
    chars_per_token=DEFAULT_CHARS_PER_TOKEN,
    message_overhead=DEFAULT_MESSAGE_OVERHEAD,
    protected_messages=None
):
    """
    Fit messages into a prompt budget.

    Priority:
    1. System instructions.
    2. Protected project evidence.
    3. Latest user message.
    4. Newest complete conversation exchanges.

    Older messages are removed from model context only.
    Original conversation records remain untouched.
    """

    if not isinstance(messages, list):
        raise TypeError("Messages must be supplied as a list.")

    if (
        not isinstance(max_prompt_tokens, int)
        or isinstance(max_prompt_tokens, bool)
        or max_prompt_tokens < 1
    ):
        raise ValueError("max_prompt_tokens must be positive.")

    if (
        not isinstance(message_overhead, int)
        or isinstance(message_overhead, bool)
        or message_overhead < 0
    ):
        raise ValueError("message_overhead must be non-negative.")

    if protected_messages is None:
        protected_messages = []

    if not isinstance(protected_messages, list):
        raise TypeError("Protected messages must be a list.")

    for message in protected_messages:
        if not isinstance(message, dict):
            raise TypeError("Each protected message must be a dictionary.")

    if not messages and not protected_messages:
        return []

    system_message = None
    conversation_messages = messages

    if messages and messages[0].get("role") == "system":
        system_message = dict(messages[0])
        conversation_messages = messages[1:]

    result = []
    remaining = max_prompt_tokens

    # 1. Preserve system instructions.
    if system_message is not None:
        system_cost = estimate_message_tokens(
            system_message,
            chars_per_token,
            message_overhead
        )

        if system_cost > remaining:
            raise ValueError(
                "System instructions exceed the available prompt budget."
            )

        result.append(system_message)
        remaining -= system_cost

    # 2. Preserve project evidence before conversation history.
    for message in protected_messages:
        protected = dict(message)

        protected_cost = estimate_message_tokens(
            protected,
            chars_per_token,
            message_overhead
        )

        if protected_cost > remaining:
            raise ValueError(
                "Protected project evidence exceeds the remaining "
                "prompt budget. Reduce the retrieved source context."
            )

        result.append(protected)
        remaining -= protected_cost

    if not conversation_messages:
        return result

    # 3. Build complete conversation exchanges, newest first.
    blocks = []
    index = len(conversation_messages) - 1

    # Preserve the latest unanswered user message.
    if conversation_messages[index].get("role") == "user":
        blocks.append([
            dict(conversation_messages[index])
        ])
        index -= 1

    while index >= 0:
        current = conversation_messages[index]

        if (
            current.get("role") == "assistant"
            and index > 0
            and conversation_messages[index - 1].get("role") == "user"
        ):
            blocks.append([
                dict(conversation_messages[index - 1]),
                dict(current)
            ])
            index -= 2
        else:
            break

    selected_blocks = []

    # 4. Add the latest message and newest exchanges while space remains.
    for block in blocks:
        block_cost = sum(
            estimate_message_tokens(
                message,
                chars_per_token,
                message_overhead
            )
            for message in block
        )

        if block_cost <= remaining:
            selected_blocks.append(block)
            remaining -= block_cost
            continue

        # Preserve the latest question by truncating its beginning.
        if not selected_blocks and len(block) == 1:
            latest = _truncate_latest_message(
                block[0],
                remaining,
                chars_per_token,
                message_overhead
            )
            selected_blocks.append([latest])

        break

    # Restore chronological order.
    for block in reversed(selected_blocks):
        result.extend(block)

    return result