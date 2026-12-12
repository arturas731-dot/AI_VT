import unittest
from unittest.mock import Mock

from src.scope_policy import (
    scope_allows,
    is_memory_command_blocked,
    is_file_command_blocked,
    is_file_action_blocked,
    should_run_automatic_memory,
    should_search_personal_memories,
    should_search_project_files,
)


class ScopePolicyTests(unittest.TestCase):

    def test_personal_scope_permissions(self):
        self.assertTrue(scope_allows("personal", "personal_memory"))
        self.assertTrue(scope_allows("personal", "project_files"))
        self.assertTrue(scope_allows("personal", "automatic_memory"))

    def test_project_scope_permissions(self):
        self.assertFalse(scope_allows("project", "personal_memory"))
        self.assertTrue(scope_allows("project", "project_files"))
        self.assertFalse(scope_allows("project", "automatic_memory"))

    def test_test_scope_permissions(self):
        self.assertFalse(scope_allows("test", "personal_memory"))
        self.assertFalse(scope_allows("test", "project_files"))
        self.assertFalse(scope_allows("test", "automatic_memory"))

    def test_unknown_permission_rejected(self):
        with self.assertRaises(ValueError):
            scope_allows("personal", "unknown")

    def test_unknown_scope_rejected(self):
        with self.assertRaises(ValueError):
            scope_allows("unknown", "personal_memory")

    def test_memory_commands_blocked_outside_personal_scope(self):
        commands = (
            "/remember test",
            "/recall car",
            "/semantic vehicle",
            "/memories",
            "/importance 1 high",
            "/history 1",
            "/forget 1",
        )

        for scope in ("project", "test"):
            for command in commands:
                with self.subTest(scope=scope, command=command):
                    self.assertTrue(
                        is_memory_command_blocked(command, scope)
                    )

    def test_memory_commands_allowed_in_personal_scope(self):
        self.assertFalse(
            is_memory_command_blocked("/remember test", "personal")
        )

    def test_partial_memory_command_names_are_not_matched(self):
        self.assertFalse(
            is_memory_command_blocked("/remembered text", "test")
        )

    def test_manual_file_commands_blocked_in_test_scope(self):
        commands = (
            "/files",
            "/read src/chat.py",
            "/openfile src/chat.py",
            "/openfolder src",
        )

        for command in commands:
            with self.subTest(command=command):
                self.assertTrue(
                    is_file_command_blocked(command, "test")
                )

    def test_manual_file_commands_allowed_in_project_scope(self):
        self.assertFalse(
            is_file_command_blocked("/files", "project")
        )

    def test_file_actions_blocked_in_test_scope(self):
        self.assertTrue(is_file_action_blocked("open_file", "test"))
        self.assertTrue(is_file_action_blocked("open_folder", "test"))

    def test_file_actions_allowed_in_project_scope(self):
        self.assertFalse(is_file_action_blocked("open_file", "project"))
        self.assertFalse(is_file_action_blocked("open_folder", "project"))

    def test_unrelated_pc_actions_are_not_blocked(self):
        self.assertFalse(is_file_action_blocked("open_application", "test"))
        self.assertFalse(is_file_action_blocked("close_window", "test"))

    def test_automatic_memory_disabled_without_calling_extractor(self):
        extraction_check = Mock(return_value=True)

        for scope in ("project", "test"):
            with self.subTest(scope=scope):
                self.assertFalse(
                    should_run_automatic_memory(
                        scope,
                        "My fictional project",
                        extraction_check
                    )
                )

        extraction_check.assert_not_called()

    def test_automatic_memory_runs_in_personal_scope(self):
        extraction_check = Mock(return_value=True)

        self.assertTrue(
            should_run_automatic_memory(
                "personal",
                "My favorite color is purple",
                extraction_check
            )
        )

        extraction_check.assert_called_once()

    def test_automatic_memory_respects_extraction_result(self):
        extraction_check = Mock(return_value=False)

        self.assertFalse(
            should_run_automatic_memory(
                "personal",
                "Hello",
                extraction_check
            )
        )

        extraction_check.assert_called_once()

    def test_memory_retrieval_permissions(self):
        self.assertTrue(should_search_personal_memories("personal"))
        self.assertFalse(should_search_personal_memories("project"))
        self.assertFalse(should_search_personal_memories("test"))

    def test_project_file_search_permissions(self):
        self.assertTrue(should_search_project_files("personal"))
        self.assertTrue(should_search_project_files("project"))
        self.assertFalse(should_search_project_files("test"))


if __name__ == "__main__":
    unittest.main()