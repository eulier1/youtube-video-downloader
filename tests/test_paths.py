from pathlib import Path

import pytest

from ydl.errors import SecurityError, UserError
from ydl.paths import assert_within_root, ensure_private_file, prepare_output, safe_component


def test_finished_file_must_stay_inside_the_root(tmp_path: Path) -> None:
    root = prepare_output(tmp_path / "library")
    inside = assert_within_root(root, root / "20200101 - Title [Nc6KKSv_Ljc].mp4")
    assert inside.is_relative_to(root)

    outside = tmp_path / "escaped.mp4"
    outside.write_bytes(b"keep")
    with pytest.raises(SecurityError, match="outside"):
        assert_within_root(root, outside)
    assert outside.read_bytes() == b"keep"

    with pytest.raises(SecurityError):
        assert_within_root(root, root / ".." / "escaped.mp4")


def test_safe_component_strips_path_separators() -> None:
    name = safe_component("../../etc/passwd", fallback="playlist")
    assert name not in {".", ".."}
    assert "/" not in name and "\\" not in name
    assert safe_component("   ", fallback="playlist") == "playlist"
    assert safe_component("..", fallback="playlist") == "playlist"
    cleaned = safe_component("a/b\\c%name", fallback="playlist")
    assert "/" not in cleaned and "\\" not in cleaned and "%" not in cleaned


def test_cookie_file_must_be_private(tmp_path: Path) -> None:
    cookies = tmp_path / "cookies.txt"
    cookies.write_text("not-a-real-cookie\n", encoding="utf-8")
    cookies.chmod(0o644)
    with pytest.raises(UserError, match="0600"):
        ensure_private_file(cookies)
    cookies.chmod(0o600)
    ensure_private_file(cookies)
    cookies.chmod(0o400)
    ensure_private_file(cookies)

    link = tmp_path / "link"
    link.symlink_to(cookies)
    with pytest.raises(UserError, match="symlink"):
        ensure_private_file(link)


def test_missing_cookie_file(tmp_path: Path) -> None:
    with pytest.raises(UserError, match="not found"):
        ensure_private_file(tmp_path / "missing.txt")
