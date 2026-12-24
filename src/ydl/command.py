"""Decide whether a login shell can run the ydl command."""

from __future__ import annotations

import os
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from ydl.errors import UserError

COMMAND_NAME = "ydl"
INSTALL_HINT = "uv run python -m ydl.install"


class CommandVisibility(Enum):
    """How a shell that did not activate this virtualenv sees ydl."""

    MISSING = "missing"
    VENV_ONLY = "venv-only"
    ON_PATH = "on-path"


@dataclass(frozen=True)
class CommandDiagnosis:
    visibility: CommandVisibility
    location: Path | None
    message: str


def path_entries(path_env: str) -> tuple[Path, ...]:
    return tuple(Path(entry) for entry in path_env.split(os.pathsep) if entry)


def find_on_path(path_env: str, name: str = COMMAND_NAME) -> Path | None:
    for directory in path_entries(path_env):
        candidate = directory / name
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return candidate
    return None


def diagnose(
    path_env: str,
    *,
    project_root: Path | None,
    name: str = COMMAND_NAME,
) -> CommandDiagnosis:
    """Explain a `command not found` result for the console script.

    `uv sync` writes the script into `.venv/bin`. A login shell does not search
    that directory. `uv run` hides the gap by putting the virtualenv on PATH
    for one process, so this classifies that hit as virtualenv-only.
    `project_root` is None when this copy is not a source checkout.
    """

    found = find_on_path(path_env, name)
    venv_script = None if project_root is None else project_root / ".venv" / "bin" / name
    if (
        found is not None
        and project_root is not None
        and _is_project_venv_script(found, project_root)
    ):
        return CommandDiagnosis(
            visibility=CommandVisibility.VENV_ONLY,
            location=found,
            message=(
                f"{name} resolves to {found} only while this project virtualenv is on PATH. "
                "A login shell does not search .venv/bin, so zsh reports "
                f"'command not found: {name}'. From this repository run: {INSTALL_HINT}"
            ),
        )
    if found is not None:
        return CommandDiagnosis(
            visibility=CommandVisibility.ON_PATH,
            location=found,
            message=f"{name} is on PATH at {found}",
        )
    if venv_script is not None and venv_script.is_file():
        return CommandDiagnosis(
            visibility=CommandVisibility.MISSING,
            location=venv_script,
            message=(
                f"{name} is installed at {venv_script}, and that directory is not on PATH. "
                f"zsh reports 'command not found: {name}'. From this repository run: {INSTALL_HINT}"
            ),
        )
    return CommandDiagnosis(
        visibility=CommandVisibility.MISSING,
        location=None,
        message=(
            f"{name} is not on PATH. zsh reports 'command not found: {name}'. "
            f"From a checkout of this repository run: {INSTALL_HINT}"
        ),
    )


def source_checkout() -> Path:
    root = Path(__file__).resolve().parents[2]
    if not (root / "pyproject.toml").is_file():
        raise UserError(
            "Cannot find the ydl checkout (pyproject.toml is missing above the package). "
            f"From a checkout run: {INSTALL_HINT}"
        )
    return root


def _is_project_venv_script(found: Path, project_root: Path) -> bool:
    venv_bin = project_root / ".venv" / "bin"
    return found.parent.resolve() == venv_bin.resolve()
