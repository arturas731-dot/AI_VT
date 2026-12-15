"""Persistent conversation storage using the assistant's SQLite database."""

import os
import re
import sqlite3
from contextlib import contextmanager
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = BASE_DIR / "config" / "ai_memory.db"

NEW_CONVERSATION_TITLE = "New conversation"
MAX_TITLE_LENGTH = 60

CONVERSATION_SCOPES = {
    "personal",
    "project",
    "test"
}

DEFAULT_CONVERSATION_SCOPE = "personal"

SCOPE_PERMISSIONS = {
    "personal": {
        "personal_memory": True,
        "project_files": True,
        "automatic_memory": True
    },
    "project": {
        "personal_memory": False,
        "project_files": True,
        "automatic_memory": False
    },
    "test": {
        "personal_memory": False,
        "project_files": False,
        "automatic_memory": False
    }
}


def get_scope_permissions(scope):
    """Return a copy of the permission settings for a conversation scope."""

    if scope not in SCOPE_PERMISSIONS:
        raise ValueError(f"Unknown conversation scope: {scope}")

    return SCOPE_PERMISSIONS[scope].copy()

class ChatHistory:
    """Store and retrieve conversations independently of long-term memories."""

    def __init__(self, db_path=DEFAULT_DB_PATH):
        self.db_path = os.fspath(db_path)

    @contextmanager
    def _connection(self):
        """Open a database connection with reliable commit and cleanup."""

        db = sqlite3.connect(self.db_path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")

        try:
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def initialize(self):
        """Create conversation tables and indexes if they do not exist."""

        os.makedirs(
            os.path.dirname(os.path.abspath(self.db_path)),
            exist_ok=True
        )

        with self._connection() as db:
            # Create conversations table
            db.execute("""
                CREATE TABLE IF NOT EXISTS conversations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL DEFAULT 'New conversation',
                    scope TEXT NOT NULL DEFAULT 'personal'
                        CHECK (scope IN ('personal', 'project', 'test')),
                    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """)
            # Migrate existing databases
            conversation_columns = {
                row["name"]
                for row in db.execute(
                    "PRAGMA table_info(conversations)"
                ).fetchall()
            }

            if "scope" not in conversation_columns:
                db.execute("""
                    ALTER TABLE conversations
                    ADD COLUMN scope TEXT NOT NULL DEFAULT 'personal'
                    CHECK (scope IN ('personal', 'project', 'test'))
                """)

            # Create conversation messages table
            db.execute("""
                CREATE TABLE IF NOT EXISTS conversation_messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    conversation_id INTEGER NOT NULL,
                    role TEXT NOT NULL
                        CHECK (role IN ('user', 'assistant')),
                    content TEXT NOT NULL,
                    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (conversation_id)
                        REFERENCES conversations(id)
                        ON DELETE CASCADE
                )
            """)

            db.execute("""
                CREATE INDEX IF NOT EXISTS
                idx_conversation_messages_conversation
                ON conversation_messages(conversation_id, id)
            """)

            db.execute("""
                CREATE TABLE IF NOT EXISTS conversation_summaries (
                    conversation_id INTEGER PRIMARY KEY,
                    summary TEXT NOT NULL,
                    through_message_id INTEGER NOT NULL,
                    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (conversation_id)
                        REFERENCES conversations(id)
                        ON DELETE CASCADE
                )
            """)

    @staticmethod
    def _validate_message(role, content):
        if role not in {"user", "assistant"}:
            raise ValueError("Role must be 'user' or 'assistant'.")

        if not isinstance(content, str) or not content.strip():
            raise ValueError("Message content must be a non-empty string.")

    @staticmethod
    def _make_title(content):
        """Build a short conversation title from its first user message."""

        title = " ".join(content.split())

        if len(title) > MAX_TITLE_LENGTH:
            title = title[:MAX_TITLE_LENGTH - 3].rstrip() + "..."

        return title or NEW_CONVERSATION_TITLE

    def _check_conversation(self, db, conversation_id):
        row = db.execute(
            "SELECT id, title, scope FROM conversations WHERE id = ?",
            (conversation_id,)
        ).fetchone()

        if row is None:
            raise ValueError(
                f"Conversation {conversation_id} does not exist."
            )

        return row

    def _update_title_if_first_user_message(
        self, db, conversation_id, content
    ):
        conversation = self._check_conversation(db, conversation_id)

        if conversation["title"] != NEW_CONVERSATION_TITLE:
            return

        existing_user_message = db.execute("""
            SELECT 1
            FROM conversation_messages
            WHERE conversation_id = ?
              AND role = 'user'
            LIMIT 1
        """, (conversation_id,)).fetchone()

        if existing_user_message is None:
            db.execute("""
                UPDATE conversations
                SET title = ?
                WHERE id = ?
            """, (self._make_title(content), conversation_id))

    def create_conversation(
        self,
        title=NEW_CONVERSATION_TITLE,
        scope=DEFAULT_CONVERSATION_SCOPE
    ):
        """Create a new, empty conversation and return its ID."""

        if not isinstance(title, str) or not title.strip():
            title = NEW_CONVERSATION_TITLE

        if scope not in CONVERSATION_SCOPES:
            raise ValueError(
                f"Invalid conversation scope: {scope}"
            )

        title = " ".join(title.split())[:MAX_TITLE_LENGTH]

        with self._connection() as db:
            cursor = db.execute("""
                INSERT INTO conversations (title, scope)
                VALUES (?, ?)
            """, (title, scope))

            return cursor.lastrowid

    def get_conversation(self, conversation_id):
        """Return one conversation, or None if it does not exist."""

        with self._connection() as db:
            row = db.execute("""
                SELECT id, title, scope, created_at, updated_at
                FROM conversations
                WHERE id = ?
            """, (conversation_id,)).fetchone()

            return dict(row) if row else None

    def update_conversation_title(self, conversation_id, title):
        """Update a conversation title."""

        if not isinstance(title, str) or not title.strip():
            raise ValueError("Conversation title cannot be empty.")

        title = " ".join(title.split())[:MAX_TITLE_LENGTH]

        with self._connection() as db:
            self._check_conversation(db, conversation_id)

            db.execute("""
                UPDATE conversations
                SET title = ?,
                    updated_at = STRFTIME('%Y-%m-%d %H:%M:%f', 'now')
                WHERE id = ?
            """, (title, conversation_id))

        return title

    def delete_conversation(self, conversation_id):
        """Delete a conversation and its dependent records."""

        with self._connection() as db:
            self._check_conversation(db, conversation_id)

            db.execute("""
                DELETE FROM conversations
                WHERE id = ?
            """, (conversation_id,))

        return True

    def get_latest_conversation(self):
        """Return the most recently updated conversation, if one exists."""

        with self._connection() as db:
            row = db.execute("""
                SELECT id, title, scope, created_at, updated_at
                FROM conversations
                ORDER BY updated_at DESC, id DESC
                LIMIT 1
            """).fetchone()

            return dict(row) if row else None


    def get_latest_exchange(self, conversation_id):
        """Return the latest complete user/assistant exchange."""

        with self._connection() as db:
            self._check_conversation(db, conversation_id)

            rows = db.execute("""
                SELECT id, role, content
                FROM conversation_messages
                WHERE conversation_id = ?
                ORDER BY id DESC
                LIMIT 2
            """, (conversation_id,)).fetchall()

            if len(rows) != 2:
                return None

            user_message, assistant_message = reversed(rows)

            if (
                user_message["role"] != "user"
                or assistant_message["role"] != "assistant"
            ):
                return None

            return {
                "user": dict(user_message),
                "assistant": dict(assistant_message)
            }

    def replace_latest_exchange(
        self,
        conversation_id,
        user_message,
        assistant_message,
        *,
        expected_user_message_id,
        expected_assistant_message_id
    ):
        """Replace the latest complete exchange without adding new rows."""

        self._validate_message("user", user_message)
        self._validate_message("assistant", assistant_message)

        expected_ids = (
            expected_user_message_id,
            expected_assistant_message_id
        )

        if any(
            not isinstance(message_id, int)
            or isinstance(message_id, bool)
            or message_id < 1
            for message_id in expected_ids
        ):
            raise ValueError(
                "Expected message IDs must be positive integers."
            )

        with self._connection() as db:
            self._check_conversation(db, conversation_id)
            db.execute("BEGIN IMMEDIATE")

            rows = db.execute("""
                SELECT id, role
                FROM conversation_messages
                WHERE conversation_id = ?
                ORDER BY id DESC
                LIMIT 2
            """, (conversation_id,)).fetchall()

            if len(rows) != 2:
                raise ValueError(
                    "No complete user/assistant exchange exists."
                )

            user_row, assistant_row = reversed(rows)

            if (
                user_row["role"] != "user"
                or assistant_row["role"] != "assistant"
            ):
                raise ValueError(
                    "The latest messages are not a complete exchange."
                )

            if (
                user_row["id"] != expected_user_message_id
                or assistant_row["id"] != expected_assistant_message_id
            ):
                raise ValueError(
                    "The latest exchange changed while the replacement "
                    "was being generated. Nothing was replaced."
                )

            # Remove a summary if it includes the exchange being replaced.
            summary = db.execute("""
                SELECT through_message_id
                FROM conversation_summaries
                WHERE conversation_id = ?
            """, (conversation_id,)).fetchone()

            if (
                summary is not None
                and summary["through_message_id"] >= user_row["id"]
            ):
                db.execute("""
                    DELETE FROM conversation_summaries
                    WHERE conversation_id = ?
                """, (conversation_id,))

            db.execute("""
                UPDATE conversation_messages
                SET content = ?
                WHERE id = ? AND conversation_id = ?
            """, (
                user_message,
                user_row["id"],
                conversation_id
            ))

            db.execute("""
                UPDATE conversation_messages
                SET content = ?
                WHERE id = ? AND conversation_id = ?
            """, (
                assistant_message,
                assistant_row["id"],
                conversation_id
            ))

            db.execute("""
                UPDATE conversations
                SET updated_at = STRFTIME('%Y-%m-%d %H:%M:%f', 'now')
                WHERE id = ?
            """, (conversation_id,))

            return {
                "user_id": user_row["id"],
                "assistant_id": assistant_row["id"]
            }


    def add_message(self, conversation_id, role, content):
        """Save one message to a conversation."""

        self._validate_message(role, content)

        with self._connection() as db:
            self._check_conversation(db, conversation_id)

            if role == "user":
                self._update_title_if_first_user_message(
                    db, conversation_id, content
                )

            db.execute("""
                INSERT INTO conversation_messages (
                    conversation_id, role, content
                )
                VALUES (?, ?, ?)
            """, (conversation_id, role, content))

            db.execute("""
                UPDATE conversations
                SET updated_at = STRFTIME('%Y-%m-%d %H:%M:%f', 'now')
                WHERE id = ?
            """, (conversation_id,))

    def add_exchange(self, conversation_id, user_message, assistant_message):
        """Save a complete user/assistant exchange in one transaction."""

        self._validate_message("user", user_message)
        self._validate_message("assistant", assistant_message)

        with self._connection() as db:
            self._check_conversation(db, conversation_id)

            self._update_title_if_first_user_message(
                db, conversation_id, user_message
            )

            db.executemany("""
                INSERT INTO conversation_messages (
                    conversation_id, role, content
                )
                VALUES (?, ?, ?)
            """, [
                (conversation_id, "user", user_message),
                (conversation_id, "assistant", assistant_message)
            ])

            db.execute("""
                UPDATE conversations
                SET updated_at = STRFTIME('%Y-%m-%d %H:%M:%f', 'now')
                WHERE id = ?
            """, (conversation_id,))

    def load_messages(self, conversation_id, limit=None):
        """Load messages in chronological order."""

        if limit is not None and (
            not isinstance(limit, int)
            or isinstance(limit, bool)
            or limit < 1
        ):
            raise ValueError(
                "Message limit must be a positive integer or None."
            )

        with self._connection() as db:

            if limit is None:
                rows = db.execute("""
                    SELECT role, content
                    FROM conversation_messages
                    WHERE conversation_id = ?
                    ORDER BY id ASC
                """, (conversation_id,)).fetchall()

            else:
                rows = db.execute("""
                    SELECT role, content
                    FROM (
                        SELECT id, role, content
                        FROM conversation_messages
                        WHERE conversation_id = ?
                        ORDER BY id DESC
                        LIMIT ?
                    )
                    ORDER BY id ASC
                """, (conversation_id, limit)).fetchall()

            return [
                {"role": row["role"], "content": row["content"]}
                for row in rows
            ]

    def get_summary(self, conversation_id):
        """Return the latest summary and its message checkpoint."""

        with self._connection() as db:
            self._check_conversation(db, conversation_id)

            row = db.execute("""
                SELECT summary, through_message_id, updated_at
                FROM conversation_summaries
                WHERE conversation_id = ?
            """, (conversation_id,)).fetchone()

            return dict(row) if row else None

    def save_summary(self, conversation_id, summary, through_message_id):
        """Save or update a summary through a completed assistant message."""

        if not isinstance(summary, str) or not summary.strip():
            raise ValueError("Summary must be a non-empty string.")

        if (
            not isinstance(through_message_id, int)
            or isinstance(through_message_id, bool)
            or through_message_id < 1
        ):
            raise ValueError("Invalid summary message checkpoint.")

        with self._connection() as db:
            self._check_conversation(db, conversation_id)

            checkpoint = db.execute("""
                SELECT role
                FROM conversation_messages
                WHERE id = ? AND conversation_id = ?
            """, (through_message_id, conversation_id)).fetchone()

            if checkpoint is None or checkpoint["role"] != "assistant":
                raise ValueError(
                    "Summary checkpoint must identify an assistant message "
                    "in this conversation."
                )

            existing = db.execute("""
                SELECT through_message_id
                FROM conversation_summaries
                WHERE conversation_id = ?
            """, (conversation_id,)).fetchone()

            if (
                existing
                and through_message_id < existing["through_message_id"]
            ):
                raise ValueError(
                    "A summary checkpoint cannot move backwards."
                )

            db.execute("""
                INSERT INTO conversation_summaries (
                    conversation_id,
                    summary,
                    through_message_id
                )
                VALUES (?, ?, ?)
                ON CONFLICT(conversation_id) DO UPDATE SET
                    summary = excluded.summary,
                    through_message_id = excluded.through_message_id,
                    updated_at = STRFTIME('%Y-%m-%d %H:%M:%f', 'now')
            """, (
                conversation_id,
                summary.strip(),
                through_message_id
            ))

    def load_messages_after(
        self,
        conversation_id,
        after_message_id=0,
        limit=None
    ):
        """Load messages newer than a checkpoint, in chronological order."""

        if (
            not isinstance(after_message_id, int)
            or isinstance(after_message_id, bool)
            or after_message_id < 0
        ):
            raise ValueError("Invalid message checkpoint.")

        if limit is not None and (
            not isinstance(limit, int)
            or isinstance(limit, bool)
            or limit < 1
        ):
            raise ValueError(
                "Message limit must be a positive integer or None."
            )

        with self._connection() as db:

            if limit is None:
                rows = db.execute("""
                    SELECT id, role, content
                    FROM conversation_messages
                    WHERE conversation_id = ?
                      AND id > ?
                    ORDER BY id ASC
                """, (
                    conversation_id,
                    after_message_id
                )).fetchall()

            else:
                rows = db.execute("""
                    SELECT id, role, content
                    FROM (
                        SELECT id, role, content
                        FROM conversation_messages
                        WHERE conversation_id = ?
                          AND id > ?
                        ORDER BY id DESC
                        LIMIT ?
                    )
                    ORDER BY id ASC
                """, (
                    conversation_id,
                    after_message_id,
                    limit
                )).fetchall()

            return [dict(row) for row in rows]

    def load_messages_for_summarization(
        self,
        conversation_id,
        after_message_id=0,
        keep_recent=8,
        min_batch=12,
        max_chars=7000
    ):
        """
        Load older unsummarized messages within a conservative size budget.

        Preserve recent messages and only return complete exchanges.
        """

        if not isinstance(after_message_id, int) or after_message_id < 0:
            raise ValueError("Invalid message checkpoint.")

        if not isinstance(keep_recent, int) or keep_recent < 0:
            raise ValueError("keep_recent must be a non-negative integer.")

        if not isinstance(min_batch, int) or min_batch < 1:
            raise ValueError("min_batch must be a positive integer.")

        if (
            not isinstance(max_chars, int)
            or isinstance(max_chars, bool)
            or max_chars < 1
        ):
            raise ValueError("max_chars must be a positive integer.")

        with self._connection() as db:
            self._check_conversation(db, conversation_id)

            rows = db.execute("""
                SELECT id, role, content
                FROM conversation_messages
                WHERE conversation_id = ?
                  AND id > ?
                ORDER BY id ASC
            """, (
                conversation_id,
                after_message_id
            )).fetchall()

            if len(rows) < keep_recent + min_batch:
                return []

            eligible = rows[:-keep_recent] if keep_recent else rows

            selected = []
            used_chars = 0

            for row in eligible:
                # Reserve extra space for message formatting and role labels.
                message_size = len(row["content"]) + 32

                if used_chars + message_size > max_chars:
                    break

                selected.append(dict(row))
                used_chars += message_size

            # Never include an incomplete user/assistant exchange.
            while (
                selected
                and selected[-1]["role"] != "assistant"
            ):
                selected.pop()

            if len(selected) < min_batch:
                return []

            return selected

    def list_conversations(self, limit=20):
        """List conversations from most recently updated to oldest."""

        if not isinstance(limit, int) or limit < 1:
            raise ValueError("Conversation limit must be a positive integer.")

        with self._connection() as db:
            rows = db.execute("""
                SELECT
                    c.id,
                    c.title,
                    c.created_at,
                    c.updated_at,
                    c.scope,
                    COUNT(m.id) AS message_count
                FROM conversations AS c
                LEFT JOIN conversation_messages AS m
                    ON m.conversation_id = c.id
                GROUP BY c.id
                ORDER BY c.updated_at DESC, c.id DESC
                LIMIT ?
            """, (limit,)).fetchall()

            return [dict(row) for row in rows]

    def search_messages(self, query, limit=20):
        """Search conversation message contents."""

        if not isinstance(query, str) or not query.strip():
            return []

        if not isinstance(limit, int) or limit < 1:
            raise ValueError("Search limit must be a positive integer.")

        # Treat SQL LIKE wildcard characters as literal search characters.
        escaped = (
            query.strip()
            .replace("!", "!!")
            .replace("%", "!%")
            .replace("_", "!_")
        )
        pattern = f"%{escaped}%"

        with self._connection() as db:
            rows = db.execute("""
                SELECT
                    m.id AS message_id,
                    c.id AS conversation_id,
                    c.title,
                    m.role,
                    m.content,
                    m.created_at
                FROM conversation_messages AS m
                JOIN conversations AS c
                    ON c.id = m.conversation_id
                WHERE m.content LIKE ? ESCAPE '!'
                ORDER BY m.id DESC
                LIMIT ?
            """, (pattern, limit)).fetchall()

            return [dict(row) for row in rows]

    def search_conversations(self, query, limit=30):
        """Find conversations by title or message content."""

        if not isinstance(query, str) or not query.strip():
            return []

        if (
            not isinstance(limit, int)
            or isinstance(limit, bool)
            or limit < 1
        ):
            raise ValueError(
                "Search limit must be a positive integer."
            )

        escaped = (
            query.strip()
            .replace("!", "!!")
            .replace("%", "!%")
            .replace("_", "!_")
        )
        pattern = f"%{escaped}%"

        with self._connection() as db:
            rows = db.execute("""
                SELECT
                    c.id,
                    c.title,
                    c.created_at,
                    c.updated_at,
                    c.scope,
                    COUNT(m.id) AS message_count
                FROM conversations AS c
                LEFT JOIN conversation_messages AS m
                    ON m.conversation_id = c.id
                WHERE c.title LIKE ? ESCAPE '!'
                   OR EXISTS (
                       SELECT 1
                       FROM conversation_messages AS matching
                       WHERE matching.conversation_id = c.id
                         AND matching.content LIKE ? ESCAPE '!'
                   )
                GROUP BY c.id
                ORDER BY c.updated_at DESC, c.id DESC
                LIMIT ?
            """, (pattern, pattern, limit)).fetchall()

            return [dict(row) for row in rows]

    def search_conversation_messages(
        self,
        conversation_id,
        query,
        limit=8
    ):
        """Search original messages within one conversation only."""

        if (
            isinstance(conversation_id, bool)
            or not isinstance(conversation_id, int)
            or conversation_id < 1
        ):
            raise ValueError("Conversation ID must be a positive integer.")

        if not isinstance(limit, int) or isinstance(limit, bool) or limit < 1:
            raise ValueError("Search limit must be a positive integer.")

        if not isinstance(query, str) or not query.strip():
            return []

        stop_words = {
            "about", "after", "again", "also", "and", "any", "are",
            "because", "been", "before", "being", "but", "can",
            "could", "did", "does", "for", "from", "give", "has",
            "have", "how", "into", "its", "just", "me", "more",
            "most", "my", "not", "our", "please", "same", "should",
            "show", "that", "the", "their", "them", "then", "there",
            "these", "they", "this", "those", "through", "was",
            "were", "what", "when", "where", "which", "who", "why",
            "will", "with", "would", "you", "your"
        }

        terms = []

        for term in re.findall(
            r"[a-z0-9]+(?:[._/-][a-z0-9]+)*",
            query.lower()
        ):
            if term in stop_words:
                continue

            if len(term) < 3 and not term.isdigit():
                continue

            if term not in terms:
                terms.append(term)

        if not terms:
            return []

        # Limit the number of SQL conditions for long user questions.
        terms = terms[:12]

        patterns = [
            "%" + term
                .replace("!", "!!")
                .replace("%", "!%")
                .replace("_", "!_")
            + "%"
            for term in terms
        ]

        score_expression = " + ".join(
            "(CASE WHEN LOWER(m.content) LIKE ? ESCAPE '!' "
            "THEN 1 ELSE 0 END)"
            for _ in terms
        )

        match_expression = " OR ".join(
            "LOWER(m.content) LIKE ? ESCAPE '!'"
            for _ in terms
        )

        with self._connection() as db:
            rows = db.execute(f"""
                SELECT
                    m.id AS message_id,
                    m.conversation_id,
                    m.role,
                    m.content,
                    m.created_at,
                    ({score_expression}) AS relevance
                FROM conversation_messages AS m
                WHERE m.conversation_id = ?
                  AND ({match_expression})
                ORDER BY relevance DESC, m.id DESC
                LIMIT ?
            """, (
                *patterns,
                conversation_id,
                *patterns,
                limit * 4
            )).fetchall()

        records = [dict(row) for row in rows]

        # Remove messages that merely repeat the search question.
        # These add keyword matches but provide no useful evidence.
        query_key = " ".join(
            re.findall(r"[a-z0-9]+", query.casefold())
        )

        filtered = [
            item
            for item in records
            if " ".join(
                re.findall(
                    r"[a-z0-9]+",
                    item["content"].casefold()
                )
            ) != query_key
        ]

        return filtered[:limit]
