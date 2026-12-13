import io
import unittest
from contextlib import redirect_stdout
from unittest.mock import Mock

from src.memory_confirmation import handle_pending_memory_confirmation


class MemoryConfirmationTests(unittest.TestCase):

    NO_PENDING_OVERRIDE = object()

    def setUp(self):
        self.pending = {
            "id": 10,
            "category": "vehicles",
            "old_content": "User owns a BMW 530d E61",
            "new_content": "User owns a BMW 530e G31"
        }

        self.set_pending = Mock()
        self.get_memories = Mock(return_value=[
            (10, "vehicles", self.pending["old_content"], "high")
        ])
        self.normalize = Mock(side_effect=lambda value: value.strip().lower())
        self.update = Mock(return_value=True)

    def run_confirmation(
        self,
        user_input,
        pending=NO_PENDING_OVERRIDE
    ):
        output = io.StringIO()

        if pending is self.NO_PENDING_OVERRIDE:
            pending = self.pending

        with redirect_stdout(output):
            result = handle_pending_memory_confirmation(
                user_input,
                pending_memory_update=pending,
                set_pending_memory_update=self.set_pending,
                memories_with_importance=self.get_memories,
                normalize_memory_content=self.normalize,
                update_memory=self.update
            )

        return result, output.getvalue()

    def test_no_pending_update_returns_false(self):
        result, _ = self.run_confirmation("yes", pending=None)

        self.assertFalse(result)
        self.set_pending.assert_not_called()
        self.update.assert_not_called()

    def test_yes_updates_existing_memory(self):
        result, output = self.run_confirmation("yes")

        self.assertTrue(result)
        self.set_pending.assert_called_once_with(None)
        self.update.assert_called_once_with(
            10,
            "User owns a BMW 530e G31",
            "vehicles"
        )
        self.assertIn("Memory updated successfully", output)

    def test_changed_original_memory_prevents_update(self):
        self.get_memories.return_value = [
            (10, "vehicles", "A different memory", "high")
        ]

        result, output = self.run_confirmation("yes")

        self.assertTrue(result)
        self.set_pending.assert_called_once_with(None)
        self.update.assert_not_called()
        self.assertIn("original memory has changed", output)

    def test_identical_normalized_content_is_not_updated(self):
        self.pending["new_content"] = (
            "  user owns a bmw 530d e61  "
        )

        result, output = self.run_confirmation("yes")

        self.assertTrue(result)
        self.update.assert_not_called()
        self.assertIn("already saved", output)

    def test_no_preserves_existing_memory(self):
        result, output = self.run_confirmation("no")

        self.assertTrue(result)
        self.set_pending.assert_called_once_with(None)
        self.update.assert_not_called()
        self.assertIn("existing memory was preserved", output)

    def test_cancel_clears_pending_update(self):
        result, output = self.run_confirmation("/cancel")

        self.assertTrue(result)
        self.set_pending.assert_called_once_with(None)
        self.update.assert_not_called()
        self.assertIn("Memory correction cancelled", output)

    def test_unclear_answer_keeps_confirmation_pending(self):
        result, output = self.run_confirmation("maybe")

        self.assertTrue(result)
        self.set_pending.assert_not_called()
        self.update.assert_not_called()
        self.assertIn("Please answer yes", output)


if __name__ == "__main__":
    unittest.main()