from pathlib import Path
import sqlite3
import hashlib
import json
import math
import zipfile
import xml.etree.ElementTree as ET
import ast
import re

from contextlib import contextmanager

try:
    from .memory import DB_PATH, embed_text
except ImportError:
    from memory import DB_PATH, embed_text


# Project paths
PROJECT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_DIR / "data"
SOURCE_DIR = PROJECT_DIR / "src"

ALLOWED_DIRECTORIES = {
    DATA_DIR.resolve(),
    SOURCE_DIR.resolve()
}

ALLOWED_EXTENSIONS = {".txt", ".pdf", ".docx", ".py"}
MAX_FILE_SIZE = 5 * 1024 * 1024  # 5 MB

@contextmanager
def connect():
    """Connect to the database and always close the connection."""

    db = sqlite3.connect(DB_PATH)

    try:
        yield db
        db.commit()

    except BaseException:
        db.rollback()
        raise

    finally:
        db.close()


def initialize_file_database():
    """Create separate tables for document search."""

    with connect() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS documents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                filename TEXT UNIQUE NOT NULL,
                file_hash TEXT NOT NULL,
                indexed_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        db.execute("""
            CREATE TABLE IF NOT EXISTS document_chunks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                document_id INTEGER NOT NULL,
                chunk_index INTEGER NOT NULL,
                content TEXT NOT NULL,
                embedding TEXT NOT NULL,
                FOREIGN KEY(document_id)
                    REFERENCES documents(id)
                    ON DELETE CASCADE
            )
        """)

        db.commit()



def read_file(filename):
    """Read a supported file from an approved project folder."""

    file_path = (PROJECT_DIR / filename).resolve()

    # Check that the file is inside an approved directory
    if not any(
        file_path.is_relative_to(directory)
        for directory in ALLOWED_DIRECTORIES
    ):
        return "Error: Access outside approved folders is not allowed."

    if file_path.suffix.lower() not in ALLOWED_EXTENSIONS:
        return "Error: This file type is not supported yet."

    if not file_path.is_file():
        return f"Error: File '{filename}' was not found."

    if file_path.stat().st_size > MAX_FILE_SIZE:
        return "Error: File exceeds the maximum allowed size of 5 MB."

    try:
        if file_path.suffix.lower() == ".pdf":
            import pymupdf

            text = []

            with pymupdf.open(file_path) as pdf:
                for page in pdf:
                    page_text = page.get_text()
                    if page_text.strip():
                        text.append(page_text)

            if not text:
                return "Error: No readable text found in the PDF."

            return "\n".join(text)

        if file_path.suffix.lower() == ".docx":
            with zipfile.ZipFile(file_path, "r") as docx:
                xml_content = docx.read("word/document.xml")

            root = ET.fromstring(xml_content)

            namespace = {
                "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
            }

            paragraphs = []

            for paragraph in root.findall(".//w:p", namespace):
                paragraph_text = "".join(
                    node.text or ""
                    for node in paragraph.findall(".//w:t", namespace)
                )

                if paragraph_text.strip():
                    paragraphs.append(paragraph_text)

            if not paragraphs:
                return "Error: No readable text found in the Word document."

            return "\n".join(paragraphs)

        return file_path.read_text(encoding="utf-8")

    except UnicodeDecodeError:
        return "Error: Could not read the file encoding."
    except Exception:
        return "Error: The file could not be read. It may be corrupted or inaccessible."


def list_files():
    """Recursively list supported files in approved project folders."""

    files = []

    for directory in ALLOWED_DIRECTORIES:
        directory.mkdir(parents=True, exist_ok=True)
        resolved_directory = directory.resolve()

        for file_path in directory.rglob("*"):
            if not file_path.is_file():
                continue

            if file_path.suffix.lower() not in ALLOWED_EXTENSIONS:
                continue

            try:
                resolved_file = file_path.resolve()
            except (OSError, RuntimeError):
                continue

            # Do not include symbolic links pointing outside approved folders.
            if not resolved_file.is_relative_to(resolved_directory):
                continue

            files.append(
                str(file_path.relative_to(PROJECT_DIR))
            )

    return sorted(files)

def split_into_chunks(content, chunk_size=500, overlap=80):
    """Split document text into overlapping chunks."""

    content = content.strip()

    if not content:
        return []

    chunks = []
    start = 0

    while start < len(content):
        end = start + chunk_size
        chunk = content[start:end].strip()

        if chunk:
            chunks.append(chunk)

        if end >= len(content):
            break

        start = end - overlap

    return chunks


