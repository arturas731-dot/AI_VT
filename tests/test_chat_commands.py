import unittest

from src.chat_commands import get_slash_command_suggestions


class SlashCommandSuggestionTests(unittest.TestCase):

    def test_returns_slash_commands(self):
        suggestions = get_slash_command_suggestions()
        commands = [command for command, _ in suggestions]

        self.assertIn("/help", commands)
        self.assertIn("/scope", commands)
        self.assertIn("/remember", commands)

    def test_commands_are_unique(self):
        suggestions = get_slash_command_suggestions()
        commands = [command for command, _ in suggestions]

        self.assertEqual(len(commands), len(set(commands)))

    def test_does_not_include_non_slash_commands(self):
        suggestions = get_slash_command_suggestions()
        commands = [command for command, _ in suggestions]

        self.assertNotIn("stop listening", commands)

    def test_descriptions_are_available(self):
        suggestions = dict(get_slash_command_suggestions())

        self.assertTrue(suggestions["/help"])
        self.assertTrue(suggestions["/scope"])


if __name__ == "__main__":
    unittest.main()