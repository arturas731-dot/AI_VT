from pathlib import Path
import sqlite3
import hashlib
import json
import zipfile
import xml.etree.ElementTree as ET
import ast
import re
from contextlib import contextmanager
try:
    from .memory import DB_PATH, embed_text, EMBEDDING_DIMENSIONS
except ImportError:
    from memory import DB_PATH, embed_text, EMBEDDING_DIMENSIONS
try:
    from .vector_utils import cosine_similarity, is_valid_vector
except ImportError:
    from vector_utils import cosine_similarity, is_valid_vector


# Shared access policy
try:
    from .access_policy import (
        PROJECT_DIR,
        DATA_DIR,
        SOURCE_DIR,
        ALLOWED_DIRECTORIES,
        ALLOWED_FILE_EXTENSIONS,
        is_path_within_allowed_directories
    )
except ImportError:
    from access_policy import (
        PROJECT_DIR,
        DATA_DIR,
        SOURCE_DIR,
        ALLOWED_DIRECTORIES,
        ALLOWED_FILE_EXTENSIONS,
        is_path_within_allowed_directories
    )

# Preserve the existing module-level name.
ALLOWED_EXTENSIONS = ALLOWED_FILE_EXTENSIONS
MAX_FILE_SIZE = 5 * 1024 * 1024  # 5 MB
MAX_DOCX_XML_SIZE = 10 * 1024 * 1024  # 10 MB

# Maximum combined source context returned by one search.
MAX_SOURCE_CONTEXT_CHARS = 6000

SOURCE_CONTEXT_TRUNCATION_MARKER = (
    "\n[Additional source omitted to fit the shared context budget.]"
)


def _fit_source_context(text, max_chars):
    """Keep retrieved source text within a character budget."""

    if max_chars <= 0:
        return ""

    if len(text) <= max_chars:
        return text

    marker = SOURCE_CONTEXT_TRUNCATION_MARKER

    if max_chars <= len(marker):
        return marker[:max_chars]

    return (
        text[:max_chars - len(marker)].rstrip()
        + marker
    )

