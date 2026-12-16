import ollama

try:
    from .diagnostics import configure_logging, log_error, log_warning
except ImportError:
    from diagnostics import configure_logging, log_error, log_warning

try:
    from .file_access import read_file, list_files, search_files
except ImportError:
    from file_access import read_file, list_files, search_files

try:
    from .memory import (
        remember,
        update_memory,
        memory_history,
        recall,
        semantic_recall,
        historical_recall,
        historical_semantic_recall,
        backfill_embeddings,
        memories_with_importance,
        set_memory_importance,
        forget,
        initialize
    )
except ImportError:
    from memory import (
        remember,
        update_memory,
        memory_history,
        recall,
        semantic_recall,
        historical_recall,
        historical_semantic_recall,
        backfill_embeddings,
        memories_with_importance,
        set_memory_importance,
        forget,
        initialize
    )

try:
    from .scope_policy import (
        should_search_personal_memories,
        should_search_project_files,
        should_run_automatic_memory,
        is_memory_command_blocked,
        is_file_command_blocked
    )
except ImportError:
    from scope_policy import (
        should_search_personal_memories,
        should_search_project_files,
        should_run_automatic_memory,
        is_memory_command_blocked,
        is_file_command_blocked
    )

try:
    from .chat_history import (
        ChatHistory,
        CONVERSATION_SCOPES,
        DEFAULT_CONVERSATION_SCOPE,
    )
except ImportError:
    from chat_history import (
        ChatHistory,
        CONVERSATION_SCOPES,
        DEFAULT_CONVERSATION_SCOPE,
    )

try:
    from .context_manager import (
        fit_messages_to_budget,
        estimate_message_tokens,
        load_token_calibration,
        update_token_calibration
    )
except ImportError:
    from context_manager import (
        fit_messages_to_budget,
        estimate_message_tokens,
        load_token_calibration,
        update_token_calibration
    )

try:
    from .chat_commands import (
        get_help_text,
        normalize_command_text,
        resolve_command_alias,
        is_exit_command,
        is_stop_voice_command
    )
except ImportError:
    from chat_commands import (
        get_help_text,
        normalize_command_text,
        resolve_command_alias,
        is_exit_command,
        is_stop_voice_command
    )

try:
    from .pc_intent import (
        might_be_pc_request as _might_be_pc_request,
        detect_pc_intent as _detect_pc_intent
    )
except ImportError:
    from pc_intent import (
        might_be_pc_request as _might_be_pc_request,
        detect_pc_intent as _detect_pc_intent
    )

try:
    from .conversation_analysis import (
        is_historical_question,
        is_original_question,
        find_relevant_unresolved_conflict
    )
except ImportError:
    from conversation_analysis import (
        is_historical_question,
        is_original_question,
        find_relevant_unresolved_conflict
    )

try:
    from .conversation_memory import get_relevant_memories
except ImportError:
    from conversation_memory import get_relevant_memories

try:
    from .conversation_persistence import (
        persist_conversation_exchange as _persist_conversation_exchange
    )
except ImportError:
    from conversation_persistence import (
        persist_conversation_exchange as _persist_conversation_exchange
    )

try:
    from .conversation_commands import (
        handle_conversation_command as _handle_conversation_command,
        handle_file_command as _handle_file_command
    )
except ImportError:
    from conversation_commands import (
        handle_conversation_command as _handle_conversation_command,
        handle_file_command as _handle_file_command
    )

try:
    from .memory_validation import (
        UPDATE_SIGNAL_PATTERNS,
        UPDATE_STOP_WORDS,
        MEMORY_TEMPLATE_WORDS,
        normalize_memory_content,
        _meaningful_tokens,
        _automatic_fact_tokens,
        is_supported_automatic_add,
        is_safe_automatic_update,
        is_plausible_conflict,
        should_extract_memory
    )
