"""Generate assistant responses using the local Ollama model."""


def generate_answer(
    conversation_messages,
    *,
    file_context,
    project_evidence_messages,
    ollama_chat,
    model,
    model_context_tokens,
    model_output_tokens,
    context_safety_margin_tokens,
    max_prompt_tokens,
    context_chars_per_token,
    load_token_calibration,
    fit_messages_to_budget,
    estimate_message_tokens,
    update_token_calibration
):
    """Fit conversation context, call Ollama and report token usage."""

    effective_chars_per_token = load_token_calibration(
        model,
        context_chars_per_token
    )

    model_messages = fit_messages_to_budget(
        conversation_messages,
        max_prompt_tokens=max_prompt_tokens,
        chars_per_token=effective_chars_per_token,
        protected_messages=project_evidence_messages
    )

    # Calculate estimated prompt token usage.
    estimated_prompt_tokens = sum(
        estimate_message_tokens(
            message,
            chars_per_token=effective_chars_per_token
        )
        for message in model_messages
    )

    remaining_prompt_tokens = max(
        0,
        max_prompt_tokens - estimated_prompt_tokens
    )

    # Verify that retrieved project evidence survived context fitting.
    evidence_in_prompt = (
        bool(file_context)
        and any(
            message.get("content") == file_context
            for message in model_messages
        )
    )

    print("\n[Context Usage]")
    print(
        f"Estimated prompt: "
        f"{estimated_prompt_tokens:,} / "
        f"{max_prompt_tokens:,} tokens"
    )
    print(
        f"Prompt budget remaining: "
        f"{remaining_prompt_tokens:,} tokens"
    )
    print(f"Model context: {model_context_tokens:,} tokens")
    print(f"Reserved for response: {model_output_tokens:,} tokens")
    print(
        f"Safety margin: "
        f"{context_safety_margin_tokens:,} tokens"
    )

    if file_context:
        print(
            f"Retrieved project entries: "
            f"{file_context.count('File:')}"
        )
        print(
            f"Project evidence in prompt: "
            f"{'YES' if evidence_in_prompt else 'NO'}"
        )
    else:
        print("Project evidence: No files retrieved")

    response = ollama_chat(
        model=model,
        messages=model_messages,
        options={
            "num_ctx": model_context_tokens,
            "num_predict": model_output_tokens
        }
    )

    # Read actual token counts reported by Ollama.
    prompt_eval_count = getattr(
        response, "prompt_eval_count", None
    )
    eval_count = getattr(
        response, "eval_count", None
    )

    if (
        isinstance(prompt_eval_count, int)
        and not isinstance(prompt_eval_count, bool)
        and prompt_eval_count > 0
    ):
        previous_calibration = effective_chars_per_token

        effective_chars_per_token = update_token_calibration(
            model_messages,
            prompt_eval_count,
            model,
            effective_chars_per_token
        )

        print(
            f"Token calibration: "
            f"{previous_calibration:.2f} -> "
            f"{effective_chars_per_token:.2f} characters/token"
        )

    # Also support dictionary responses used by tests.
    if isinstance(response, dict):
        prompt_eval_count = response.get(
            "prompt_eval_count",
            prompt_eval_count
        )
        eval_count = response.get(
            "eval_count",
            eval_count
        )

    print("\n[Ollama Token Usage]")

    if prompt_eval_count is not None:
        print(f"Actual prompt tokens: {prompt_eval_count:,}")
    else:
        print("Actual prompt tokens: Unavailable")

    if eval_count is not None:
        print(f"Actual response tokens: {eval_count:,}")
    else:
        print("Actual response tokens: Unavailable")

    if (
        isinstance(prompt_eval_count, (int, float))
        and isinstance(eval_count, (int, float))
    ):
        remaining_model_context = max(
            0,
            model_context_tokens
            - int(prompt_eval_count)
            - int(eval_count)
        )

        print(
            f"Model context remaining after response: "
            f"{remaining_model_context:,} tokens"
        )

    return response["message"]["content"].strip()