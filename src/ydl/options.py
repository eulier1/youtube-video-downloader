"""Build the yt-dlp options dict. Callers do not get a shell."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from ydl.errors import SecurityError, UserError
from ydl.logging_setup import RedactingLogger

# fullmatch names from yt-dlp's YouTube extractors. ``youtube`` alone does
# not match ``youtube:tab`` because YoutubeDL compiles these as regexes.
ALLOWED_EXTRACTORS: tuple[str, ...] = ("youtube", "youtube:tab", "youtube:playlist")
AUDIO_FORMATS = frozenset({"mp3", "m4a", "opus", "flac"})
DEFAULT_HEIGHT = 1080
MAX_HEIGHT = 4320
VIDEO_TEMPLATE = "%(upload_date)s - %(title)s [%(id)s].%(ext)s"
_ITEMS = re.compile(r"[0-9:,\-]+\Z")
_SAFE_FOLDER = re.compile(r"[A-Za-z0-9._ -]+\Z")


def validate_height(value: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= MAX_HEIGHT:
        raise UserError(f"--max-height must be an integer from 1 to {MAX_HEIGHT}")
    return value


def validate_items(spec: str) -> str:
    text = spec.strip()
    if not text or _ITEMS.fullmatch(text) is None or not any(char.isdigit() for char in text):
        raise UserError("playlist items must be a spec such as 1:5 or 1,3,5")
    return text


def playlist_template(folder: str, index: int) -> str:
    if _SAFE_FOLDER.fullmatch(folder) is None or folder in {".", ".."}:
        raise SecurityError("playlist folder name is not safe")
    if index < 1 or index > 100_000:
        raise UserError("playlist index is out of range")
    return f"{folder}/{index:03d} - %(title)s [%(id)s].%(ext)s"


def format_selector(max_height: int, *, audio: str | None) -> str:
    height = validate_height(max_height)
    if audio is not None:
        if audio not in AUDIO_FORMATS:
            raise UserError(f"audio format must be one of: {', '.join(sorted(AUDIO_FORMATS))}")
        return "ba/b"
    return f"bv*[height<={height}][ext=mp4]+ba[ext=m4a]/b[ext=mp4]/bv*[height<={height}]+ba/b"


def build_video_options(
    *,
    output_dir: Path,
    template: str,
    max_height: int,
    audio: str | None,
    subs: bool,
    archive: Path | None,
    cookiefile: Path | None,
    sleep_seconds: float,
    js_runtimes: dict[str, dict[str, str]],
    noplaylist: bool,
    write_infojson: bool,
) -> dict[str, Any]:
    """Options for one video. The format string only interpolates a checked integer."""
    opts: dict[str, Any] = _common(
        output_dir=output_dir,
        template=template,
        js_runtimes=js_runtimes,
        write_infojson=write_infojson,
    )
    opts["format"] = format_selector(max_height, audio=audio)
    opts["noplaylist"] = noplaylist
    if audio is None:
        opts["merge_output_format"] = "mp4"
    else:
        opts["postprocessors"] = [
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": audio,
                "preferredquality": "0",
            }
        ]
    if subs:
        opts["writesubtitles"] = True
        opts["writeautomaticsub"] = True
        opts["subtitleslangs"] = ["en.*", "en"]
        opts["embedsubs"] = True
    if archive is not None:
        opts["download_archive"] = str(archive)
    if cookiefile is not None:
        opts["cookiefile"] = str(cookiefile)
    if sleep_seconds > 0:
        opts["sleep_interval"] = sleep_seconds
    return opts


def build_list_options(
    *,
    output_dir: Path,
    items: str | None,
    js_runtimes: dict[str, dict[str, str]],
    cookiefile: Path | None,
) -> dict[str, Any]:
    """Flat playlist listing. This dict never selects a media format to save."""
    opts = _common(
        output_dir=output_dir,
        template="%(id)s.%(ext)s",
        js_runtimes=js_runtimes,
        write_infojson=False,
    )
    opts["extract_flat"] = "in_playlist"
    opts["skip_download"] = True
    opts["noplaylist"] = False
    if items is not None:
        opts["playlist_items"] = validate_items(items)
    if cookiefile is not None:
        opts["cookiefile"] = str(cookiefile)
    return opts


def _common(
    *,
    output_dir: Path,
    template: str,
    js_runtimes: dict[str, dict[str, str]],
    write_infojson: bool,
) -> dict[str, Any]:
    root = str(output_dir)
    return {
        "paths": {"home": root, "temp": str(output_dir / ".tmp")},
        "outtmpl": template,
        "restrictfilenames": True,
        "windowsfilenames": True,
        "trim_file_name": 180,
        "continuedl": True,
        "overwrites": False,
        "ignoreerrors": False,
        "retries": 3,
        "fragment_retries": 3,
        "concurrent_fragment_downloads": 1,
        "allowed_extractors": list(ALLOWED_EXTRACTORS),
        "js_runtimes": js_runtimes,
        "remote_components": [],
        "cachedir": False,
        "noprogress": True,
        "quiet": True,
        "no_warnings": False,
        "no_color": True,
        "writeinfojson": write_infojson,
        "logger": RedactingLogger(),
    }
