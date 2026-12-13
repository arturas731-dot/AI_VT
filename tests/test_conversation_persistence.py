import io
import unittest
from contextlib import redirect_stdout
from unittest.mock import Mock

from src.conversation_persistence import persist_conversation_exchange


class ConversationPersistenceTests(unittest.TestCase):

    def setUp(self):
        self.conversation_id = 12
        self.user_input = "What did we decide?"
        self.answer = "We decided to use SQLite."

        self.store = Mock()
        self.update_summary = Mock()

        self.refreshed_messages = [
            {"role": "system", "content": "Updated instructions"},
            {"role": "user", "content": "Latest question"}
        ]

        self.build_messages = Mock(
            return_value=self.refreshed_messages
        )

        self.messages = [
            {"role": "system", "content": "Original instructions"},
            {"role": "user", "content": self.user_input},
            {"role": "assistant", "content": self.answer}
        ]

    def run_persistence(self, conversation_id=None):
        output = io.StringIO()

        if conversation_id is None:
            conversation_id = self.conversation_id

        with redirect_stdout(output):
            persist_conversation_exchange(
                conversation_id,
                self.user_input,
                self.answer,
                conversation_store=self.store,
                update_conversation_summary=self.update_summary,
                build_conversation_messages=self.build_messages,
                messages=self.messages
            )

        return output.getvalue()

    def test_success_saves_exchange_updates_summary_and_refreshes_context(self):
        messages_reference = self.messages

        self.run_persistence()

        self.store.add_exchange.assert_called_once_with(
            self.conversation_id,
            self.user_input,
            self.answer
        )

        self.update_summary.assert_called_once_with(
            self.conversation_id
        )

        self.build_messages.assert_called_once_with(
            self.conversation_id
        )

        self.assertIs(self.messages, messages_reference)
        self.assertEqual(self.messages, self.refreshed_messages)

    def test_missing_conversation_id_does_nothing(self):
        self.run_persistence(conversation_id=0)

        self.store.add_exchange.assert_called_once_with(
            0,
            self.user_input,
            self.answer
        )

    def test_none_conversation_id_skips_persistence(self):
        output = io.StringIO()

        with redirect_stdout(output):
            persist_conversation_exchange(
                None,
                self.user_input,
                self.answer,
                conversation_store=self.store,
                update_conversation_summary=self.update_summary,
                build_conversation_messages=self.build_messages,
                messages=self.messages
            )

        self.store.add_exchange.assert_not_called()
        self.update_summary.assert_not_called()
        self.build_messages.assert_not_called()

    def test_save_failure_does_not_update_summary(self):
        self.store.add_exchange.side_effect = RuntimeError(
            "Simulated database error"
        )

        original_messages = list(self.messages)
        output = self.run_persistence()

        self.update_summary.assert_not_called()
        self.build_messages.assert_not_called()
        self.assertEqual(self.messages, original_messages)

        self.assertIn("Chat history warning", output)
        self.assertIn("Could not save conversation", output)

    def test_context_refresh_failure_preserves_existing_messages(self):
        self.build_messages.side_effect = RuntimeError(
            "Simulated context error"
        )

        original_messages = list(self.messages)
        output = self.run_persistence()

        self.store.add_exchange.assert_called_once()
        self.update_summary.assert_called_once()
        self.build_messages.assert_called_once()

        self.assertEqual(self.messages, original_messages)
        self.assertIn("Chat history warning", output)
        self.assertIn("Could not refresh model context", output)


if __name__ == "__main__":
    unittest.main()