import unittest
import io
from contextlib import redirect_stdout
from unittest.mock import Mock, patch

import src.chat as chat

from src.memory import (
    normalize_importance,
    expand_search_query,
    cosine_similarity,
    extract_identifiers,
    memory_time_context,
)

from src.chat import (
    normalize_memory_content,
    is_supported_automatic_add,
    should_extract_memory,
    might_be_pc_request,
    is_historical_question,
    is_original_question,
    normalize_command_text,
    resolve_command_alias,
    is_exit_command,
    is_stop_voice_command,
    get_help_text,
    initialize_assistant,
    is_safe_automatic_update,
    is_plausible_conflict,
)


class MemoryLogicTests(unittest.TestCase):

    def test_importance_normalization(self):
        self.assertEqual(normalize_importance(" HIGH "), "high")
        self.assertEqual(normalize_importance("CRITICAL"), "critical")
        self.assertEqual(normalize_importance("invalid"), "normal")

    def test_memory_normalization(self):
        result = normalize_memory_content(
            "My Favorite Color is Purple!"
        )
        self.assertEqual(result, "my favorite color is purple")

    def test_search_expansion_preserves_question(self):
        question = "What is my favorite color?"
        result = expand_search_query(question)

        self.assertIn(question, result)
        self.assertIn("Related context:", result)
        self.assertIn("favorite colors", result)

    def test_unrelated_search_is_unchanged(self):
        question = "Tell me about the weather"
        self.assertEqual(expand_search_query(question), question)

    def test_cosine_similarity(self):
        self.assertAlmostEqual(
            cosine_similarity([1, 0], [1, 0]),
            1.0
        )

        self.assertAlmostEqual(
            cosine_similarity([1, 0], [0, 1]),
            0.0
        )

    def test_cosine_similarity_invalid_vectors(self):
        invalid_cases = [
            ([1, 2], [1]),
            ([0, 0], [1, 2]),
            (None, [1, 0]),
            ([1, 0], None),
            ([], [1, 0]),
            ([1, float("nan")], [1, 0]),
            ([1, float("inf")], [1, 0]),
            ([True, 0], [1, 0]),
            (["1", 0], [1, 0]),
        ]

        for vector_a, vector_b in invalid_cases:
            with self.subTest(vector_a=vector_a, vector_b=vector_b):
                self.assertEqual(
                    cosine_similarity(vector_a, vector_b),
                    0.0
                )

    def test_identifier_extraction(self):
        result = extract_identifiers("BMW 530d G30")
        self.assertEqual(result, {"530d", "g30"})

    def test_memory_time_context(self):
        self.assertEqual(
            memory_time_context("I previously owned a BMW"),
            "past"
        )

        self.assertEqual(
            memory_time_context("I currently own a BMW"),
            "current"
        )


