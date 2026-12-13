
import os
import tempfile
import unittest
from unittest.mock import patch

import src.memory as memory
import src.chat as chat
import integration_tests.ollama_cleanup

class QwenChatIntegrationTests(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)

        # Redirect memory operations to a temporary database.
        self.db_path = os.path.join(
            self.temp_dir.name,
            "chat_integration.db"
        )

        self.db_patch = patch.object(
            memory,
            "DB_PATH",
            self.db_path
        )
        self.db_patch.start()
        self.addCleanup(self.db_patch.stop)

        memory.initialize()

        # Isolate conversation history.
        isolated_messages = [dict(chat.messages[0])]

        self.messages_patch = patch.object(
            chat,
            "messages",
            isolated_messages
        )
        self.messages_patch.start()
        self.addCleanup(self.messages_patch.stop)

    def test_qwen_answers_using_real_memory_context(self):

        content = (
            "The user uses Firefox as their web browser."
        )

        # Save a memory using real Nomic embeddings.
        saved = memory.remember(
            content,
            category="integration_test",
            importance="high"
        )

        self.assertTrue(saved)

        # Confirm that a real embedding was stored.
        with memory.connect() as db:
            stored = db.execute(
                """
                SELECT embedding
                FROM memories
                WHERE content = ?
                """,
                (content,)
            ).fetchone()

        self.assertIsNotNone(stored)
        self.assertIsNotNone(stored[0])

        # Confirm that semantic search retrieves the memory.
        semantic_results = memory.semantic_recall(
            "Which browser does the user use?",
            limit=5
        )

        self.assertTrue(
            any(item[2] == content for item in semantic_results),
            "Memory was not retrieved through semantic search."
        )

        captured = {}

        # Preserve the real Ollama chat function.
        real_chat = chat.ollama.chat

        def recording_chat(**kwargs):
            captured["model"] = kwargs["model"]
            captured["messages"] = [
    dict(message)
    for message in kwargs["messages"]
]

            # Execute actual Qwen inference.
            return real_chat(**kwargs)

        # Prevent indexing or searching production project files.
        with (
            patch(
                "src.chat.search_files",
                return_value=""
            ),
            patch(
                "src.chat.ollama.chat",
                side_effect=recording_chat
            )
        ):
            success = chat.answer_question(
                "According to my current memories, "
                "which web browser do I use? "
                "Reply with exactly one word."
            )

        # Verify that real Qwen inference was performed.
        self.assertTrue(success)
        self.assertEqual(captured["model"], chat.MODEL)

        # Verify that the retrieved memory reached Qwen.
        user_prompt = next(
    message["content"]
    for message in reversed(captured["messages"])
    if message["role"] == "user"
)

        self.assertIn(content, user_prompt)
        self.assertIn("FIREFOX", user_prompt.upper())

        # Verify that Qwen used the saved information.
        answer = chat.messages[-1]["content"]

        self.assertTrue(answer.strip())
        self.assertIn("firefox", answer.lower())

        # Verify that conversation history was updated.
        self.assertEqual(
            chat.messages[-1]["role"],
            "assistant"
        )

    def test_qwen_distinguishes_current_and_historical_memories(self):

        old_content = (
            "The integration test favorite number is 5467."
        )

        new_content = (
            "The integration test favorite number is 9999."
        )

        # Create a real memory using Nomic embeddings.
        self.assertTrue(
            memory.remember(
                old_content,
                category="integration_test",
                importance="high"
            )
        )

        memory_id = memory.all_memories()[0][0]

        # Update it, preserving the original in memory history.
        self.assertTrue(
            memory.update_memory(
                memory_id,
                new_content
            )
        )

        # Verify the original version was archived.
        history = memory.memory_history(memory_id)

        self.assertEqual(len(history), 1)
        self.assertEqual(history[0][3], old_content)

        captured_prompts = []

        real_chat = chat.ollama.chat

        def recording_chat(**kwargs):
            captured_prompts.append([
                dict(message)
                for message in kwargs["messages"]
            ])

            return real_chat(**kwargs)

        with (
            patch("src.chat.search_files", return_value=""),
            patch(
                "src.chat.ollama.chat",
                side_effect=recording_chat
            )
        ):

            # Ask about the current value.
            current_success = chat.answer_question(
                "What is the current favorite number "
                "in the integration test record? "
                "Reply with digits only."
            )

            self.assertTrue(current_success)

            current_answer = chat.messages[-1]["content"]
            self.assertIn("9999", current_answer)

            # Ask about the previous value.
            historical_success = chat.answer_question(
                "What was the previous favorite number "
                "in the integration test record? "
                "Reply with digits only."
            )

            self.assertTrue(historical_success)

        self.assertEqual(len(captured_prompts), 2)

        current_prompt = captured_prompts[0][-1]["content"]

        historical_prompt = captured_prompts[1][-1]["content"]

        # Verify current memory reached Qwen.
        self.assertIn(new_content, current_prompt)
        self.assertIn("CURRENT FACTS", current_prompt)

        # Verify archived memory reached Qwen.
        self.assertIn(old_content, historical_prompt)
        self.assertIn("ARCHIVED PREVIOUS FACTS", historical_prompt)

        # Verify Qwen answers using the correct version.
        current_answer = captured_prompts[0][-1]["content"]

        self.assertIn("9999", current_prompt)

        historical_answer = chat.messages[-1]["content"]

        self.assertIn("5467", historical_answer)

    def test_qwen_retrieves_original_version_after_multiple_updates(self):

        original = "The integration test original favorite number is 5467."
        first_update = "The integration test original favorite number is 9999."
        second_update = "The integration test original favorite number is 1234."

        # Save the original version.
        self.assertTrue(
            memory.remember(
                original,
                category="integration_test",
                importance="high"
            )
        )

        memory_id = memory.all_memories()[0][0]

        # Create two successive updates.
        self.assertTrue(
            memory.update_memory(memory_id, first_update)
        )

        self.assertTrue(
            memory.update_memory(memory_id, second_update)
        )

        # Verify that both previous versions were preserved.
        history = memory.memory_history(memory_id)

        self.assertEqual(len(history), 2)
        self.assertEqual(history[0][3], original)
        self.assertEqual(history[1][3], first_update)

        captured = {}
        real_chat = chat.ollama.chat

        def recording_chat(**kwargs):
            captured["messages"] = [
                dict(message)
                for message in kwargs["messages"]
            ]
            return real_chat(**kwargs)

        with (
            patch("src.chat.search_files", return_value=""),
            patch(
                "src.chat.ollama.chat",
                side_effect=recording_chat
            )
        ):
            success = chat.answer_question(
                "What was my original favorite number "
                "in the integration test record? "
                "Reply with digits only."
            )

        self.assertTrue(success)

        prompt = captured["messages"][-1]["content"]

        # Original version must reach Qwen.
        self.assertIn(original, prompt)

        # The intermediate version must not be mistaken for the original.
        self.assertNotIn(first_update, prompt)

        answer = chat.messages[-1]["content"]

        self.assertIn("5467", answer)

if __name__ == "__main__":
    unittest.main()
