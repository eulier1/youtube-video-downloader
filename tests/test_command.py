import os
from pathlib import Path

import pytest

from ydl.command import (
    COMMAND_NAME,
    CommandVisibility,
    diagnose,
    find_on_path,
    path_entries,
    source_checkout,
)
from ydl.errors import UserError


def _executable(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/sh\n", encoding="utf-8")
    path.chmod(0o755)


def test_path_entries_skip_empty_components() -> None:
    assert path_entries(f"/usr/bin{os.pathsep}{os.pathsep}/bin") == (
        Path("/usr/bin"),
        Path("/bin"),
    )


def test_find_on_path_skips_a_non_executable_and_uses_the_first_hit(tmp_path: Path) -> None:
    first = tmp_path / "first"
    second = tmp_path / "second"
    blocked = first / COMMAND_NAME
    blocked.parent.mkdir()
    blocked.write_text("not executable", encoding="utf-8")
    blocked.chmod(0o644)
    chosen = second / COMMAND_NAME
    _executable(chosen)

    found = find_on_path(f"{first}{os.pathsep}{second}")

    assert found == chosen


def test_login_path_misses_the_project_virtualenv(tmp_path: Path) -> None:
    project = tmp_path / "checkout"
    script = project / ".venv" / "bin" / COMMAND_NAME
    _executable(script)
    login_path = str(tmp_path / "empty-bin")

    diagnosis = diagnose(login_path, project_root=project)

    assert diagnosis.visibility is CommandVisibility.MISSING
    assert diagnosis.location == script
    assert "command not found: ydl" in diagnosis.message
    assert ".venv" in str(diagnosis.location)


def test_uv_run_path_is_virtualenv_only(tmp_path: Path) -> None:
    project = tmp_path / "checkout"
    script = project / ".venv" / "bin" / COMMAND_NAME
    _executable(script)

    diagnosis = diagnose(str(script.parent), project_root=project)

    assert diagnosis.visibility is CommandVisibility.VENV_ONLY
    assert diagnosis.location == script
    assert "command not found: ydl" in diagnosis.message
    assert ".venv/bin" in diagnosis.message


def test_user_bin_on_path_is_visible(tmp_path: Path) -> None:
    project = tmp_path / "checkout"
    user_bin = tmp_path / ".local" / "bin"
    script = user_bin / COMMAND_NAME
    _executable(script)

    diagnosis = diagnose(str(user_bin), project_root=project)

    assert diagnosis.visibility is CommandVisibility.ON_PATH
    assert diagnosis.location == script
    assert diagnosis.message == f"ydl is on PATH at {script}"


def test_unknown_checkout_does_not_invent_a_virtualenv() -> None:
    diagnosis = diagnose("", project_root=None)

    assert diagnosis.visibility is CommandVisibility.MISSING
    assert diagnosis.location is None
    assert "command not found: ydl" in diagnosis.message


def test_missing_without_a_virtualenv_script_names_the_installer(tmp_path: Path) -> None:
    diagnosis = diagnose("", project_root=tmp_path / "checkout")

    assert diagnosis.visibility is CommandVisibility.MISSING
    assert diagnosis.location is None
    assert "command not found: ydl" in diagnosis.message
    assert "uv run python -m ydl.install" in diagnosis.message


def test_source_checkout_is_this_repository() -> None:
    root = source_checkout()
    assert (root / "pyproject.toml").is_file()
    assert (root / "src" / "ydl" / "command.py").is_file()


def test_source_checkout_rejects_an_installed_copy(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    installed = tmp_path / "site-packages" / "ydl" / "command.py"
    installed.parent.mkdir(parents=True)
    installed.write_text("", encoding="utf-8")
    monkeypatch.setattr("ydl.command.__file__", str(installed))

    with pytest.raises(UserError, match="pyproject.toml"):
        source_checkout()