class AssistantLogicTests(unittest.TestCase):

    def test_assistant_initialization(self):

        output = io.StringIO()

        with (
            patch("src.chat.initialize") as initialize_mock,
            patch(
                "src.chat.backfill_embeddings",
                return_value=0
            ) as backfill_mock,
            redirect_stdout(output)
        ):
            initialize_assistant()

        initialize_mock.assert_called_once()
        backfill_mock.assert_called_once()

        self.assertIn(
            "AI Assistant started!",
            output.getvalue()
        )

    def test_startup_survives_embedding_failure(self):

        output = io.StringIO()

        with (
            patch("src.chat.initialize"),
            patch(
                "src.chat.backfill_embeddings",
                side_effect=RuntimeError("Test failure")
            ),
            redirect_stdout(output)
        ):
            initialize_assistant()

        self.assertIn(
            "Memory initialization warning",
            output.getvalue()
        )

    def test_valid_automatic_memory(self):
        self.assertTrue(
            is_supported_automatic_add(
                "My favorite color is purple",
                "User's favorite color is purple"
            )
        )

    def test_reject_unsupported_memory(self):
        self.assertFalse(
            is_supported_automatic_add(
                "This is my favorite color",
                "User's favorite color is This"
            )
        )

    def test_greeting_skips_memory_extraction(self):
        self.assertFalse(
            should_extract_memory("Hello, how are you?")
        )

    def test_question_skips_memory_extraction(self):
        self.assertFalse(
            should_extract_memory("What is my favorite color?")
        )

    def test_personal_fact_triggers_memory_extraction(self):
        self.assertTrue(
            should_extract_memory("My favorite color is purple.")
        )

    def test_pc_request_detection(self):
        self.assertTrue(
            might_be_pc_request("What is my CPU usage?")
        )

        self.assertTrue(
            might_be_pc_request("How much RAM is Firefox using?")
        )

        self.assertTrue(
            might_be_pc_request("Open Firefox")
        )

    def test_normal_conversation_skips_pc_detection(self):
        self.assertFalse(
            might_be_pc_request("Hello, how are you?")
        )

        self.assertFalse(
            might_be_pc_request("What is my favorite color?")
        )

    def test_historical_question_detection(self):
        self.assertTrue(
            is_historical_question(
                "What did I previously own?"
            )
        )

    def test_original_question_detection(self):
        self.assertTrue(
            is_original_question(
                "What was my original favorite number?"
            )
        )

    def test_command_normalization(self):
        self.assertEqual(normalize_command_text(" EXIT! "), "exit")
        self.assertEqual(normalize_command_text(" /MEMORIES. "), "/memories")

    def test_exit_commands(self):
        for command in ["exit", "Exit.", "EXIT!", "quit", "/exit."]:
            with self.subTest(command=command):
                self.assertTrue(is_exit_command(command))

    def test_non_exit_command(self):
        self.assertFalse(is_exit_command("Hello"))

    def test_voice_stop_commands(self):
        for command in ["stop listening", "Stop Listening.", "STOP VOICE!"]:
            with self.subTest(command=command):
                self.assertTrue(is_stop_voice_command(command))

    def test_non_voice_stop_command(self):
        self.assertFalse(is_stop_voice_command("Hello"))

    def test_command_aliases(self):
        self.assertEqual(
            resolve_command_alias("Show my memories!"),
            "/memories"
        )

        self.assertEqual(
            resolve_command_alias("List files."),
            "/files"
        )

    def test_help_aliases(self):
        for command in ["help", "commands", "show help"]:
            with self.subTest(command=command):
                self.assertEqual(resolve_command_alias(command), "/help")

    def test_help_text_lists_supported_commands(self):
        help_text = get_help_text()
        for command in [
            "/help", "/voice", "/listen", "/remember", "/recall",
            "/semantic", "/memories", "/importance", "/history",
            "/forget", "/files", "/read", "/apps", "/openfolder",
            "/openfile", "/system", "/cpu", "/ram", "/gpu", "/disk",
            "/battery", "/processes", "/topcpu", "/clear", "/exit",
        ]:
            with self.subTest(command=command):
                self.assertIn(command, help_text)

    def test_unknown_command_remains_unchanged(self):
        self.assertEqual(
            resolve_command_alias("Hello there"),
            "Hello there"
        )

    def test_cnc_work_fact_accepts_simple_word_variations(self):
        self.assertTrue(
            is_supported_automatic_add(
                "I operate Haas vmc's and make a lot of parts "
                "for all kinds of different customers mostly "
                "related to medicine, lasers and photonics.",
                "User operates Haas VMCs and makes parts "
                "related to medicine, lasers and photonics."
            )
        )


    def test_automatic_add_rejects_invented_work_details(self):
        self.assertFalse(
            is_supported_automatic_add(
                "I operate Haas VMCs and make parts for customers.",
                "User operates Haas VMCs and manufactures "
                "aerospace components for defense customers."
            )
        )


    def test_historical_hobby_is_supported_as_separate_memory(self):
        self.assertTrue(
            is_supported_automatic_add(
                "I used to like tinkering with car's, "
                "but now it just feels like a chore.",
                "User used to like tinkering with cars; "
                "it now feels like a chore."
            )
        )


    def test_historical_hobby_does_not_update_vehicle_memory(self):
        user_input = (
            "I used to like tinkering with cars, "
            "but now it feels like a chore."
        )

        old_fact = "User owns a BMW 530d E61"
        new_fact = "User used to like tinkering with cars"

        self.assertFalse(
            is_safe_automatic_update(
                user_input, old_fact, new_fact
            )
        )

        self.assertFalse(
            is_plausible_conflict(
                user_input, old_fact, new_fact
            )
        )


    def test_explicit_vehicle_replacement_is_still_allowed(self):
        self.assertTrue(
            is_safe_automatic_update(
                "I sold my BMW 530d E61 and bought "
                "a BMW 530e G31.",
                "User owns a BMW 530d E61",
                "User owns a BMW 530e G31"
            )
        )


    def test_short_cnc_statement_triggers_memory_extraction(self):
        self.assertTrue(
            should_extract_memory("I operate Haas VMCs.")
        )

    def test_automatic_add_rejects_isolated_fact_fragments(self):
        source = (
            "I operate Haas VMCs and make parts related "
            "to medicine, lasers and photonics."
        )

        for fragment in [
            "Haas VMCs",
            "Medicine",
            "Lasers",
            "Photonics"
        ]:
            with self.subTest(fragment=fragment):
                self.assertFalse(
                    is_supported_automatic_add(source, fragment)
                )

    def test_cnc_fact_accepts_verb_form_variations(self):
        source = (
            "I operate Haas VMCs and make parts for customers "
            "mostly related to medicine, lasers and photonics."
        )

        fact = (
            "User operates Haas VMCs and makes parts related "
            "to medicine, lasers, and photonics."
        )

        self.assertTrue(
            is_supported_automatic_add(source, fact)
        )