def _combine_source_context(blocks, max_chars):
    """Combine source blocks while sharing one total character budget."""

    blocks = [
        block for block in blocks
        if isinstance(block, str) and block.strip()
    ]

    if not blocks or max_chars <= 0:
        return ""

    separator = "\n\n"
    content_budget = max_chars - (
        len(separator) * (len(blocks) - 1)
    )

    if content_budget <= 0:
        return ""

    allocations = [0] * len(blocks)
    active = list(range(len(blocks)))
    remaining = content_budget

    # Distribute available space fairly across the source blocks.
    while active and remaining > 0:
        share = max(1, remaining // len(active))
        next_active = []

        for index in active:
            needed = len(blocks[index]) - allocations[index]
            grant = min(share, needed, remaining)

            allocations[index] += grant
            remaining -= grant

            if allocations[index] < len(blocks[index]):
                next_active.append(index)

        active = next_active

    fitted_blocks = [
        _fit_source_context(block, allocation)
        for block, allocation in zip(blocks, allocations)
        if allocation > 0
    ]

    return separator.join(fitted_blocks)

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
    if not is_path_within_allowed_directories(
        file_path,
        ALLOWED_DIRECTORIES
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
                document_xml = docx.getinfo("word/document.xml")

                if document_xml.file_size > MAX_DOCX_XML_SIZE:
                    return (
                        "Error: Word document content exceeds "
                        "the maximum allowed size of 10 MB."
                    )

                with docx.open(document_xml) as xml_file:
                    xml_content = xml_file.read(
                        MAX_DOCX_XML_SIZE + 1
                    )

            if len(xml_content) > MAX_DOCX_XML_SIZE:
                return (
                    "Error: Word document content exceeds "
                    "the maximum allowed size of 10 MB."
                )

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
            if not is_path_within_allowed_directories(
                resolved_file,
                {resolved_directory}
            ):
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

        chunks.extend(split_into_chunks(section))
        position = end_line

    # Preserve everything after the final definition.
    if position < len(lines):
        module_section = "\n".join(lines[position:]).strip()

        if module_section:
            chunks.extend(split_into_chunks(module_section))

    return chunks

def _is_valid_embedding(embedding):
    """Validate embedding values and expected model dimensions."""

    return (
        is_valid_vector(embedding)
        and len(embedding) == EMBEDDING_DIMENSIONS
    )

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
            hash_content += "\nPYTHON_CHUNKING_V3"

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

    # Exact filename matches take priority over semantic search.
    normalized_query = query.replace("\\", "/").casefold()

    with connect() as db:
        filenames = [
            row[0]
            for row in db.execute(
                "SELECT filename FROM documents"
            ).fetchall()
        ]

        exact_filenames = [
            filename
            for filename in filenames
            if filename.replace("\\", "/").casefold()
            in normalized_query
        ]

        if exact_filenames:
            formatted_results = []

            for filename in exact_filenames:

                if Path(filename).suffix.lower() == ".py":
                    content = read_file(filename)

                    if content.startswith("Error:"):
                        formatted_results.append(
                            f"File: {filename}\n{content}"
                        )
                        continue

                    formatted_results.append(
                        _extract_python_file_context(
                            filename,
                            content,
                            query
                        )
                    )

                else:
                    rows = db.execute(
                        """
                        SELECT document_chunks.chunk_index,
                               document_chunks.content
                        FROM document_chunks
                        JOIN documents
                            ON documents.id = document_chunks.document_id
                        WHERE documents.filename = ?
                        ORDER BY document_chunks.chunk_index
                        """,
                        (filename,)
                    ).fetchall()

                    formatted_results.append(
                        "\n\n".join(
                            f"File: {filename}\n"
                            f"Chunk: {chunk_index + 1}\n"
                            f"Content: {content}"
                            for chunk_index, content in rows
                        )
                    )

            return _combine_source_context(
                formatted_results,
                MAX_SOURCE_CONTEXT_CHARS
            )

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
            _is_valid_embedding(query_embedding)
            and _is_valid_embedding(embedding)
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

    return _combine_source_context(
        formatted_results,
        MAX_SOURCE_CONTEXT_CHARS
    )

def _extract_python_file_context(filename, content, query):
    """Build compact, source-grounded context from a Python file."""

    try:
        tree = ast.parse(content)
    except SyntaxError:
        return (
            f"File: {filename}\n"
            "Warning: Python AST parsing failed. "
            "Source excerpt follows:\n"
            + content[:6000]
        )

    lines = content.splitlines()

    # Build parent relationships to identify methods and nested functions.
    parents = {}

    for parent in ast.walk(tree):
        for child in ast.iter_child_nodes(parent):
            parents[child] = parent

    functions = [
        node for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    ]

    functions.sort(key=lambda node: node.lineno)

    def qualified_name(node):
        parts = [node.name]
        parent = parents.get(node)

        while parent is not None:
            if isinstance(
                parent,
                (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
            ):
                parts.append(parent.name)

            parent = parents.get(parent)

        return ".".join(reversed(parts))

    def source_start(node):
        decorator_lines = [
            decorator.lineno
            for decorator in node.decorator_list
        ]
        return min([node.lineno] + decorator_lines) - 1

    def function_header(node):
        start = source_start(node)
        body_start = node.body[0].lineno - 1

        return "\n".join(lines[start:body_start]).strip()

    def call_name(node):
        parts = []

        while isinstance(node, ast.Attribute):
            parts.append(node.attr)
            node = node.value

        if isinstance(node, ast.Name):
            parts.append(node.id)
            return ".".join(reversed(parts))

        return None

    def function_calls(node):
        names = []
        seen = set()

        for item in ast.walk(node):
            if isinstance(item, ast.Call):
                name = call_name(item.func)

                if name and name not in seen:
                    names.append(name)
                    seen.add(name)

        return names[:18]

    def function_summary(node):
        name = qualified_name(node)
        header = function_header(node)
        docstring = ast.get_docstring(node)
        calls = function_calls(node)

        parts = [
            f"Function: {name}",
            f"Signature:\n{header}"
        ]

        if docstring:
            parts.append(f"Docstring: {docstring}")
        else:
            parts.append("Docstring: None")

        if calls:
            parts.append(
                "Calls found in implementation: "
                + ", ".join(calls)
            )

        return "\n".join(parts)

    query_lower = query.casefold()

    inventory_requested = (
        bool(re.search(
            r"\b(function|functions|method|methods)\b",
            query_lower
        ))
        and bool(re.search(
            r"\b(list|every|all|defined|names|inventory)\b",
            query_lower
        ))
    )

    # A function name explicitly mentioned in the question
    # takes priority over a general inventory.
    matched_functions = []

    for node in functions:
        pattern = (
            r"(?<![a-zA-Z0-9_])"
            + re.escape(node.name)
            + r"(?![a-zA-Z0-9_])"
        )

        if re.search(pattern, query, re.IGNORECASE):
            matched_functions.append(node)

    if matched_functions and not inventory_requested:
        blocks = []
        total_chars = 0
        max_chars = 6000

        for node in matched_functions:
            # Reconstruct executable Python syntax without comments
            # and unnecessary blank lines.
            source = ast.unparse(node)

            # Include module-level constants referenced by this function.
            referenced_names = {
                item.id
                for item in ast.walk(node)
                if isinstance(item, ast.Name)
                and isinstance(item.ctx, ast.Load)
            }

            supporting_definitions = []

            for module_node in tree.body:
                if isinstance(module_node, ast.Assign):
                    targets = module_node.targets
                elif isinstance(module_node, ast.AnnAssign):
                    targets = [module_node.target]
                else:
                    continue

                assigned_names = {
                    item.id
                    for target in targets
                    for item in ast.walk(target)
                    if isinstance(item, ast.Name)
                }

                if assigned_names.intersection(referenced_names):
                    supporting_definitions.append(ast.unparse(module_node))

            supporting_text = "\n".join(supporting_definitions)

            block = (
                f"File: {filename}\n"
                f"Verified source definition: {qualified_name(node)}\n"
                f"Supporting module constants:\n{supporting_text}\n\n"
                f"Function implementation:\n{source}"
            )

            if total_chars + len(block) > max_chars:
                blocks.append(
                    "[Additional matching definitions omitted "
                    "to respect the source context limit.]"
                )
                break

            blocks.append(block)
            total_chars += len(block)

        return "\n\n".join(blocks)

    # Compact inventory: no function bodies are copied.
    if functions:
        inventory = [
            f"File: {filename}",
            "Python function inventory generated from the parsed source.",
            f"Total functions and methods: {len(functions)}",
            ""
        ]

        for node in functions:
            inventory.append(function_summary(node))
            inventory.append("")

        return "\n".join(inventory)

    return (
        f"File: {filename}\n"
        "No functions or methods were found in this Python file.\n"
        "Module-level declarations:\n"
        + "\n".join(
            f"- {type(node).__name__}: {getattr(node, 'name', '<unnamed>')}"
            for node in tree.body
        )
    )