"""Centralized conversation scope enforcement."""

try:
    from .chat_history import get_scope_permissions
except ImportError:
    from chat_history import get_scope_permissions


PERSONAL_MEMORY_COMMANDS = (
    "/remember",
    "/recall",
    "/semantic",
    "/memories",
    "/importance",
    "/history",
    "/forget",
)

MANUAL_FILE_COMMANDS = (
    "/files",
    "/read",
    "/openfile",
    "/openfolder",
)


def scope_allows(scope, permission):
    """Check whether a scope grants a specific capability."""

    permissions = get_scope_permissions(scope)

    if permission not in permissions:
        raise ValueError(f"Unknown scope permission: {permission}")

    return permissions[permission]


def _matches_command(user_input, commands):
    """Match commands without accepting partial command names."""

    if not isinstance(user_input, str):
        return False

    text = user_input.strip().lower()

    return any(
        text == command or text.startswith(command + " ")
        for command in commands
    )


def is_memory_command_blocked(user_input, scope):
    """Check whether a personal-memory command is forbidden."""

    return (
        _matches_command(user_input, PERSONAL_MEMORY_COMMANDS)
        and not scope_allows(scope, "personal_memory")
    )


def is_file_command_blocked(user_input, scope):
    """Check whether a manual file-access command is forbidden."""

    return (
        _matches_command(user_input, MANUAL_FILE_COMMANDS)
        and not scope_allows(scope, "project_files")
    )


def is_file_action_blocked(action, scope):
    """Check whether a classified file-opening action is forbidden."""

    if action not in {"open_file", "open_folder"}:
        return False

    return not scope_allows(scope, "project_files")


def should_run_automatic_memory(scope, user_input, extraction_check):
    """
    Decide whether automatic personal-memory extraction may run.

    The extraction check is deliberately not called when the scope
    does not permit automatic memory.
    """

    if not scope_allows(scope, "automatic_memory"):
        return False

    return bool(extraction_check(user_input))


def should_search_personal_memories(scope):
    return scope_allows(scope, "personal_memory")


def should_search_project_files(scope):
    return scope_allows(scope, "project_files")