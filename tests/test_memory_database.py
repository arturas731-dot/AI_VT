import os
import tempfile
import unittest
from unittest.mock import patch
import json
import src.memory as memory

VALID_EMBEDDING = [1.0] + [0.0] * (
    memory.EMBEDDING_DIMENSIONS - 1
)

ORTHOGONAL_EMBEDDING = [0.0, 1.0] + [0.0] * (
    memory.EMBEDDING_DIMENSIONS - 2
)

COMBINED_EMBEDDING = [1.0, 1.0] + [0.0] * (
    memory.EMBEDDING_DIMENSIONS - 2
)

SCALED_EMBEDDING = [2.0, 1.0] + [0.0] * (
    memory.EMBEDDING_DIMENSIONS - 2
)

class MemoryDatabaseTests(unittest.TestCase):

    def test_set_importance_repairs_invalid_embedding(self):

        with patch(
            "src.memory.embed_text",
            return_value=VALID_EMBEDDING
        ):
            self.assertTrue(
                memory.remember("Test importance memory", "test")
            )

        memory_id = memory.all_memories()[0][0]

        # Simulate previously corrupted embedding data.
        with memory.connect() as db:
            db.execute(
                "UPDATE memories SET embedding = ? WHERE id = ?",
                ("invalid-json", memory_id)
            )

        with patch(
            "src.memory.embed_text",
            return_value=ORTHOGONAL_EMBEDDING
        ) as mock_embedding:
            self.assertTrue(
                memory.set_memory_importance(memory_id, "high")
            )

        mock_embedding.assert_called_once_with("Test importance memory")

        with memory.connect() as db:
            current = db.execute(
                "SELECT importance, embedding FROM memories WHERE id = ?",
                (memory_id,)
            ).fetchone()

            historical = db.execute(
                """
                SELECT importance, embedding
                FROM memory_history
                WHERE memory_id = ?
                """,
                (memory_id,)
            ).fetchone()

        self.assertEqual(current, ("high", json.dumps(ORTHOGONAL_EMBEDDING)))
        self.assertEqual(historical, ("normal", json.dumps(ORTHOGONAL_EMBEDDING)))

    def test_backfill_retries_after_embedding_failure(self):

        with memory.connect() as db:
            cursor = db.execute(
                """
                INSERT INTO memories
                    (category, content, embedding, importance)
                VALUES (?, ?, ?, ?)
                """,
                ("test", "Retry current memory", None, "normal")
            )

            memory_id = cursor.lastrowid

            db.execute(
                """
                INSERT INTO memory_history
                    (memory_id, category, content, importance, embedding)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    memory_id,
                    "test",
                    "Retry historical memory",
                    "normal",
                    "null"
                )
            )

        # First attempt: embedding generation is unavailable.
        with patch(
            "src.memory.embed_text",
            return_value=None
        ) as mock_embedding:
            result = memory.backfill_embeddings()

        self.assertEqual(result, 0)
        self.assertEqual(mock_embedding.call_count, 2)

        # Both records must remain available for another attempt.
        with memory.connect() as db:
            current_embedding = db.execute(
                "SELECT embedding FROM memories WHERE id = ?",
                (memory_id,)
            ).fetchone()[0]

            historical_embedding = db.execute(
                "SELECT embedding FROM memory_history WHERE memory_id = ?",
                (memory_id,)
            ).fetchone()[0]

        self.assertIsNone(current_embedding)
        self.assertEqual(historical_embedding, "null")

        # Second attempt: embeddings become available.
        with patch(
            "src.memory.embed_text",
            side_effect=[
                VALID_EMBEDDING,
                ORTHOGONAL_EMBEDDING
            ]
        ):
            self.assertEqual(memory.backfill_embeddings(), 2)

        with memory.connect() as db:
            current_embedding = db.execute(
                "SELECT embedding FROM memories WHERE id = ?",
                (memory_id,)
            ).fetchone()[0]

            historical_embedding = db.execute(
                "SELECT embedding FROM memory_history WHERE memory_id = ?",
                (memory_id,)
            ).fetchone()[0]

        self.assertEqual(current_embedding, json.dumps(VALID_EMBEDDING))
        self.assertEqual(historical_embedding, json.dumps(ORTHOGONAL_EMBEDDING))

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
            return_value=VALID_EMBEDDING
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
            return_value=VALID_EMBEDDING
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
            return_value=VALID_EMBEDDING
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
            return_value=VALID_EMBEDDING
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
            return_value=VALID_EMBEDDING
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
            return_value=VALID_EMBEDDING
        ):
            memory.remember("Original memory", "test")

        memory_id = memory.all_memories()[0][0]

        def simulate_concurrent_update(_content):
            with memory.connect() as db:
                db.execute(
                    "UPDATE memories SET content = ? WHERE id = ?",
                    ("Concurrent update", memory_id)
                )

            return ORTHOGONAL_EMBEDDING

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
            return_value=VALID_EMBEDDING
        ):
            memory.remember("User owns BMW 530d E61", "vehicles")
            memory.remember("User owns BMW 530d G31", "vehicles")

        self.assertEqual(len(memory.all_memories()), 2)

    def test_semantic_duplicates_respect_time_context(self):

        with patch(
            "src.memory.embed_text",
            return_value=VALID_EMBEDDING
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

    def test_remember_stores_null_for_invalid_embedding(self):

        with patch(
            "src.memory.embed_text",
            return_value=[float("nan"), 0.0]
        ):
            self.assertTrue(
                memory.remember("Test invalid embedding", "test")
            )

        with memory.connect() as db:
            result = db.execute(
                "SELECT embedding FROM memories"
            ).fetchone()

        self.assertIsNone(result[0])

    def test_update_memory_stores_null_for_invalid_embedding(self):

        with patch(
            "src.memory.embed_text",
            return_value=VALID_EMBEDDING
        ):
            self.assertTrue(
                memory.remember("Original memory", "test")
            )

        memory_id = memory.all_memories()[0][0]

        with patch(
            "src.memory.embed_text",
            return_value=[float("inf"), 0.0]
        ):
            self.assertTrue(
                memory.update_memory(
                    memory_id,
                    "Updated memory"
                )
            )

        with memory.connect() as db:
            current_embedding = db.execute(
                "SELECT embedding FROM memories WHERE id = ?",
                (memory_id,)
            ).fetchone()[0]

            historical_embedding = db.execute(
                "SELECT embedding FROM memory_history WHERE memory_id = ?",
                (memory_id,)
            ).fetchone()[0]

        self.assertIsNone(current_embedding)
        self.assertEqual(
            historical_embedding,
            json.dumps(VALID_EMBEDDING)
        )

    def test_backfill_repairs_missing_and_invalid_embeddings(self):

        with memory.connect() as db:
            memory_ids = []

            for content, embedding in [
                ("Current missing", None),
                ("Current invalid", "not-json")
            ]:
                cursor = db.execute(
                    """
                    INSERT INTO memories
                        (category, content, embedding, importance)
                    VALUES (?, ?, ?, ?)
                    """,
                    ("test", content, embedding, "normal")
                )

                memory_ids.append(cursor.lastrowid)

            for index, embedding in enumerate([None, "null"]):
                db.execute(
                    """
                    INSERT INTO memory_history
                        (memory_id, category, content, importance, embedding)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        memory_ids[index],
                        "test",
                        f"Historical memory {index}",
                        "normal",
                        embedding
                    )
                )

        generated_embeddings = [
            VALID_EMBEDDING,
            ORTHOGONAL_EMBEDDING,
            COMBINED_EMBEDDING,
            SCALED_EMBEDDING
        ]

        with patch(
            "src.memory.embed_text",
            side_effect=generated_embeddings
        ) as mock_embedding:
            result = memory.backfill_embeddings()

        self.assertEqual(result, 4)
        self.assertEqual(mock_embedding.call_count, 4)

        with memory.connect() as db:
            current = db.execute(
                "SELECT content, embedding FROM memories ORDER BY id"
            ).fetchall()

            historical = db.execute(
                "SELECT content, embedding FROM memory_history ORDER BY id"
            ).fetchall()

        self.assertEqual(
            current,
            [
                ("Current missing", json.dumps(VALID_EMBEDDING)),
                ("Current invalid", json.dumps(ORTHOGONAL_EMBEDDING))
            ]
        )

        self.assertEqual(
            historical,
            [
                ("Historical memory 0", json.dumps(COMBINED_EMBEDDING)),
                ("Historical memory 1", json.dumps(SCALED_EMBEDDING))
            ]
        )

    def test_semantic_recall_rejects_invalid_inputs(self):

        invalid_calls = [
            lambda: memory.semantic_recall(None),
            lambda: memory.semantic_recall("test", limit=0),
            lambda: memory.semantic_recall("test", limit=-1),
            lambda: memory.semantic_recall("test", limit=True),
            lambda: memory.semantic_recall("test", limit="5"),
            lambda: memory.semantic_recall(
                "test", min_similarity=float("nan")
            ),
            lambda: memory.semantic_recall(
                "test", min_similarity=2.0
            ),
            lambda: memory.semantic_recall(
                "test", relevance_margin=-0.1
            ),
        ]

        for call in invalid_calls:
            with self.subTest(call=call):
                with (
                    patch("src.memory.embed_text") as mock_embed,
                    patch("src.memory.connect") as mock_connect
                ):
                    self.assertEqual(call(), [])

                mock_embed.assert_not_called()
                mock_connect.assert_not_called()

    def test_historical_semantic_recall_rejects_invalid_inputs(self):

        invalid_calls = [
            lambda: memory.historical_semantic_recall(None),
            lambda: memory.historical_semantic_recall("test", limit=0),
            lambda: memory.historical_semantic_recall("test", limit=-1),
            lambda: memory.historical_semantic_recall("test", limit=True),
            lambda: memory.historical_semantic_recall("test", limit="5"),
            lambda: memory.historical_semantic_recall(
                "test", min_similarity=float("nan")
            ),
            lambda: memory.historical_semantic_recall(
                "test", min_similarity=2.0
            ),
        ]

        for call in invalid_calls:
            with self.subTest(call=call):
                with (
                    patch("src.memory.embed_text") as mock_embed,
                    patch("src.memory.connect") as mock_connect
                ):
                    self.assertEqual(call(), [])

                mock_embed.assert_not_called()
                mock_connect.assert_not_called()

    def test_semantic_recall_rejects_invalid_query_embeddings(self):

        for recall_function in (
            memory.semantic_recall,
            memory.historical_semantic_recall
        ):
            for invalid_embedding in (
                None,
                [],
                [float("nan"), 0.0],
                [float("inf"), 0.0],
                [True, 0.0],
                ["invalid", 0.0],
                [1.0, 0.0]
            ):
                with self.subTest(
                    function=recall_function.__name__,
                    embedding=invalid_embedding
                ):
                    with (
                        patch(
                            "src.memory.embed_text",
                            return_value=invalid_embedding
                        ),
                        patch("src.memory.connect") as mock_connect
                    ):
                        self.assertEqual(
                            recall_function("test query"),
                            []
                        )

                    mock_connect.assert_not_called()

    def test_semantic_recall_skips_invalid_stored_embeddings(self):

        with memory.connect() as db:
            cursor = db.execute(
                """
                INSERT INTO memories
                    (category, content, embedding, importance)
                VALUES (?, ?, ?, ?)
                """,
                ("test", "Corrupted current memory", "null", "normal")
            )

        with (
            patch(
                "src.memory.embed_text",
                return_value=VALID_EMBEDDING
            ),
        ):
            results = memory.semantic_recall(
                "test",
                min_similarity=0.0
            )

        self.assertEqual(results, [])


    def test_historical_semantic_recall_skips_invalid_stored_embeddings(self):

        with memory.connect() as db:
            cursor = db.execute(
                """
                INSERT INTO memories
                    (category, content, importance)
                VALUES (?, ?, ?)
                """,
                ("test", "Original memory", "normal")
            )

            db.execute(
                """
                INSERT INTO memory_history
                    (memory_id, category, content, importance, embedding)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    cursor.lastrowid,
                    "test",
                    "Corrupted historical memory",
                    "normal",
                    "null"
                )
            )

        with patch(
            "src.memory.embed_text",
            return_value=VALID_EMBEDDING
        ):
            results = memory.historical_semantic_recall(
                "test",
                min_similarity=0.0
            )

        self.assertEqual(results, [])

    def test_remember_rejects_non_string_content(self):

        for content in (None, 123, [], {}):
            with self.subTest(content=content):
                self.assertFalse(
                    memory.remember(content, "test")
                )

        self.assertEqual(memory.all_memories(), [])

    def test_update_memory_rejects_non_string_content(self):

        with patch(
            "src.memory.embed_text",
            return_value=VALID_EMBEDDING
        ):
            self.assertTrue(
                memory.remember("Original memory", "test")
            )

        memory_id = memory.all_memories()[0][0]

        for content in (None, 123, [], {}):
            with self.subTest(content=content):
                self.assertFalse(
                    memory.update_memory(memory_id, content)
                )

        self.assertEqual(
            memory.all_memories()[0][2],
            "Original memory"
        )

        self.assertEqual(memory.memory_history(memory_id), [])

    def test_embed_text_rejects_wrong_dimensions(self):

        with patch(
            "src.memory.ollama.embeddings",
            return_value={"embedding": [1.0, 0.0]}
        ):
            result = memory.embed_text("Test embedding")

        self.assertIsNone(result)

    def test_stored_embedding_rejects_wrong_dimensions(self):

        self.assertFalse(
            memory._is_valid_embedding_json(
                json.dumps([1.0, 0.0])
            )
        )

        self.assertTrue(
            memory._is_valid_embedding_json(
                json.dumps([1.0] * 768)
            )
        )

    def test_backfill_repairs_wrong_dimension_embedding(self):

        with memory.connect() as db:
            cursor = db.execute(
                """
                INSERT INTO memories
                    (category, content, embedding, importance)
                VALUES (?, ?, ?, ?)
                """,
                (
                    "test",
                    "Wrong dimension memory",
                    json.dumps([1.0, 0.0]),
                    "normal"
                )
            )

            memory_id = cursor.lastrowid

        valid_embedding = [0.5] * 768

        with patch(
            "src.memory.embed_text",
            return_value=valid_embedding
        ) as mock_embedding:
            result = memory.backfill_embeddings()

        self.assertEqual(result, 1)
        mock_embedding.assert_called_once_with("Wrong dimension memory")

        with memory.connect() as db:
            stored = db.execute(
                "SELECT embedding FROM memories WHERE id = ?",
                (memory_id,)
            ).fetchone()[0]

        self.assertEqual(len(json.loads(stored)), 768)

if __name__ == "__main__":
    unittest.main()