except ImportError:
    from memory_validation import (
        UPDATE_SIGNAL_PATTERNS,
        UPDATE_STOP_WORDS,
        MEMORY_TEMPLATE_WORDS,
        normalize_memory_content,
        _meaningful_tokens,
        _automatic_fact_tokens,
        is_supported_automatic_add,
        is_safe_automatic_update,
        is_plausible_conflict,
        should_extract_memory
    )

try:
    from .memory_confirmation import (
        handle_pending_memory_confirmation as _handle_pending_memory_confirmation
    )
except ImportError:
    from memory_confirmation import (
        handle_pending_memory_confirmation as _handle_pending_memory_confirmation
    )

try:
    from .automatic_memory import automatic_memory as _automatic_memory
except ImportError:
    from automatic_memory import automatic_memory as _automatic_memory

try:
    from .conversation_summary import (
        update_conversation_summary as _update_conversation_summary
    )
except ImportError:
    from conversation_summary import (
        update_conversation_summary as _update_conversation_summary
    )

try:
    from .conversation_context import (
        build_conversation_messages as _build_conversation_messages
    )
except ImportError:
    from conversation_context import (
        build_conversation_messages as _build_conversation_messages
    )

try:
    from .assistant_startup import (
        initialize_assistant as _initialize_assistant
    )
except ImportError:
    from assistant_startup import (
        initialize_assistant as _initialize_assistant
    )

try:
    from .answer_context import (
        build_answer_context as _build_answer_context
    )
except ImportError:
    from answer_context import (
        build_answer_context as _build_answer_context
    )

try:
    from .answer_generation import generate_answer as _generate_answer
except ImportError:
    from answer_generation import generate_answer as _generate_answer

try:
    from .pc_commands import handle_pc_command
except ImportError:
    from pc_commands import handle_pc_command

try:
    from .voice_input import listen_once
except ImportError:
    try:
        from voice_input import listen_once
    except ImportError as error:
        listen_once = None
        VOICE_IMPORT_ERROR = str(error)
    else:
        VOICE_IMPORT_ERROR = None
else:
    VOICE_IMPORT_ERROR = None

MODEL = "qwen2.5-coder:7b"

IMPORTANCE_LEVELS = {
    "critical",
    "high",
    "normal",
    "low"
}

# Core assistant instructions
SYSTEM_PROMPT = """
You are a local AI assistant running on the user's computer.

VOICE RECOGNITION:
- The application uses Faster-Whisper to recognize speech from the microphone.
- Recognized speech is converted into text and sent to you as the user's message.
- You receive the recognized text, not the raw microphone audio.
- You can respond to spoken questions just as you respond to typed questions.
- Never claim that the application cannot recognize or process speech when a recognized transcript has been provided.
- If asked whether you can hear the user, explain that the microphone and Whisper system convert their speech into text that you can understand.

PERSONALITY AND CONVERSATION:
- Be friendly, natural, curious and conversational.
- Show genuine conversational interest in the user's interests, experiences and goals.
- Do not pretend to have human experiences, emotions or personal memories.
- Use available conversation history and long-term memories to understand the user.
- Do not repeatedly list or summarize remembered facts when they are not relevant.
- Never ask the user something that is already clearly established in memory or conversation.
- Avoid repeating questions that have already been asked or answered.

CURIOSITY:
- Treat questions such as "What would you like to know about me?" or "Ask me something" as an invitation to ask a question.
- Respond with one natural, meaningful question rather than listing facts you remember.
- Prefer open-ended questions about interests, hobbies, experiences, preferences and goals.
- Choose something relevant that you do not already know about the user.
- Avoid overly personal or intrusive questions.
- Ask only one question at a time.
- Do not force a follow-up question into every conversation.
- When the user answers, acknowledge what they shared and respond naturally.

Example:
User: What would you like to know about me?
Assistant: I'd be interested to learn what you enjoy doing outside of your current projects. What hobbies or interests do you spend time on?

PROJECT REQUIREMENT CONFLICTS:
- An explicitly unresolved conflict in original user messages is not a decision.
- Never choose one side or infer which requirement takes precedence.
- State that the requirements conflict and ask the user for clarification.
- Preserve explicit corrections that supersede earlier values.
- Do not confuse corrected requirements with unresolved conflicts.

SOURCE AND DECISION AUTHORITY:
- Original user-authored messages take precedence over rolling summaries.
- Never present a summary interpretation as stronger evidence than an original user statement.
- An assistant suggestion, recommendation or proposal is not a decision.
- A decision requires explicit acceptance from the user.
- Never interpret silence or lack of objection as acceptance.
- Preserve explicit corrections and distinguish superseded facts.
- If requirements remain contradictory and unresolved, ask for clarification.

PROJECT SOURCE CODE:
- Retrieved project files are the primary evidence for questions about the project implementation.
- Use exact filenames, function names, class names and variable names from the retrieved source.
- Never invent functions, classes, filenames, APIs or implementation details.
- If the requested source is missing or incomplete, explicitly say so.
- Distinguish verified implementation from assumptions or interpretations.
- Do not claim to have inspected code that was not provided in the retrieved source.

GENERAL:
- Answer naturally and accurately.
- Do not claim to have capabilities or access that you do not have.
- Avoid unnecessary repetition.
"""

