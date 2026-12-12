import math


def is_valid_vector(vector):
    """Check that a vector contains finite numeric values."""

    if not isinstance(vector, (list, tuple)) or not vector:
        return False

    try:
        return all(
            not isinstance(value, bool)
            and isinstance(value, (int, float))
            and math.isfinite(value)
            for value in vector
        )
    except (OverflowError, TypeError, ValueError):
        return False


def cosine_similarity(vector_a, vector_b):
    """Calculate cosine similarity between two valid embedding vectors."""

    if (
        not is_valid_vector(vector_a)
        or not is_valid_vector(vector_b)
        or len(vector_a) != len(vector_b)
    ):
        return 0.0

    try:
        dot_product = sum(
            a * b for a, b in zip(vector_a, vector_b)
        )

        magnitude_a = math.sqrt(
            sum(a * a for a in vector_a)
        )

        magnitude_b = math.sqrt(
            sum(b * b for b in vector_b)
        )

        if magnitude_a == 0 or magnitude_b == 0:
            return 0.0

        similarity = dot_product / (magnitude_a * magnitude_b)

        return similarity if math.isfinite(similarity) else 0.0

    except (OverflowError, TypeError, ValueError, ZeroDivisionError):
        return 0.0