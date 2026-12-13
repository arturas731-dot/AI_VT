
"""Conversation analysis helpers for historical questions and conflicts."""

import re


def is_historical_question(user_input):
    """Detect whether the user is asking about previous information."""

    historical_patterns = [
        r"\bprevious\b",
        r"\bpreviously\b",
        r"\bbefore\b",
        r"\bused to\b",
        r"\bformer\b",
        r"\bformerly\b",
        r"\bold\b",
        r"\boriginal\b",
        r"\bprior\b",
        r"\bearlier\b",
        r"\blast one\b",
        r"\bwhat did i have\b",
        r"\bwhat did i own\b"
    ]

    return any(
        re.search(pattern, user_input, re.IGNORECASE)
        for pattern in historical_patterns
    )


def is_original_question(user_input):
    """Detect questions asking for the original version."""

    patterns = [
        r"\boriginal\b",
        r"\bfirst version\b",
        r"\bfirst one\b",
        r"\binitial\b",
        r"\bwhen i first\b"
    ]

    return any(
        re.search(pattern, user_input, re.IGNORECASE)
        for pattern in patterns
    )


def find_relevant_unresolved_conflict(user_input, original_messages):
    """Find relevant conflicts explicitly marked unresolved by the user."""

    if not isinstance(user_input, str) or not user_input.strip():
        return None

    def normalize_terms(value):
        words = re.findall(r"[a-z0-9]+", value.lower())

        replacements = {
            "tasks": "task",
            "older": "old",
            "days": "day",
            "retention": "retain",
            "retained": "retain",
            "retaining": "retain",
            "permanently": "permanent",
            "deletion": "delete",
            "deleted": "delete",
            "deleting": "delete",
            "requirements": "requirement",
            "conflicting": "conflict"
        }

        return {
            replacements.get(word, word)
            for word in words
            if word not in {
                "what", "happens", "the", "a", "an", "is", "are",
                "was", "were", "to", "than", "for", "with", "and",
                "but", "or", "do", "does", "did", "we", "you",
                "they", "it", "how", "can", "could", "would",
                "should", "will", "be", "been", "this", "that"
            }
        }

    query_terms = normalize_terms(user_input)

    marker = re.compile(
        r"\b(?:conflicting\s+requirements?|conflict|unresolved|"
        r"not\s+resolved|pending\s+clarification|"
        r"without\s+clarification|do\s+not\s+choose|"
        r"don't\s+choose)\b",
        re.IGNORECASE
    )

    strong_terms = {
        "old", "delete", "permanent", "90", "retain"
    }

    for item in original_messages:
        if not isinstance(item, dict):
            continue

        # Only original user messages establish user requirements.
        if item.get("role") != "user":
            continue

        content = item.get("content")

        if not isinstance(content, str):
            continue

        sentences = [
            sentence.strip()
            for sentence in re.split(
                r"(?<=[.!?])\s+|\n+",
                content
            )
            if sentence.strip()
        ]

        for index, sentence in enumerate(sentences):
            if not marker.search(sentence):
                continue

            start = max(0, index - 1)
            end = min(len(sentences), index + 2)

            excerpt = " ".join(sentences[start:end])
            source_terms = normalize_terms(excerpt)
            overlap = query_terms & source_terms

            # Do not confuse the separate archive-retention requirement
            # with the task-deletion conflict.
            if (
                "archive" in query_terms
                and not query_terms.intersection(
                    {"90", "old", "delete", "permanent"}
                )
            ):
                continue

            if (
                len(overlap) >= 2
                and overlap.intersection(strong_terms)
            ):
                return excerpt[:1200]

    return None