class AnswerQuestionScopeTests(unittest.TestCase):

    QUESTION = "Explain how project file indexing works."

    def run_answer_in_scope(self, scope):
        test_messages = [
            {"role": "system", "content": "Test system prompt"}
        ]

        with (
            patch.object(chat, "active_conversation_scope", scope),
            patch.object(chat, "active_conversation_id", None),
            patch.object(chat, "messages", test_messages),
            patch.object(
                chat,
                "get_relevant_memories",
                return_value=([], [])
            ) as memory_search,
            patch.object(
                chat,
                "search_files",
                return_value=""
            ) as file_search,
            patch.object(
                chat.ollama,
                "chat",
                return_value={
                    "message": {"content": "Test answer"}
                }
            ) as model_chat,
        ):
            result = chat.answer_question(self.QUESTION)

        return result, memory_search, file_search, model_chat

    def test_personal_scope_searches_memories_and_files(self):
        result, memory_search, file_search, model_chat = (
            self.run_answer_in_scope("personal")
        )

        self.assertTrue(result)
        memory_search.assert_called_once_with(self.QUESTION)
        file_search.assert_called_once_with(self.QUESTION)
        model_chat.assert_called_once()

    def test_project_scope_skips_personal_memories(self):
        result, memory_search, file_search, model_chat = (
            self.run_answer_in_scope("project")
        )

        self.assertTrue(result)
        memory_search.assert_not_called()
        file_search.assert_called_once_with(self.QUESTION)
        model_chat.assert_called_once()

    def test_test_scope_skips_memories_and_project_files(self):
        result, memory_search, file_search, model_chat = (
            self.run_answer_in_scope("test")
        )

        self.assertTrue(result)
        memory_search.assert_not_called()
        file_search.assert_not_called()
        model_chat.assert_called_once()



