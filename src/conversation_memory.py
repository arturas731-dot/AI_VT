"""Current and historical conversation memory retrieval."""

try:
    from .memory import (
        semantic_recall,
        recall,
        historical_recall,
        historical_semantic_recall
    )
    from .conversation_analysis import (
        is_historical_question,
        is_original_question
    )
except ImportError:
    from memory import (
        semantic_recall,
        recall,
        historical_recall,
        historical_semantic_recall
    )
    from conversation_analysis import (
        is_historical_question,
        is_original_question
    )


def get_relevant_memories(user_input):
    """
    Retrieve current and historical memories.
    Original questions prioritize the oldest matching memory.
    """

    relevant = []
    existing_ids = set()

    # Search current memories semantically.
    semantic_results = semantic_recall(
        user_input,
        limit=5
    )

    for item in semantic_results:
        if item[0] not in existing_ids:
            relevant.append(item)
            existing_ids.add(item[0])

    # Search current memories by keywords.
    keyword_results = recall(user_input)

    for item in keyword_results:
        if item[0] not in existing_ids:
            relevant.append(item)
            existing_ids.add(item[0])

    historical = []

    if is_historical_question(user_input):

        if is_original_question(user_input):

            # Find the most relevant current memory first.
            if relevant:

                target_memory_id = relevant[0][0]

                # Search only the historical versions of that memory.
                keyword_history = historical_recall(
                    user_input,
                    limit=1,
                    oldest=True,
                    memory_id=target_memory_id
                )

                if keyword_history:
                    historical.append(keyword_history[0])

        else:
            historical_ids = set()

            semantic_history = historical_semantic_recall(
                user_input,
                limit=5
            )

            for item in semantic_history:
                key = (item[1], item[3])

                if key not in historical_ids:
                    historical.append(item)
                    historical_ids.add(key)

            keyword_history = historical_recall(
                user_input,
                limit=10
            )

            for item in keyword_history:
                key = (item[1], item[3])

                if key not in historical_ids:
                    historical.append(item)
                    historical_ids.add(key)

    return relevant, historical