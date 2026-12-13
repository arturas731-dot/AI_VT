import io
import unittest
from contextlib import redirect_stdout
from unittest.mock import Mock

from src.answer_generation import generate_answer


class OllamaResponse(dict):

    def __init__(self, *args, prompt_eval_count=None, eval_count=None):
        super().__init__(*args)
        self.prompt_eval_count = prompt_eval_count
        self.eval_count = eval_count


class AnswerGenerationTests(unittest.TestCase):

    def setUp(self):
        self.messages = [
            {"role": "system", "content": "Test instructions"},
            {"role": "user", "content": "Test question"}
        ]

        self.file_context = "File: src/example.py\nExample code"

        self.evidence = [{
            "role": "user",
            "content": self.file_context
        }]

        self.load_calibration = Mock(return_value=4.5)

        self.fit_messages = Mock(
            side_effect=lambda messages, **kwargs: (
                messages + kwargs["protected_messages"]
            )
        )

        self.estimate_tokens = Mock(return_value=100)
        self.update_calibration = Mock(return_value=4.2)

        self.model = Mock(return_value={
            "message": {"content": "  Generated test answer  "}
        })

    def run_generation(self, file_context=None, evidence=None):
        output = io.StringIO()

        if file_context is None:
            file_context = self.file_context

        if evidence is None:
            evidence = self.evidence if file_context else []

        with redirect_stdout(output):
            result = generate_answer(
                self.messages,
                file_context=file_context,
                project_evidence_messages=evidence,
                ollama_chat=self.model,
                model="test-model",
                model_context_tokens=4096,
                model_output_tokens=768,
                context_safety_margin_tokens=256,
                max_prompt_tokens=3072,
                context_chars_per_token=2.5,
                load_token_calibration=self.load_calibration,
                fit_messages_to_budget=self.fit_messages,
                estimate_message_tokens=self.estimate_tokens,
                update_token_calibration=self.update_calibration
            )

        return result, output.getvalue()

    def test_generates_and_strips_model_response(self):
        result, _ = self.run_generation()

        self.assertEqual(result, "Generated test answer")
        self.model.assert_called_once()

        self.assertEqual(
            self.model.call_args.kwargs["model"],
            "test-model"
        )
        self.assertEqual(
            self.model.call_args.kwargs["options"],
            {
                "num_ctx": 4096,
                "num_predict": 768
            }
        )

    def test_uses_calibrated_context_budget(self):
        self.run_generation()

        self.load_calibration.assert_called_once_with(
            "test-model",
            2.5
        )

        self.fit_messages.assert_called_once()

        self.assertEqual(
            self.fit_messages.call_args.kwargs["max_prompt_tokens"],
            3072
        )

        self.assertEqual(
            self.fit_messages.call_args.kwargs["chars_per_token"],
            4.5
        )

    def test_project_evidence_is_reported_when_preserved(self):
        _, output = self.run_generation()

        self.assertIn("Project evidence in prompt: YES", output)
        self.assertIn("Retrieved project entries: 1", output)

    def test_missing_project_evidence_is_reported(self):
        _, output = self.run_generation(
            file_context="",
            evidence=[]
        )

        self.assertIn("Project evidence: No files retrieved", output)

    def test_reports_unavailable_token_counts(self):
        self.model.return_value = {
            "message": {"content": "Test answer"}
        }

        _, output = self.run_generation()

        self.assertIn("Actual prompt tokens: Unavailable", output)
        self.assertIn("Actual response tokens: Unavailable", output)
        self.update_calibration.assert_not_called()

    def test_updates_calibration_from_ollama_usage(self):
        self.model.return_value = OllamaResponse(
            {
                "message": {"content": "Test answer"},
                "prompt_eval_count": 120,
                "eval_count": 30
            },
            prompt_eval_count=120,
            eval_count=30
        )

        _, output = self.run_generation()

        self.update_calibration.assert_called_once_with(
            self.messages + self.evidence,
            120,
            "test-model",
            4.5
        )

        self.assertIn("Actual prompt tokens: 120", output)
        self.assertIn("Actual response tokens: 30", output)
        self.assertIn("Model context remaining after response: 3,946 tokens", output)
        self.assertIn("Token calibration: 4.50 -> 4.20", output)

    def test_empty_model_response_is_returned_for_orchestrator_fallback(self):
        self.model.return_value = {
            "message": {"content": "   "}
        }

        result, _ = self.run_generation()

        self.assertEqual(result, "")


if __name__ == "__main__":
    unittest.main()