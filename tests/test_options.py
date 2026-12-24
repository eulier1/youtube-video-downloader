from pathlib import Path

import pytest

from ydl.errors import UserError
from ydl.options import (
    ALLOWED_EXTRACTORS,
    build_list_options,
    build_video_options,
    format_selector,
    validate_height,
    validate_items,
)


def _video(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "output_dir": Path("/library"),
        "template": "%(title)s [%(id)s].%(ext)s",
        "max_height": 1080,
        "audio": None,
        "subs": False,
        "archive": None,
        "cookiefile": None,
        "sleep_seconds": 0,
        "js_runtimes": {"deno": {}},
        "noplaylist": True,
        "write_infojson": True,
    }
    base.update(overrides)
    return build_video_options(**base)  # type: ignore[arg-type]


def test_default_format_caps_height_and_prefers_mp4() -> None:
    opts = _video()
    assert opts["format"] == format_selector(1080, audio=None)
    assert "height<=1080" in str(opts["format"])
    assert opts["merge_output_format"] == "mp4"
    assert opts["noplaylist"] is True
    assert opts["allowed_extractors"] == list(ALLOWED_EXTRACTORS)
    assert opts["remote_components"] == []
    assert "nocheckcertificate" not in opts
    assert opts["concurrent_fragment_downloads"] == 1
    assert "sleep_interval" not in opts


def test_audio_and_subs_options() -> None:
    opts = _video(audio="mp3", subs=True, sleep_seconds=1.5, archive=Path("/library/archive.txt"))
    assert opts["format"] == "ba/b"
    assert "merge_output_format" not in opts
    assert opts["postprocessors"] == [
        {"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "0"}
    ]
    assert opts["embedsubs"] is True
    assert opts["sleep_interval"] == 1.5
    assert opts["download_archive"] == "/library/archive.txt"


def test_height_is_a_checked_integer() -> None:
    with pytest.raises(UserError):
        validate_height(True)  # type: ignore[arg-type]
    with pytest.raises(UserError):
        validate_height(0)
    with pytest.raises(UserError):
        validate_height(4321)
    assert "height<=720" in format_selector(720, audio=None)
    assert "720" not in format_selector(1080, audio=None)


def test_playlist_items_spec() -> None:
    opts = build_list_options(
        output_dir=Path("/library"),
        items="1:5",
        js_runtimes={"deno": {}},
        cookiefile=Path("/secret/cookies.txt"),
    )
    assert opts["playlist_items"] == "1:5"
    assert opts["extract_flat"] == "in_playlist"
    assert opts["skip_download"] is True
    assert opts["noplaylist"] is False
    assert opts["cookiefile"] == "/secret/cookies.txt"
    assert validate_items("1,3,5") == "1,3,5"
    assert validate_items("-5::2") == "-5::2"
    with pytest.raises(UserError):
        validate_items("1;rm")
    with pytest.raises(UserError):
        validate_items(":")