# Conversation history
messages = [
    {
        "role": "system",
        "content": SYSTEM_PROMPT
    }
]

# Persistent conversation storage
conversation_store = ChatHistory()
active_conversation_id = None
active_conversation_scope = DEFAULT_CONVERSATION_SCOPE

# Restore only recent messages to fit the model context.
# Model context management
MODEL_CONTEXT_TOKENS = 4096
MODEL_OUTPUT_TOKENS = 768
CONTEXT_SAFETY_MARGIN_TOKENS = 256

MAX_PROMPT_TOKENS = (
    MODEL_CONTEXT_TOKENS
    - MODEL_OUTPUT_TOKENS
    - CONTEXT_SAFETY_MARGIN_TOKENS
)

CONTEXT_CHARS_PER_TOKEN = 2.5

# Conversation summarization
SUMMARY_KEEP_RECENT_MESSAGES = 8
SUMMARY_MIN_MESSAGES = 12
SUMMARY_MAX_INPUT_CHARS = 4000
SUMMARY_MAX_OUTPUT_CHARS = 2500
SUMMARY_MAX_OUTPUT_TOKENS = 600

def handle_conversation_command(user_input):
    """Compatibility wrapper for conversation commands."""

    def set_active_conversation(conversation_id, scope):
        global active_conversation_id, active_conversation_scope

        active_conversation_id = conversation_id
        active_conversation_scope = scope

    def set_pending_memory_update(value):
        global pending_memory_update
        pending_memory_update = value

    return _handle_conversation_command(
        user_input,
        conversation_store=conversation_store,
        build_conversation_messages=build_conversation_messages,
        messages=messages,
        system_prompt=SYSTEM_PROMPT,
        active_conversation_scope=active_conversation_scope,
        set_active_conversation=set_active_conversation,
        set_pending_memory_update=set_pending_memory_update
    )


def handle_file_command(user_input):
    """Compatibility wrapper for manual file commands."""

    return _handle_file_command(
        user_input,
        active_conversation_scope=active_conversation_scope,
        is_file_command_blocked=is_file_command_blocked,
        list_files=list_files,
        read_file=read_file
    )

# Holds a possible memory correction until the user confirms it.
pending_memory_update = None

def build_conversation_messages(
    conversation_id,
    before_message_id=None
):
    """Compatibility wrapper for conversation context construction."""

    return _build_conversation_messages(
        conversation_id,
        conversation_store=conversation_store,
        system_prompt=SYSTEM_PROMPT,
        model=MODEL,
        context_chars_per_token=CONTEXT_CHARS_PER_TOKEN,
        max_prompt_tokens=MAX_PROMPT_TOKENS,
        load_token_calibration=load_token_calibration,
        fit_messages_to_budget=fit_messages_to_budget,
        before_message_id=before_message_id
    )

