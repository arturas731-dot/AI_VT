
"""Secure local-file attachment handling for the desktop GUI."""

from pathlib import Path
import importlib.util

try:
    from . import access_policy, file_access
except ImportError:
    import access_policy
    import file_access


MAX_ATTACHMENT_FILES = 5


class AttachmentError(ValueError):
    """Raised when an attachment is invalid or cannot be read."""


def validate_attachment(filename):
    """Validate a selected file against the shared access policy."""

    try:
        path = Path(filename).expanduser().resolve(strict=True)
    except (OSError, RuntimeError, TypeError, ValueError):
        raise AttachmentError("The selected file could not be found.")

    if not path.is_file():
        raise AttachmentError("The selected path is not a file.")

    if not access_policy.is_path_within_allowed_directories(
        path,
        access_policy.ALLOWED_DIRECTORIES
    ):
        raise AttachmentError(
            "Files outside the approved data and src folders are not allowed."
        )

    if path.suffix.lower() not in access_policy.ALLOWED_FILE_EXTENSIONS:
        raise AttachmentError("This file type is not supported.")

    if path.stat().st_size > file_access.MAX_FILE_SIZE:
        raise AttachmentError("The file exceeds the 5 MB size limit.")

    if (
        path.suffix.lower() == ".pdf"
        and importlib.util.find_spec("pymupdf") is None
    ):
        raise AttachmentError(
            "PDF reading is unavailable because PyMuPDF "
            "is not installed in the current runtime."
        )

    return path


def read_attachments(filenames):
    """Read approved attachments within the shared context budget."""

    if not filenames:
        return ""

    if len(filenames) > MAX_ATTACHMENT_FILES:
        raise AttachmentError(
            f"A maximum of {MAX_ATTACHMENT_FILES} files can be attached."
        )

    paths = []
    seen = set()

    for filename in filenames:
        path = validate_attachment(filename)

        if path not in seen:
            paths.append(path)
            seen.add(path)

    blocks = []

    for path in paths:
        relative_path = path.relative_to(
            access_policy.PROJECT_DIR.resolve()
        ).as_posix()

        content = file_access.read_file(relative_path)

        if content.startswith("Error:"):
            raise AttachmentError(
                f"Could not read {path.name}: {content}"
            )

        blocks.append(
            f"Attached file: {relative_path}\n{content}"
        )

    context = "\n\n".join(blocks)

    if len(context) > file_access.MAX_SOURCE_CONTEXT_CHARS:
        raise AttachmentError(
            "The combined attachment text exceeds the "
            f"{file_access.MAX_SOURCE_CONTEXT_CHARS}-character limit. "
            "Attach fewer or smaller files."
        )

    return context
