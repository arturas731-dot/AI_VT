
import io
import unittest
from contextlib import redirect_stdout
from unittest.mock import Mock

from src.conversation_commands import (
    handle_conversation_command,
    handle_file_command
)
from src.scope_policy import is_file_command_blocked


class ConversationCommandTests(unittest.TestCase):

    def setUp(self):
        self.store = Mock()
        self.store.create_conversation.return_value = 88
        self.store.get_conversation.return_value = {
            "scope": "project",
            "title": "Previous project discussion"
        }
        self.store.list_conversations.return_value = [
            {
                "id": 12,
                "title": "Project discussion",
                "message_count": 8,
                "updated_at": "2026-12-13"
            }
        ]
        self.store.search_messages.return_value = [
            {
                "conversation_id": 12,
                "role": "user",
                "created_at": "2026-12-13",
                "content": "A matching message"
            }
        ]

        self.messages = [
            {"role": "system", "content": "Old prompt"}
        ]

        self.active_state = {}
        self.pending_state = {"pending": True}

        self.build_messages = Mock(return_value=[
            {"role": "system", "content": "System prompt"},
            {"role": "user", "content": "Previous question"}
        ])

    def set_active(self, conversation_id, scope):
        self.active_state["id"] = conversation_id
        self.active_state["scope"] = scope

    def set_pending(self, value):
        self.pending_state["pending"] = value

    def run_command(self, command):
        output = io.StringIO()

        with redirect_stdout(output):
            result = handle_conversation_command(
                command,
                conversation_store=self.store,
                build_conversation_messages=self.build_messages,
                messages=self.messages,
                system_prompt="System prompt",
                active_conversation_scope="personal",
                set_active_conversation=self.set_active,
                set_pending_memory_update=self.set_pending
            )

        return result, output.getvalue()

    def test_lists_saved_conversations(self):
        result, output = self.run_command("/conversations")

        self.assertTrue(result)
        self.store.list_conversations.assert_called_once()
        self.assertIn("Project discussion", output)
        self.assertIn("8 messages", output)

    def test_reports_no_saved_conversations(self):
        self.store.list_conversations.return_value = []

        result, output = self.run_command("/conversations")

        self.assertTrue(result)
        self.assertIn("No saved conversations", output)

    def test_list_failure_is_handled(self):
        self.store.list_conversations.side_effect = RuntimeError("DB error")

        result, output = self.run_command("/conversations")

        self.assertTrue(result)
        self.assertIn("Could not list conversations", output)

    def test_resumes_conversation_and_restores_state(self):
        result, output = self.run_command("/resume 42")

        self.assertTrue(result)
        self.store.get_conversation.assert_called_once_with(42)
        self.build_messages.assert_called_once_with(42)

        self.assertEqual(self.active_state, {
            "id": 42,
            "scope": "project"
        })
        self.assertIsNone(self.pending_state["pending"])
        self.assertEqual(len(self.messages), 2)
        self.assertIn("Resumed conversation #42", output)

    def test_resume_reports_missing_conversation(self):
        self.store.get_conversation.return_value = None

        result, output = self.run_command("/resume 42")

        self.assertTrue(result)
        self.assertIn("Conversation not found", output)
        self.build_messages.assert_not_called()

    def test_resume_rejects_invalid_id(self):
        result, output = self.run_command("/resume abc")

        self.assertTrue(result)
        self.assertIn("Usage: /resume", output)

    def test_resume_handles_store_failure(self):
        self.store.get_conversation.side_effect = RuntimeError("DB error")

        result, output = self.run_command("/resume 42")

        self.assertTrue(result)
        self.assertIn("Could not resume conversation", output)

    def test_searches_previous_messages(self):
        result, output = self.run_command("/searchchat project")

        self.assertTrue(result)
        self.store.search_messages.assert_called_once_with("project")
        self.assertIn("Found 1 matching messages", output)
        self.assertIn("A matching message", output)

    def test_search_rejects_empty_query(self):
        result, output = self.run_command("/searchchat")

        self.assertTrue(result)
        self.assertIn("Usage: /searchchat", output)
        self.store.search_messages.assert_not_called()

    def test_search_truncates_long_messages(self):
        self.store.search_messages.return_value = [{
            "conversation_id": 12,
            "role": "user",
            "created_at": "2026-12-13",
            "content": "x" * 500
        }]

        result, output = self.run_command("/searchchat long")

        self.assertTrue(result)
        self.assertIn("...", output)
        self.assertNotIn("x" * 400, output)

    def test_search_handles_store_failure(self):
        self.store.search_messages.side_effect = RuntimeError("DB error")

        result, output = self.run_command("/searchchat project")

        self.assertTrue(result)
        self.assertIn("Could not search conversations", output)

    def test_clear_creates_new_conversation(self):
        result, output = self.run_command("/clear")

        self.assertTrue(result)
        self.store.create_conversation.assert_called_once_with(
            scope="personal"
        )
        self.assertEqual(self.active_state, {
            "id": 88,
            "scope": "personal"
        })
        self.assertEqual(self.messages, [
            {"role": "system", "content": "System prompt"}
        ])
        self.assertIn("Started a new conversation #88", output)

    def test_clear_handles_creation_failure(self):
        self.store.create_conversation.side_effect = RuntimeError("DB error")

        result, output = self.run_command("/clear")

        self.assertTrue(result)
        self.assertIn("Could not start a new conversation", output)

    def test_unrelated_command_is_not_handled(self):
        result, _ = self.run_command("Hello")

        self.assertFalse(result)


class FileCommandTests(unittest.TestCase):

    def setUp(self):
        self.list_files = Mock(return_value=["notes.txt", "script.py"])
        self.read_file = Mock(return_value="File contents")

    def run_command(self, command, scope="personal"):
        output = io.StringIO()

        with redirect_stdout(output):
            result = handle_file_command(
                command,
                active_conversation_scope=scope,
                is_file_command_blocked=is_file_command_blocked,
                list_files=self.list_files,
                read_file=self.read_file
            )

        return result, output.getvalue()

    def test_lists_accessible_files(self):
        result, output = self.run_command("/files")

        self.assertTrue(result)
        self.list_files.assert_called_once()
        self.assertIn("notes.txt", output)
        self.assertIn("script.py", output)

    def test_reports_empty_file_list(self):
        self.list_files.return_value = []

        result, output = self.run_command("/files")

        self.assertTrue(result)
        self.assertIn("No supported files found", output)

    def test_reads_file(self):
        result, output = self.run_command("/read notes.txt")

        self.assertTrue(result)
        self.read_file.assert_called_once_with("notes.txt")
        self.assertIn("File contents", output)

    def test_read_requires_filename(self):
        result, output = self.run_command("/read ")

        self.assertTrue(result)
        self.assertIn("Please specify a filename", output)
        self.read_file.assert_not_called()

    def test_test_scope_blocks_manual_file_commands(self):
        for command in ["/files", "/read notes.txt"]:
            with self.subTest(command=command):
                result, output = self.run_command(
                    command,
                    scope="test"
                )
                self.assertTrue(result)
                self.assertIn("File access is unavailable", output)

        self.list_files.assert_not_called()
        self.read_file.assert_not_called()

    def test_test_scope_blocks_open_file_and_folder_commands(self):
        for command in ["/openfile notes.txt", "/openfolder data"]:
            with self.subTest(command=command):
                result, output = self.run_command(
                    command,
                    scope="test"
                )
                self.assertTrue(result)
                self.assertIn("File access is unavailable", output)

if __name__ == "__main__":
    unittest.main()
