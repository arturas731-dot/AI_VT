import tempfile
import unittest
from pathlib import Path

try:
    from src.chat_history import ChatHistory
except ImportError:
    from chat_history import ChatHistory


class ChatHistoryTests(unittest.TestCase):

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


if __name__ == "__main__":
    unittest.main()