import sqlite3
import os
import json
import ollama
import re
from contextlib import contextmanager
try:
    from .vector_utils import cosine_similarity, is_valid_vector
except ImportError:
    from vector_utils import cosine_similarity, is_valid_vector

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

DB_PATH = os.path.join(BASE_DIR, "config", "ai_memory.db")
EMBEDDING_MODEL = "nomic-embed-text"
EMBEDDING_DIMENSIONS = 768

def _is_valid_embedding(embedding):
    """Validate an embedding against the configured model dimensions."""

    return (
        is_valid_vector(embedding)
        and len(embedding) == EMBEDDING_DIMENSIONS
    )

# Minimum similarity required for a semantic match.
MIN_SIMILARITY = 0.41

# Available memory importance levels.
IMPORTANCE_LEVELS = {
    "critical": 4,
    "high": 3,
    "normal": 2,
    "low": 1
}

DEFAULT_IMPORTANCE = "normal"

os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)


@contextmanager
def connect():
    db = sqlite3.connect(DB_PATH)

    try:
        yield db
        db.commit()

    except BaseException:
        db.rollback()
        raise

    finally:
        db.close()


def normalize_importance(importance):
    """Validate and normalize a memory importance level."""

    if not isinstance(importance, str):
        return DEFAULT_IMPORTANCE

    importance = importance.strip().lower()

    if importance not in IMPORTANCE_LEVELS:
        return DEFAULT_IMPORTANCE

    return importance


