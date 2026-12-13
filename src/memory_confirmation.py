"""Handle confirmation of proposed personal-memory corrections."""


def handle_pending_memory_confirmation(
    user_input,
    *,
    pending_memory_update,
    set_pending_memory_update,
    memories_with_importance,
    normalize_memory_content,
    update_memory
):
    """
    Handle yes/no confirmation for a pending memory correction.

    Returns True if the input was consumed.
    """

    if pending_memory_update is None:
        return False

    answer = user_input.strip().lower().strip(" .,!?:;")

    yes_answers = {
        "yes", "yes replace it", "replace it",
        "confirm", "confirmed", "correct",
        "that's correct", "that is correct",
        "do it", "update it"
    }

    no_answers = {
        "no", "no keep it", "keep the old one",
        "keep the old memory", "cancel",
        "don't change it", "do not change it"
    }

    if answer in yes_answers:
        pending = pending_memory_update
        set_pending_memory_update(None)

        # Make sure the original memory still exists
        # and has not changed while confirmation was pending.
        current_memories = {
            item[0]: item
            for item in memories_with_importance()
        }

        current = current_memories.get(pending["id"])

        if current is None or current[2] != pending["old_content"]:
            print(
                "AI: The original memory has changed or no longer "
                "exists. No update was made.\n"
            )
            return True

        if (
            normalize_memory_content(pending["old_content"])
            == normalize_memory_content(pending["new_content"])
        ):
            print(
                "AI: This information is already saved. "
                "No update was necessary.\n"
            )

        elif update_memory(
            pending["id"],
            pending["new_content"],
            pending["category"]
        ):
            print(
                "AI: Memory updated successfully!\n"
                f"Old: {pending['old_content']}\n"
                f"New: {pending['new_content']}\n"
            )
        else:
            print("AI: Memory was not changed.\n")

        return True

    if answer in no_answers:
        set_pending_memory_update(None)
        print("AI: Okay. The existing memory was preserved.\n")
        return True

    if answer == "/cancel":
        set_pending_memory_update(None)
        print("AI: Memory correction cancelled.\n")
        return True

    print(
        "AI: Please answer yes to replace the memory, "
        "or no to keep the existing version.\n"
    )
    return True