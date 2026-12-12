"""Token-budget-aware conversation context management."""

import math


DEFAULT_CHARS_PER_TOKEN = 3.0
DEFAULT_MESSAGE_OVERHEAD = 8

TRUNCATION_MARKER = (
    "[Earlier content omitted to fit the model context budget.]\n"
)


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
    message_overhead=DEFAULT_MESSAGE_OVERHEAD
):
    """
    Fit messages into a prompt budget.

    Keeps the system message, newest conversation exchanges,
    and the latest unanswered user message when possible.

    Older messages are removed from the model context only.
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

    if not messages:
        return []

    system_message = None
    conversation_messages = messages

    if messages[0].get("role") == "system":
        system_message = dict(messages[0])
        conversation_messages = messages[1:]

    result = []

    remaining = max_prompt_tokens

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

    if not conversation_messages:
        return result

    # Build complete exchanges, newest first.
    blocks = []
    index = len(conversation_messages) - 1

    # An unanswered latest user message must be preserved.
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
            # Stop rather than include an incomplete older exchange.
            break

    selected_blocks = []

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

        # If the latest user message alone is too large,
        # preserve its ending instead of discarding the question.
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