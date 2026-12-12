import os
import tempfile
import unittest
from unittest.mock import patch

import src.memory as memory


class MemoryDatabaseTests(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(
            self.temp_dir.name,
            "test_memory.db"
        )

        self.path_patch = patch.object(
            memory,
            "DB_PATH",
            self.db_path
        )

        self.path_patch.start()

        self.addCleanup(self.path_patch.stop)
        self.addCleanup(self.temp_dir.cleanup)

        memory.initialize()

    def test_remember_and_prevent_duplicates(self):

        with patch(
            "src.memory.embed_text",
            return_value=[1.0, 0.0]
        ):

            self.assertTrue(
                memory.remember(
                    "My favorite color is purple",
                    "preferences"
                )
            )

            self.assertFalse(
                memory.remember(
                    "My favorite color is purple",
                    "preferences"
                )
            )

        self.assertEqual(len(memory.all_memories()), 1)

    def test_update_preserves_history(self):

        with patch(
            "src.memory.embed_text",
            return_value=[1.0, 0.0]
        ):

            memory.remember(
                "My favorite number is 5467",
                "general"
            )

            memory_id = memory.all_memories()[0][0]

            self.assertTrue(
                memory.update_memory(
                    memory_id,
                    "My favorite number is 9999"
                )
            )

        current = memory.all_memories()[0]
        history = memory.memory_history(memory_id)

        self.assertEqual(current[2], "My favorite number is 9999")
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0][3], "My favorite number is 5467")

    def test_importance_change_preserves_history(self):

        with patch(
            "src.memory.embed_text",
            return_value=[1.0, 0.0]
        ):

            memory.remember(
                "Python programming",
                "skills"
            )

            memory_id = memory.all_memories()[0][0]

            self.assertTrue(
                memory.set_memory_importance(
                    memory_id,
                    "critical"
                )
            )

        with memory.connect() as db:
            result = db.execute(
                "SELECT importance FROM memories WHERE id = ?",
                (memory_id,)
            ).fetchone()

            archived = db.execute(
                "SELECT importance FROM memory_history WHERE memory_id = ?",
                (memory_id,)
            ).fetchone()

        self.assertEqual(result[0], "critical")
        self.assertEqual(archived[0], "normal")

    def test_forget_removes_memory_and_history(self):

        with patch(
            "src.memory.embed_text",
            return_value=[1.0, 0.0]
        ):

            memory.remember("Original test memory", "test")

            memory_id = memory.all_memories()[0][0]

            memory.update_memory(
                memory_id,
                "Updated test memory"
            )

        self.assertTrue(memory.forget(memory_id))

        self.assertEqual(memory.all_memories(), [])
        self.assertEqual(memory.memory_history(memory_id), [])

    def test_historical_search_filters_memory_id(self):

        with patch(
            "src.memory.embed_text",
            return_value=[1.0, 0.0]
        ):

            memory.remember(
                "My favorite test number is 5467",
                "general"
            )

            first_id = memory.all_memories()[0][0]

            memory.remember(
                "My favorite number is 9999",
                "general"
            )

            memory.update_memory(
                first_id,
                "My favorite test number is 7777"
            )

        results = memory.historical_recall(
            "favorite test number",
            limit=10,
            oldest=True,
            memory_id=first_id
        )

        self.assertTrue(results)

        for result in results:
            self.assertEqual(result[1], first_id)

        self.assertEqual(
            results[0][3],
            "My favorite test number is 5467"
        )

    def test_update_cancels_if_memory_changes_concurrently(self):

        with patch(
            "src.memory.embed_text",
            return_value=[1.0, 0.0]
        ):
            memory.remember("Original memory", "test")

        memory_id = memory.all_memories()[0][0]

        def simulate_concurrent_update(_content):
            with memory.connect() as db:
                db.execute(
                    "UPDATE memories SET content = ? WHERE id = ?",
                    ("Concurrent update", memory_id)
                )

            return [0.0, 1.0]

        with patch(
            "src.memory.embed_text",
            side_effect=simulate_concurrent_update
        ):
            result = memory.update_memory(
                memory_id,
                "Assistant update"
            )

        self.assertFalse(result)
        self.assertEqual(
            memory.all_memories()[0][2],
            "Concurrent update"
        )
        self.assertEqual(memory.memory_history(memory_id), [])

    def test_semantic_duplicates_respect_identifiers(self):

        with patch(
            "src.memory.embed_text",
            return_value=[1.0, 0.0]
        ):
            memory.remember("User owns BMW 530d E61", "vehicles")
            memory.remember("User owns BMW 530d G31", "vehicles")

        self.assertEqual(len(memory.all_memories()), 2)

    def test_semantic_duplicates_respect_time_context(self):

        with patch(
            "src.memory.embed_text",
            return_value=[1.0, 0.0]
        ):
            memory.remember(
                "I previously owned a BMW",
                "vehicles"
            )

            memory.remember(
                "I currently own a BMW",
                "vehicles"
            )

        self.assertEqual(len(memory.all_memories()), 2)

    def test_database_integrity(self):

        with memory.connect() as db:
            result = db.execute(
                "PRAGMA integrity_check"
            ).fetchone()[0]

        self.assertEqual(result, "ok")


if __name__ == "__main__":
    unittest.main()