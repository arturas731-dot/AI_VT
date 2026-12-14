import unittest

from src.gui_messages import split_message_content


class MessageSplittingTests(unittest.TestCase):

    def test_splits_markdown_and_python_code(self):
        content = (
            "Here is an example:\n\n"
            "```python\n"
            "print('Hello')\n"
            "```\n\n"
            "That is the code."
        )

        parts = split_message_content(content)

        self.assertEqual(parts[0][0], "markdown")
        self.assertEqual(
            parts[1],
            ("code", "python", "print('Hello')")
        )
        self.assertEqual(parts[2][0], "markdown")

    def test_supports_multiple_code_blocks(self):
        content = (
            "Python:\n"
            "```python\n"
            "print('Hello')\n"
            "```\n"
            "PowerShell:\n"
            "```powershell\n"
            "Write-Host 'Hello'\n"
            "```"
        )

        parts = split_message_content(content)

        code_parts = [
            part for part in parts
            if part[0] == "code"
        ]

        self.assertEqual(len(code_parts), 2)
        self.assertEqual(code_parts[0][1], "python")
        self.assertEqual(code_parts[1][1], "powershell")

    def test_supports_unlabelled_code_blocks(self):
        content = (
            "Example:\n"
            "```\n"
            "some code\n"
            "```"
        )

        parts = split_message_content(content)

        self.assertEqual(
            parts[1],
            ("code", "text", "some code")
        )

    def test_supports_tilde_fences(self):
        content = (
            "Example:\n"
            "~~~python\n"
            "print('Tilde')\n"
            "~~~"
        )

        parts = split_message_content(content)

        self.assertEqual(
            parts[1],
            ("code", "python", "print('Tilde')")
        )

    def test_preserves_unformatted_markdown(self):
        content = "# Heading\n\nA normal paragraph."

        parts = split_message_content(content)

        self.assertEqual(
            parts,
            [("markdown", content)]
        )

    def test_empty_content(self):
        self.assertEqual(
            split_message_content(""),
            [("markdown", "")]
        )

    def test_rejects_non_string_content(self):
        with self.assertRaises(TypeError):
            split_message_content(None)


if __name__ == "__main__":
    unittest.main()