
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path


_logger = logging.getLogger("ai_vt")


def configure_logging():
    """Configure local rotating logs. Return False if logging is unavailable."""

    if _logger.handlers:
        return True

    try:
        project_root = Path(__file__).resolve().parent.parent
        log_directory = project_root / "logs"
        log_directory.mkdir(parents=True, exist_ok=True)

        handler = RotatingFileHandler(
            log_directory / "assistant.log",
            maxBytes=1_000_000,
            backupCount=3,
            encoding="utf-8"
        )

        handler.setFormatter(logging.Formatter(
            "%(asctime)s | %(levelname)s | %(name)s | %(message)s"
        ))

        _logger.setLevel(logging.INFO)
        _logger.addHandler(handler)
        _logger.propagate = False

        return True

    except Exception:
        return False


def log_error(component, error):
    """Log an error without recording its potentially sensitive message."""

    try:
        if not _logger.handlers:
            return
        _logger.error(
            "%s failed (exception type: %s)",
            component,
            type(error).__name__
        )
    except Exception:
        pass


def log_warning(component):
    """Log a warning without recording potentially sensitive details."""

    try:
        if not _logger.handlers:
            return
        _logger.warning("%s reported a warning", component)
    except Exception:
        pass
