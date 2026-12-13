"""Initialize the assistant and restore its conversation state."""


def initialize_assistant(
    *,
    initialize_memory,
    conversation_store,
    build_conversation_messages,
    default_conversation_scope,
    set_active_conversation,
    messages,
    backfill_embeddings,
    model
):
    """Initialize databases, restore conversation state and prepare startup."""

    initialize_memory()
    conversation_store.initialize()

    latest = conversation_store.get_latest_conversation()

    if latest:
        conversation_id = latest["id"]
        conversation_scope = latest["scope"]

        set_active_conversation(
            conversation_id,
            conversation_scope
        )

        messages[:] = build_conversation_messages(conversation_id)

        restored_count = len(messages) - 1
        summary_available = (
            conversation_store.get_summary(conversation_id)
            is not None
        )

        summary_status = (
            "; older summary loaded"
            if summary_available else ""
        )

        print(
            f"[Chat history] Restored conversation "
            f"#{conversation_id} "
            f"({restored_count} recent messages"
            f"{summary_status}).\n"
        )

    else:
        conversation_scope = default_conversation_scope

        conversation_id = conversation_store.create_conversation(
            scope=conversation_scope
        )

        set_active_conversation(
            conversation_id,
            conversation_scope
        )

        print(
            f"[Chat history] Started conversation "
            f"#{conversation_id}.\n"
        )

    print("AI Assistant started!")
    print(f"Chat model: {model}")
    print("Memory search: Semantic + Keyword")
    print("Memory importance: Critical / High / Normal / Low")
    print("Type /help to see the complete command reference.\n")

    try:
        updated = backfill_embeddings()

        if updated:
            print(f"[Memory] Updated {updated} old memories.\n")
        else:
            print("[Memory] Existing embeddings are up to date.\n")

    except Exception as error:
        print(f"[Memory initialization warning] {error}\n")