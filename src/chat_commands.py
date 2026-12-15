"""Command normalization, aliases and help text."""


def get_help_text():
    """Return the complete built-in command reference."""

    return """AI ASSISTANT COMMAND REFERENCE

GENERAL
  /help                         Show this command reference.
  /exit                         Exit the assistant.
CHAT HISTORY
  /clear                        Start a new conversation; save the old one.
  /conversations                 List saved conversations.
  /resume <ID>                  Resume a previous conversation.
  /searchchat <query>           Search previous conversations.
  /scope                        Show the current conversation scope.
  /scope personal               Start a personal conversation.
  /scope project                Start a project conversation.
  /scope test                   Start an isolated test conversation.
VOICE
  /voice                        Record and transcribe one spoken message.
  /listen                       Enter continuous listening mode.
  stop listening / stop voice   Return from continuous listening to text mode.
MEMORY
  /remember [LEVEL] <fact>      Save a memory; LEVEL is optional.
  /recall <query>               Search memories by keywords.
  /semantic <query>             Search memories by meaning.
  /memories                     List saved memories.
  /importance <ID> <LEVEL>      Set critical, high, normal or low importance.
  /history <ID>                 Show archived versions of a memory.
  /forget <ID>                  Delete a memory and its history.
FILES
  /files                        List supported files in approved folders.
  /read <path>                  Read an approved TXT, PDF, DOCX or PY file.
  /apps                         List applications available to the assistant.
  /open [application]           Open an approved application.
  /openfolder <path>            Open an approved folder.
  /openfile <path>              Open an approved file.
SYSTEM INFORMATION
  /system                       Show general computer information.
  /cpu                          Show CPU information.
  /ram                          Show RAM information.
  /gpu                          Show GPU information.
  /disk                         Show disk information.
  /battery                      Show battery information, when available.
  /processes                    List running processes.
  /topcpu                       List processes sorted by CPU use.
NATURAL-LANGUAGE PC CONTROL
  You can also ask for supported actions in ordinary language, such as
  opening an application, listing windows, focusing/minimizing/maximizing/
  restoring/closing a window, or controlling the mouse and keyboard.
  Actions that can change the computer require confirmation.
NOTES
  File access is restricted to approved project folders and file types.
  Screen text controls use OCR and are limited to the primary monitor.
  Voice recognition currently uses English Faster-Whisper.
"""

def get_slash_command_suggestions():
    """Return unique slash commands and descriptions from the help text."""

    suggestions = []
    seen = set()

    for line in get_help_text().splitlines():
        line = line.strip()

        if not line.startswith("/"):
            continue

        parts = [
            part.strip()
            for part in line.split("  ")
            if part.strip()
        ]

        if not parts:
            continue

        command = parts[0].split(maxsplit=1)[0]

        if command in seen:
            continue

        seen.add(command)

        description = parts[-1] if len(parts) > 1 else ""
        suggestions.append((command, description))

    return suggestions

def normalize_command_text(text):
    """Normalize spoken or typed commands."""

    if not isinstance(text, str):
        return ""

    return text.strip().lower().strip(" .,!?:;")


def resolve_command_alias(user_input):
    """Convert natural-language commands into assistant commands."""

    aliases = {
        "help": "/help",
        "commands": "/help",
        "show help": "/help",
        "memories": "/memories",
        "show memories": "/memories",
        "show my memories": "/memories",
        "list memories": "/memories",
        "list my memories": "/memories",
        "clear conversation": "/clear",
        "clear conversation history": "/clear",
        "new conversation": "/clear",
        "start new conversation": "/clear",
        "show conversations": "/conversations",
        "list conversations": "/conversations",
        "show saved conversations": "/conversations",
        "show files": "/files",
        "list files": "/files"
    }

    normalized = normalize_command_text(user_input)

    return aliases.get(normalized, user_input)


def is_exit_command(user_input):
    """Recognize exit commands regardless of punctuation."""

    return normalize_command_text(user_input) in {
        "/exit",
        "exit",
        "quit"
    }


def is_stop_voice_command(user_input):
    """Recognize continuous voice-mode stop commands."""

    return normalize_command_text(user_input) in {
        "stop listening",
        "stop voice"
    }