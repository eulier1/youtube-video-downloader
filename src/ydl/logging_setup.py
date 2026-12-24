"""Redact secrets before they reach stderr."""

from __future__ import annotations

import re
import sys

_SECRET = re.compile(r"(?i)(\b(?:cookie|set-cookie|authorization)\b\s*[:=]\s*)\S.*")


def redact(text: str) -> str:
    """Replace cookie and authorization values on each line."""
    return "\n".join(_SECRET.sub(r"\1[redacted]", line) for line in text.splitlines()) or ""


class RedactingLogger:
    """yt-dlp logger that prints warnings and errors without secrets."""

    def debug(self, message: object) -> None:
        return None

    def info(self, message: object) -> None:
        return None

    def warning(self, message: object) -> None:
        self._emit("warning", message)

    def error(self, message: object) -> None:
        self._emit("error", message)

    def _emit(self, level: str, message: object) -> None:
        text = message.decode("utf-8", "replace") if isinstance(message, bytes) else str(message)
        print(f"{level}: {redact(text)}", file=sys.stderr)
