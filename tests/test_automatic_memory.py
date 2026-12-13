import io
import json
import unittest
from contextlib import redirect_stdout
from unittest.mock import Mock

from src.automatic_memory import automatic_memory


class AutomaticMemoryWorkflowTests(unittest.TestCase):

    def setUp(self):
        self.memories = Mock(return_value=[])
        self.model = Mock()
        self.remember = Mock(return_value=True)
        self.update = Mock(return_value=True)

        self.supported_add = Mock(return_value=True)
        self.normalize = lambda value: " ".join(value.lower().split())
        self.safe_update = Mock(return_value=True)
        self.plausible_conflict = Mock(return_value=False)

        self.pending_values = []

    def run_workflow(
        self,
        user_input,
        actions,
        existing_memories=None,
        response_text=None
    ):
        if existing_memories is not None:
            self.memories.return_value = existing_memories

        if response_text is None:
            response_text = json.dumps({"actions": actions})

        self.model.return_value = {
            "message": {"content": response_text}
        }

        output = io.StringIO()

        with redirect_stdout(output):
            automatic_memory(
                user_input,
                memories_with_importance=self.memories,
                ollama_chat=self.model,
                model="test-model",
                importance_levels={
                    "critical", "high", "normal", "low"
                },
                remember=self.remember,
                update_memory=self.update,
                is_supported_automatic_add=self.supported_add,
                normalize_memory_content=self.normalize,
                is_safe_automatic_update=self.safe_update,
                is_plausible_conflict=self.plausible_conflict,
                set_pending_memory_update=self.pending_values.append
            )

        return output.getvalue()

    def test_supported_add_saves_fact(self):
        self.run_workflow(
            "My favorite color is purple.",
            [{
                "action": "add",
                "category": "preferences",
                "content": "User's favorite color is purple",
                "importance": "urgent"
            }]
        )

        self.remember.assert_called_once_with(
            "User's favorite color is purple",
            "preferences",
            "normal"
        )

    def test_unsupported_add_is_skipped(self):
        self.supported_add.return_value = False

        output = self.run_workflow(
            "My favorite color is purple.",
            [{
                "action": "add",
                "category": "preferences",
                "content": "User works as a doctor",
                "importance": "high"
            }]
        )

        self.remember.assert_not_called()
        self.assertIn("Memory add skipped", output)

    def test_safe_update_updates_existing_memory(self):
        old_memory = (
            7, "vehicles", "User owns a BMW 530d E61", "high"
        )

        self.run_workflow(
            "I sold my BMW 530d E61 and bought a BMW 530e G31.",
            [{
                "action": "update",
                "existing_id": 7,
                "category": "vehicles",
                "content": "User owns a BMW 530e G31"
            }],
            existing_memories=[old_memory]
        )

        self.update.assert_called_once_with(
            7,
            "User owns a BMW 530e G31",
            "vehicles"
        )

    def test_plausible_conflict_requests_confirmation(self):
        self.safe_update.return_value = False
        self.plausible_conflict.return_value = True

        old_memory = (
            7, "vehicles", "User owns a BMW 530d E61", "high"
        )

        output = self.run_workflow(
            "I have a BMW 530e G31.",
            [{
                "action": "update",
                "existing_id": 7,
                "category": "vehicles",
                "content": "User owns a BMW 530e G31"
            }],
            existing_memories=[old_memory]
        )

        self.update.assert_not_called()
        self.assertEqual(len(self.pending_values), 1)
        self.assertEqual(
            self.pending_values[0],
            {
                "id": 7,
                "category": "vehicles",
                "old_content": "User owns a BMW 530d E61",
                "new_content": "User owns a BMW 530e G31"
            }
        )
        self.assertIn("Should I replace the existing memory", output)

    def test_update_with_wrong_category_is_rejected(self):
        old_memory = (
            7, "vehicles", "User owns a BMW 530d E61", "high"
        )

        self.run_workflow(
            "I sold my BMW.",
            [{
                "action": "update",
                "existing_id": 7,
                "category": "preferences",
                "content": "User owns a BMW 530e G31"
            }],
            existing_memories=[old_memory]
        )

        self.update.assert_not_called()
        self.safe_update.assert_not_called()

    def test_update_with_missing_memory_id_is_rejected(self):
        self.run_workflow(
            "I sold my BMW.",
            [{
                "action": "update",
                "existing_id": 999,
                "category": "vehicles",
                "content": "User owns a BMW 530e G31"
            }]
        )

        self.update.assert_not_called()
        self.safe_update.assert_not_called()

    def test_invalid_model_json_is_handled(self):
        output = self.run_workflow(
            "My favorite color is purple.",
            [],
            response_text="not valid JSON"
        )

        self.remember.assert_not_called()
        self.update.assert_not_called()
        self.assertIn("Memory extraction error", output)


if __name__ == "__main__":
    unittest.main()