class AutomaticMemoryScopeTests(unittest.TestCase):

    def test_personal_scope_runs_memory_extraction(self):
        with (
            patch.object(chat, "should_extract_memory", return_value=True),
            patch.object(chat, "automatic_memory") as extract
        ):
            result = chat.run_automatic_memory_if_allowed(
                "My favorite color is purple.",
                scope="personal"
            )

        self.assertTrue(result)
        extract.assert_called_once_with(
            "My favorite color is purple."
        )

    def test_personal_scope_skips_non_memory_message(self):
        with (
            patch.object(chat, "should_extract_memory", return_value=False),
            patch.object(chat, "automatic_memory") as extract
        ):
            result = chat.run_automatic_memory_if_allowed(
                "Hello!",
                scope="personal"
            )

        self.assertFalse(result)
        extract.assert_not_called()

    def test_project_scope_never_extracts_personal_memory(self):
        with (
            patch.object(chat, "should_extract_memory") as should_extract,
            patch.object(chat, "automatic_memory") as extract
        ):
            result = chat.run_automatic_memory_if_allowed(
                "My favorite color is purple.",
                scope="project"
            )

        self.assertFalse(result)
        should_extract.assert_not_called()
        extract.assert_not_called()

    def test_test_scope_never_extracts_personal_memory(self):
        with (
            patch.object(chat, "should_extract_memory") as should_extract,
            patch.object(chat, "automatic_memory") as extract
        ):
            result = chat.run_automatic_memory_if_allowed(
                "My favorite color is purple.",
                scope="test"
            )

        self.assertFalse(result)
        should_extract.assert_not_called()
        extract.assert_not_called()



class ConversationSummaryUpdateTests(unittest.TestCase):

    def setUp(self):
        self.conversation_id = 12

        self.previous_summary = (
            "PROJECT AND TECHNICAL STATE\n"
            "- ORION archive retention: 30 days.\n"
        )

        self.batch = [
            {
                "id": 101,
                "role": "user",
                "content": "Completed tasks should be archived for 30 days."
            },
            {
                "id": 102,
                "role": "assistant",
                "content": "The archive retention is 30 days."
            },
            {
                "id": 103,
                "role": "user",
                "content": (
                    "Correction: retain completed tasks for 45 days. "
                    "Keep all tasks permanently, but permanently delete "
                    "tasks older than 90 days. These requirements conflict; "
                    "do not decide between them yet."
                )
            },
            {
                "id": 104,
                "role": "assistant",
                "content": "Both requirements remain unresolved."
            }
        ]

        self.store = Mock()

        self.store.get_summary.return_value = {
            "summary": self.previous_summary,
            "through_message_id": 100
        }

        self.store.load_messages_for_summarization.return_value = (
            self.batch
        )

    def run_update(self, response_content):
        response = {
            "message": {
                "content": response_content
            }
        }

        with (
            patch.object(chat, "conversation_store", self.store),
            patch.object(
                chat.ollama,
                "chat",
                return_value=response
            ) as model_mock,
            redirect_stdout(io.StringIO())
        ):
            result = chat.update_conversation_summary(
                self.conversation_id
            )

        return result, model_mock

    def test_summary_receives_previous_facts_and_new_corrections(self):
        generated_summary = (
            "PROJECT AND TECHNICAL STATE\n"
            "- ORION completed-task archive retention: 45 days.\n"
            "- Permanent retention and deletion after 90 days conflict.\n"
            "OPEN TASKS AND UNRESOLVED ISSUES\n"
            "- Retention conflict remains unresolved."
        )

        result, model_mock = self.run_update(generated_summary)

        self.assertTrue(result)

        prompt = model_mock.call_args.kwargs["messages"][0]["content"]

        self.assertIn(self.previous_summary, prompt)
        self.assertIn("30 days", prompt)
        self.assertIn("45 days", prompt)
        self.assertIn("90 days", prompt)
        self.assertIn("conflict", prompt.lower())

        self.store.save_summary.assert_called_once_with(
            self.conversation_id,
            generated_summary,
            104
        )

    def test_empty_summary_preserves_existing_summary(self):
        result, model_mock = self.run_update("   ")

        self.assertFalse(result)
        model_mock.assert_called_once()
        self.store.save_summary.assert_not_called()

    def test_oversized_summary_preserves_existing_summary(self):
        with patch.object(chat, "SUMMARY_MAX_OUTPUT_CHARS", 20):
            result, model_mock = self.run_update(
                "This generated summary is deliberately too long."
            )

        self.assertFalse(result)
        model_mock.assert_called_once()
        self.store.save_summary.assert_not_called()

    def test_model_failure_preserves_existing_summary(self):
        with (
            patch.object(chat, "conversation_store", self.store),
            patch.object(
                chat.ollama,
                "chat",
                side_effect=RuntimeError("Simulated Ollama failure")
            ),
            redirect_stdout(io.StringIO())
        ):
            result = chat.update_conversation_summary(
                self.conversation_id
            )

        self.assertFalse(result)
        self.store.save_summary.assert_not_called()

    def test_empty_batch_does_not_call_model_or_overwrite_summary(self):
        self.store.load_messages_for_summarization.return_value = []

        with (
            patch.object(chat, "conversation_store", self.store),
            patch.object(chat.ollama, "chat") as model_mock,
            redirect_stdout(io.StringIO())
        ):
            result = chat.update_conversation_summary(
                self.conversation_id
            )

        self.assertFalse(result)
        model_mock.assert_not_called()
        self.store.save_summary.assert_not_called()




