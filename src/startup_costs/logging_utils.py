"""Logging helpers used by scripts and modules."""

from __future__ import annotations

import logging
import re
from pathlib import Path


class _RedactSecretsFilter(logging.Filter):
    """Redact known URL query secrets before records reach handlers."""

    _TOKEN_RE = re.compile(r"(securityToken=)[^&\\s\"]+")

    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        redacted = self._TOKEN_RE.sub(r"\1<redacted>", message)
        if redacted != message:
            record.msg = redacted
            record.args = ()
        return True


def setup_logging(
    log_file: str | Path | None = None,
    level: int = logging.INFO,
    logger_name: str | None = None,
) -> logging.Logger:
    """Configure console and optional file logging."""
    formatter = logging.Formatter("%(asctime)s | %(levelname)s | %(name)s | %(message)s")
    root = logging.getLogger()
    root.setLevel(level)
    root.handlers.clear()

    console = logging.StreamHandler()
    console.setLevel(level)
    console.setFormatter(formatter)
    console.addFilter(_RedactSecretsFilter())
    root.addHandler(console)

    if log_file is not None:
        path = Path(log_file)
        path.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(path, encoding="utf-8")
        file_handler.setLevel(level)
        file_handler.setFormatter(formatter)
        file_handler.addFilter(_RedactSecretsFilter())
        root.addHandler(file_handler)

    logger = logging.getLogger(logger_name)
    logger.setLevel(level)
    logger.handlers.clear()
    logger.propagate = True

    return logger
