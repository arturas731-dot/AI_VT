import unittest
import io
from contextlib import redirect_stdout
from unittest.mock import patch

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

if __name__ == "__main__":
    unittest.main()