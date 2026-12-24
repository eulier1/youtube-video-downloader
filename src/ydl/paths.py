"""Filesystem checks for the output root and cookie files."""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path

from ydl.errors import SecurityError, UserError

_UNSAFE_COMPONENT = re.compile(r"[^A-Za-z0-9._ -]+")


def prepare_output(path: Path) -> Path:
    """Create the library root and its temporary directory."""
    root = path.expanduser().resolve()
    if root.exists() and not root.is_dir():
        raise UserError(f"output path is not a directory: {root}")
    root.mkdir(parents=True, exist_ok=True)
    (root / ".tmp").mkdir(exist_ok=True)
    return root


def assert_within_root(root: Path, candidate: Path) -> Path:
    """Return the resolved candidate when it stays inside ``root``.

    A file that resolves outside the root is left in place. Deleting an
    arbitrary path would be a worse failure than reporting it.
    """
    root_resolved = root.expanduser().resolve()
    raw = candidate.expanduser()
    absolute = raw if raw.is_absolute() else root_resolved / raw
    resolved = absolute.resolve()
    if resolved == root_resolved or not resolved.is_relative_to(root_resolved):
        raise SecurityError(f"refusing path outside the output directory: {resolved}")
    return resolved


def safe_component(value: str, *, fallback: str, max_len: int = 80) -> str:
    """Return one directory name that cannot escape the output root."""
    text = unicodedata.normalize("NFC", value).replace("%", "_")
    text = _UNSAFE_COMPONENT.sub("_", text)
    text = re.sub(r"\s+", " ", text).strip(" ._")
    text = text[:max_len].strip(" ._")
    if not text or text in {".", ".."} or "/" in text or "\\" in text:
        text = fallback
    if _UNSAFE_COMPONENT.search(text) or text in {".", ".."}:
        raise SecurityError("playlist folder name is not safe")
    return text


def ensure_private_file(path: Path) -> None:
    """Require a regular cookie file that is not group- or world-readable."""
    if path.is_symlink():
        raise UserError(f"cookie file must be a regular file, not a symlink: {path}")
    if not path.is_file():
        raise UserError(f"cookie file not found: {path}")
    mode = path.stat().st_mode & 0o777
    if mode & 0o077:
        raise UserError(f"cookie file {path} is mode {mode:04o}; set it to 0600 or stricter")
