import unittest

from src.context_manager import (
    estimate_tokens,
    estimate_message_tokens,
    fit_messages_to_budget
)


class ContextManagerTests(unittest.TestCase):

    def test_estimate_tokens(self):
        self.assertEqual(estimate_tokens("abcdefghij"), 4)

    def test_estimate_empty_text(self):
        self.assertEqual(estimate_tokens(""), 0)

    def test_estimate_rejects_invalid_input(self):
        with self.assertRaises(TypeError):
            estimate_tokens(123)

    def test_estimate_message_includes_overhead(self):
        message = {
            "role": "user",
            "content": "abcdefghij"
        }

        self.assertEqual(
            estimate_message_tokens(
                message,
                chars_per_token=2,
                message_overhead=5
            ),
            10
        )

    def test_preserves_system_message(self):
        messages = [
            {"role": "system", "content": "Instructions"},
            {"role": "user", "content": "Question"},
            {"role": "assistant", "content": "Answer"}
        ]

        result = fit_messages_to_budget(messages, 1000)

        self.assertEqual(result[0]["role"], "system")

    def test_keeps_recent_exchanges(self):
        messages = [
            {"role": "system", "content": "S"},
            {"role": "user", "content": "Old question"},
            {"role": "assistant", "content": "Old answer"},
            {"role": "user", "content": "Recent question"},
            {"role": "assistant", "content": "Recent answer"}
        ]

        result = fit_messages_to_budget(
            messages,
            max_prompt_tokens=40,
            chars_per_token=1,
            message_overhead=1
        )

        contents = [item["content"] for item in result]

        self.assertEqual(contents[0], "S")
        self.assertEqual(
            contents[-2:],
            ["Recent question", "Recent answer"]
        )

    def test_preserves_latest_unanswered_user_message(self):
        messages = [
            {"role": "system", "content": "S"},
            {"role": "user", "content": "Old question"},
            {"role": "assistant", "content": "Old answer"},
            {"role": "user", "content": "Latest question"}
        ]

        result = fit_messages_to_budget(
            messages,
            max_prompt_tokens=25,
            chars_per_token=1,
            message_overhead=1
        )

        self.assertEqual(
            result[-1]["content"],
            "Latest question"
        )

    def test_truncates_oversized_latest_message(self):
        messages = [
            {"role": "system", "content": "S"},
            {"role": "user", "content": "X" * 1000}
        ]

        result = fit_messages_to_budget(
            messages,
            max_prompt_tokens=100,
            chars_per_token=1,
            message_overhead=1
        )

        self.assertIn(
            "context budget",
            result[-1]["content"]
        )

        self.assertLessEqual(
            sum(
                estimate_message_tokens(
                    item,
                    chars_per_token=1,
                    message_overhead=1
                )
                for item in result
            ),
            100
        )

    def test_does_not_include_incomplete_old_exchange(self):
        messages = [
            {"role": "system", "content": "S"},
            {"role": "user", "content": "Old question"},
            {"role": "assistant", "content": "Old answer"},
            {"role": "user", "content": "Latest question"}
        ]

        result = fit_messages_to_budget(
            messages,
            max_prompt_tokens=20,
            chars_per_token=1,
            message_overhead=1
        )

        self.assertNotIn(
            "Old answer",
            [item["content"] for item in result]
        )

    def test_rejects_budget_smaller_than_system_message(self):
        messages = [
            {"role": "system", "content": "Very long system instructions"}
        ]

        with self.assertRaises(ValueError):
            fit_messages_to_budget(messages, 2)

    def test_does_not_modify_original_messages(self):
        messages = [
            {"role": "system", "content": "S"},
            {"role": "user", "content": "X" * 1000}
        ]

        original = [dict(item) for item in messages]

        fit_messages_to_budget(
            messages,
            max_prompt_tokens=100,
            chars_per_token=1,
            message_overhead=1
        )

        self.assertEqual(messages, original)


if __name__ == "__main__":
    unittest.main()