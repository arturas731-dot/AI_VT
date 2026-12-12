import tempfile
import unittest
from pathlib import Path

from src.chat_history import ChatHistory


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

if __name__ == "__main__":
    unittest.main()