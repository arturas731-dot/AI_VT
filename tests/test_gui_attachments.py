
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src import gui_attachments
from src import access_policy, file_access


class GuiAttachmentTests(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)

        self.data_dir = self.root / "data"
        self.source_dir = self.root / "src"
        self.external_dir = self.root / "external"

        self.data_dir.mkdir()
        self.source_dir.mkdir()
        self.external_dir.mkdir()

        self.allowed = {
            self.data_dir.resolve(),
            self.source_dir.resolve()
        }

        self.patches = [
            patch.object(access_policy, "PROJECT_DIR", self.root),
            patch.object(access_policy, "ALLOWED_DIRECTORIES", self.allowed),
            patch.object(file_access, "PROJECT_DIR", self.root),
            patch.object(file_access, "ALLOWED_DIRECTORIES", self.allowed)
        ]

        for item in self.patches:
            item.start()
            self.addCleanup(item.stop)

        self.addCleanup(self.temp_dir.cleanup)

    def create_text_file(self, directory, name="example.txt", content="Hello"):
        path = directory / name
        path.write_text(content, encoding="utf-8")
        return path

    def test_reads_approved_text_attachment(self):
        path = self.create_text_file(self.data_dir)

        result = gui_attachments.read_attachments([str(path)])

        self.assertIn("Attached file: data/example.txt", result)
        self.assertIn("Hello", result)

    def test_accepts_python_file_in_source_directory(self):
        path = self.create_text_file(
            self.source_dir,
            "example.py",
            "print('Hello')"
        )

        result = gui_attachments.read_attachments([str(path)])

        self.assertIn("src/example.py", result)
        self.assertIn("print('Hello')", result)

    def test_rejects_file_outside_approved_directories(self):
        path = self.create_text_file(
            self.external_dir,
            "private.txt"
        )

        with self.assertRaises(gui_attachments.AttachmentError):
            gui_attachments.read_attachments([str(path)])

    def test_rejects_unsupported_extension(self):
        path = self.create_text_file(
            self.data_dir,
            "example.exe"
        )

        with self.assertRaises(gui_attachments.AttachmentError):
            gui_attachments.read_attachments([str(path)])

    def test_rejects_oversized_file(self):
        path = self.create_text_file(
            self.data_dir,
            content="123456789"
        )

        with patch.object(file_access, "MAX_FILE_SIZE", 5):
            with self.assertRaises(gui_attachments.AttachmentError):
                gui_attachments.read_attachments([str(path)])

    def test_rejects_more_than_five_files(self):
        filenames = [f"file{i}.txt" for i in range(6)]

        with self.assertRaises(gui_attachments.AttachmentError):
            gui_attachments.read_attachments(filenames)

    def test_duplicate_attachments_are_read_once(self):
        path = self.create_text_file(self.data_dir)

        result = gui_attachments.read_attachments([
            str(path),
            str(path)
        ])

        self.assertEqual(
            result.count("Attached file:"),
            1
        )

    def test_rejects_combined_context_over_budget(self):
        path = self.create_text_file(
            self.data_dir,
            content="This content exceeds the test limit."
        )

        with patch.object(
            file_access,
            "MAX_SOURCE_CONTEXT_CHARS",
            20
        ):
            with self.assertRaises(gui_attachments.AttachmentError):
                gui_attachments.read_attachments([str(path)])

    def test_handles_file_read_failure(self):
        path = self.create_text_file(self.data_dir)

        with patch.object(
            file_access,
            "read_file",
            return_value="Error: Simulated read failure"
        ):
            with self.assertRaises(gui_attachments.AttachmentError):
                gui_attachments.read_attachments([str(path)])


if __name__ == "__main__":
    unittest.main()
