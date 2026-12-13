import io
import unittest
from contextlib import redirect_stdout
from unittest.mock import Mock

from src.assistant_startup import initialize_assistant


class AssistantStartupTests(unittest.TestCase):

    def setUp(self):
        self.initialize_memory = Mock()

        self.store = Mock()
        self.store.get_latest_conversation.return_value = {
            "id": 42,
            "scope": "project"
        }
        self.store.get_summary.return_value = {
            "summary": "Previous discussion",
            "through_message_id": 20
        }

        self.build_messages = Mock(return_value=[
            {"role": "system", "content": "System prompt"},
            {"role": "user", "content": "Previous question"},
            {"role": "assistant", "content": "Previous answer"}
        ])

        self.backfill = Mock(return_value=0)

        self.messages = [
            {"role": "system", "content": "Old prompt"}
        ]

        self.active_state = {}

        def set_active_conversation(conversation_id, scope):
            self.active_state["id"] = conversation_id
            self.active_state["scope"] = scope

        self.set_active = set_active_conversation

    def run_startup(self):
        output = io.StringIO()

        with redirect_stdout(output):
            initialize_assistant(
                initialize_memory=self.initialize_memory,
                conversation_store=self.store,
                build_conversation_messages=self.build_messages,
                default_conversation_scope="personal",
                set_active_conversation=self.set_active,
                messages=self.messages,
                backfill_embeddings=self.backfill,
                model="test-model"
            )

        return output.getvalue()

    def test_restores_latest_conversation(self):
        output = self.run_startup()

        self.initialize_memory.assert_called_once()
        self.store.initialize.assert_called_once()
        self.store.get_latest_conversation.assert_called_once()

        self.build_messages.assert_called_once_with(42)

        self.assertEqual(self.active_state, {
            "id": 42,
            "scope": "project"
        })

        self.assertEqual(len(self.messages), 3)
        self.assertIn("Restored conversation #42", output)
        self.assertIn("2 recent messages", output)
        self.assertIn("older summary loaded", output)
        self.assertIn("AI Assistant started!", output)

    def test_creates_conversation_when_none_exists(self):
        self.store.get_latest_conversation.return_value = None
        self.store.create_conversation.return_value = 55

        output = self.run_startup()

        self.store.create_conversation.assert_called_once_with(
            scope="personal"
        )

        self.build_messages.assert_not_called()

        self.assertEqual(self.active_state, {
            "id": 55,
            "scope": "personal"
        })

        self.assertIn("Started conversation #55", output)

    def test_reports_successful_embedding_backfill(self):
        self.backfill.return_value = 3

        output = self.run_startup()

        self.assertIn("Updated 3 old memories", output)

    def test_reports_embeddings_already_up_to_date(self):
        self.backfill.return_value = 0

        output = self.run_startup()

        self.assertIn("Existing embeddings are up to date", output)

    def test_embedding_failure_does_not_abort_startup(self):
        self.backfill.side_effect = RuntimeError("Simulated failure")

        output = self.run_startup()

        self.assertIn("Memory initialization warning", output)
        self.assertIn("Simulated failure", output)
        self.assertIn("AI Assistant started!", output)

    def test_database_initialization_failure_propagates(self):
        self.initialize_memory.side_effect = RuntimeError(
            "Database unavailable"
        )

        with self.assertRaisesRegex(
            RuntimeError,
            "Database unavailable"
        ):
            self.run_startup()

        self.store.initialize.assert_not_called()


if __name__ == "__main__":
    unittest.main()