def split_python_code(content):
    """Split Python code into definitions and complete module sections."""

    try:
        tree = ast.parse(content)
    except SyntaxError:
        return split_into_chunks(content)

    lines = content.splitlines()
    definitions = []

    # Collect top-level functions and classes.
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            decorator_lines = [
                decorator.lineno
                for decorator in node.decorator_list
            ]

            start_line = min([node.lineno] + decorator_lines) - 1
            end_line = node.end_lineno

            section = "\n".join(lines[start_line:end_line]).strip()

            if section:
                definitions.append((start_line, end_line, section))

    # Files without top-level definitions are split normally.
    if not definitions:
        return split_into_chunks(content)

    chunks = []
    position = 0

    # Preserve all module-level code before and between definitions.
    for start_line, end_line, section in definitions:
        if position < start_line:
            module_section = "\n".join(
                lines[position:start_line]
            ).strip()

            if module_section:
                chunks.extend(split_into_chunks(module_section))

        chunks.append(section)
        position = end_line

    # Preserve everything after the final definition.
    if position < len(lines):
        module_section = "\n".join(lines[position:]).strip()

        if module_section:
            chunks.extend(split_into_chunks(module_section))

    return chunks

def _is_valid_embedding(embedding):
    """Check that an embedding is a non-empty finite numeric vector."""

    if not isinstance(embedding, (list, tuple)) or not embedding:
        return False

    try:
        return all(
            not isinstance(value, bool)
            and isinstance(value, (int, float))
            and math.isfinite(value)
            for value in embedding
        )
    except (OverflowError, TypeError, ValueError):
        return False

def index_files():
    """Index new or modified text files without holding SQLite during embedding generation."""

    initialize_file_database()

    indexed_count = 0
    files = list_files()
    current_filenames = set(files)

    # Read existing documents and identify invalid stored embeddings.
    existing_files = {}
    invalid_embedding_files = set()

    with connect() as db:
        rows = db.execute("""
            SELECT documents.id,
                   documents.filename,
                   documents.file_hash,
                   document_chunks.id,
                   document_chunks.embedding
            FROM documents
            LEFT JOIN document_chunks
                ON documents.id = document_chunks.document_id
        """).fetchall()

    for document_id, filename, file_hash, chunk_id, stored_embedding in rows:
        existing_files[filename] = (document_id, file_hash)

        if chunk_id is not None:
            try:
                embedding = json.loads(stored_embedding)
            except (TypeError, json.JSONDecodeError):
                embedding = None

            if not _is_valid_embedding(embedding):
                invalid_embedding_files.add(filename)

    # Generate embeddings outside all database connections.
    prepared_documents = []

    for filename in files:
        content = read_file(filename)

        if not content:
            continue

        if content.startswith("Error:"):
            print(
                f"[File indexing warning] Could not index "
                f"'{filename}': {content}"
            )
            continue

        hash_content = content

        if Path(filename).suffix.lower() == ".py":
            hash_content += "\nPYTHON_CHUNKING_V2"

        file_hash = hashlib.sha256(
            hash_content.encode("utf-8")
        ).hexdigest()

        existing = existing_files.get(filename)

        # Skip unchanged files only when their stored embeddings are valid.
        if (
            existing
            and file_hash == existing[1]
            and filename not in invalid_embedding_files
        ):
            continue

        if Path(filename).suffix.lower() == ".py":
            chunks = split_python_code(content)
        else:
            chunks = split_into_chunks(content)

        embedded_chunks = []
        embedding_failed = False

        for chunk_index, chunk in enumerate(chunks):
            try:
                embedding = embed_text(chunk)
            except Exception as error:
                print(
                    f"[File indexing warning] Embedding failed for "
                    f"'{filename}', chunk {chunk_index}: {error}"
                )
                embedding_failed = True
                break

            if not _is_valid_embedding(embedding):
                print(
                    f"[File indexing warning] Invalid or unavailable "
                    f"embedding for '{filename}', chunk {chunk_index}."
                )
                embedding_failed = True
                break

            embedded_chunks.append(
                (
                    chunk_index,
                    chunk,
                    json.dumps(embedding)
                )
            )

        # Do not replace the previous index with incomplete embeddings.
        if embedding_failed:
            continue

        prepared_documents.append(
            (filename, file_hash, embedded_chunks)
        )

    # Perform database updates after all embeddings are generated.
    with connect() as db:

        existing_now = {
            row[1]: row[0]
            for row in db.execute(
                "SELECT id, filename FROM documents"
            )
        }

        # Remove documents that no longer exist.
        for filename, document_id in existing_now.items():

            if filename not in current_filenames:
                db.execute(
                    "DELETE FROM document_chunks WHERE document_id = ?",
                    (document_id,)
                )

                db.execute(
                    "DELETE FROM documents WHERE id = ?",
                    (document_id,)
                )

        # Insert new documents and update modified documents.
        for filename, file_hash, embedded_chunks in prepared_documents:

            current = db.execute(
                """
                SELECT id, file_hash
                FROM documents
                WHERE filename = ?
                """,
                (filename,)
            ).fetchone()

            if current:

                document_id, current_hash = current

                # Another indexing operation may already have updated it.
                # Invalid stored embeddings must still be replaced.
                if (
                    current_hash == file_hash
                    and filename not in invalid_embedding_files
                ):
                    continue

                db.execute(
                    "DELETE FROM document_chunks WHERE document_id = ?",
                    (document_id,)
                )

                db.execute(
                    """
                    UPDATE documents
                    SET file_hash = ?, indexed_at = CURRENT_TIMESTAMP
                    WHERE id = ?
                    """,
                    (file_hash, document_id)
                )

            else:
                cursor = db.execute(
                    """
                    INSERT INTO documents (filename, file_hash)
                    VALUES (?, ?)
                    """,
                    (filename, file_hash)
                )

                document_id = cursor.lastrowid

            # Save the already-generated embeddings.
            for chunk_index, chunk, embedding_json in embedded_chunks:
                db.execute(
                    """
                    INSERT INTO document_chunks
                        (document_id, chunk_index, content, embedding)
                    VALUES (?, ?, ?, ?)
                    """,
                    (
                        document_id,
                        chunk_index,
                        chunk,
                        embedding_json
                    )
                )

            indexed_count += 1

    return indexed_count