def initialize():
    """Create tables and safely migrate existing databases."""

    with connect() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS memories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                category TEXT,
                content TEXT NOT NULL,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)

        columns = [
            row[1]
            for row in db.execute(
                "PRAGMA table_info(memories)"
            ).fetchall()
        ]

        if "embedding" not in columns:
            db.execute(
                "ALTER TABLE memories ADD COLUMN embedding TEXT"
            )

        if "importance" not in columns:
            db.execute("""
                ALTER TABLE memories
                ADD COLUMN importance TEXT DEFAULT 'normal'
            """)

        db.execute("""
            CREATE TABLE IF NOT EXISTS memory_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                memory_id INTEGER NOT NULL,
                category TEXT,
                content TEXT NOT NULL,
                archived_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)

        history_columns = [
            row[1]
            for row in db.execute(
                "PRAGMA table_info(memory_history)"
            ).fetchall()
        ]

        if "importance" not in history_columns:
            db.execute("""
                ALTER TABLE memory_history
                ADD COLUMN importance TEXT DEFAULT 'normal'
            """)

        if "embedding" not in history_columns:
            db.execute("""
                ALTER TABLE memory_history
                ADD COLUMN embedding TEXT
            """)

        # Ensure existing records always have a valid importance.
        db.execute("""
            UPDATE memories
            SET importance = 'normal'
            WHERE importance IS NULL
               OR importance NOT IN ('critical', 'high', 'normal', 'low')
        """)


def embed_text(text):
    """Convert text into a numerical embedding using Ollama."""

    try:
        response = ollama.embeddings(
            model=EMBEDDING_MODEL,
            prompt=text
        )

        embedding = response["embedding"]

        if not _is_valid_embedding(embedding):
            raise ValueError(
                f"Expected a valid {EMBEDDING_DIMENSIONS}-dimensional embedding."
            )

        return embedding

    except Exception as e:
        print(f"[Embedding error] {e}")
        return None

def _is_valid_embedding_json(embedding_json):
    """Check whether stored JSON contains a valid embedding vector."""

    try:
        return _is_valid_embedding(json.loads(embedding_json))
    except (TypeError, ValueError):
        return False

def _valid_recall_parameters(
    search,
    limit,
    min_similarity,
    relevance_margin=None
):
    """Validate semantic retrieval parameters."""

    if not isinstance(search, str) or not search.strip():
        return False

    if (
        isinstance(limit, bool)
        or not isinstance(limit, int)
        or limit <= 0
    ):
        return False

    if (
        not is_valid_vector([min_similarity])
        or not 0.0 <= min_similarity <= 1.0
    ):
        return False

    if relevance_margin is not None:
        if (
            not is_valid_vector([relevance_margin])
            or not 0.0 <= relevance_margin <= 2.0
        ):
            return False

    return True

def extract_identifiers(text):
    """Extract numbers and model-like identifiers that must match."""

    return set(
        re.findall(r"\b[a-z]*\d+[a-z0-9]*\b", text.lower())
    )


def memory_time_context(text):
    """Identify whether a memory describes a current or past situation."""

    text = text.lower()

    past_markers = [
        "previous", "formerly", "used to",
        "in the past", "old car", "previously",
        "sold my", "sold the"
    ]

    current_markers = [
        "currently", "right now", "now own",
        "currently own", "my current"
    ]

    if any(marker in text for marker in past_markers):
        return "past"

    if any(marker in text for marker in current_markers):
        return "current"

    return None




def remember(content, category="general", importance=DEFAULT_IMPORTANCE):
    """Save a memory while preventing exact and semantic duplicates."""

    if not isinstance(content, str):
        return False

    content = content.strip()
    category = category.strip() if isinstance(category, str) else "general"
    importance = normalize_importance(importance)

    if not content:
        return False

    # First check for an exact duplicate.
    with connect() as db:
        existing = db.execute(
            """
            SELECT id FROM memories
            WHERE LOWER(TRIM(content)) = LOWER(TRIM(?))
            """,
            (content,)
        ).fetchone()

        if existing:
            print(f"[Memory] Exact duplicate skipped: {content}")
            return False

        # Only compare memories in the same category.
        existing_memories = db.execute(
            """
            SELECT id, content, embedding
            FROM memories
            WHERE LOWER(TRIM(category)) = LOWER(TRIM(?))
            AND embedding IS NOT NULL
            """,
            (category,)
        ).fetchall()

    # Generate the new memory's embedding locally through Ollama.
    embedding = embed_text(content)

    if not _is_valid_embedding(embedding):
        embedding = None

    if embedding is not None:

        new_identifiers = extract_identifiers(content)
        new_time_context = memory_time_context(content)

        for memory_id, old_content, old_embedding_json in existing_memories:

            try:
                old_embedding = json.loads(old_embedding_json)
            except (ValueError, TypeError, json.JSONDecodeError):
                continue

            # Never merge memories with different numbers or identifiers.
            old_identifiers = extract_identifiers(old_content)

            if old_identifiers != new_identifiers:
                continue

            # Protect differences between current and past facts.
            old_time_context = memory_time_context(old_content)

            if (
                old_time_context is not None
                and new_time_context is not None
                and old_time_context != new_time_context
            ):
                continue

            similarity = cosine_similarity(
                embedding,
                old_embedding
            )

            # High threshold to avoid accidentally merging different facts.
            if similarity >= 0.92:
                print(
                    f"[Memory] Semantic duplicate skipped "
                    f"(similarity: {similarity:.3f})"
                )
                print(f"Existing memory: {old_content}")
                print(f"New memory:      {content}")
                return False

    embedding_json = (
        json.dumps(embedding)
        if embedding is not None
        else None
    )

    with connect() as db:
        db.execute(
            """
            INSERT INTO memories
                (category, content, embedding, importance)
            VALUES (?, ?, ?, ?)
            """,
            (category, content, embedding_json, importance)
        )

    print(f"[Memory] Saved: {content}")
    return True



def update_memory(
    memory_id,
    new_content,
    new_category=None,
    new_importance=None
):
    """Update a memory while preserving its previous version and embedding."""

    if not isinstance(new_content, str):
        return False

    new_content = new_content.strip()

    if not new_content:
        return False

    # Read the existing memory and close the connection.
    with connect() as db:
        existing = db.execute(
            """
            SELECT category, content, importance, embedding
            FROM memories
            WHERE id = ?
            """,
            (memory_id,)
        ).fetchone()

    if not existing:
        return False

    old_category, old_content, old_importance, old_embedding = existing

    category = new_category or old_category

    importance = (
        normalize_importance(new_importance)
        if new_importance is not None
        else normalize_importance(old_importance)
    )

    if (
        old_content.strip().lower() == new_content.lower()
        and category == old_category
        and importance == old_importance
    ):
        return False

    # Generate embeddings while no database connection is open.
    if not _is_valid_embedding_json(old_embedding):
        old_vector = embed_text(old_content)

        old_embedding = (
            json.dumps(old_vector)
            if _is_valid_embedding(old_vector)
            else None
        )

    embedding = embed_text(new_content)

    embedding_json = (
        json.dumps(embedding)
        if _is_valid_embedding(embedding)
        else None
    )

    # Recheck the memory to prevent overwriting concurrent changes.
    with connect() as db:

        current = db.execute(
            """
            SELECT category, content, importance, embedding
            FROM memories
            WHERE id = ?
            """,
            (memory_id,)
        ).fetchone()

        if current != existing:
            print("[Memory] Update cancelled because the memory changed.")
            return False

        # Preserve the old version and its embedding.
        db.execute(
            """
            INSERT INTO memory_history
                (memory_id, category, content, importance, embedding)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                memory_id,
                old_category,
                old_content,
                old_importance,
                old_embedding
            )
        )

        db.execute(
            """
            UPDATE memories
            SET category = ?,
                content = ?,
                embedding = ?,
                importance = ?
            WHERE id = ?
            """,
            (
                category,
                new_content,
                embedding_json,
                importance,
                memory_id
            )
        )

    return True


