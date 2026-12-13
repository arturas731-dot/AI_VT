
"""Handlers for conversation management and manual file commands."""


def handle_conversation_command(
    user_input,
    *,
    conversation_store,
    build_conversation_messages,
    messages,
    system_prompt,
    active_conversation_scope,
    set_active_conversation,
    set_pending_memory_update
):
    """Handle conversation listing, search, resume and creation."""

    if user_input == "/conversations":
        try:
            conversations = conversation_store.list_conversations()

            if conversations:
                print("AI: Saved conversations:")

                for item in conversations:
                    print(
                        f"[{item['id']}] "
                        f"{item['title']} | "
                        f"{item['message_count']} messages | "
                        f"Updated: {item['updated_at']}"
                    )
            else:
                print("AI: No saved conversations found.")

        except Exception as error:
            print(f"AI: Could not list conversations: {error}")

        print()
        return True

    if user_input == "/resume" or user_input.startswith("/resume "):
        try:
            conversation_id = int(user_input[7:].strip())

            conversation = conversation_store.get_conversation(
                conversation_id
            )

            if conversation is None:
                print("AI: Conversation not found.\n")
                return True

            set_active_conversation(
                conversation_id,
                conversation["scope"]
            )

            set_pending_memory_update(None)

            messages[:] = build_conversation_messages(conversation_id)

            print(
                f"AI: Resumed conversation #{conversation_id}: "
                f"{conversation['title']}\n"
            )

        except ValueError:
            print("AI: Usage: /resume <ID>\n")

        except Exception as error:
            print(f"AI: Could not resume conversation: {error}\n")

        return True

    if user_input == "/searchchat" or user_input.startswith("/searchchat "):
        query = user_input[len("/searchchat"):].strip()

        if not query:
            print("AI: Usage: /searchchat <query>\n")
            return True

        try:
            results = conversation_store.search_messages(query)

            if results:
                print(f"AI: Found {len(results)} matching messages:")

                for item in results:
                    content = " ".join(item["content"].split())

                    if len(content) > 400:
                        content = content[:397] + "..."

                    print(
                        f"\n[Conversation #{item['conversation_id']}] "
                        f"[{item['role']}] "
                        f"[{item['created_at']}]"
                    )
                    print(content)

            else:
                print("AI: No matching messages found.")

        except Exception as error:
            print(f"AI: Could not search conversations: {error}")

        print()
        return True

    if user_input == "/clear":
        try:
            new_id = conversation_store.create_conversation(
                scope=active_conversation_scope
            )

            set_active_conversation(
                new_id,
                active_conversation_scope
            )

            messages[:] = [
                {
                    "role": "system",
                    "content": system_prompt
                }
            ]

            print(
                f"AI: Started a new conversation #{new_id}. "
                "Previous conversations are saved.\n"
            )

        except Exception as error:
            print(f"AI: Could not start a new conversation: {error}\n")

        return True

    return False


def handle_file_command(
    user_input,
    *,
    active_conversation_scope,
    is_file_command_blocked,
    list_files,
    read_file
):
    """Handle manual file listing and reading commands."""

    if is_file_command_blocked(
        user_input,
        active_conversation_scope
    ):
        print(
            "AI: File access is unavailable in the "
            f"{active_conversation_scope} scope.\n"
        )
        return True

    if user_input == "/files":
        files = list_files()

        if files:
            print("AI: Available files:")
            for filename in files:
                print(f"- {filename}")
        else:
            print("AI: No supported files found.")

        print()
        return True

    if user_input.startswith("/read "):
        filename = user_input[6:].strip()

        if not filename:
            print("AI: Please specify a filename.\n")
            return True

        content = read_file(filename)

        print(f"\nAI: Contents of {filename}:")
        print(content)
        print()
        return True

    return False
