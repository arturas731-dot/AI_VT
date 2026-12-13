"""Persist assistant exchanges and refresh conversation context."""


def persist_conversation_exchange(
    conversation_id,
    user_input,
    answer,
    *,
    conversation_store,
    update_conversation_summary,
    build_conversation_messages,
    messages
):
    """Save an exchange and refresh its summary and model context."""

    if conversation_id is not None:

        try:
            conversation_store.add_exchange(
                conversation_id,
                user_input,
                answer
            )

        except Exception as history_error:
            print(
                f"[Chat history warning] "
                f"Could not save conversation: {history_error}"
            )

        else:
            # Update the rolling summary when enough messages exist.
            update_conversation_summary(conversation_id)

            # Rebuild context using the summary and original messages.
            try:
                messages[:] = build_conversation_messages(
                    conversation_id
                )

            except Exception as context_error:
                print(
                    f"[Chat history warning] "
                    f"Could not refresh model context: {context_error}"
                )