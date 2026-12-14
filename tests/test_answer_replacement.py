
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src import chat
from src.chat_history import ChatHistory


class AnswerReplacementTests(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.store = ChatHistory(
            Path(self.temp_dir.name) / "test_memory.db"
        )
        self.store.initialize()

        self.conversation_id = self.store.create_conversation(
            scope="test"
        )

        self.store.add_exchange(
            self.conversation_id,
            "Earlier question",
            "Earlier answer"
        )

        self.store.add_exchange(
            self.conversation_id,
            "Original latest question",
            "Original latest answer"
        )

        self.original_exchange = self.store.get_latest_exchange(
            self.conversation_id
        )

        self.old_globals = {
            "conversation_store": chat.conversation_store,
            "active_conversation_id": chat.active_conversation_id,
            "active_conversation_scope": chat.active_conversation_scope,
            "messages": list(chat.messages)
        }

        chat.conversation_store = self.store
        chat.active_conversation_id = self.conversation_id
        chat.active_conversation_scope = "test"
        chat.messages[:] = [
            {"role": "system", "content": chat.SYSTEM_PROMPT},
            *self.store.load_messages(self.conversation_id)
        ]

    def tearDown(self):
        chat.conversation_store = self.old_globals["conversation_store"]
        chat.active_conversation_id = self.old_globals[
            "active_conversation_id"
        ]
        chat.active_conversation_scope = self.old_globals[
            "active_conversation_scope"
        ]
        chat.messages[:] = self.old_globals["messages"]

        self.temp_dir.cleanup()

    def build_context(self, conversation_id, before_message_id=None):
        rows = self.store.load_messages_after(
            conversation_id,
            after_message_id=0
        )

        if before_message_id is not None:
            rows = [
                item for item in rows
                if item["id"] < before_message_id
            ]

        return [
            {"role": "system", "content": chat.SYSTEM_PROMPT},
            *[
                {"role": item["role"], "content": item["content"]}
                for item in rows
            ]
        ]

    @staticmethod
    def answer_context(user_input, **kwargs):
        return {
            "current_message": "User's latest message:\n" + user_input,
            "file_context": "",
            "unresolved_conflict": None,
            "project_evidence_messages": []
        }

    def test_successful_replacement_updates_existing_exchange(self):
        self.store.save_summary(
            self.conversation_id,
            "Summary containing the original latest answer.",
            self.original_exchange["assistant"]["id"]
        )

        callback_results = []

        with (
            patch.object(
                chat,
                "build_conversation_messages",
                side_effect=self.build_context
            ) as build_mock,
            patch.object(
                chat,
                "_build_answer_context",
                side_effect=self.answer_context
            ) as context_mock,
            patch.object(
                chat,
                "_generate_answer",
                return_value="Replacement answer"
            ) as generate_mock,
            patch.object(chat, "update_conversation_summary") as summary_mock
        ):
            result = chat.answer_question(
                "Edited latest question",
                print_response=False,
                speak_response=False,
                on_response=callback_results.append,
                replace_latest_exchange=True
            )

        self.assertTrue(result)

        exchange = self.store.get_latest_exchange(
            self.conversation_id
        )

        self.assertEqual(
            exchange["user"]["content"],
            "Edited latest question"
        )
        self.assertEqual(
            exchange["assistant"]["content"],
            "Replacement answer"
        )

        self.assertEqual(
            exchange["user"]["id"],
            self.original_exchange["user"]["id"]
        )
        self.assertEqual(
            exchange["assistant"]["id"],
            self.original_exchange["assistant"]["id"]
        )

        self.assertEqual(
            callback_results,
            ["Replacement answer"]
        )

        self.assertEqual(
            context_mock.call_args.kwargs["excluded_message_ids"],
            (
                self.original_exchange["user"]["id"],
                self.original_exchange["assistant"]["id"]
            )
        )

        generated_messages = generate_mock.call_args.args[0]
        generated_content = [
            item["content"] for item in generated_messages
        ]

        self.assertNotIn(
            "Original latest question",
            generated_content
        )
        self.assertNotIn(
            "Original latest answer",
            generated_content
        )

        build_mock.assert_any_call(
            self.conversation_id,
            before_message_id=self.original_exchange["user"]["id"]
        )

        summary_mock.assert_called_once_with(self.conversation_id)

        # The old summary must be invalidated before a new one is generated.
        self.assertIsNone(
            self.store.get_summary(self.conversation_id)
        )

        history = self.store.load_messages(self.conversation_id)

        self.assertEqual(len(history), 4)
        self.assertEqual(
            history[-2]["content"],
            "Edited latest question"
        )
        self.assertEqual(
            history[-1]["content"],
            "Replacement answer"
        )

    def test_failed_generation_preserves_original_exchange(self):
        self.store.save_summary(
            self.conversation_id,
            "Original conversation summary.",
            self.original_exchange["assistant"]["id"]
        )

        original_history = self.store.load_messages(
            self.conversation_id
        )
        original_summary = self.store.get_summary(
            self.conversation_id
        )
        original_memory = [
            dict(item) for item in chat.messages
        ]

        with (
            patch.object(
                chat,
                "build_conversation_messages",
                side_effect=self.build_context
            ),
            patch.object(
                chat,
                "_build_answer_context",
                side_effect=self.answer_context
            ),
            patch.object(
                chat,
                "_generate_answer",
                side_effect=RuntimeError("Simulated generation failure")
            ),
            patch.object(chat, "log_error")
        ):
            result = chat.answer_question(
                "Edited latest question",
                print_response=False,
                speak_response=False,
                replace_latest_exchange=True
            )

        self.assertFalse(result)

        self.assertEqual(
            self.store.load_messages(self.conversation_id),
            original_history
        )

        self.assertEqual(
            self.store.get_summary(self.conversation_id),
            original_summary
        )

        self.assertEqual(chat.messages, original_memory)

    def test_replacement_without_active_conversation_fails(self):
        chat.active_conversation_id = None

        result = chat.answer_question(
            "Test replacement",
            print_response=False,
            speak_response=False,
            replace_latest_exchange=True
        )

        self.assertFalse(result)


if __name__ == "__main__":
    unittest.main()
