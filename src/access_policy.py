"""Shared security policies for project file and folder access."""

from pathlib import Path


# Project paths
PROJECT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_DIR / "data"
SOURCE_DIR = PROJECT_DIR / "src"


# Directories the assistant is allowed to access.
ALLOWED_DIRECTORIES = {
    DATA_DIR.resolve(),
    SOURCE_DIR.resolve()
}


# File types permitted by the file-access and PC-control modules.
ALLOWED_FILE_EXTENSIONS = {
    ".txt",
    ".pdf",
    ".docx",
    ".py"
}


def is_path_within_allowed_directories(path, allowed_directories):
    """Check whether a resolved path is inside an approved directory."""

    resolved_path = Path(path).resolve()

    for directory in allowed_directories:
        resolved_directory = Path(directory).resolve()

        if (
            resolved_path == resolved_directory
            or resolved_directory in resolved_path.parents
        ):
            return True

    return False