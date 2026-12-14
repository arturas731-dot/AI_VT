
import unittest

from src.conversation_context import build_conversation_messages


class FakeConversationStore:
    def __init__(self, messages, summary=None):
        self.messages = messages
        self.summary = summary

    def get_summary(self, conversation_id):
        return self.summary

    def load_messages_after(
        self,
        conversation_id,
        after_message_id=0,
        limit=None
    ):
        result = [
            dict(message)
            for message in self.messages
            if message["id"] > after_message_id
        ]

        return result if limit is None else result[:limit]

    def load_messages(self, conversation_id, limit=None):
        result = [
            {
                "role": message["role"],
                "content": message["content"]
            }
            for message in self.messages
        ]

        return result if limit is None else result[-limit:]


class ConversationContextBoundaryTests(unittest.TestCase):

    def build_context(self, store, before_message_id=None):
        return build_conversation_messages(
            1,
            conversation_store=store,
            system_prompt="Test system prompt",
            model="test-model",
            context_chars_per_token=2.5,
            max_prompt_tokens=1000,
            load_token_calibration=lambda model, default: default,
            fit_messages_to_budget=lambda messages, **kwargs: messages,
            before_message_id=before_message_id
        )

    def test_excludes_latest_exchange_without_summary(self):
        store = FakeConversationStore([
            {"id": 1, "role": "user", "content": "Old question"},
            {"id": 2, "role": "assistant", "content": "Old answer"},
            {"id": 3, "role": "user", "content": "Latest question"},
            {"id": 4, "role": "assistant", "content": "Latest answer"}
        ])

        result = self.build_context(store, before_message_id=3)

        self.assertEqual(
            [message.get("id") for message in result[1:]],
            [1, 2]
        )

        contents = [message["content"] for message in result]

        self.assertNotIn("Latest question", contents)
        self.assertNotIn("Latest answer", contents)

    def test_keeps_older_summary_before_replacement(self):
        store = FakeConversationStore(
            messages=[
                {"id": 3, "role": "user", "content": "Earlier question"},
                {"id": 4, "role": "assistant", "content": "Earlier answer"},
                {"id": 5, "role": "user", "content": "Latest question"},
                {"id": 6, "role": "assistant", "content": "Latest answer"}
            ],
            summary={
                "summary": "Older conversation summary",
                "through_message_id": 2
            }
        )

        result = self.build_context(store, before_message_id=5)

        self.assertIn("Older conversation summary", result[0]["content"])

        self.assertEqual(
            [message.get("id") for message in result[1:]],
            [3, 4]
        )

    def test_discards_summary_that_includes_replaced_exchange(self):
        store = FakeConversationStore(
            messages=[
                {"id": 1, "role": "user", "content": "First question"},
                {"id": 2, "role": "assistant", "content": "First answer"},
                {"id": 3, "role": "user", "content": "Latest question"},
                {"id": 4, "role": "assistant", "content": "Latest answer"}
            ],
            summary={
                "summary": "Summary containing latest answer",
                "through_message_id": 4
            }
        )

        result = self.build_context(store, before_message_id=3)

        self.assertNotIn("Summary containing latest answer", result[0]["content"])

        self.assertEqual(
            [message.get("id") for message in result[1:]],
            [1, 2]
        )

    def test_normal_context_building_remains_unchanged(self):
        store = FakeConversationStore([
            {"id": 1, "role": "user", "content": "Question"},
            {"id": 2, "role": "assistant", "content": "Answer"}
        ])

        result = self.build_context(store)

        self.assertEqual(len(result), 3)
        self.assertEqual(result[1]["content"], "Question")
        self.assertEqual(result[2]["content"], "Answer")


if __name__ == "__main__":
    unittest.main()