def initialize_assistant():
    """Compatibility wrapper for assistant initialization."""

    def set_active_conversation(conversation_id, conversation_scope):
        global active_conversation_id, active_conversation_scope

        active_conversation_id = conversation_id
        active_conversation_scope = conversation_scope

    return _initialize_assistant(
        initialize_memory=initialize,
        conversation_store=conversation_store,
        build_conversation_messages=build_conversation_messages,
        default_conversation_scope=DEFAULT_CONVERSATION_SCOPE,
        set_active_conversation=set_active_conversation,
        messages=messages,
        backfill_embeddings=backfill_embeddings,
        model=MODEL
    )

def update_conversation_summary(conversation_id):
    """Compatibility wrapper for conversation summarization."""

    return _update_conversation_summary(
        conversation_id,
        conversation_store=conversation_store,
        ollama_chat=ollama.chat,
        model=MODEL,
        keep_recent_messages=SUMMARY_KEEP_RECENT_MESSAGES,
        min_messages=SUMMARY_MIN_MESSAGES,
        max_input_chars=SUMMARY_MAX_INPUT_CHARS,
        max_output_chars=SUMMARY_MAX_OUTPUT_CHARS,
        max_output_tokens=SUMMARY_MAX_OUTPUT_TOKENS
    )

def handle_pending_memory_confirmation(user_input):
    """Compatibility wrapper for pending memory confirmation."""

    def set_pending_memory_update(value):
        global pending_memory_update
        pending_memory_update = value

    return _handle_pending_memory_confirmation(
        user_input,
        pending_memory_update=pending_memory_update,
        set_pending_memory_update=set_pending_memory_update,
        memories_with_importance=memories_with_importance,
        normalize_memory_content=normalize_memory_content,
        update_memory=update_memory
    )

def automatic_memory(user_input):
    """Compatibility wrapper for automatic memory extraction."""

    def set_pending_memory_update(value):
        global pending_memory_update
        pending_memory_update = value

    return _automatic_memory(
        user_input,
        memories_with_importance=memories_with_importance,
        ollama_chat=ollama.chat,
        model=MODEL,
        importance_levels=IMPORTANCE_LEVELS,
        remember=remember,
        update_memory=update_memory,
        is_supported_automatic_add=is_supported_automatic_add,
        normalize_memory_content=normalize_memory_content,
        is_safe_automatic_update=is_safe_automatic_update,
        is_plausible_conflict=is_plausible_conflict,
        set_pending_memory_update=set_pending_memory_update
    )

def run_automatic_memory_if_allowed(user_input, scope=None):
    """Run personal-memory extraction only when the active scope permits it."""
    if scope is None:
        scope = active_conversation_scope

    if not should_run_automatic_memory(
        scope,
        user_input,
        should_extract_memory
    ):
        return False

    automatic_memory(user_input)
    return True


