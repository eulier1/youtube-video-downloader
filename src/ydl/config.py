"""Defaults, the XDG config file, and environment overrides.

Precedence is command-line flags, then environment variables, then the
config file, then built-in defaults.
"""

from __future__ import annotations

import os
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from ydl.errors import UserError
from ydl.options import DEFAULT_HEIGHT, validate_height

_KNOWN_KEYS = frozenset({"output", "archive", "max_height", "sleep_seconds"})
_DEFAULT_SLEEP = 1.0


@dataclass(frozen=True)
class FileConfig:
    output: Path | None = None
    archive: Path | None = None
    archive_set: bool = False
    max_height: int | None = None
    sleep_seconds: float | None = None


@dataclass(frozen=True)
class Settings:
    output_dir: Path
    archive: Path | None
    max_height: int
    sleep_seconds: float


def default_config_path(environ: Mapping[str, str] | None = None) -> Path:
    env = os.environ if environ is None else environ
    base = env.get("XDG_CONFIG_HOME")
    root = Path(base).expanduser() if base else Path.home() / ".config"
    return root / "ydl" / "config.toml"


def load_file_config(path: Path) -> FileConfig:
    if not path.is_file():
        return FileConfig()
    try:
        loaded = tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as exc:
        raise UserError(f"cannot read {path}: {exc}") from exc
    if not isinstance(loaded, dict):
        raise UserError(f"cannot read {path}: expected a table")
    unknown = sorted(set(loaded) - _KNOWN_KEYS)
    if unknown:
        raise UserError(f"unknown config keys: {', '.join(unknown)}")
    archive_set = "archive" in loaded
    archive: Path | None = None
    if archive_set:
        raw_archive = loaded["archive"]
        if raw_archive is False:
            archive = None
        elif isinstance(raw_archive, str) and raw_archive.strip():
            archive = Path(raw_archive).expanduser()
        else:
            raise UserError("config archive must be a path or false")
    return FileConfig(
        output=_optional_path(loaded.get("output"), "output"),
        archive=archive,
        archive_set=archive_set,
        max_height=_optional_height(loaded.get("max_height")),
        sleep_seconds=_optional_sleep(loaded.get("sleep_seconds")),
    )


def resolve_settings(
    *,
    output: Path | None,
    archive: Path | None,
    no_archive: bool,
    max_height: int | None,
    sleep_seconds: float | None,
    environ: Mapping[str, str] | None = None,
    config_path: Path | None = None,
) -> Settings:
    """Merge the three configuration layers into one settings object."""
    if no_archive and archive is not None:
        raise UserError("pass only one of --archive and --no-archive")
    env = os.environ if environ is None else environ
    file_config = load_file_config(config_path or default_config_path(env))
    env_output = _env_path(env, "YDL_OUTPUT")
    env_archive = _env_path(env, "YDL_ARCHIVE")
    env_no_archive = _env_flag(env, "YDL_NO_ARCHIVE")
    if env_no_archive and env_archive is not None:
        raise UserError("set only one of YDL_ARCHIVE and YDL_NO_ARCHIVE")

    chosen_output = output or env_output or file_config.output or (Path.home() / "Movies" / "ydl")
    chosen_output = chosen_output.expanduser()
    chosen_archive = _choose_archive(
        output=chosen_output,
        cli_archive=archive,
        cli_no_archive=no_archive,
        env_archive=env_archive,
        env_no_archive=env_no_archive,
        file_config=file_config,
    )
    env_height = _env_height(env)
    if max_height is not None:
        raw_height = max_height
    elif env_height is not None:
        raw_height = env_height
    elif file_config.max_height is not None:
        raw_height = file_config.max_height
    else:
        raw_height = DEFAULT_HEIGHT
    chosen_height = validate_height(raw_height)
    chosen_sleep = _choose_sleep(sleep_seconds, env, file_config)
    return Settings(
        output_dir=chosen_output,
        archive=chosen_archive,
        max_height=chosen_height,
        sleep_seconds=chosen_sleep,
    )


def _choose_archive(
    *,
    output: Path,
    cli_archive: Path | None,
    cli_no_archive: bool,
    env_archive: Path | None,
    env_no_archive: bool,
    file_config: FileConfig,
) -> Path | None:
    if cli_no_archive:
        return None
    if cli_archive is not None:
        return cli_archive.expanduser()
    if env_no_archive:
        return None
    if env_archive is not None:
        return env_archive
    if file_config.archive_set:
        return file_config.archive
    return output / "archive.txt"


def _choose_sleep(
    cli_sleep: float | None,
    env: Mapping[str, str],
    file_config: FileConfig,
) -> float:
    if cli_sleep is not None:
        return _check_sleep(cli_sleep, "--sleep")
    raw = env.get("YDL_SLEEP")
    if raw is not None and raw != "":
        try:
            return _check_sleep(float(raw), "YDL_SLEEP")
        except ValueError as exc:
            raise UserError("YDL_SLEEP must be a number") from exc
    if file_config.sleep_seconds is not None:
        return file_config.sleep_seconds
    return _DEFAULT_SLEEP


def _optional_path(value: object, key: str) -> Path | None:
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise UserError(f"config {key} must be a path")
    return Path(value).expanduser()


def _optional_height(value: object) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        raise UserError("config max_height must be an integer")
    return validate_height(value)


def _optional_sleep(value: object) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise UserError("config sleep_seconds must be a number")
    return _check_sleep(float(value), "config sleep_seconds")


def _check_sleep(value: float, label: str) -> float:
    if value < 0:
        raise UserError(f"{label} must be zero or greater")
    return value


def _env_path(env: Mapping[str, str], key: str) -> Path | None:
    raw = env.get(key)
    if raw is None or raw.strip() == "":
        return None
    return Path(raw).expanduser()


def _env_flag(env: Mapping[str, str], key: str) -> bool:
    raw = env.get(key)
    if raw is None or raw == "":
        return False
    if raw == "1":
        return True
    raise UserError(f"{key} must be 1 when it is set")


def _env_height(env: Mapping[str, str]) -> int | None:
    raw = env.get("YDL_MAX_HEIGHT")
    if raw is None or raw == "":
        return None
    if not raw.isdigit():
        raise UserError("YDL_MAX_HEIGHT must be an integer")
    return validate_height(int(raw))
