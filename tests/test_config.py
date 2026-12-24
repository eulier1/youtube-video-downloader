from pathlib import Path

import pytest

from ydl.config import resolve_settings
from ydl.errors import UserError


def _write_config(directory: Path, text: str) -> Path:
    config = directory / "ydl" / "config.toml"
    config.parent.mkdir(parents=True, exist_ok=True)
    config.write_text(text, encoding="utf-8")
    return config


def test_precedence_is_cli_then_env_then_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    config = _write_config(
        tmp_path,
        "\n".join(
            [
                'output = "/from/file"',
                "max_height = 720",
                "sleep_seconds = 3",
                'archive = "/from/file/archive.txt"',
                "",
            ]
        ),
    )
    monkeypatch.setenv("YDL_OUTPUT", "/from/env")
    monkeypatch.setenv("YDL_MAX_HEIGHT", "480")
    settings = resolve_settings(
        output=Path("/from/cli"),
        archive=None,
        no_archive=False,
        max_height=360,
        sleep_seconds=None,
        environ={
            "XDG_CONFIG_HOME": str(tmp_path),
            "YDL_OUTPUT": "/from/env",
            "YDL_MAX_HEIGHT": "480",
        },
        config_path=config,
    )
    assert settings.output_dir == Path("/from/cli")
    assert settings.max_height == 360
    assert settings.sleep_seconds == 3
    assert settings.archive == Path("/from/file/archive.txt")


def test_default_archive_lives_in_the_output_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    settings = resolve_settings(
        output=None,
        archive=None,
        no_archive=False,
        max_height=None,
        sleep_seconds=None,
        environ={"HOME": str(tmp_path), "XDG_CONFIG_HOME": str(tmp_path / "missing")},
        config_path=tmp_path / "missing.toml",
    )
    assert settings.output_dir == tmp_path / "Movies" / "ydl"
    assert settings.archive == settings.output_dir / "archive.txt"
    assert settings.max_height == 1080
    assert settings.sleep_seconds == 1


def test_archive_false_and_conflicts(tmp_path: Path) -> None:
    config = _write_config(tmp_path, "archive = false\n")
    settings = resolve_settings(
        output=Path("/library"),
        archive=None,
        no_archive=False,
        max_height=None,
        sleep_seconds=None,
        environ={},
        config_path=config,
    )
    assert settings.archive is None
    with pytest.raises(UserError, match="only one"):
        resolve_settings(
            output=None,
            archive=Path("/tmp/archive.txt"),
            no_archive=True,
            max_height=None,
            sleep_seconds=None,
            environ={},
            config_path=config,
        )


def test_unknown_config_key(tmp_path: Path) -> None:
    config = _write_config(tmp_path, 'cookies = "/tmp/cookies.txt"\n')
    with pytest.raises(UserError, match="unknown config keys"):
        resolve_settings(
            output=None,
            archive=None,
            no_archive=False,
            max_height=None,
            sleep_seconds=None,
            environ={},
            config_path=config,
        )