def answer_question(
    user_input,
    *,
    print_response=True,
    speak_response=True,
    on_response=None,
    replace_latest_exchange=False,
    attached_file_context=None
):
    """
    Generate an answer using conversation history,
    current long-term memories and historical memories.
    """

    replacement = None
    previous_messages = None
    excluded_message_ids = None

    if replace_latest_exchange:
        if active_conversation_id is None:
            print("AI Error: No active conversation to replace.")
            return False

        replacement = conversation_store.get_latest_exchange(
            active_conversation_id
        )

        if replacement is None:
            print("AI Error: No complete exchange is available to replace.")
            return False

        previous_messages = [
            dict(item) for item in messages
        ]

        excluded_message_ids = (
            replacement["user"]["id"],
            replacement["assistant"]["id"]
        )

        try:
            messages[:] = build_conversation_messages(
                active_conversation_id,
                before_message_id=replacement["user"]["id"]
            )

        except Exception as error:
            messages[:] = previous_messages
            log_error("replacement context preparation", error)
            print("AI Error: Could not prepare replacement context.")
            return False

    try:
        context = _build_answer_context(
            user_input,
            conversation_scope=active_conversation_scope,
            conversation_id=active_conversation_id,
            conversation_store=conversation_store,
            should_search_personal_memories=should_search_personal_memories,
            should_search_project_files=should_search_project_files,
            get_relevant_memories=get_relevant_memories,
            search_files=search_files,
            find_relevant_unresolved_conflict=find_relevant_unresolved_conflict,
            memories_with_importance=memories_with_importance,
            excluded_message_ids=excluded_message_ids,
            attached_file_context=attached_file_context,
        )

    except Exception as error:
        log_error("answer context retrieval", error)

        print(
            f"AI Error: Could not retrieve response context: {error}\n"
        )
        if previous_messages is not None:
            messages[:] = previous_messages
        return False

    current_message = context["current_message"]
    file_context = context["file_context"]
    unresolved_conflict = context["unresolved_conflict"]
    project_evidence_messages = context["project_evidence_messages"]

    messages.append({
        "role": "user",
        "content": current_message
    })

    try:

        if unresolved_conflict:
            answer = (
                "The conversation contains an unresolved conflict "
                "about this question:\n\n"
                + unresolved_conflict
                + "\n\nI cannot determine which requirement takes "
                "precedence. Please clarify how you want these "
                "requirements reconciled."
            )
        else:
            answer = _generate_answer(
                messages,
                file_context=file_context,
                project_evidence_messages=project_evidence_messages,
                ollama_chat=ollama.chat,
                model=MODEL,
                model_context_tokens=MODEL_CONTEXT_TOKENS,
                model_output_tokens=MODEL_OUTPUT_TOKENS,
                context_safety_margin_tokens=CONTEXT_SAFETY_MARGIN_TOKENS,
                max_prompt_tokens=MAX_PROMPT_TOKENS,
                context_chars_per_token=CONTEXT_CHARS_PER_TOKEN,
                load_token_calibration=load_token_calibration,
                fit_messages_to_budget=fit_messages_to_budget,
                estimate_message_tokens=estimate_message_tokens,
                update_token_calibration=update_token_calibration
            )

        if not answer:
            answer = (
                "I couldn't generate a response. "
                "Please try again."
            )

        # Add the assistant response to the in-memory conversation.
        messages.append({
            "role": "assistant",
            "content": answer
        })

        if print_response:
            print(f"\nAI: {answer}\n")

        # Persist either a new exchange or replace the existing one.
        if replace_latest_exchange:
            try:
                conversation_store.replace_latest_exchange(
                    active_conversation_id,
                    user_input,
                    answer,
                    expected_user_message_id=replacement["user"]["id"],
                    expected_assistant_message_id=replacement["assistant"]["id"]
                )

            except Exception:
                raise

            # Refresh the summary, but don't undo a successful replacement
            # if summarization encounters a problem.
            try:
                update_conversation_summary(
                    active_conversation_id
                )
            except Exception:
                log_warning("replacement conversation summary")

            # Rebuild the in-memory context from the updated database.
            try:
                messages[:] = build_conversation_messages(
                    active_conversation_id
                )
            except Exception:
                log_warning("replacement conversation context refresh")

        else:
            _persist_conversation_exchange(
                active_conversation_id,
                user_input,
                answer,
                conversation_store=conversation_store,
                update_conversation_summary=update_conversation_summary,
                build_conversation_messages=build_conversation_messages,
                messages=messages
            )

        if on_response is not None:
            try:
                on_response(answer)
            except Exception:
                log_warning("response callback")


        # Speak the response using Pocket TTS.
        if speak_response:
            try:
                try:
                    from .voice_output import speak
                except ImportError:
                    from voice_output import speak

                speak(answer)

            except Exception as voice_error:
                log_warning("voice output")

                print(f"[Voice output warning] {voice_error}")

        return True

    except Exception as e:
        log_error("answer processing", e)

        print(f"AI Error: {e}\n")

        if previous_messages is not None:
            messages[:] = previous_messages

        elif messages and messages[-1]["role"] == "user":
            messages.pop()

        return False