class ConversationSourceRetrievalTests(unittest.TestCase):

    def run_with_retrieval(self, retrieval_result=None, retrieval_error=None):
        store = Mock()

        if retrieval_error is not None:
            store.search_conversation_messages.side_effect = retrieval_error
        else:
            store.search_conversation_messages.return_value = (
                retrieval_result or []
            )

        test_messages = [
            {"role": "system", "content": "Test system prompt"}
        ]

        with (
            patch.object(chat, "active_conversation_scope", "project"),
            patch.object(chat, "active_conversation_id", 77),
            patch.object(chat, "messages", test_messages),
            patch.object(chat, "conversation_store", store),
            patch.object(chat, "search_files", return_value=""),
            patch.object(chat, "update_conversation_summary"),
            patch.object(chat, "build_conversation_messages", return_value=[]),
            patch.object(
                chat.ollama,
                "chat",
                return_value={
                    "message": {"content": "Test answer"}
                }
            ) as model_mock,
            redirect_stdout(io.StringIO())
        ):
            result = chat.answer_question(
                "What was the ORION archive retention requirement?"
            )

        return result, store, model_mock

    def test_answer_receives_original_messages_from_active_conversation(self):
        original = {
            "message_id": 321,
            "conversation_id": 77,
            "role": "user",
            "content": (
                "Correction: ORION completed-task archive retention "
                "is 45 days. Deletion after 90 days remains unresolved."
            ),
            "relevance": 4
        }

        result, store, model_mock = self.run_with_retrieval(
            retrieval_result=[original]
        )

        self.assertTrue(result)

        store.search_conversation_messages.assert_called_once_with(
            77,
            "What was the ORION archive retention requirement?",
            limit=8
        )

        model_messages = model_mock.call_args.kwargs["messages"]
        user_message = next(
            item for item in model_messages
            if item["role"] == "user"
        )

        self.assertIn("RELEVANT ORIGINAL MESSAGES", user_message["content"])
        self.assertIn("Original message #321 | user", user_message["content"])
        self.assertIn("45 days", user_message["content"])
        self.assertIn("90 days", user_message["content"])
        self.assertIn("unresolved", user_message["content"])

    def test_retrieval_failure_does_not_prevent_answer(self):
        result, store, model_mock = self.run_with_retrieval(
            retrieval_error=RuntimeError("Simulated database error")
        )

        self.assertTrue(result)
        store.search_conversation_messages.assert_called_once()
        model_mock.assert_called_once()




