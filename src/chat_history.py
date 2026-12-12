"""Persistent conversation storage using the assistant's SQLite database."""

import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = BASE_DIR / "config" / "ai_memory.db"

NEW_CONVERSATION_TITLE = "New conversation"
MAX_TITLE_LENGTH = 60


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
            db.execute("""
                CREATE TABLE IF NOT EXISTS conversations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL DEFAULT 'New conversation',
                    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """)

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
            "SELECT id, title FROM conversations WHERE id = ?",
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

    def create_conversation(self, title=NEW_CONVERSATION_TITLE):
        """Create a new, empty conversation and return its ID."""

        if not isinstance(title, str) or not title.strip():
            title = NEW_CONVERSATION_TITLE

        title = " ".join(title.split())[:MAX_TITLE_LENGTH]

        with self._connection() as db:
            cursor = db.execute("""
                INSERT INTO conversations (title)
                VALUES (?)
            """, (title,))

            return cursor.lastrowid

    def get_conversation(self, conversation_id):
        """Return one conversation, or None if it does not exist."""

        with self._connection() as db:
            row = db.execute("""
                SELECT id, title, created_at, updated_at
                FROM conversations
                WHERE id = ?
            """, (conversation_id,)).fetchone()

            return dict(row) if row else None

    def get_latest_conversation(self):
        """Return the most recently updated conversation, if one exists."""

        with self._connection() as db:
            row = db.execute("""
                SELECT id, title, created_at, updated_at
                FROM conversations
                ORDER BY updated_at DESC, id DESC
                LIMIT 1
            """).fetchone()

            return dict(row) if row else None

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

    def load_messages(self, conversation_id, limit=18):
        """Load the most recent messages in their original order."""

        if not isinstance(limit, int) or limit < 1:
            raise ValueError("Message limit must be a positive integer.")

        with self._connection() as db:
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
        """Search conversation titles and message contents."""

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