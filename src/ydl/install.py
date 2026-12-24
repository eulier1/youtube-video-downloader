"""Install the ydl console script into a directory that is already on PATH.

uv's executable directory order is UV_TOOL_BIN_DIR, then XDG_BIN_HOME,
then $XDG_DATA_HOME/../bin, then ~/.local/bin.
https://docs.astral.sh/uv/reference/storage/
"""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

from ydl.command import COMMAND_NAME, path_entries, source_checkout
from ydl.errors import UserError

Runner = Callable[[Sequence[str]], int]


def tool_bin_dir(
    home: Path,
    *,
    tool_bin_env: str | None,
    xdg_bin_home: str | None,
    xdg_data_home: str | None,
) -> Path:
    if tool_bin_env:
        return Path(tool_bin_env).expanduser()
    if xdg_bin_home:
        return Path(xdg_bin_home).expanduser()
    if xdg_data_home:
        return Path(xdg_data_home).expanduser().parent / "bin"
    return home / ".local" / "bin"


def tool_install_argv(project_root: Path) -> list[str]:
    return ["uv", "tool", "install", "--editable", "--force", str(project_root)]


def bin_is_on_path(bin_dir: Path, path_env: str) -> bool:
    target = bin_dir.expanduser().resolve()
    return any(entry.expanduser().resolve() == target for entry in path_entries(path_env))


def install(
    project_root: Path,
    *,
    home: Path,
    path_env: str,
    tool_bin_env: str | None,
    xdg_bin_home: str | None,
    xdg_data_home: str | None,
    runner: Runner,
) -> Path:
    if not (project_root / "pyproject.toml").is_file():
        raise UserError(f"{project_root} has no pyproject.toml.")
    bin_dir = tool_bin_dir(
        home,
        tool_bin_env=tool_bin_env,
        xdg_bin_home=xdg_bin_home,
        xdg_data_home=xdg_data_home,
    )
    if not bin_is_on_path(bin_dir, path_env):
        raise UserError(
            f"{bin_dir} is not on PATH. uv would install {COMMAND_NAME} there, and zsh would "
            f"still report 'command not found: {COMMAND_NAME}'. Add that directory to PATH, "
            "then rerun this installer."
        )
    try:
        code = runner(tool_install_argv(project_root))
    except FileNotFoundError as exc:
        raise UserError(
            "uv is not on PATH. Install uv, then rerun: uv run python -m ydl.install"
        ) from exc
    if code != 0:
        raise UserError(f"uv tool install failed with exit code {code}.")
    return bin_dir / COMMAND_NAME


def run_argv(argv: Sequence[str]) -> int:
    completed = subprocess.run(list(argv), check=False)
    return int(completed.returncode)


def main() -> int:
    try:
        destination = install(
            source_checkout(),
            home=Path.home(),
            path_env=os.environ.get("PATH", ""),
            tool_bin_env=os.environ.get("UV_TOOL_BIN_DIR"),
            xdg_bin_home=os.environ.get("XDG_BIN_HOME"),
            xdg_data_home=os.environ.get("XDG_DATA_HOME"),
            runner=run_argv,
        )
    except UserError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(destination)
    print(
        "If this shell still reports 'command not found: ydl', open a new terminal.",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
