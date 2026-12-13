
import unittest
from unittest.mock import patch

import src.conversation_memory as conversation_memory


class ConversationMemoryTests(unittest.TestCase):

    QUERY = "What did I previously own?"

    def test_current_memories_are_deduplicated(self):
        semantic = [
            (1, "vehicles", "BMW 530d E61"),
            (2, "hobbies", "Woodworking")
        ]

        keyword = [
            (2, "hobbies", "Woodworking"),
            (3, "projects", "Local AI assistant")
        ]

        with (
            patch.object(
                conversation_memory, "semantic_recall", return_value=semantic
            ),
            patch.object(
                conversation_memory, "recall", return_value=keyword
            ),
            patch.object(
                conversation_memory, "is_historical_question", return_value=False
            ),
            patch.object(conversation_memory, "historical_recall") as keyword_history,
            patch.object(
                conversation_memory, "historical_semantic_recall"
            ) as semantic_history
        ):
            relevant, historical = conversation_memory.get_relevant_memories(
                self.QUERY
            )

        self.assertEqual(
            relevant,
            [semantic[0], semantic[1], keyword[1]]
        )
        self.assertEqual(historical, [])
        keyword_history.assert_not_called()
        semantic_history.assert_not_called()

    def test_historical_question_combines_and_deduplicates_results(self):
        semantic = [
            (1, "vehicles", "BMW current")
        ]

        semantic_history = [
            (101, 1, "vehicles", "BMW E61", "2024-01-01"),
            (102, 2, "hobbies", "Old hobby", "2023-01-01")
        ]

        keyword_history = [
            (103, 1, "vehicles", "BMW E61", "2024-01-01"),
            (104, 3, "projects", "Old project", "2022-01-01")
        ]

        with (
            patch.object(
                conversation_memory, "semantic_recall", return_value=semantic
            ),
            patch.object(conversation_memory, "recall", return_value=[]),
            patch.object(
                conversation_memory, "is_historical_question", return_value=True
            ),
            patch.object(
                conversation_memory, "is_original_question", return_value=False
            ),
            patch.object(
                conversation_memory,
                "historical_semantic_recall",
                return_value=semantic_history
            ),
            patch.object(
                conversation_memory,
                "historical_recall",
                return_value=keyword_history
            ) as keyword_search
        ):
            relevant, historical = conversation_memory.get_relevant_memories(
                self.QUERY
            )

        self.assertEqual(relevant, semantic)
        self.assertEqual(
            historical,
            [semantic_history[0], semantic_history[1],
             keyword_history[1]]
        )

        keyword_search.assert_called_once_with(
            self.QUERY,
            limit=10
        )

    def test_original_question_searches_oldest_version_of_best_match(self):
        semantic = [
            (7, "vehicles", "BMW current"),
            (8, "hobbies", "Current hobby")
        ]

        original_history = [
            (201, 7, "vehicles", "BMW original", "2020-01-01")
        ]

        with (
            patch.object(
                conversation_memory, "semantic_recall", return_value=semantic
            ),
            patch.object(conversation_memory, "recall", return_value=[]),
            patch.object(
                conversation_memory, "is_historical_question", return_value=True
            ),
            patch.object(
                conversation_memory, "is_original_question", return_value=True
            ),
            patch.object(
                conversation_memory, "historical_semantic_recall"
            ) as semantic_history,
            patch.object(
                conversation_memory,
                "historical_recall",
                return_value=original_history
            ) as keyword_history
        ):
            relevant, historical = conversation_memory.get_relevant_memories(
                self.QUERY
            )

        self.assertEqual(relevant, semantic)
        self.assertEqual(historical, original_history)

        keyword_history.assert_called_once_with(
            self.QUERY,
            limit=1,
            oldest=True,
            memory_id=7
        )

        semantic_history.assert_not_called()

    def test_original_question_without_current_match_skips_history_search(self):
        with (
            patch.object(conversation_memory, "semantic_recall", return_value=[]),
            patch.object(conversation_memory, "recall", return_value=[]),
            patch.object(
                conversation_memory, "is_historical_question", return_value=True
            ),
            patch.object(
                conversation_memory, "is_original_question", return_value=True
            ),
            patch.object(
                conversation_memory, "historical_recall"
            ) as keyword_history,
            patch.object(
                conversation_memory, "historical_semantic_recall"
            ) as semantic_history
        ):
            relevant, historical = conversation_memory.get_relevant_memories(
                self.QUERY
            )

        self.assertEqual(relevant, [])
        self.assertEqual(historical, [])
        keyword_history.assert_not_called()
        semantic_history.assert_not_called()


if __name__ == "__main__":
    unittest.main()
