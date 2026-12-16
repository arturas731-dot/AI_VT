
import unittest
from unittest.mock import patch

from src import gui_worker
from src.gui_worker import AssistantWorker
from src.gui_attachments import AttachmentError


class GuiWorkerAttachmentTests(unittest.TestCase):

    def make_worker(self, message="Summarize this file", paths=None):
        return AssistantWorker(
            "message",
            message=message,
            attachment_paths=paths or ()
        )

    def test_attachment_paths_are_stored_as_tuple(self):
        worker = self.make_worker(
            paths=["file1.txt", "file2.py"]
        )

        self.assertEqual(
            worker.attachment_paths,
            ("file1.txt", "file2.py")
        )

    def test_project_scope_passes_attachment_context(self):
        worker = self.make_worker(paths=["example.txt"])

        responses = []
        worker.response_ready.connect(responses.append)

        def answer_side_effect(message, **kwargs):
            kwargs["on_response"]("Test answer")
            return True

        with (
            patch.object(
                gui_worker.assistant_chat,
                "active_conversation_scope",
                "project"
            ),
            patch.object(
                gui_worker.gui_attachments,
                "read_attachments",
                return_value="Example file contents"
            ),
            patch.object(
                gui_worker.assistant_chat,
                "answer_question",
                side_effect=answer_side_effect
            ) as answer,
            patch.object(worker, "_emit_active_conversation"),
            patch.object(worker, "_update_generated_conversation_title"),
            patch.object(worker, "_emit_conversation_list")
        ):
            worker._process_attached_message(
                "Summarize this file"
            )

        answer.assert_called_once()

        self.assertEqual(
            answer.call_args.kwargs["attached_file_context"],
            "Example file contents"
        )

        self.assertTrue(
            answer.call_args.kwargs["speak_response"] is False
        )

    def test_personal_scope_allows_attachments(self):
        worker = self.make_worker(paths=["example.txt"])

        with (
            patch.object(
                gui_worker.assistant_chat,
                "active_conversation_scope",
                "personal"
            ),
            patch.object(
                gui_worker.gui_attachments,
                "read_attachments",
                return_value="Example contents"
            ) as reader,
            patch.object(
                gui_worker.assistant_chat,
                "answer_question",
                return_value=True
            ),
            patch.object(worker, "_emit_active_conversation"),
            patch.object(worker, "_update_generated_conversation_title"),
            patch.object(worker, "_emit_conversation_list")
        ):
            worker._process_attached_message("Read this")

        reader.assert_called_once_with(worker.attachment_paths)

    def test_test_scope_blocks_attachments(self):
        worker = self.make_worker(paths=["example.txt"])

        responses = []
        worker.response_ready.connect(responses.append)

        with (
            patch.object(
                gui_worker.assistant_chat,
                "active_conversation_scope",
                "test"
            ),
            patch.object(
                gui_worker.gui_attachments,
                "read_attachments"
            ) as reader,
            patch.object(
                gui_worker.assistant_chat,
                "answer_question"
            ) as answer
        ):
            worker._process_attached_message("Read this")

        reader.assert_not_called()
        answer.assert_not_called()

        self.assertTrue(
            any("Test scope" in response for response in responses)
        )

    def test_invalid_attachment_is_reported(self):
        worker = self.make_worker(paths=["invalid.txt"])

        responses = []
        worker.response_ready.connect(responses.append)

        with (
            patch.object(
                gui_worker.assistant_chat,
                "active_conversation_scope",
                "project"
            ),
            patch.object(
                gui_worker.gui_attachments,
                "read_attachments",
                side_effect=AttachmentError("Invalid attachment")
            ),
            patch.object(
                gui_worker.assistant_chat,
                "answer_question"
            ) as answer
        ):
            worker._process_attached_message("Read this")

        answer.assert_not_called()
        self.assertTrue(
            any("Invalid attachment" in response for response in responses)
        )

    def test_attached_slash_command_is_not_executed(self):
        worker = self.make_worker(
            message="/help",
            paths=["example.txt"]
        )

        responses = []
        worker.response_ready.connect(responses.append)

        with patch.object(
            gui_worker.assistant_chat,
            "active_conversation_scope",
            "project"
        ):
            worker._process_message()

        self.assertTrue(
            any("Remove attachments" in response for response in responses)
        )


if __name__ == "__main__":
    unittest.main()
