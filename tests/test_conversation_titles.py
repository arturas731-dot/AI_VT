
import unittest
from unittest.mock import Mock

from src.conversation_titles import (
    generate_conversation_title,
    MAX_TITLE_LENGTH
)


class ConversationTitleTests(unittest.TestCase):

    def test_generates_title_from_user_messages(self):
        ollama_chat = Mock(return_value={
            "message": {
                "content": "GUI Improvements"
            }
        })

        title = generate_conversation_title(
            [
                "My GUI needs improvements.",
                "I also want better code formatting."
            ],
            ollama_chat=ollama_chat,
            model="qwen2.5-coder:7b"
        )

        self.assertEqual(title, "GUI Improvements")
        ollama_chat.assert_called_once()

    def test_uses_only_first_two_messages(self):
        ollama_chat = Mock(return_value={
            "message": {
                "content": "Memory Improvements"
            }
        })

        generate_conversation_title(
            [
                "First question",
                "Second question",
                "Third question"
            ],
            ollama_chat=ollama_chat,
            model="qwen2.5-coder:7b"
        )

        prompt = (
            ollama_chat.call_args.kwargs["messages"][1]["content"]
        )

        self.assertIn("First question", prompt)
        self.assertIn("Second question", prompt)
        self.assertNotIn("Third question", prompt)

    def test_removes_quotes_and_title_prefix(self):
        ollama_chat = Mock(return_value={
            "message": {
                "content": 'Title: "Voice Improvements"'
            }
        })

        title = generate_conversation_title(
            ["Improve my assistant voice"],
            ollama_chat=ollama_chat,
            model="qwen2.5-coder:7b"
        )

        self.assertEqual(title, "Voice Improvements")

    def test_limits_generated_title_length(self):
        ollama_chat = Mock(return_value={
            "message": {
                "content": (
                    "This is an excessively long "
                    "conversation title"
                )
            }
        })

        title = generate_conversation_title(
            ["A question about Python"],
            ollama_chat=ollama_chat,
            model="qwen2.5-coder:7b"
        )

        self.assertLessEqual(len(title), MAX_TITLE_LENGTH)

    def test_empty_model_response_uses_fallback(self):
        ollama_chat = Mock(return_value={
            "message": {
                "content": ""
            }
        })

        title = generate_conversation_title(
            ["Help me debug my Python application"],
            ollama_chat=ollama_chat,
            model="qwen2.5-coder:7b"
        )

        self.assertEqual(
            title,
            "Help me debug my Python"
        )

    def test_empty_messages_do_not_call_model(self):
        ollama_chat = Mock()

        title = generate_conversation_title(
            [],
            ollama_chat=ollama_chat,
            model="qwen2.5-coder:7b"
        )

        self.assertEqual(title, "New conversation")
        ollama_chat.assert_not_called()

    def test_model_failure_uses_fallback(self):
        ollama_chat = Mock(
            side_effect=RuntimeError("Ollama unavailable")
        )

        title = generate_conversation_title(
            ["Help me debug my Python application"],
            ollama_chat=ollama_chat,
            model="qwen2.5-coder:7b"
        )

        self.assertEqual(
            title,
            "Help me debug my Python"
        )

if __name__ == "__main__":
    unittest.main()
