import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import sqlite3
from contextlib import contextmanager
import src.file_access as file_access
import zipfile
import os
import subprocess

VALID_EMBEDDING = [1.0] + [0.0] * (
    file_access.EMBEDDING_DIMENSIONS - 1
)

ORTHOGONAL_EMBEDDING = [0.0, 1.0] + [0.0] * (
    file_access.EMBEDDING_DIMENSIONS - 2
)


class FileAccessTests(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)

        self.data_dir = self.root / "data"
        self.source_dir = self.root / "src"
        self.config_dir = self.root / "config"

        self.data_dir.mkdir()
        self.source_dir.mkdir()
        self.config_dir.mkdir()

        self.db_path = self.config_dir / "test.db"

        replacements = {
            "PROJECT_DIR": self.root,
            "DATA_DIR": self.data_dir,
            "SOURCE_DIR": self.source_dir,
            "DB_PATH": self.db_path,
            "ALLOWED_DIRECTORIES": {
                self.data_dir.resolve(),
                self.source_dir.resolve()
            }
        }

        for name, value in replacements.items():
            context = patch.object(file_access, name, value)
            context.start()
            self.addCleanup(context.stop)

        self.addCleanup(self.temp_dir.cleanup)

    def create_directory_link_or_skip(self, link_path, target_path):
        if os.name == "nt":
            command = (
                f'mklink /J "{link_path}" "{target_path}"'
            )

            result = subprocess.run(
                command,
                shell=True,
                capture_output=True,
                text=True
            )

            if result.returncode != 0:
                self.skipTest(
                    f"Could not create directory junction: "
                    f"{result.stderr or result.stdout}"
                )

            self.addCleanup(link_path.rmdir)

        else:
            try:
                link_path.symlink_to(
                    target_path,
                    target_is_directory=True
                )
            except (OSError, NotImplementedError) as error:
                self.skipTest(str(error))

            self.addCleanup(link_path.unlink)

    def test_read_supported_text_file(self):
        (self.data_dir / "sample.txt").write_text(
            "Hello from the test file",
            encoding="utf-8"
        )

        result = file_access.read_file("data/sample.txt")

        self.assertEqual(result, "Hello from the test file")

    def test_read_supported_docx_file(self):
        docx_path = self.data_dir / "sample.docx"

        xml_content = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<w:document xmlns:w="http://schemas.openxmlformats.org/'
            'wordprocessingml/2006/main">'
            '<w:body><w:p><w:r><w:t>'
            'Hello from DOCX'
            '</w:t></w:r></w:p></w:body></w:document>'
        )

        with zipfile.ZipFile(
            docx_path,
            "w",
            compression=zipfile.ZIP_DEFLATED
        ) as docx:
            docx.writestr("word/document.xml", xml_content)

        result = file_access.read_file("data/sample.docx")

        self.assertEqual(result, "Hello from DOCX")

    def test_reject_oversized_docx_xml(self):
        docx_path = self.data_dir / "large.docx"

        xml_content = (
            '<document>'
            + ("A" * 1000)
            + '</document>'
        )

        with zipfile.ZipFile(
            docx_path,
            "w",
            compression=zipfile.ZIP_DEFLATED
        ) as docx:
            docx.writestr("word/document.xml", xml_content)

        # The compressed DOCX remains below the normal file-size limit.
        self.assertLess(
            docx_path.stat().st_size,
            file_access.MAX_FILE_SIZE
        )

        with patch.object(file_access, "MAX_DOCX_XML_SIZE", 256):
            result = file_access.read_file("data/large.docx")

        self.assertIn(
            "Word document content exceeds",
            result
        )

    def test_reject_access_outside_approved_directories(self):
        (self.root / "secret.txt").write_text(
            "Private information",
            encoding="utf-8"
        )

        result = file_access.read_file("secret.txt")

        self.assertIn("Access outside approved folders", result)

    def test_reject_path_traversal(self):
        result = file_access.read_file("../outside.txt")

        self.assertIn("Access outside approved folders", result)

    def test_read_rejects_symlink_outside_approved_directory(self):
        outside_dir = self.root / "outside"
        outside_dir.mkdir()

        outside_file = outside_dir / "secret.txt"
        outside_file.write_text(
            "Private information",
            encoding="utf-8"
        )

        link_path = self.data_dir / "external"

        self.create_directory_link_or_skip(
            link_path,
            outside_dir
        )

        result = file_access.read_file(
            "data/external/secret.txt"
        )

        self.assertIn(
            "Access outside approved folders",
            result
        )

    def test_list_files_ignores_symlink_outside_approved_directory(self):
        outside_dir = self.root / "outside"
        outside_dir.mkdir()

        outside_file = outside_dir / "secret.txt"
        outside_file.write_text(
            "Private information",
            encoding="utf-8"
        )

        link_path = self.data_dir / "external"

        self.create_directory_link_or_skip(
            link_path,
            outside_dir
        )

        result = file_access.list_files()

        self.assertNotIn(
            str(Path("data") / "external" / "secret.txt"),
            result
        )

    def test_reject_unsupported_extension(self):
        (self.data_dir / "program.exe").write_text(
            "Test",
            encoding="utf-8"
        )

        result = file_access.read_file("data/program.exe")

        self.assertIn("file type is not supported", result)

    def test_missing_file(self):
        result = file_access.read_file("data/missing.txt")

        self.assertIn("was not found", result)

    def test_reject_oversized_file(self):
        (self.data_dir / "large.txt").write_text(
            "0123456789",
            encoding="utf-8"
        )

        with patch.object(file_access, "MAX_FILE_SIZE", 5):
            result = file_access.read_file("data/large.txt")

        self.assertIn("maximum allowed size", result)

    def test_list_supported_files(self):
        (self.data_dir / "notes.txt").write_text("Notes")
        (self.source_dir / "example.py").write_text("print('hello')")
        (self.source_dir / "example_backup.py").write_text("backup")
        (self.data_dir / "ignored.exe").write_text("ignored")

        result = file_access.list_files()

        self.assertEqual(
            result,
            [
                str(Path("data") / "notes.txt"),
                str(Path("src") / "example.py"),
                str(Path("src") / "example_backup.py")
            ]
        )

    def test_list_supported_files_in_subdirectories(self):
        nested_data = self.data_dir / "nested"
        nested_source = self.source_dir / "modules"

        nested_data.mkdir()
        nested_source.mkdir()

        (nested_data / "notes.txt").write_text(
            "Nested notes",
            encoding="utf-8"
        )
        (nested_source / "helper.py").write_text(
            "def helper(): pass",
            encoding="utf-8"
        )
        (nested_data / "ignored.exe").write_text(
            "Ignored",
            encoding="utf-8"
        )

        result = file_access.list_files()

        expected = [
            str(Path("data") / "nested" / "notes.txt"),
            str(Path("src") / "modules" / "helper.py")
        ]

        self.assertEqual(result, sorted(expected))

    def test_read_supported_file_in_subdirectory(self):
        nested_dir = self.data_dir / "nested"
        nested_dir.mkdir()

        (nested_dir / "notes.txt").write_text(
            "Nested file content",
            encoding="utf-8"
        )

        result = file_access.read_file("data/nested/notes.txt")

        self.assertEqual(result, "Nested file content")

    def test_split_into_chunks(self):
        result = file_access.split_into_chunks(
            "abcdefghij",
            chunk_size=6,
            overlap=2
        )

        self.assertEqual(result, ["abcdef", "efghij"])

    def test_split_empty_content(self):
        self.assertEqual(
            file_access.split_into_chunks("   "),
            []
        )

    def test_split_python_code(self):
        code = (
            "import os\n\n"
            "def first():\n"
            "    return 1\n\n"
            "class Example:\n"
            "    pass\n"
        )

        result = file_access.split_python_code(code)

        combined = "\n".join(result)

        self.assertIn("def first", combined)
        self.assertIn("class Example", combined)

    def test_split_python_code_includes_module_code_after_definitions(self):
        code = (
            "import os\n\n"
            "def helper():\n"
            "    return 1\n\n"
        )

        code += "\n".join(
            f"MODULE_SETTING_{i} = {i}"
            for i in range(45)
        )

        result = file_access.split_python_code(code)
        combined = "\n".join(result)

        self.assertIn("def helper", combined)
        self.assertIn("MODULE_SETTING_0 = 0", combined)
        self.assertIn("MODULE_SETTING_44 = 44", combined)

    def test_invalid_python_uses_fallback_chunking(self):
        code = "def broken(:\n    pass"

        result = file_access.split_python_code(code)

        self.assertEqual(
            result,
            file_access.split_into_chunks(code)
        )

    def test_index_file(self):

        with (
            patch(
                "src.file_access.list_files",
                return_value=["data/sample.txt"]
            ),
            patch(
                "src.file_access.read_file",
                return_value="Sample document content"
            ),
            patch(
                "src.file_access.embed_text",
                return_value=VALID_EMBEDDING
            )
        ):
            result = file_access.index_files()

        self.assertEqual(result, 1)

        with file_access.connect() as db:
            documents = db.execute(
                "SELECT filename FROM documents"
            ).fetchall()

            chunks = db.execute(
                "SELECT content, embedding FROM document_chunks"
            ).fetchall()

        self.assertEqual(documents, [("data/sample.txt",)])
        self.assertEqual(len(chunks), 1)
        self.assertEqual(chunks[0][0], "Sample document content")
        self.assertEqual(
            json.loads(chunks[0][1]),
            VALID_EMBEDDING
        )

    def test_indexing_unchanged_file_does_not_duplicate(self):

        with (
            patch(
                "src.file_access.list_files",
                return_value=["data/sample.txt"]
            ),
            patch(
                "src.file_access.read_file",
                return_value="Original content"
            ),
            patch(
                "src.file_access.embed_text",
                return_value=[1.0] * file_access.EMBEDDING_DIMENSIONS
            )
        ):
            self.assertEqual(file_access.index_files(), 1)
            self.assertEqual(file_access.index_files(), 0)

        with file_access.connect() as db:
            count = db.execute(
                "SELECT COUNT(*) FROM document_chunks"
            ).fetchone()[0]

        self.assertEqual(count, 1)

    def test_embedding_failure_preserves_existing_index_and_retries(self):

        # First, successfully index the original content.
        with (
            patch(
                "src.file_access.list_files",
                return_value=["data/sample.txt"]
            ),
            patch(
                "src.file_access.read_file",
                return_value="Original content"
            ),
            patch(
                "src.file_access.embed_text",
                return_value=VALID_EMBEDDING
            )
        ):
            self.assertEqual(file_access.index_files(), 1)

        # Simulate an embedding failure after the file changes.
        with (
            patch(
                "src.file_access.list_files",
                return_value=["data/sample.txt"]
            ),
            patch(
                "src.file_access.read_file",
                return_value="Updated content"
            ),
            patch(
                "src.file_access.embed_text",
                return_value=None
            ),
            patch("builtins.print") as mock_print
        ):
            self.assertEqual(file_access.index_files(), 0)

        # The previous successfully indexed content must survive.
        with file_access.connect() as db:
            chunks = db.execute(
                "SELECT content, embedding FROM document_chunks"
            ).fetchall()

        self.assertEqual(
            chunks,
            [("Original content", json.dumps(VALID_EMBEDDING))]
        )

        mock_print.assert_called()
        self.assertIn("data/sample.txt", str(mock_print.call_args))

        # Retry after embeddings become available.
        with (
            patch(
                "src.file_access.list_files",
                return_value=["data/sample.txt"]
            ),
            patch(
                "src.file_access.read_file",
                return_value="Updated content"
            ),
            patch(
                "src.file_access.embed_text",
                return_value=ORTHOGONAL_EMBEDDING
            )
        ):
            self.assertEqual(file_access.index_files(), 1)

        with file_access.connect() as db:
            chunks = db.execute(
                "SELECT content, embedding FROM document_chunks"
            ).fetchall()

        self.assertEqual(
            chunks,
            [("Updated content", json.dumps(ORTHOGONAL_EMBEDDING))]
        )

    def test_existing_invalid_embedding_is_regenerated(self):

        content = "Existing document content"

        # First, create a normally indexed document.
        with (
            patch(
                "src.file_access.list_files",
                return_value=["data/sample.txt"]
            ),
            patch(
                "src.file_access.read_file",
                return_value=content
            ),
            patch(
                "src.file_access.embed_text",
                return_value=VALID_EMBEDDING
            )
        ):
            self.assertEqual(file_access.index_files(), 1)

        # Simulate an invalid embedding left by an earlier indexing version.
        with file_access.connect() as db:
            db.execute(
                "UPDATE document_chunks SET embedding = ?",
                ("null",)
            )

        # The file content and hash remain unchanged.
        with (
            patch(
                "src.file_access.list_files",
                return_value=["data/sample.txt"]
            ),
            patch(
                "src.file_access.read_file",
                return_value=content
            ),
            patch(
                "src.file_access.embed_text",
                return_value=ORTHOGONAL_EMBEDDING
            ) as mock_embedding
        ):
            self.assertEqual(file_access.index_files(), 1)

        mock_embedding.assert_called_once_with(content)

        with file_access.connect() as db:
            chunks = db.execute(
                "SELECT content, embedding FROM document_chunks"
            ).fetchall()

        self.assertEqual(
            chunks,
            [(content, json.dumps(ORTHOGONAL_EMBEDDING))]
        )

    def test_unreadable_file_preserves_index_and_reports_warning(self):

        with (
            patch(
                "src.file_access.list_files",
                return_value=["data/sample.txt"]
            ),
            patch(
                "src.file_access.read_file",
                return_value="Original content"
            ),
            patch(
                "src.file_access.embed_text",
                return_value=VALID_EMBEDDING
            )
        ):
            self.assertEqual(file_access.index_files(), 1)

        # Simulate a temporary read failure.
        with (
            patch(
                "src.file_access.list_files",
                return_value=["data/sample.txt"]
            ),
            patch(
                "src.file_access.read_file",
                return_value="Error: File is temporarily inaccessible."
            ),
            patch("builtins.print") as mock_print
        ):
            self.assertEqual(file_access.index_files(), 0)

        with file_access.connect() as db:
            documents = db.execute(
                "SELECT filename FROM documents"
            ).fetchall()

            chunks = db.execute(
                "SELECT content FROM document_chunks"
            ).fetchall()

        self.assertEqual(documents, [("data/sample.txt",)])
        self.assertEqual(chunks, [("Original content",)])

        mock_print.assert_called()
        self.assertIn("data/sample.txt", str(mock_print.call_args))

    def test_deleted_file_is_removed_from_index(self):

        with (
            patch(
                "src.file_access.list_files",
                return_value=["data/sample.txt"]
            ),
            patch(
                "src.file_access.read_file",
                return_value="Original content"
            ),
            patch(
                "src.file_access.embed_text",
                return_value=VALID_EMBEDDING
            )
        ):
            file_access.index_files()

        with patch(
            "src.file_access.list_files",
            return_value=[]
        ):
            file_access.index_files()

        with file_access.connect() as db:
            document_count = db.execute(
                "SELECT COUNT(*) FROM documents"
            ).fetchone()[0]

            chunk_count = db.execute(
                "SELECT COUNT(*) FROM document_chunks"
            ).fetchone()[0]

        self.assertEqual(document_count, 0)
        self.assertEqual(chunk_count, 0)

    def test_nested_file_is_indexed_and_removed_from_index(self):

        with (
            patch(
                "src.file_access.list_files",
                return_value=["data/nested/sample.txt"]
            ),
            patch(
                "src.file_access.read_file",
                return_value="Nested document content"
            ),
            patch(
                "src.file_access.embed_text",
                return_value=VALID_EMBEDDING
            )
        ):
            self.assertEqual(file_access.index_files(), 1)

        with file_access.connect() as db:
            documents = db.execute(
                "SELECT filename FROM documents"
            ).fetchall()

            chunks = db.execute(
                "SELECT content FROM document_chunks"
            ).fetchall()

        self.assertEqual(
            documents,
            [("data/nested/sample.txt",)]
        )
        self.assertEqual(
            chunks,
            [("Nested document content",)]
        )

        # Simulate the nested file being deleted.
        with patch(
            "src.file_access.list_files",
            return_value=[]
        ):
            self.assertEqual(file_access.index_files(), 0)

        with file_access.connect() as db:
            document_count = db.execute(
                "SELECT COUNT(*) FROM documents"
            ).fetchone()[0]

            chunk_count = db.execute(
                "SELECT COUNT(*) FROM document_chunks"
            ).fetchone()[0]

        self.assertEqual(document_count, 0)
        self.assertEqual(chunk_count, 0)

    def test_search_returns_relevant_document(self):

        file_access.initialize_file_database()

        with file_access.connect() as db:
            cursor = db.execute(
                """
                INSERT INTO documents (filename, file_hash)
                VALUES (?, ?)
                """,
                ("data/example.txt", "test-hash")
            )

            db.execute(
                """
                INSERT INTO document_chunks
                    (document_id, chunk_index, content, embedding)
                VALUES (?, ?, ?, ?)
                """,
                (
                    cursor.lastrowid,
                    0,
                    "The test document contains useful information",
                    json.dumps(VALID_EMBEDDING)
                )
            )

        with (
            patch(
                "src.file_access.index_files"
            ),
            patch(
                "src.file_access.embed_text",
                return_value=VALID_EMBEDDING
            )
        ):
            result = file_access.search_files(
                "test document",
                top_k=3
            )

        self.assertIn("data/example.txt", result)
        self.assertIn("useful information", result)

    def test_search_rejects_invalid_top_k(self):
        invalid_values = [0, -1, None, "5", 1.5, True, False]

        for value in invalid_values:
            with self.subTest(top_k=value):
                with patch(
                    "src.file_access.index_files"
                ) as mock_index:
                    result = file_access.search_files(
                        "test query",
                        top_k=value
                    )

                self.assertEqual(result, "")
                mock_index.assert_not_called()

    def test_search_tie_ranks_filenames_alphabetically(self):

        file_access.initialize_file_database()

        with file_access.connect() as db:
            for filename in ("data/zeta.txt", "data/alpha.txt"):
                cursor = db.execute(
                    """
                    INSERT INTO documents (filename, file_hash)
                    VALUES (?, ?)
                    """,
                    (filename, f"hash-{filename}")
                )

                db.execute(
                    """
                    INSERT INTO document_chunks
                        (document_id, chunk_index, content, embedding)
                    VALUES (?, ?, ?, ?)
                    """,
                    (
                        cursor.lastrowid,
                        0,
                        "Test document content",
                        json.dumps(VALID_EMBEDDING)
                    )
                )

        with (
            patch("src.file_access.index_files"),
            patch(
                "src.file_access.embed_text",
                return_value=VALID_EMBEDDING
            )
        ):
            result = file_access.search_files("test", top_k=2)

        alpha_position = result.index("File: data/alpha.txt")
        zeta_position = result.index("File: data/zeta.txt")

        self.assertLess(alpha_position, zeta_position)

    def test_search_falls_back_to_keywords_when_embedding_fails(self):

        file_access.initialize_file_database()

        with file_access.connect() as db:
            cursor = db.execute(
                """
                INSERT INTO documents (filename, file_hash)
                VALUES (?, ?)
                """,
                ("data/fallback.txt", "fallback-test-hash")
            )

            db.execute(
                """
                INSERT INTO document_chunks
                    (document_id, chunk_index, content, embedding)
                VALUES (?, ?, ?, ?)
                """,
                (
                    cursor.lastrowid,
                    0,
                    "The test document contains useful information",
                    json.dumps(VALID_EMBEDDING)
                )
            )

        with (
            patch("src.file_access.index_files"),
            patch(
                "src.file_access.embed_text",
                return_value=None
            )
        ):
            result = file_access.search_files(
                "test document",
                top_k=3
            )

        self.assertIn("data/fallback.txt", result)
        self.assertIn("useful information", result)

    def test_search_falls_back_to_keywords_when_semantic_match_is_weak(self):

        file_access.initialize_file_database()

        with file_access.connect() as db:
            cursor = db.execute(
                """
                INSERT INTO documents (filename, file_hash)
                VALUES (?, ?)
                """,
                ("data/semantic-fallback.txt", "semantic-fallback-hash")
            )

            db.execute(
                """
                INSERT INTO document_chunks
                    (document_id, chunk_index, content, embedding)
                VALUES (?, ?, ?, ?)
                """,
                (
                    cursor.lastrowid,
                    0,
                    "The test document contains useful information",
                    json.dumps(ORTHOGONAL_EMBEDDING)
                )
            )

        with (
            patch("src.file_access.index_files"),
            patch(
                "src.file_access.embed_text",
                return_value=VALID_EMBEDDING
            )
        ):
            result = file_access.search_files(
                "test document",
                top_k=3
            )

        self.assertIn("data/semantic-fallback.txt", result)
        self.assertIn("useful information", result)

    def test_embeddings_generated_outside_database_connection(self):

        file_access.initialize_file_database()

        active_connections = 0

        @contextmanager
        def tracked_connect():
            nonlocal active_connections

            db = sqlite3.connect(file_access.DB_PATH)
            active_connections += 1

            try:
                yield db
                db.commit()

            except BaseException:
                db.rollback()
                raise

            finally:
                active_connections -= 1
                db.close()

        def mock_embedding(content):
            self.assertEqual(
                active_connections,
                0,
                "Embedding generation occurred while SQLite was open."
            )
            return VALID_EMBEDDING

        with (
            patch("src.file_access.initialize_file_database"),
            patch(
                "src.file_access.connect",
                side_effect=tracked_connect
            ),
            patch(
                "src.file_access.list_files",
                return_value=["data/sample.txt"]
            ),
            patch(
                "src.file_access.read_file",
                return_value="Test document content"
            ),
            patch(
                "src.file_access.embed_text",
                side_effect=mock_embedding
            )
        ):
            result = file_access.index_files()

        self.assertEqual(result, 1)
        self.assertEqual(active_connections, 0)

    def test_cosine_similarity(self):
        self.assertAlmostEqual(
            file_access.cosine_similarity(
                [1.0, 0.0],
                [1.0, 0.0]
            ),
            1.0
        )

        self.assertAlmostEqual(
            file_access.cosine_similarity(
                [1.0, 0.0],
                [0.0, 1.0]
            ),
            0.0
        )

    def test_cosine_similarity_invalid_vectors(self):
        self.assertEqual(
            file_access.cosine_similarity([1.0], [1.0, 0.0]),
            0.0
        )

        self.assertEqual(
            file_access.cosine_similarity([0.0, 0.0], [1.0, 0.0]),
            0.0
        )

        # Missing embeddings must not crash document search.
        self.assertEqual(
            file_access.cosine_similarity(None, [1.0, 0.0]),
            0.0
        )

        self.assertEqual(
            file_access.cosine_similarity([1.0, 0.0], None),
            0.0
        )

        self.assertEqual(
            file_access.cosine_similarity(
                [1.0, float("nan")],
                [1.0, 0.0]
            ),
            0.0
        )

        self.assertEqual(
            file_access.cosine_similarity(
                [1.0, 0.0],
                [1.0, float("inf")]
            ),
            0.0
        )

    def test_combine_source_context_respects_shared_budget(self):
        blocks = [
            "File: src/first.py\n" + "A" * 4000,
            "File: src/second.py\n" + "B" * 4000
        ]

        result = file_access._combine_source_context(
            blocks,
            6000
        )

        self.assertLessEqual(len(result), 6000)
        self.assertIn("File: src/first.py", result)
        self.assertIn("File: src/second.py", result)
        self.assertIn(
            "Additional source omitted",
            result
        )

    def test_exact_filename_search_shares_budget(self):
        file_access.initialize_file_database()

        filenames = [
            "src/first.py",
            "src/second.py"
        ]

        with file_access.connect() as db:
            for filename in filenames:
                db.execute(
                    """
                    INSERT INTO documents (filename, file_hash)
                    VALUES (?, ?)
                    """,
                    (filename, "test-hash-" + filename)
                )

        def mock_extract(filename, content, query):
            return (
                f"File: {filename}\n"
                + "X" * 5000
            )

        with (
            patch("src.file_access.index_files"),
            patch(
                "src.file_access.read_file",
                return_value="placeholder"
            ),
            patch(
                "src.file_access._extract_python_file_context",
                side_effect=mock_extract
            )
        ):
            result = file_access.search_files(
                "src/first.py src/second.py"
            )

        self.assertLessEqual(
            len(result),
            file_access.MAX_SOURCE_CONTEXT_CHARS
        )
        self.assertIn("src/first.py", result)
        self.assertIn("src/second.py", result)

    def test_semantic_search_shares_budget(self):
        file_access.initialize_file_database()

        with file_access.connect() as db:
            for filename, marker in [
                ("data/first.txt", "A"),
                ("data/second.txt", "B")
            ]:
                cursor = db.execute(
                    """
                    INSERT INTO documents (filename, file_hash)
                    VALUES (?, ?)
                    """,
                    (filename, "test-hash-" + filename)
                )

                db.execute(
                    """
                    INSERT INTO document_chunks
                        (document_id, chunk_index, content, embedding)
                    VALUES (?, ?, ?, ?)
                    """,
                    (
                        cursor.lastrowid,
                        0,
                        "common topic details " + marker * 5000,
                        json.dumps(VALID_EMBEDDING)
                    )
                )

        with (
            patch("src.file_access.index_files"),
            patch(
                "src.file_access.embed_text",
                return_value=VALID_EMBEDDING
            )
        ):
            result = file_access.search_files(
                "common topic details",
                top_k=2
            )

        self.assertLessEqual(
            len(result),
            file_access.MAX_SOURCE_CONTEXT_CHARS
        )
        self.assertIn("data/first.txt", result)
        self.assertIn("data/second.txt", result)

    def test_file_index_rejects_wrong_embedding_dimensions(self):

        self.assertFalse(
            file_access._is_valid_embedding([1.0, 0.0])
        )

        self.assertTrue(
            file_access._is_valid_embedding([1.0] * 768)
        )

def test_split_python_code_chunks_large_definitions(self):
    content = (
        "def large_function():\n"
        + "".join(
            f"    value_{index} = {index}\n"
            for index in range(100)
        )
    )

    chunks = file_access.split_python_code(content)

    self.assertGreater(len(chunks), 1)
    self.assertTrue(
        all(len(chunk) <= 500 for chunk in chunks)
    )

    combined = "".join(chunks)
    self.assertIn("def large_function():", combined)
    self.assertIn("value_99", combined)

if __name__ == "__main__":
    unittest.main()