def cosine_similarity(vector_a, vector_b):
    """Calculate cosine similarity between two valid embeddings."""

    # Missing or incorrectly formatted embeddings cannot be compared.
    if not isinstance(vector_a, (list, tuple)):
        return 0.0

    if not isinstance(vector_b, (list, tuple)):
        return 0.0

    if not vector_a or len(vector_a) != len(vector_b):
        return 0.0

    # Reject invalid values before performing calculations.
    for value in (*vector_a, *vector_b):
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
        ):
            return 0.0

    dot_product = sum(
        a * b for a, b in zip(vector_a, vector_b)
    )

    magnitude_a = math.sqrt(sum(a * a for a in vector_a))
    magnitude_b = math.sqrt(sum(b * b for b in vector_b))

    if magnitude_a == 0 or magnitude_b == 0:
        return 0.0

    similarity = dot_product / (magnitude_a * magnitude_b)

    if not math.isfinite(similarity):
        return 0.0

    return similarity



def search_files(query, top_k=5):
    """Search files using semantic similarity with keyword fallback."""

    if not isinstance(query, str) or not query.strip():
        return ""

    if (
        isinstance(top_k, bool)
        or not isinstance(top_k, int)
        or top_k <= 0
    ):
        return ""

    index_files()

    query_embedding = embed_text(query)
    results = []

    query_lower = query.lower()

    stop_words = {
        "a", "an", "the", "in", "into", "on", "to",
        "of", "for", "and", "or", "is", "my", "me",
        "please", "it", "this", "that", "with", "at", "by"
    }

    query_terms = {
        word for word in re.findall(r"[a-z0-9_]+", query_lower)
        if len(word) > 1 and word not in stop_words
    }

    with connect() as db:
        rows = db.execute("""
            SELECT documents.filename,
                   document_chunks.content,
                   document_chunks.embedding
            FROM document_chunks
            JOIN documents
                ON documents.id = document_chunks.document_id
        """).fetchall()

    for filename, content, stored_embedding in rows:

        # Read stored embedding safely.
        try:
            embedding = json.loads(stored_embedding)
        except (TypeError, json.JSONDecodeError):
            embedding = None

        embeddings_available = (
            isinstance(query_embedding, (list, tuple))
            and isinstance(embedding, (list, tuple))
            and len(query_embedding) > 0
            and len(query_embedding) == len(embedding)
        )

        # Calculate keyword relevance for every document.
        content_terms = set(
            re.findall(r"[a-z0-9_]+", content.lower())
        )

        matching_terms = query_terms.intersection(content_terms)

        keyword_score = (
            len(matching_terms) / len(query_terms)
            if query_terms else 0.0
        )

        if embeddings_available:
            # Use semantic similarity as the primary score.
            score = cosine_similarity(
                query_embedding,
                embedding
            )

            # Recover relevant keyword matches when semantic similarity is weak.
            if score < 0.35:
                score = max(score, keyword_score)

        else:
            # Use keyword matching when embeddings are unavailable.
            score = keyword_score

        # Give a ranking bonus for exact Python function/class names.
        if filename.endswith(".py"):
            try:
                tree = ast.parse(content)

                for node in ast.walk(tree):
                    if isinstance(
                        node,
                        (
                            ast.FunctionDef,
                            ast.AsyncFunctionDef,
                            ast.ClassDef
                        )
                    ):
                        name = node.name.lower()

                        if name in query_lower:
                            score += 0.25

            except SyntaxError:
                pass

        # In fallback mode, even one matching keyword is useful.
        if score >= 0.35 or (
            not embeddings_available and score > 0
        ):
            results.append(
                (score, filename, content)
            )

    # Rank by relevance (highest first), then filename alphabetically.
    results.sort(key=lambda result: (-result[0], result[1]))

    formatted_results = []

    for similarity, filename, content in results[:top_k]:
        formatted_results.append(
            f"File: {filename}\n"
            f"Relevance: {similarity:.3f}\n"
            f"Content: {content}"
        )

    return "\n\n".join(formatted_results)