class UnresolvedConflictGuardTests(unittest.TestCase):

    SOURCE = (
        "The original completed-task archive retention requirement "
        "was 30 days. This was corrected to 45 days. The 30-day "
        "requirement is superseded. There are conflicting requirements: "
        "all tasks must be retained permanently, but tasks older than "
        "90 days must also be permanently deleted. This conflict is "
        "unresolved. Do not choose either requirement without clarification."
    )

    def make_source_message(self, role="user"):
        return {
            "message_id": 321,
            "conversation_id": 77,
            "role": role,
            "content": self.SOURCE
        }

    def test_detects_90_day_conflict(self):
        conflict = chat.find_relevant_unresolved_conflict(
            "What happens to tasks older than 90 days?",
            [self.make_source_message()]
        )

        self.assertIsNotNone(conflict)
        self.assertIn("90 days", conflict)
        self.assertIn("unresolved", conflict.lower())

    def test_does_not_block_45_day_archive_question(self):
        conflict = chat.find_relevant_unresolved_conflict(
            "What is the archive retention period?",
            [self.make_source_message()]
        )

        self.assertIsNone(conflict)

    def test_assistant_message_does_not_establish_conflict(self):
        conflict = chat.find_relevant_unresolved_conflict(
            "What happens to tasks older than 90 days?",
            [self.make_source_message(role="assistant")]
        )

        self.assertIsNone(conflict)

    def run_answer(self, question):
        store = Mock()
        store.search_conversation_messages.return_value = [
            self.make_source_message()
        ]

        test_messages = [
            {"role": "system", "content": "Test system prompt"}
        ]

        output = io.StringIO()

        with (
            patch.object(chat, "active_conversation_scope", "project"),
            patch.object(chat, "active_conversation_id", 77),
            patch.object(chat, "messages", test_messages),
            patch.object(chat, "conversation_store", store),
            patch.object(chat, "search_files", return_value=""),
            patch.object(chat, "update_conversation_summary"),
            patch.object(
                chat,
                "build_conversation_messages",
                return_value=[
                    {"role": "system", "content": "Test system prompt"}
                ]
            ),
            patch.object(
                chat.ollama,
                "chat",
                return_value={
                    "message": {"content": "The archive retention is 45 days."}
                }
            ) as model_mock,
            redirect_stdout(output)
        ):
            result = chat.answer_question(question)

        return result, output.getvalue(), model_mock, store

    def test_90_day_conflict_bypasses_model(self):
        result, output, model_mock, store = self.run_answer(
            "What happens to tasks older than 90 days?"
        )

        self.assertTrue(result)
        model_mock.assert_not_called()
        store.add_exchange.assert_called_once()
        self.assertIn("unresolved conflict", output.lower())
        self.assertIn("90 days", output)
        self.assertIn("Please clarify", output)

    def test_45_day_archive_question_still_uses_model(self):
        result, output, model_mock, store = self.run_answer(
            "What is the archive retention period?"
        )

        self.assertTrue(result)
        model_mock.assert_called_once()
        store.add_exchange.assert_called_once()
        self.assertIn("45 days", output)





