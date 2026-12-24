from collections.abc import Sequence
from importlib.metadata import entry_points
from pathlib import Path

import pytest

from ydl.errors import UserError
from ydl.install import bin_is_on_path, install, main, tool_bin_dir, tool_install_argv


def _checkout(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    (path / "pyproject.toml").write_text("[project]\nname = 'ydl'\n", encoding="utf-8")
    return path


def test_tool_bin_dir_follows_uv_precedence(tmp_path: Path) -> None:
    home = tmp_path / "home"
    assert (
        tool_bin_dir(
            home,
            tool_bin_env=None,
            xdg_bin_home=None,
            xdg_data_home=None,
        )
        == home / ".local" / "bin"
    )
    assert (
        tool_bin_dir(
            home,
            tool_bin_env=None,
            xdg_bin_home=None,
            xdg_data_home=str(tmp_path / "share"),
        )
        == tmp_path / "bin"
    )
    assert (
        tool_bin_dir(
            home,
            tool_bin_env=None,
            xdg_bin_home=str(tmp_path / "xdg-bin"),
            xdg_data_home=str(tmp_path / "share"),
        )
        == tmp_path / "xdg-bin"
    )
    assert (
        tool_bin_dir(
            home,
            tool_bin_env=str(tmp_path / "custom"),
            xdg_bin_home=str(tmp_path / "xdg-bin"),
            xdg_data_home=str(tmp_path / "share"),
        )
        == tmp_path / "custom"
    )


def test_console_script_points_at_the_cli() -> None:
    matches = [item for item in entry_points(group="console_scripts") if item.name == "ydl"]
    assert [item.value for item in matches] == ["ydl.cli:main"]


def test_tool_install_argv_is_a_fixed_editable_install(tmp_path: Path) -> None:
    assert tool_install_argv(tmp_path) == [
        "uv",
        "tool",
        "install",
        "--editable",
        "--force",
        str(tmp_path),
    ]


def test_bin_is_on_path_accepts_a_trailing_slash(tmp_path: Path) -> None:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    assert bin_is_on_path(bin_dir, f"{bin_dir}/")
    assert not bin_is_on_path(bin_dir, "/usr/bin")


def test_install_refuses_a_directory_that_is_not_on_path(tmp_path: Path) -> None:
    calls: list[Sequence[str]] = []

    def runner(argv: Sequence[str]) -> int:
        calls.append(argv)
        return 0

    with pytest.raises(UserError, match="not on PATH"):
        install(
            _checkout(tmp_path / "checkout"),
            home=tmp_path / "home",
            path_env="/usr/bin",
            tool_bin_env=None,
            xdg_bin_home=None,
            xdg_data_home=None,
            runner=runner,
        )
    assert calls == []


def test_install_runs_uv_and_returns_the_command_path(tmp_path: Path) -> None:
    home = tmp_path / "home"
    bin_dir = home / ".local" / "bin"
    seen: list[Sequence[str]] = []

    def runner(argv: Sequence[str]) -> int:
        seen.append(tuple(argv))
        return 0

    project = _checkout(tmp_path / "checkout")
    destination = install(
        project,
        home=home,
        path_env=str(bin_dir),
        tool_bin_env=None,
        xdg_bin_home=None,
        xdg_data_home=None,
        runner=runner,
    )

    assert destination == bin_dir / "ydl"
    assert seen == [tuple(tool_install_argv(project))]


def test_install_reports_a_failed_uv_exit(tmp_path: Path) -> None:
    home = tmp_path / "home"

    def runner(_argv: Sequence[str]) -> int:
        return 2

    with pytest.raises(UserError, match="exit code 2"):
        install(
            _checkout(tmp_path / "checkout"),
            home=home,
            path_env=str(home / ".local" / "bin"),
            tool_bin_env=None,
            xdg_bin_home=None,
            xdg_data_home=None,
            runner=runner,
        )


def test_install_reports_a_missing_uv_binary(tmp_path: Path) -> None:
    home = tmp_path / "home"

    def runner(_argv: Sequence[str]) -> int:
        raise FileNotFoundError("uv")

    with pytest.raises(UserError, match="uv is not on PATH"):
        install(
            _checkout(tmp_path / "checkout"),
            home=home,
            path_env=str(home / ".local" / "bin"),
            tool_bin_env=None,
            xdg_bin_home=None,
            xdg_data_home=None,
            runner=runner,
        )


def test_install_requires_a_checkout(tmp_path: Path) -> None:
    def runner(_argv: Sequence[str]) -> int:
        raise AssertionError("uv should not run")

    with pytest.raises(UserError, match="pyproject.toml"):
        install(
            tmp_path / "missing",
            home=tmp_path / "home",
            path_env=str(tmp_path),
            tool_bin_env=None,
            xdg_bin_home=None,
            xdg_data_home=None,
            runner=runner,
        )


def test_main_prints_the_installed_path(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    destination = tmp_path / ".local" / "bin" / "ydl"

    def fake_install(*_args: object, **_kwargs: object) -> Path:
        return destination

    monkeypatch.setattr("ydl.install.install", fake_install)
    assert main() == 0
    captured = capsys.readouterr()
    assert captured.out.strip() == str(destination)
    assert "command not found: ydl" in captured.err


def test_main_returns_1_when_install_is_refused(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def fake_install(*_args: object, **_kwargs: object) -> Path:
        raise UserError("refused")

    monkeypatch.setattr("ydl.install.install", fake_install)
    assert main() == 1
    assert "error: refused" in capsys.readouterr().err
