"""Argument parsing and exit codes for the ydl command."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Never

import ydl.downloader as downloader
from ydl import __version__
from ydl.command import CommandDiagnosis, diagnose, source_checkout
from ydl.config import resolve_settings
from ydl.doctor import collect_report, format_report
from ydl.downloader import DownloadRequest, FormatRow, InfoResult
from ydl.errors import DependencyError, DownloadError, PartialDownloadError, UserError
from ydl.urls import parse_media_url, resolve_download


class Parser(argparse.ArgumentParser):
    def error(self, message: str) -> Never:
        self.print_usage(sys.stderr)
        raise UserError(message)


def build_parser() -> argparse.ArgumentParser:
    parser = Parser(
        prog="ydl",
        description="Download YouTube media you have the rights to keep into a local directory.",
    )
    parser.add_argument("--version", action="version", version=f"ydl {__version__}")
    commands = parser.add_subparsers(dest="command", required=True, parser_class=Parser)

    download = commands.add_parser(
        "download",
        help="Download one video, or a playlist when you pass --playlist.",
        description=(
            "A watch URL that also has a list id downloads that video only. "
            "Pass --playlist to download the playlist."
        ),
    )
    _add_url(download)
    _add_selection(download)
    _add_output(download)
    download.add_argument("--audio", choices=sorted(("mp3", "m4a", "opus", "flac")))
    download.add_argument("--subs", action="store_true", help="Embed English subtitles.")
    download.add_argument(
        "--dry-run", action="store_true", help="Resolve metadata without writing media."
    )
    download.add_argument("--cookies", type=Path, help="Netscape cookie file, mode 0600.")
    download.set_defaults(handler=_cmd_download)

    info = commands.add_parser("info", help="Print metadata without writing media.")
    _add_url(info)
    _add_selection(info)
    _add_output(info)
    info.add_argument("--cookies", type=Path)
    info.set_defaults(handler=_cmd_info)

    formats = commands.add_parser("formats", help="List formats for one video.")
    _add_url(formats)
    formats.add_argument("--cookies", type=Path)
    formats.set_defaults(handler=_cmd_formats)

    doctor = commands.add_parser(
        "doctor",
        help="Check Python, yt-dlp, ffmpeg, a JS runtime, and the ydl command.",
    )
    doctor.set_defaults(handler=_cmd_doctor)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
        return int(args.handler(args))
    except SystemExit as exc:
        code = exc.code
        if code is None:
            return 0
        return code if isinstance(code, int) else 1
    except PartialDownloadError as exc:
        for path in exc.outputs:
            print(path)
        print(f"error: {exc}", file=sys.stderr)
        return 4
    except DownloadError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 3
    except DependencyError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except UserError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


def _cmd_download(args: argparse.Namespace) -> int:
    request = _request(args, dry_run=bool(args.dry_run), audio=args.audio, subs=bool(args.subs))
    report = downloader.run_download(request)
    for path in report.outputs:
        print(path)
    if report.succeeded and not report.outputs:
        print("finished: nothing new written", file=sys.stderr)
    return 0


def _cmd_info(args: argparse.Namespace) -> int:
    request = _request(args, dry_run=True, audio=None, subs=False)
    result = downloader.run_info(request)
    print(_format_info(result))
    return 0


def _cmd_formats(args: argparse.Namespace) -> int:
    request = _request(args, dry_run=True, audio=None, subs=False, playlist=False)
    rows = downloader.run_formats(request)
    print(_format_formats(rows))
    return 0


def _cmd_doctor(_args: argparse.Namespace) -> int:
    report = collect_report()
    print(format_report(report))
    print(f"command: {_command_diagnosis().message}")
    return 2 if report.download_missing() else 0


def _command_diagnosis() -> CommandDiagnosis:
    try:
        root: Path | None = source_checkout()
    except UserError:
        root = None
    return diagnose(os.environ.get("PATH", ""), project_root=root)


def _request(
    args: argparse.Namespace,
    *,
    dry_run: bool,
    audio: str | None,
    subs: bool,
    playlist: bool | None = None,
) -> DownloadRequest:
    want_playlist = bool(args.playlist) if playlist is None else playlist
    resolved = resolve_download(parse_media_url(args.url), playlist=want_playlist)
    if resolved.hint:
        print(resolved.hint, file=sys.stderr)
    settings = resolve_settings(
        output=getattr(args, "output", None),
        archive=getattr(args, "archive", None),
        no_archive=bool(getattr(args, "no_archive", False)),
        max_height=getattr(args, "max_height", None),
        sleep_seconds=getattr(args, "sleep", None),
    )
    items = getattr(args, "items", None)
    limit = getattr(args, "limit", None)
    return DownloadRequest(
        canonical_url=resolved.canonical_url,
        mode=resolved.mode,
        video_id=resolved.target.video_id,
        playlist_id=resolved.target.playlist_id,
        output_dir=settings.output_dir,
        archive=None if dry_run else settings.archive,
        max_height=settings.max_height,
        sleep_seconds=settings.sleep_seconds,
        items=items,
        limit=limit,
        audio=audio,
        subs=subs,
        dry_run=dry_run,
        cookiefile=getattr(args, "cookies", None),
    )


def _format_info(result: InfoResult) -> str:
    if result.kind == "video" and result.video is not None:
        video = result.video
        rows = [
            ("id", video.video_id),
            ("title", video.title),
            ("channel", video.channel),
            ("upload_date", video.upload_date),
            ("duration", None if video.duration is None else str(video.duration)),
            ("license", video.license),
            ("webpage_url", video.webpage_url),
            ("availability", video.availability),
        ]
        return "\n".join(f"{key}: {value}" for key, value in rows if value)
    playlist = result.playlist
    if playlist is None:
        return ""
    lines = [f"playlist_id: {playlist.playlist_id}"]
    if playlist.title:
        lines.append(f"title: {playlist.title}")
    lines.append(f"count: {len(playlist.entries)}")
    for entry in playlist.entries:
        title = f"  {entry.title}" if entry.title else ""
        lines.append(f"{entry.index:03d}  {entry.video_id}{title}")
    return "\n".join(lines)


def _format_formats(rows: tuple[FormatRow, ...]) -> str:
    header = (
        f"{'id':<8} {'ext':<6} {'resolution':<12} {'fps':<6} {'vcodec':<12} {'acodec':<12} size"
    )
    lines = [header]
    for row in rows:
        fps = "" if row.fps is None else f"{row.fps:g}"
        size = "" if row.filesize is None else str(row.filesize)
        lines.append(
            f"{row.format_id:<8} {(row.ext or ''):<6} {(row.resolution or ''):<12} "
            f"{fps:<6} {(row.vcodec or ''):<12} {(row.acodec or ''):<12} {size}"
        )
    return "\n".join(lines)


def _add_url(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("url")


def _add_selection(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--playlist",
        action="store_true",
        help="Download the playlist instead of one video.",
    )
    parser.add_argument("--items", help="Playlist item spec, for example 1:5 or 1,3,5.")
    parser.add_argument("--limit", type=int, help="Stop after this many playlist items.")


def _add_output(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--output", type=Path, help="Directory for saved files.")
    parser.add_argument(
        "--archive",
        type=Path,
        help="Download archive. Defaults to archive.txt in the output directory.",
    )
    parser.add_argument(
        "--no-archive",
        action="store_true",
        help="Do not read or write a download archive.",
    )
    parser.add_argument("--max-height", type=int, help="Maximum video height. Default 1080.")
    parser.add_argument(
        "--sleep",
        type=float,
        help="Seconds to sleep before each playlist item. Default 1.",
    )