class SummaryAuthorityRulesTests(unittest.TestCase):

    def test_restored_conversation_uses_saved_token_calibration(self):
        store = Mock()
        store.get_summary.return_value = None

        original_messages = [
            {"role": "user", "content": "Previous question"},
            {"role": "assistant", "content": "Previous answer"}
        ]
        store.load_messages.return_value = original_messages

        with (
            patch.object(chat, "conversation_store", store),
            patch.object(
                chat,
                "load_token_calibration",
                return_value=4.75
            ) as calibration_mock,
            patch.object(
                chat,
                "fit_messages_to_budget",
                side_effect=lambda candidate, **kwargs: candidate
            ) as fit_mock
        ):
            result = chat.build_conversation_messages(77)

        calibration_mock.assert_called_once_with(
            chat.MODEL,
            chat.CONTEXT_CHARS_PER_TOKEN
        )

        self.assertEqual(
            fit_mock.call_args.kwargs["chars_per_token"],
            4.75
        )

        self.assertEqual(result[1:], original_messages)

    def test_original_user_messages_override_rolling_summary(self):
        store = Mock()

        store.get_summary.return_value = {
            "summary": "The archive retention period is 30 days.",
            "through_message_id": 100
        }

        correction = {
            "id": 101,
            "role": "user",
            "content": (
                "Correction: the archive retention period is 45 days. "
                "The earlier 30-day requirement is superseded."
            )
        }

        store.load_messages_after.return_value = [correction]

        with (
            patch.object(chat, "conversation_store", store),
            patch.object(
                chat,
                "fit_messages_to_budget",
                side_effect=lambda candidate, **kwargs: candidate
            )
        ):
            result = chat.build_conversation_messages(77)

        system_content = result[0]["content"]

        self.assertIn("NON-AUTHORITATIVE REFERENCE", system_content)
        self.assertIn(
            "Original user-authored messages always take precedence",
            system_content
        )
        self.assertIn(
            "Assistant suggestions are not decisions",
            system_content
        )
        self.assertEqual(result[1]["content"], correction["content"])

    def test_summary_prompt_requires_explicit_user_acceptance(self):
        store = Mock()
        store.get_summary.return_value = None
        store.load_messages_for_summarization.return_value = [
            {"id": 1, "role": "assistant", "content": "I suggest SQLite."},
            {"id": 2, "role": "user", "content": "What are the alternatives?"}
        ]

        with (
            patch.object(chat, "conversation_store", store),
            patch.object(
                chat.ollama,
                "chat",
                return_value={
                    "message": {"content": "A test summary."}
                }
            ) as model_mock,
            redirect_stdout(io.StringIO())
        ):
            result = chat.update_conversation_summary(77)

        self.assertTrue(result)

        prompt = model_mock.call_args.kwargs["messages"][0]["content"]

        self.assertIn(
            "explicitly accepts them in a later user message",
            prompt
        )
        self.assertIn(
            "Silence and lack of objection are not acceptance",
            prompt
        )
        self.assertIn(
            "Keep unaccepted proposals separate from confirmed decisions",
            prompt
        )





class DecisionAcceptanceSummaryTests(unittest.TestCase):

    def test_explicitly_accepted_recommendation_reaches_summary(self):
        store = Mock()
        store.get_summary.return_value = None

        batch = [
            {
                "id": 501,
                "role": "assistant",
                "content": (
                    "I recommend using UTC for the test project's timestamps."
                )
            },
            {
                "id": 502,
                "role": "user",
                "content": (
                    "I accept your recommendation. "
                    "Use UTC for this test project's timestamps."
                )
            }
        ]

        store.load_messages_for_summarization.return_value = batch

        generated_summary = (
            "DECISIONS AND PREFERENCES\n"
            "- User explicitly accepted UTC for the test project's timestamps."
        )

        with (
            patch.object(chat, "conversation_store", store),
            patch.object(
                chat.ollama,
                "chat",
                return_value={
                    "message": {"content": generated_summary}
                }
            ) as model_mock,
            redirect_stdout(io.StringIO())
        ):
            result = chat.update_conversation_summary(88)

        self.assertTrue(result)

        prompt = model_mock.call_args.kwargs["messages"][0]["content"]

        self.assertIn("I recommend using UTC", prompt)
        self.assertIn("I accept your recommendation", prompt)
        self.assertIn("Use UTC", prompt)

        store.save_summary.assert_called_once_with(
            88,
            generated_summary,
            502
        )

class AnswerQuestionContextFailureTests(unittest.TestCase):

    def test_context_failure_does_not_crash_assistant(self):

        output = io.StringIO()

        test_messages = [
            {"role": "system", "content": "Test system prompt"}
        ]

        with (
            patch.object(chat, "messages", test_messages),
            patch.object(
                chat,
                "_build_answer_context",
                side_effect=RuntimeError("Simulated database failure")
            ),
            redirect_stdout(output)
        ):
            result = chat.answer_question("Test question")

        self.assertFalse(result)

        self.assertIn(
            "Could not retrieve response context",
            output.getvalue()
        )

        self.assertEqual(len(test_messages), 1)

if __name__ == "__main__":
    unittest.main()