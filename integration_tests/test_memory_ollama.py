
import os
import tempfile
import unittest
from unittest.mock import patch

import src.memory as memory
import integration_tests.ollama_cleanup


class OllamaMemoryIntegrationTests(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)

        self.db_path = os.path.join(
            self.temp_dir.name,
            "integration_memory.db"
        )

        self.db_patch = patch.object(
            memory,
            "DB_PATH",
            self.db_path
        )

        self.db_patch.start()
        self.addCleanup(self.db_patch.stop)

        # Initialize an isolated database.
        memory.initialize()

    def test_real_embedding_generation(self):
        vector = memory.embed_text(
            "This is a real Ollama embedding integration test."
        )

        self.assertIsNotNone(vector)
        self.assertIsInstance(vector, list)
        self.assertEqual(len(vector), 768)

        self.assertTrue(
            all(isinstance(value, (int, float)) for value in vector)
        )

    def test_real_memory_save_and_semantic_recall(self):
        content = (
            "The integration test uses Firefox as its browser."
        )

        saved = memory.remember(
            content,
            category="integration_test",
            importance="high"
        )

        self.assertTrue(saved)

        results = memory.semantic_recall(
            "Which browser is used by the integration test?",
            limit=3,
            include_scores=True
        )

        self.assertTrue(results, "Semantic search returned no results.")

        recalled_content = [
            result[2] for result in results
        ]

        self.assertIn(content, recalled_content)

        recalled = next(
            result for result in results
            if result[2] == content
        )

        self.assertGreaterEqual(
            recalled[3],
            memory.MIN_SIMILARITY
        )

        self.assertEqual(
            memory.get_memory_importance(recalled[0]),
            "high"
        )

    def test_real_embedding_duplicate_prevention(self):
        content = (
            "Integration test duplicate prevention example 92741."
        )

        first_save = memory.remember(
            content,
            category="integration_test"
        )

        second_save = memory.remember(
            content,
            category="integration_test"
        )

        self.assertTrue(first_save)
        self.assertFalse(second_save)

        with memory.connect() as db:
            count = db.execute(
                """
                SELECT COUNT(*)
                FROM memories
                WHERE content = ?
                """,
                (content,)
            ).fetchone()[0]

        self.assertEqual(count, 1)


if __name__ == "__main__":
    unittest.main()
