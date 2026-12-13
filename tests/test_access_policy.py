import tempfile
import unittest
from pathlib import Path

from src.access_policy import is_path_within_allowed_directories


class AccessPolicyTests(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)

        self.allowed_dir = self.root / "data"
        self.allowed_dir.mkdir()

        self.allowed_directories = {
            self.allowed_dir.resolve()
        }

        self.addCleanup(self.temp_dir.cleanup)

    def test_accepts_approved_directory(self):
        result = is_path_within_allowed_directories(
            self.allowed_dir,
            self.allowed_directories
        )

        self.assertTrue(result)

    def test_accepts_file_inside_approved_directory(self):
        file_path = self.allowed_dir / "notes.txt"

        result = is_path_within_allowed_directories(
            file_path,
            self.allowed_directories
        )

        self.assertTrue(result)

    def test_accepts_nested_file_inside_approved_directory(self):
        nested_file = (
            self.allowed_dir / "nested" / "notes.txt"
        )

        result = is_path_within_allowed_directories(
            nested_file,
            self.allowed_directories
        )

        self.assertTrue(result)

    def test_rejects_path_outside_approved_directories(self):
        outside_file = self.root / "secret.txt"

        result = is_path_within_allowed_directories(
            outside_file,
            self.allowed_directories
        )

        self.assertFalse(result)

    def test_rejects_directory_with_similar_name(self):
        similar_dir = self.root / "data_backup"
        similar_dir.mkdir()

        result = is_path_within_allowed_directories(
            similar_dir / "secret.txt",
            self.allowed_directories
        )

        self.assertFalse(result)

    def test_rejects_path_traversal_outside_approved_directory(self):
        traversal_path = (
            self.allowed_dir / ".." / "secret.txt"
        )

        result = is_path_within_allowed_directories(
            traversal_path,
            self.allowed_directories
        )

        self.assertFalse(result)

    def test_accepts_file_inside_any_of_multiple_approved_directories(self):
        source_dir = self.root / "src"
        source_dir.mkdir()

        source_file = source_dir / "assistant.py"

        result = is_path_within_allowed_directories(
            source_file,
            {
                self.allowed_dir.resolve(),
                source_dir.resolve()
            }
        )

        self.assertTrue(result)


if __name__ == "__main__":
    unittest.main()