def set_memory_importance(memory_id, importance):
    """Change importance while preserving the previous version and embedding."""

    importance = normalize_importance(importance)

    # Read the existing memory and close the connection.
    with connect() as db:
        existing = db.execute(
            """
            SELECT category, content, importance, embedding
            FROM memories
            WHERE id = ?
            """,
            (memory_id,)
        ).fetchone()

    if not existing:
        return False

    category, content, old_importance, embedding = existing

    if old_importance == importance:
        return False

    # Generate a missing embedding outside the database connection.
    if not _is_valid_embedding_json(embedding):
        vector = embed_text(content)

        embedding = (
            json.dumps(vector)
            if _is_valid_embedding(vector)
            else None
        )

    # Recheck the memory to prevent overwriting concurrent changes.
    with connect() as db:

        current = db.execute(
            """
            SELECT category, content, importance, embedding
            FROM memories
            WHERE id = ?
            """,
            (memory_id,)
        ).fetchone()

        if current != existing:
            print("[Memory] Importance change cancelled because the memory changed.")
            return False

        # Preserve the previous version and embedding.
        db.execute(
            """
            INSERT INTO memory_history
                (memory_id, category, content, importance, embedding)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                memory_id,
                category,
                content,
                old_importance,
                embedding
            )
        )

        db.execute(
            """
            UPDATE memories
            SET importance = ?,
                embedding = ?
            WHERE id = ?
            """,
            (importance, embedding, memory_id)
        )

    return True

def get_memory_importance(memory_id):
    """Get the importance level of a memory."""

    with connect() as db:
        result = db.execute(
            """
            SELECT importance
            FROM memories
            WHERE id = ?
            """,
            (memory_id,)
        ).fetchone()

    return result[0] if result else None


def memories_with_importance():
    """Return all memories including their importance."""

    with connect() as db:
        return db.execute(
            """
            SELECT id, category, content, importance
            FROM memories
            ORDER BY id
            """
        ).fetchall()


def memory_history(memory_id):
    """Return previous versions of a memory."""

    with connect() as db:
        return db.execute(
            """
            SELECT id, memory_id, category, content, archived_at
            FROM memory_history
            WHERE memory_id = ?
            ORDER BY id ASC
            """,
            (memory_id,)
        ).fetchall()



def backfill_embeddings():
    """Generate missing or invalid embeddings for all memories."""

    with connect() as db:
        current_rows = db.execute(
            "SELECT id, content, embedding FROM memories"
        ).fetchall()

        history_rows = db.execute(
            "SELECT id, content, embedding FROM memory_history"
        ).fetchall()

    missing_current = [
        (memory_id, content, embedding)
        for memory_id, content, embedding in current_rows
        if not _is_valid_embedding_json(embedding)
    ]

    missing_history = [
        (history_id, content, embedding)
        for history_id, content, embedding in history_rows
        if not _is_valid_embedding_json(embedding)
    ]

    total_missing = len(missing_current) + len(missing_history)

    if not total_missing:
        return 0

    print(
        f"[Memory] Generating embeddings for "
        f"{len(missing_current)} current and "
        f"{len(missing_history)} historical memories..."
    )

    updated = 0

    # Process current memories.
    for memory_id, content, old_embedding in missing_current:

        embedding = embed_text(content)

        if not _is_valid_embedding(embedding):
            continue

        with connect() as db:
            cursor = db.execute(
                """
                UPDATE memories
                SET embedding = ?
                WHERE id = ? AND embedding IS ?
                """,
                (
                    json.dumps(embedding),
                    memory_id,
                    old_embedding
                )
            )

            if cursor.rowcount:
                updated += 1

    # Process historical memories.
    for history_id, content, old_embedding in missing_history:

        embedding = embed_text(content)

        if not _is_valid_embedding(embedding):
            continue

        with connect() as db:
            cursor = db.execute(
                """
                UPDATE memory_history
                SET embedding = ?
                WHERE id = ? AND embedding IS ?
                """,
                (
                    json.dumps(embedding),
                    history_id,
                    old_embedding
                )
            )

            if cursor.rowcount:
                updated += 1

    return updated

def expand_search_query(search):
    """Expand memory searches without losing the original question."""

    query = search.strip()
    lower_query = query.lower()

    context = []

    if re.search(
        r"\b(project|projects|assistant|software|programming)\b",
        lower_query
    ):
        context.append(
            "User's projects, software development, "
            "AI assistant and programming activities"
        )

    if re.search(
        r"\b(car|cars|vehicle|vehicles|bmw|automobile)\b",
        lower_query
    ):
        context.append(
            "User's current and previous vehicles "
            "and vehicle ownership"
        )

    if re.search(
        r"\b(favorite|favourite|number|numbers|color|colour|preference|preferences)\b",
        lower_query
    ):
        context.append(
            "User's personal preferences, favorite colors, "
            "favorite numbers and other stated preferences"
        )

    if not context:
        return query

    return query + "\nRelated context: " + "; ".join(context)


def semantic_recall(
    search,
    limit=3,
    min_similarity=MIN_SIMILARITY,
    include_scores=False,
    relevance_margin=0.05
):
    """Find relevant memories by meaning."""

    if not _valid_recall_parameters(
        search,
        limit,
        min_similarity,
        relevance_margin
    ):
        return []

    expanded_search = expand_search_query(search)
    query_embedding = embed_text(expanded_search)

    if not _is_valid_embedding(query_embedding):
        return []

    with connect() as db:
        memories = db.execute(
            """
            SELECT id, category, content, embedding, importance
            FROM memories
            WHERE embedding IS NOT NULL
            """
        ).fetchall()

    matches = []

    for memory_id, category, content, embedding_json, importance in memories:
        try:
            stored_embedding = json.loads(embedding_json)

            if not _is_valid_embedding(stored_embedding):
                continue

            similarity = cosine_similarity(
                query_embedding,
                stored_embedding
            )

            if similarity >= min_similarity:
                priority = IMPORTANCE_LEVELS.get(
                    normalize_importance(importance),
                    2
                )

                matches.append((
                    memory_id,
                    category,
                    content,
                    similarity,
                    priority
                ))

        except (ValueError, TypeError, json.JSONDecodeError):
            continue

    if not matches:
        return []

    # Similarity comes first; importance breaks ties.
    matches.sort(
        key=lambda item: (item[3], item[4]),
        reverse=True
    )

    best_score = matches[0][3]

    minimum_score = max(
        min_similarity,
        best_score - relevance_margin
    )

    matches = [
        item for item in matches
        if item[3] >= minimum_score
    ]

    matches = matches[:limit]

    if include_scores:
        return [
            (item[0], item[1], item[2], item[3])
            for item in matches
        ]

    return [
        (item[0], item[1], item[2])
        for item in matches
    ]




def historical_semantic_recall(
    search,
    limit=5,
    min_similarity=MIN_SIMILARITY,
    include_scores=False
):
    """Search archived memories using stored embeddings."""

    if not _valid_recall_parameters(
        search,
        limit,
        min_similarity
    ):
        return []

    query_embedding = embed_text(search)

    if not _is_valid_embedding(query_embedding):
        return []

    with connect() as db:
        memories = db.execute(
            """
            SELECT id, memory_id, category, content,
                   archived_at, importance, embedding
            FROM memory_history
            WHERE embedding IS NOT NULL
            """
        ).fetchall()

    matches = []

    for (
        history_id,
        memory_id,
        category,
        content,
        archived_at,
        importance,
        embedding_json
    ) in memories:

        try:
            embedding = json.loads(embedding_json)
        except (json.JSONDecodeError, TypeError):
            continue

        if not _is_valid_embedding(embedding):
            continue

        similarity = cosine_similarity(
            query_embedding,
            embedding
        )

        if similarity >= min_similarity:
            matches.append((
                history_id,
                memory_id,
                category,
                content,
                archived_at,
                similarity,
                IMPORTANCE_LEVELS.get(
                    normalize_importance(importance), 2
                )
            ))

    matches.sort(
        key=lambda item: (item[5], item[6]),
        reverse=True
    )

    matches = matches[:limit]

    if include_scores:
        return [
            (m[0], m[1], m[2], m[3], m[4], m[5])
            for m in matches
        ]

    return [
        (m[0], m[1], m[2], m[3], m[4])
        for m in matches
    ]




def historical_recall(search, limit=10, oldest=False, memory_id=None):
    """Search archived memories by content and category.

    oldest=False: newest archived versions first.
    oldest=True: oldest archived versions first.
    """

    stopwords = {
        "what", "is", "my", "the", "a", "an",
        "do", "you", "know", "remember", "tell",
        "me", "about", "was", "are", "i", "your",
        "previous", "old", "original", "former",
        "description", "information", "fact",
        "first", "initial"
    }

    words = [
        word.strip("?!.,:;").lower()
        for word in search.split()
    ]

    keywords = [
        word for word in words
        if word not in stopwords and len(word) > 1
    ]

    if not keywords:
        return []

    conditions = " OR ".join(
        ["LOWER(content) LIKE ? OR LOWER(category) LIKE ?"]
        * len(keywords)
    )

    params = []

    if memory_id is not None:
        if not isinstance(memory_id, int) or memory_id <= 0:
            return []

        conditions = f"memory_id = ? AND ({conditions})"
        params.append(memory_id)

    for word in keywords:
        params.extend([f"%{word}%", f"%{word}%"])

    order = "ASC" if oldest else "DESC"

    with connect() as db:
        results = db.execute(
            f"""
            SELECT id, memory_id, category, content,
                   archived_at, importance
            FROM memory_history
            WHERE {conditions}
            ORDER BY id {order}
            LIMIT ?
            """,
            (*params, limit)
        ).fetchall()

    return results




def recall(search):
    """Search current memories by keywords in content and category."""

    stopwords = {
        "what", "is", "my", "the", "a", "an",
        "do", "you", "know", "remember", "tell",
        "me", "about", "was", "are", "i", "your",
        "current", "description", "information",
        "fact", "please"
    }

    words = [
        word.strip("?!.,:;").lower()
        for word in search.split()
    ]

    keywords = [
        word for word in words
        if word not in stopwords and len(word) > 1
    ]

    if not keywords:
        return []

    conditions = " OR ".join(
        ["LOWER(content) LIKE ? OR LOWER(category) LIKE ?"]
        * len(keywords)
    )

    params = []

    for word in keywords:
        params.extend([
            f"%{word}%",
            f"%{word}%"
        ])

    with connect() as db:
        results = db.execute(
            f"""
            SELECT id, category, content
            FROM memories
            WHERE {conditions}
            ORDER BY
                CASE importance
                    WHEN 'critical' THEN 4
                    WHEN 'high' THEN 3
                    WHEN 'normal' THEN 2
                    WHEN 'low' THEN 1
                    ELSE 2
                END DESC,
                id DESC
            LIMIT 10
            """,
            params
        ).fetchall()

    return results


def all_memories():
    """Return memories in the original three-column format."""

    with connect() as db:
        return db.execute(
            """
            SELECT id, category, content
            FROM memories
            ORDER BY id
            """
        ).fetchall()


def forget(memory_id):
    """Delete a memory and all of its archived versions atomically.

    Returns True when a current memory was deleted, or False when the
    memory ID does not exist. The SQLite connection context manager
    commits both deletes together and rolls them back if an error occurs.
    """

    with connect() as db:
        existing = db.execute(
            "SELECT id FROM memories WHERE id = ?",
            (memory_id,)
        ).fetchone()

        if existing is None:
            return False

        # Remove archived versions first, then the current memory.
        # Both operations are part of the same SQLite transaction.
        db.execute(
            "DELETE FROM memory_history WHERE memory_id = ?",
            (memory_id,)
        )

        deleted = db.execute(
            "DELETE FROM memories WHERE id = ?",
            (memory_id,)
        )

        return deleted.rowcount == 1