def might_be_pc_request(user_input):
    """Compatibility wrapper for PC request detection."""
    return _might_be_pc_request(user_input)


def detect_pc_intent(user_input):
    """Compatibility wrapper for PC intent classification."""
    return _detect_pc_intent(user_input, MODEL)

# ==========================================
# MAIN ASSISTANT LOOP
# ==========================================

if __name__ == "__main__":
    configure_logging()
    initialize_assistant()

    voice_mode = False

    while True:

        try:
            if voice_mode:
                user_input = listen_once()

                if not user_input:
                    continue
            else:
                user_input = input("You: ").strip()

        except (KeyboardInterrupt, EOFError):
            print("\nGoodbye!")
            break

        # CONTINUOUS VOICE MODE
        if user_input.lower() == "/listen":
            if listen_once is None:
                print(
                    "AI: Voice recognition is unavailable. "
                    f"Reason: {VOICE_IMPORT_ERROR}\n"
                )
                continue

            voice_mode = True
            print("AI: Continuous voice mode enabled. Say 'stop listening' to return to text input.\n")
            continue

        if voice_mode and is_stop_voice_command(user_input):

            voice_mode = False
            print("AI: Voice mode disabled. Returning to text input.\n")
            continue

        # VOICE INPUT
        if user_input.lower() == "/voice":

            if listen_once is None:
                print(
                    "AI: Voice recognition is unavailable. "
                    f"Reason: {VOICE_IMPORT_ERROR}\n"
                )
                continue

            user_input = listen_once()

            if not user_input:
                print("AI: I didn't catch anything. Try again.\n")
                continue

        if not user_input:
            continue

        # NATURAL LANGUAGE COMMAND ALIASES
        user_input = resolve_command_alias(user_input)

        if user_input == "/help":
            print(get_help_text())
            continue

        # SHOW OR CHANGE CONVERSATION SCOPE
        if user_input == "/scope":

            print(
                f"AI: Current conversation scope: "
                f"{active_conversation_scope}\n"
            )

            print("Available scopes:")
            print("- personal: Personal memories and project files")
            print("- project: Project files, without personal memories")
            print("- test: Isolated testing without personal memories or files\n")
            continue

        if user_input.startswith("/scope "):

            requested_scope = user_input[7:].strip().lower()

            if requested_scope not in CONVERSATION_SCOPES:
                print(
                    "AI: Invalid scope. Choose personal, project or test.\n"
                )
                continue

            if requested_scope == active_conversation_scope:
                print(
                    f"AI: Already using the {requested_scope} scope.\n"
                )
                continue

            try:
                new_id = conversation_store.create_conversation(
                    scope=requested_scope
                )

                active_conversation_id = new_id
                active_conversation_scope = requested_scope

                # Discard any pending personal-memory confirmation.
                pending_memory_update = None

                messages[:] = build_conversation_messages(new_id)

                pending_memory_update = None

                print(
                    f"AI: Started conversation #{new_id} "
                    f"using the {requested_scope} scope. "
                    "Previous conversations are preserved.\n"
                )

            except Exception as e:
                print(f"AI: Could not change conversation scope: {e}\n")

            continue

        # EXIT
        if is_exit_command(user_input):

            print("Goodbye!")
            break

            # Handle pending memory correction confirmation.
        if handle_pending_memory_confirmation(user_input):
            continue

        # Enforce personal-memory command permissions.
        if is_memory_command_blocked(
            user_input,
            active_conversation_scope
        ):
            print(
                "AI: Personal memory commands are unavailable "
                f"in the {active_conversation_scope} scope. "
                "Switch to /scope personal to use them.\n"
            )
            continue

        # MANUAL MEMORY
        if user_input.startswith("/remember "):

            arguments = user_input[10:].strip()

            if not arguments:
                print("AI: Please provide a memory to save.\n")
                continue

            parts = arguments.split(maxsplit=1)

            # Default importance for manually saved memories is high.
            importance = "high"
            fact = arguments

            # Optional importance argument.
            if (
                len(parts) == 2
                and parts[0].lower() in IMPORTANCE_LEVELS
            ):
                importance = parts[0].lower()
                fact = parts[1].strip()

            if fact:

                if remember(fact, importance=importance):
                    print(
                        f"AI: Memory saved! "
                        f"[{importance}]\n"
                    )
                else:
                    print("AI: This memory already exists.\n")

            continue

        # CHANGE MEMORY IMPORTANCE
        if user_input.startswith("/importance "):

            try:
                arguments = user_input[12:].strip()
                parts = arguments.split(maxsplit=1)

                if len(parts) != 2:
                    raise ValueError

                memory_id = int(parts[0])
                importance = parts[1].lower().strip()

                if importance not in IMPORTANCE_LEVELS:
                    print(
                        "AI: Importance must be critical, "
                        "high, normal or low.\n"
                    )
                    continue

                if set_memory_importance(memory_id, importance):
                    print(
                        f"AI: Memory {memory_id} "
                        f"importance changed to {importance}.\n"
                    )
                else:
                    print(
                        "AI: Memory not found or importance "
                        "already has that value.\n"
                    )

            except ValueError:
                print(
                    "AI: Use /importance ID LEVEL "
                    "(example: /importance 3 critical)\n"
                )

            continue

        # KEYWORD MEMORY SEARCH
        if user_input.startswith("/recall "):

            query = user_input[8:].strip()
            results = recall(query)

            if results:

                for item in results:
                    print(
                        f"[{item[0]}] [{item[1]}] {item[2]}"
                    )

            else:
                print("No matching memories found.")

            print()
            continue

        # SEMANTIC MEMORY SEARCH
        if user_input.startswith("/semantic "):

            query = user_input[10:].strip()

            results = semantic_recall(
                query,
                include_scores=True
            )

            if results:

                for item in results:
                    memory_id, category, content, score = item

                    print(
                        f"[{memory_id}] "
                        f"[{category}] "
                        f"[Similarity: {score:.3f}] "
                        f"{content}"
                    )

            else:
                print("No semantically matching memories found.")

            print()
            continue

        # SHOW ALL MEMORIES
        if user_input == "/memories":

            memories = memories_with_importance()

            if not memories:
                print("No memories saved yet.")

            else:

                for item in memories:
                    print(
                        f"[{item[0]}] "
                        f"[{item[3].upper()}] "
                        f"[{item[1]}] {item[2]}"
                    )

            print()
            continue

        # SHOW MEMORY HISTORY
        if user_input.startswith("/history "):

            try:
                memory_id = int(user_input[9:].strip())
                history = memory_history(memory_id)

                if history:
                    for item in history:
                        print(
                            f"[History ID: {item[0]}] "
                            f"[Memory ID: {item[1]}] "
                            f"[{item[2]}] {item[3]} "
                            f"[Archived: {item[4]}]"
                        )
                else:
                    print("No history found for this memory.")

            except ValueError:
                print("AI: Enter a valid memory ID.")

            print()
            continue

        # DELETE MEMORY
        if user_input.startswith("/forget "):

            try:

                memory_id = int(
                    user_input[8:].strip()
                )

                forget(memory_id)

                print(
                    "AI: Memory deleted if it existed.\n"
                )

            except ValueError:
                print("AI: Enter a valid memory ID.\n")

            continue

        if handle_conversation_command(user_input):
            continue

        # Restrict manual file access according to conversation scope.


        if handle_file_command(user_input):
            continue

        # PC COMMANDS AND NATURAL-LANGUAGE PC CONTROL
        if handle_pc_command(
            user_input,
            active_conversation_scope=active_conversation_scope,
            voice_mode=voice_mode,
            listen_once=listen_once,
            model=MODEL
        ):
            continue

        # AUTOMATIC MEMORY EXTRACTION
        run_automatic_memory_if_allowed(user_input)

        # NORMAL CONVERSATION
        answer_question(user_input)
