import sqlite3
import tempfile
import unittest
from pathlib import Path

from src.chat_history import ChatHistory, get_scope_permissions


class ChatHistoryTests(unittest.TestCase):

    def test_summary_is_initially_empty(self):
        conversation_id = self.history.create_conversation()

        self.assertIsNone(
            self.history.get_summary(conversation_id)
        )

    def test_save_and_get_summary(self):
        conversation_id = self.history.create_conversation()

        self.history.add_exchange(
            conversation_id,
            "I operate Haas VMCs.",
            "You operate Haas VMCs."
        )

        saved_messages = self.history.load_messages_after(
            conversation_id,
            limit=2
        )

        checkpoint = saved_messages[-1]["id"]

        self.history.save_summary(
            conversation_id,
            "The user operates Haas VMCs.",
            checkpoint
        )

        summary = self.history.get_summary(conversation_id)

        self.assertEqual(
            summary["summary"],
            "The user operates Haas VMCs."
        )
        self.assertEqual(
            summary["through_message_id"],
            checkpoint
        )

    def test_summary_checkpoint_must_be_assistant_message(self):
        conversation_id = self.history.create_conversation()

        self.history.add_exchange(
            conversation_id,
            "First question",
            "First answer"
        )

        messages = self.history.load_messages_after(
            conversation_id,
            limit=2
        )

        user_message_id = messages[0]["id"]

        with self.assertRaises(ValueError):
            self.history.save_summary(
                conversation_id,
                "A summary.",
                user_message_id
            )

    def test_summary_checkpoint_cannot_move_backwards(self):
        conversation_id = self.history.create_conversation()

        self.history.add_exchange(
            conversation_id,
            "First question",
            "First answer"
        )

        self.history.add_exchange(
            conversation_id,
            "Second question",
            "Second answer"
        )

        messages = self.history.load_messages_after(
            conversation_id,
            limit=4
        )

        first_checkpoint = messages[1]["id"]
        second_checkpoint = messages[3]["id"]

        self.history.save_summary(
            conversation_id,
            "First summary.",
            second_checkpoint
        )

        with self.assertRaises(ValueError):
            self.history.save_summary(
                conversation_id,
                "Older summary.",
                first_checkpoint
            )

    def test_load_messages_after_checkpoint(self):
        conversation_id = self.history.create_conversation()

        self.history.add_exchange(
            conversation_id,
            "First question",
            "First answer"
        )

        self.history.add_exchange(
            conversation_id,
            "Second question",
            "Second answer"
        )

        messages = self.history.load_messages_after(
            conversation_id,
            after_message_id=2
        )

        self.assertEqual(
            [item["content"] for item in messages],
            ["Second question", "Second answer"]
        )

    def test_summarization_preserves_recent_messages(self):
        conversation_id = self.history.create_conversation()

        for number in range(1, 6):
            self.history.add_exchange(
                conversation_id,
                f"User message {number}",
                f"Assistant reply {number}"
            )

        batch = self.history.load_messages_for_summarization(
            conversation_id,
            keep_recent=4,
            min_batch=6
        )

        self.assertEqual(len(batch), 6)
        self.assertEqual(batch[-1]["role"], "assistant")
        self.assertEqual(
            batch[-1]["content"],
            "Assistant reply 3"
        )

    def test_summarization_waits_for_minimum_batch(self):
        conversation_id = self.history.create_conversation()

        for number in range(1, 5):
            self.history.add_exchange(
                conversation_id,
                f"User message {number}",
                f"Assistant reply {number}"
            )

        batch = self.history.load_messages_for_summarization(
            conversation_id,
            keep_recent=4,
            min_batch=6
        )

        self.assertEqual(batch, [])

    def test_summarization_respects_character_budget(self):
        conversation_id = self.history.create_conversation()

        for number in range(1, 4):
            self.history.add_exchange(
                conversation_id,
                f"User message {number}",
                f"Assistant reply {number}"
            )

        batch = self.history.load_messages_for_summarization(
            conversation_id,
            keep_recent=2,
            min_batch=2,
            max_chars=100
        )

        self.assertEqual(len(batch), 2)
        self.assertEqual(batch[0]["role"], "user")
        self.assertEqual(batch[1]["role"], "assistant")
        self.assertEqual(batch[-1]["content"], "Assistant reply 1")

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        db_path = Path(self.temp_dir.name) / "test_history.db"

        self.history = ChatHistory(db_path)
        self.history.initialize()

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_create_conversation(self):
        conversation_id = self.history.create_conversation()

        conversation = self.history.get_conversation(conversation_id)

        self.assertIsNotNone(conversation)
        self.assertEqual(conversation["title"], "New conversation")
        self.assertEqual(
            self.history.get_latest_conversation()["id"],
            conversation_id
        )

    def test_add_exchange_and_load_messages(self):
        conversation_id = self.history.create_conversation()

        self.history.add_exchange(
            conversation_id,
            "I operate Haas VMCs.",
            "You operate Haas vertical machining centers."
        )

        messages = self.history.load_messages(conversation_id)

        self.assertEqual(
            messages,
            [
                {
                    "role": "user",
                    "content": "I operate Haas VMCs."
                },
                {
                    "role": "assistant",
                    "content": "You operate Haas vertical machining centers."
                }
            ]
        )

    def test_first_user_message_sets_conversation_title(self):
        conversation_id = self.history.create_conversation()

        self.history.add_message(
            conversation_id,
            "user",
            "Tell me about CNC machining."
        )

        conversation = self.history.get_conversation(conversation_id)

        self.assertEqual(
            conversation["title"],
            "Tell me about CNC machining."
        )

    def test_load_messages_returns_most_recent_in_order(self):
        conversation_id = self.history.create_conversation()

        for number in range(1, 4):
            self.history.add_exchange(
                conversation_id,
                f"User message {number}",
                f"Assistant reply {number}"
            )

        messages = self.history.load_messages(
            conversation_id,
            limit=4
        )

        self.assertEqual(
            [message["content"] for message in messages],
            [
                "User message 2",
                "Assistant reply 2",
                "User message 3",
                "Assistant reply 3"
            ]
        )

    def test_list_conversations(self):
        first_id = self.history.create_conversation("First chat")
        second_id = self.history.create_conversation("Second chat")

        self.history.add_exchange(
            first_id,
            "First question",
            "First answer"
        )

        conversations = self.history.list_conversations()

        self.assertEqual(len(conversations), 2)
        self.assertEqual(conversations[0]["id"], first_id)
        self.assertEqual(conversations[1]["id"], second_id)
        self.assertEqual(conversations[0]["message_count"], 2)

    def test_search_conversation_messages_stays_within_conversation(self):
        conversation_id = self.history.create_conversation()
        another_id = self.history.create_conversation()

        self.history.add_message(
            conversation_id,
            "user",
            "ORION archive retention is 45 days."
        )

        self.history.add_message(
            another_id,
            "user",
            "ORION archive retention is 120 days."
        )

        results = self.history.search_conversation_messages(
            conversation_id,
            "What is the ORION archive retention?"
        )

        self.assertEqual(len(results), 1)
        self.assertEqual(
            results[0]["conversation_id"],
            conversation_id
        )
        self.assertEqual(
            results[0]["content"],
            "ORION archive retention is 45 days."
        )

    def test_search_conversation_messages_ranks_relevant_messages(self):
        conversation_id = self.history.create_conversation()

        self.history.add_message(
            conversation_id,
            "user",
            "ORION archive retention is being reviewed."
        )

        expected = (
            "ORION completed-task archive retention is 45 days; "
            "permanent deletion after 90 days remains unresolved."
        )

        self.history.add_message(
            conversation_id,
            "user",
            expected
        )

        results = self.history.search_conversation_messages(
            conversation_id,
            "ORION archive retention 45 days 90 days unresolved"
        )

        self.assertGreaterEqual(len(results), 2)
        self.assertEqual(results[0]["content"], expected)
        self.assertGreater(results[0]["relevance"], results[1]["relevance"])

    def test_search_conversation_messages_handles_empty_queries(self):
        conversation_id = self.history.create_conversation()

        self.assertEqual(
            self.history.search_conversation_messages(
                conversation_id,
                " "
            ),
            []
        )

        self.assertEqual(
            self.history.search_conversation_messages(
                conversation_id,
                "what is the"
            ),
            []
        )

    def test_search_conversation_messages_validates_arguments(self):
        conversation_id = self.history.create_conversation()

        with self.assertRaises(ValueError):
            self.history.search_conversation_messages(
                0,
                "ORION"
            )

        with self.assertRaises(ValueError):
            self.history.search_conversation_messages(
                conversation_id,
                "ORION",
                limit=0
            )

        with self.assertRaises(ValueError):
            self.history.search_conversation_messages(
                conversation_id,
                "ORION",
                limit=True
            )

    def test_orion_regression_recovers_corrected_requirements_and_open_issues(self):
        conversation_id = self.history.create_conversation(scope="test")

        original_messages = [
            "The ORION completed-task archive retention was initially set to 30 days.",
            "Correction: ORION completed-task archive retention is 45 days, replacing the earlier 30-day requirement.",
            "ORION has conflicting requirements: retain all tasks permanently, but permanently delete tasks older than 90 days. The retention-versus-deletion conflict remains unresolved pending clarification.",
            "ORION CSV export happens only when explicitly requested and has a maximum of 500 rows.",
            "ORION timestamp timezone is undecided; neither UTC nor local time has been selected.",
            "The ORION repeated-record duplicate bug occurs at the CSV batch boundary; it has been observed but is not fixed.",
            "ORION tests for duplicate IDs, invalid statuses, CSV batch boundaries, archive preservation and repeated-record handling have not yet been implemented."
        ]

        for message in original_messages:
            self.history.add_message(
                conversation_id,
                "user",
                message
            )

        regression_queries = [
            (
                "ORION archive retention days",
                "45 days"
            ),
            (
                "ORION permanently delete 90 days conflict unresolved",
                "90 days"
            ),
            (
                "ORION CSV explicitly requested 500 rows",
                "500 rows"
            ),
            (
                "ORION timestamp timezone UTC local undecided",
                "neither UTC nor local time"
            ),
            (
                "ORION repeated-record duplicate CSV batch boundary fixed",
                "not fixed"
            ),
            (
                "ORION duplicate IDs invalid statuses CSV batch archive preservation repeated-record tests implemented",
                "not yet been implemented"
            )
        ]

        for query, expected_content in regression_queries:
            with self.subTest(query=query):
                results = self.history.search_conversation_messages(
                    conversation_id,
                    query,
                    limit=8
                )

                combined_content = "\n".join(
                    item["content"] for item in results
                )

                self.assertIn(
                    expected_content,
                    combined_content
                )

        # Both the obsolete value and its correction remain recoverable.
        archive_results = self.history.search_conversation_messages(
            conversation_id,
            "ORION archive retention days",
            limit=8
        )

        archive_content = "\n".join(
            item["content"] for item in archive_results
        )

        self.assertIn("30 days", archive_content)
        self.assertIn("45 days", archive_content)


    def test_original_conflict_retrieval_survives_summary_checkpoint(self):
        conversation_id = self.history.create_conversation(scope="test")

        original_conflict = (
            "There are conflicting requirements: all tasks must be "
            "retained permanently, but tasks older than 90 days must "
            "also be permanently deleted. This conflict is unresolved. "
            "Do not choose either requirement without clarification."
        )

        self.history.add_exchange(
            conversation_id,
            original_conflict,
            "Both requirements remain unresolved."
        )

        original_messages = self.history.load_messages_after(
            conversation_id,
            limit=2
        )

        checkpoint = original_messages[-1]["id"]

        # Deliberately omit the conflict from the rolling summary.
        self.history.save_summary(
            conversation_id,
            "ORION project requirements summary.",
            checkpoint
        )

        results = self.history.search_conversation_messages(
            conversation_id,
            "What happens to tasks older than 90 days?",
            limit=8
        )

        matching_user_messages = [
            item for item in results
            if item["role"] == "user"
            and "90 days" in item["content"]
        ]

        self.assertTrue(
            matching_user_messages,
            "Original conflict must remain searchable after summarization."
        )

        self.assertLess(
            matching_user_messages[0]["message_id"],
            checkpoint
        )

        self.assertIn(
            "unresolved",
            matching_user_messages[0]["content"].lower()
        )


    def test_search_conversation_messages_excludes_exact_question_echoes(self):
        conversation_id = self.history.create_conversation()

        query = "Under what circumstances can CSV export happen?"

        self.history.add_message(conversation_id, "user", query)
        self.history.add_message(conversation_id, "assistant", query)

        original_fact = (
            "CSV export happens only when explicitly requested. "
            "Maximum export size is 500 rows."
        )

        self.history.add_message(
            conversation_id,
            "user",
            original_fact
        )

        results = self.history.search_conversation_messages(
            conversation_id,
            query,
            limit=8
        )

        self.assertTrue(results)
        self.assertEqual(results[0]["content"], original_fact)

        for item in results:
            normalized = " ".join(
                item["content"].casefold().split()
            )
            self.assertNotEqual(
                normalized.rstrip("?!.,"),
                query.casefold().rstrip("?!.,")
            )

    def test_search_messages(self):
        conversation_id = self.history.create_conversation()

        self.history.add_exchange(
            conversation_id,
            "I operate Haas VMCs.",
            "That is CNC machining work."
        )

        results = self.history.search_messages("Haas")

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["conversation_id"], conversation_id)
        self.assertEqual(results[0]["role"], "user")
        self.assertIn("Haas", results[0]["content"])

    def test_search_empty_query_returns_no_results(self):
        self.assertEqual(self.history.search_messages(" "), [])

    def test_invalid_message_role_is_rejected(self):
        conversation_id = self.history.create_conversation()

        with self.assertRaises(ValueError):
            self.history.add_message(
                conversation_id,
                "system",
                "This should not be saved."
            )

    def test_empty_message_is_rejected(self):
        conversation_id = self.history.create_conversation()

        with self.assertRaises(ValueError):
            self.history.add_message(
                conversation_id,
                "user",
                "   "
            )

    def test_unknown_conversation_is_rejected(self):
        with self.assertRaises(ValueError):
            self.history.add_message(
                999999,
                "user",
                "This conversation does not exist."
            )

    def test_load_messages_without_limit(self):
        conversation_id = self.history.create_conversation()

        for number in range(1, 13):
            self.history.add_exchange(
                conversation_id,
                f"User {number}",
                f"Assistant {number}"
            )

        messages = self.history.load_messages(
            conversation_id,
            limit=None
        )

        self.assertEqual(len(messages), 24)
        self.assertEqual(messages[0]["content"], "User 1")
        self.assertEqual(messages[-1]["content"], "Assistant 12")

    def test_load_messages_after_without_limit(self):
        conversation_id = self.history.create_conversation()

        for number in range(1, 13):
            self.history.add_exchange(
                conversation_id,
                f"User {number}",
                f"Assistant {number}"
            )

        messages = self.history.load_messages_after(
            conversation_id,
            after_message_id=10,
            limit=None
        )

        self.assertEqual(len(messages), 14)
        self.assertEqual(messages[0]["content"], "User 6")
        self.assertEqual(messages[-1]["content"], "Assistant 12")

    def test_new_conversation_defaults_to_personal_scope(self):
        conversation_id = self.history.create_conversation()

        conversation = self.history.get_conversation(
            conversation_id
        )

        self.assertEqual(conversation["scope"], "personal")

    def test_create_conversation_with_project_scope(self):
        conversation_id = self.history.create_conversation(
            scope="project"
        )

        conversation = self.history.get_conversation(
            conversation_id
        )

        self.assertEqual(conversation["scope"], "project")

    def test_create_conversation_with_test_scope(self):
        conversation_id = self.history.create_conversation(
            scope="test"
        )

        conversation = self.history.get_conversation(
            conversation_id
        )

        self.assertEqual(conversation["scope"], "test")

    def test_invalid_scope_is_rejected(self):
        with self.assertRaises(ValueError):
            self.history.create_conversation(
                scope="unknown"
            )

    def test_existing_database_migrates_to_personal_scope(self):
        legacy_path = Path(self.temp_dir.name) / "legacy.db"

        db = sqlite3.connect(legacy_path)

        try:
            with db:
                db.execute("""
                    CREATE TABLE conversations (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        title TEXT NOT NULL DEFAULT 'New conversation',
                        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
                    )
                """)

                db.execute("""
                    INSERT INTO conversations (title)
                    VALUES ('Old conversation')
                """)

        finally:
            db.close()

        legacy_history = ChatHistory(legacy_path)
        legacy_history.initialize()

        conversation = legacy_history.get_conversation(1)

        self.assertEqual(conversation["title"], "Old conversation")
        self.assertEqual(conversation["scope"], "personal")

    def test_conversation_listing_includes_scope(self):
        conversation_id = self.history.create_conversation(
            scope="project"
        )

        conversations = self.history.list_conversations()

        self.assertEqual(conversations[0]["id"], conversation_id)
        self.assertEqual(conversations[0]["scope"], "project")

    def test_personal_scope_permissions(self):
        permissions = get_scope_permissions("personal")

        self.assertTrue(permissions["personal_memory"])
        self.assertTrue(permissions["project_files"])
        self.assertTrue(permissions["automatic_memory"])

    def test_project_scope_permissions(self):
        permissions = get_scope_permissions("project")

        self.assertFalse(permissions["personal_memory"])
        self.assertTrue(permissions["project_files"])
        self.assertFalse(permissions["automatic_memory"])

    def test_test_scope_permissions(self):
        permissions = get_scope_permissions("test")

        self.assertFalse(permissions["personal_memory"])
        self.assertFalse(permissions["project_files"])
        self.assertFalse(permissions["automatic_memory"])

    def test_unknown_scope_permissions_rejected(self):
        with self.assertRaises(ValueError):
            get_scope_permissions("unknown")

    def test_scope_permissions_cannot_modify_defaults(self):
        permissions = get_scope_permissions("test")
        permissions["personal_memory"] = True

        self.assertFalse(
            get_scope_permissions("test")["personal_memory"]
        )

    def test_update_conversation_title(self):
        conversation_id = self.history.create_conversation()

        updated_title = self.history.update_conversation_title(
            conversation_id,
            "  GUI   Improvements  "
        )

        conversation = self.history.get_conversation(
            conversation_id
        )

        self.assertEqual(updated_title, "GUI Improvements")
        self.assertEqual(
            conversation["title"],
            "GUI Improvements"
        )

    def test_update_conversation_title_rejects_empty_title(self):
        conversation_id = self.history.create_conversation()

        with self.assertRaises(ValueError):
            self.history.update_conversation_title(
                conversation_id,
                "   "
            )

    def test_update_conversation_title_rejects_unknown_conversation(self):
        with self.assertRaises(ValueError):
            self.history.update_conversation_title(
                999999,
                "Unknown conversation"
            )

    def test_delete_conversation(self):
        conversation_id = self.history.create_conversation(
            "Conversation to delete"
        )

        self.assertTrue(
            self.history.delete_conversation(conversation_id)
        )

        self.assertIsNone(
            self.history.get_conversation(conversation_id)
        )


    def test_delete_conversation_cascades_messages_and_summary(self):
        conversation_id = self.history.create_conversation()

        self.history.add_exchange(
            conversation_id,
            "First question",
            "First answer"
        )

        messages = self.history.load_messages_after(
            conversation_id,
            limit=2
        )

        self.history.save_summary(
            conversation_id,
            "Test summary",
            messages[-1]["id"]
        )

        self.history.delete_conversation(conversation_id)

        # Verify dependent records were removed by SQLite.
        db = sqlite3.connect(self.history.db_path)

        try:
            message_count = db.execute(
                """
                SELECT COUNT(*)
                FROM conversation_messages
                WHERE conversation_id = ?
                """,
                (conversation_id,)
            ).fetchone()[0]

            summary_count = db.execute(
                """
                SELECT COUNT(*)
                FROM conversation_summaries
                WHERE conversation_id = ?
                """,
                (conversation_id,)
            ).fetchone()[0]

        finally:
            db.close()

        self.assertEqual(message_count, 0)
        self.assertEqual(summary_count, 0)

        self.assertIsNone(
            self.history.get_conversation(conversation_id)
        )


    def test_delete_unknown_conversation(self):
        with self.assertRaises(ValueError):
            self.history.delete_conversation(999999)


    def test_get_latest_exchange(self):
        conversation_id = self.history.create_conversation()

        self.history.add_exchange(
            conversation_id,
            "Original question",
            "Original answer"
        )

        exchange = self.history.get_latest_exchange(conversation_id)

        self.assertEqual(
            exchange["user"]["role"],
            "user"
        )
        self.assertEqual(
            exchange["user"]["content"],
            "Original question"
        )
        self.assertEqual(
            exchange["assistant"]["role"],
            "assistant"
        )
        self.assertEqual(
            exchange["assistant"]["content"],
            "Original answer"
        )

    def test_get_latest_exchange_returns_none_when_empty(self):
        conversation_id = self.history.create_conversation()

        self.assertIsNone(
            self.history.get_latest_exchange(conversation_id)
        )

    def test_get_latest_exchange_returns_none_for_incomplete_exchange(self):
        conversation_id = self.history.create_conversation()

        self.history.add_message(
            conversation_id,
            "user",
            "Question without an answer"
        )

        self.assertIsNone(
            self.history.get_latest_exchange(conversation_id)
        )

    def test_replace_latest_exchange_preserves_message_ids(self):
        conversation_id = self.history.create_conversation()

        self.history.add_exchange(
            conversation_id,
            "Original question",
            "Original answer"
        )

        before = self.history.get_latest_exchange(conversation_id)

        result = self.history.replace_latest_exchange(
            conversation_id,
            "Edited question",
            "Regenerated answer",
            expected_user_message_id=before["user"]["id"],
            expected_assistant_message_id=before["assistant"]["id"]
        )

        after = self.history.get_latest_exchange(conversation_id)

        self.assertEqual(result["user_id"], before["user"]["id"])
        self.assertEqual(
            result["assistant_id"],
            before["assistant"]["id"]
        )

        self.assertEqual(
            after["user"]["content"],
            "Edited question"
        )
        self.assertEqual(
            after["assistant"]["content"],
            "Regenerated answer"
        )

        self.assertEqual(
            len(self.history.load_messages(conversation_id)),
            2
        )

    def test_replace_latest_exchange_invalidates_stale_summary(self):
        conversation_id = self.history.create_conversation()

        self.history.add_exchange(
            conversation_id,
            "Original question",
            "Original answer"
        )

        exchange = self.history.get_latest_exchange(conversation_id)

        self.history.save_summary(
            conversation_id,
            "Summary containing the original exchange.",
            exchange["assistant"]["id"]
        )

        self.history.replace_latest_exchange(
            conversation_id,
            "Edited question",
            "New answer",
            expected_user_message_id=exchange["user"]["id"],
            expected_assistant_message_id=exchange["assistant"]["id"]
        )

        self.assertIsNone(
            self.history.get_summary(conversation_id)
        )

    def test_replace_latest_exchange_rejects_incomplete_exchange(self):
        conversation_id = self.history.create_conversation()

        self.history.add_message(
            conversation_id,
            "user",
            "Incomplete question"
        )

        with self.assertRaises(ValueError):
            self.history.replace_latest_exchange(
                conversation_id,
                "Edited question",
                "New answer",
                expected_user_message_id=1,
                expected_assistant_message_id=2
            )

    def test_replace_latest_exchange_rejects_stale_message_ids(self):
        conversation_id = self.history.create_conversation()

        self.history.add_exchange(
            conversation_id,
            "Original question",
            "Original answer"
        )

        original_exchange = self.history.get_latest_exchange(
            conversation_id
        )

        # Simulate another operation adding a newer exchange.
        self.history.add_exchange(
            conversation_id,
            "Newer question",
            "Newer answer"
        )

        history_before = self.history.load_messages(conversation_id)

        with self.assertRaisesRegex(ValueError, "changed"):
            self.history.replace_latest_exchange(
                conversation_id,
                "Edited original question",
                "Replacement answer",
                expected_user_message_id=original_exchange["user"]["id"],
                expected_assistant_message_id=original_exchange["assistant"]["id"]
            )

        # Nothing in the database should have been overwritten.
        self.assertEqual(
            self.history.load_messages(conversation_id),
            history_before
        )

    def test_search_conversations_matches_titles(self):
        matching_id = self.history.create_conversation(
            "ORION project planning"
        )
        self.history.create_conversation("General discussion")

        results = self.history.search_conversations("ORION")

        self.assertEqual(
            [item["id"] for item in results],
            [matching_id]
        )

    def test_search_conversations_matches_message_content(self):
        matching_id = self.history.create_conversation(
            "General discussion"
        )

        self.history.add_exchange(
            matching_id,
            "What is the ORION archive retention?",
            "The retention period is 45 days."
        )

        self.history.create_conversation("Unrelated conversation")

        results = self.history.search_conversations("ORION archive")

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["id"], matching_id)
        self.assertEqual(results[0]["message_count"], 2)

    def test_search_conversations_handles_empty_queries_and_invalid_limits(self):
        self.assertEqual(
            self.history.search_conversations(" "),
            []
        )

        with self.assertRaises(ValueError):
            self.history.search_conversations("ORION", limit=0)

        with self.assertRaises(ValueError):
            self.history.search_conversations("ORION", limit=True)

if __name__ == "__main__":
    unittest.main()