"""Logging setup with a filter that redacts secrets from every record (NFR-001-04)."""

from __future__ import annotations

import logging
from collections.abc import Iterable

REDACTED = "***"


class SecretRedactionFilter(logging.Filter):
    """Replace any occurrence of the given secret values in a log record's rendered message."""

    def __init__(self, secrets: Iterable[str]) -> None:
        super().__init__()
        self._secrets = [s for s in secrets if s]

    def filter(self, record: logging.LogRecord) -> bool:
        if not self._secrets:
            return True
        message = record.getMessage()
        redacted = message
        for secret in self._secrets:
            redacted = redacted.replace(secret, REDACTED)
        if redacted != message:
            record.msg = redacted
            record.args = None
        return True


def configure_logging(level: int | str = logging.INFO, secrets: Iterable[str] = ()) -> None:
    """Configure root logging and attach the redaction filter to every root handler."""
    logging.basicConfig(level=level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    redaction = SecretRedactionFilter(secrets)
    for handler in logging.getLogger().handlers:
        handler.addFilter(redaction)
