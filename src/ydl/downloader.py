"""Drive yt-dlp in-process. Tests pass a fake client and never open a socket."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from ydl.doctor import require_download, require_metadata
from ydl.errors import DownloadError, PartialDownloadError, SecurityError, UserError
from ydl.logging_setup import redact
from ydl.options import (
    VIDEO_TEMPLATE,
    build_list_options,
    build_video_options,
    playlist_template,
    validate_height,
    validate_items,
)
from ydl.paths import assert_within_root, ensure_private_file, prepare_output, safe_component
from ydl.urls import VIDEO_ID_RE, parse_media_url

Factory = Callable[[dict[str, Any]], Any]


@dataclass(frozen=True)
class DownloadRequest:
    canonical_url: str
    mode: Literal["video", "playlist"]
    video_id: str | None
    playlist_id: str | None
    output_dir: Path
    archive: Path | None
    max_height: int
    sleep_seconds: float
    items: str | None
    limit: int | None
    audio: str | None
    subs: bool
    dry_run: bool
    cookiefile: Path | None
    check_dependencies: bool = True


@dataclass(frozen=True)
class DownloadReport:
    succeeded: int
    failed: int
    outputs: tuple[str, ...]
    failures: tuple[str, ...]
    planned: tuple[str, ...]


@dataclass(frozen=True)
class VideoDetails:
    video_id: str
    title: str | None
    channel: str | None
    upload_date: str | None
    duration: int | None
    license: str | None
    webpage_url: str | None
    availability: str | None


@dataclass(frozen=True)
class PlaylistEntry:
    index: int
    video_id: str
    title: str | None


@dataclass(frozen=True)
class PlaylistDetails:
    playlist_id: str
    title: str | None
    entries: tuple[PlaylistEntry, ...]


@dataclass(frozen=True)
class InfoResult:
    kind: Literal["video", "playlist"]
    video: VideoDetails | None = None
    playlist: PlaylistDetails | None = None


@dataclass(frozen=True)
class FormatRow:
    format_id: str
    ext: str | None
    resolution: str | None
    fps: float | None
    vcodec: str | None
    acodec: str | None
    filesize: int | None


@dataclass(frozen=True)
class _Item:
    index: int
    video_id: str
    title: str | None


def run_download(request: DownloadRequest, *, factory: Factory | None = None) -> DownloadReport:
    """Download one video, or each selected playlist item, into the output root."""
    _validate_request(request)
    output = _prepare(request)
    js_runtimes = _runtimes(request, need_ffmpeg=not request.dry_run)
    client_factory = factory or real_factory
    if request.mode == "video":
        return _download_video(request, output, js_runtimes, client_factory)
    return _download_playlist(request, output, js_runtimes, client_factory)


def run_info(request: DownloadRequest, *, factory: Factory | None = None) -> InfoResult:
    """Return metadata. Playlist listings stay flat and do not download media."""
    _validate_request(request)
    output = request.output_dir.expanduser()
    js_runtimes = _runtimes(request, need_ffmpeg=False)
    client_factory = factory or real_factory
    if request.mode == "playlist":
        details = _playlist_details(request, output, js_runtimes, client_factory)
        return InfoResult(kind="playlist", playlist=details)
    info = _extract_video(request, output, js_runtimes, client_factory)
    return InfoResult(kind="video", video=_video_details(info, request.canonical_url))


def run_formats(
    request: DownloadRequest, *, factory: Factory | None = None
) -> tuple[FormatRow, ...]:
    if request.mode != "video":
        raise UserError("formats lists one video. Pass the watch URL without --playlist.")
    _validate_request(request)
    output = request.output_dir.expanduser()
    js_runtimes = _runtimes(request, need_ffmpeg=False)
    info = _extract_video(request, output, js_runtimes, factory or real_factory)
    raw_formats = info.get("formats")
    if not isinstance(raw_formats, list) or not raw_formats:
        raise DownloadError("no formats were returned")
    return tuple(_format_row(item) for item in raw_formats if isinstance(item, dict))


def real_factory(params: Mapping[str, Any]) -> Any:
    """Open YoutubeDL with third-party plugins disabled."""
    disable_third_party_plugins()
    from yt_dlp import YoutubeDL

    return YoutubeDL(dict(params))


def disable_third_party_plugins() -> None:
    """Stop yt-dlp from importing plugins out of its default directories.

    YoutubeDL loads plugins on construction from ``yt_dlp.globals.plugin_dirs``.
    Clearing that list first keeps the process on the built-in YouTube extractors.
    """
    from yt_dlp.globals import all_plugins_loaded, plugin_dirs

    if all_plugins_loaded.value:
        if list(plugin_dirs.value):
            raise SecurityError(
                "yt-dlp plugins are already loaded. Start from a fresh process "
                "so third-party plugins stay disabled."
            )
        return
    plugin_dirs.value = []


def _download_video(
    request: DownloadRequest,
    output: Path,
    js_runtimes: dict[str, dict[str, str]],
    factory: Factory,
) -> DownloadReport:
    if request.video_id is None:
        raise UserError("URL has no video id")
    if request.dry_run:
        _extract_video(request, output, js_runtimes, factory)
        return DownloadReport(0, 0, (), (), (request.video_id,))
    seen: list[Path] = []
    options = build_video_options(
        output_dir=output,
        template=VIDEO_TEMPLATE,
        max_height=request.max_height,
        audio=request.audio,
        subs=request.subs,
        archive=request.archive,
        cookiefile=request.cookiefile,
        sleep_seconds=0,
        js_runtimes=js_runtimes,
        noplaylist=True,
        write_infojson=True,
    )
    options["progress_hooks"] = [_hook(output, seen)]
    options["postprocessor_hooks"] = [_hook(output, seen)]
    _run_client(factory, options, [request.canonical_url])
    return DownloadReport(1, 0, _unique_paths(seen), (), (request.video_id,))


def _download_playlist(
    request: DownloadRequest,
    output: Path,
    js_runtimes: dict[str, dict[str, str]],
    factory: Factory,
) -> DownloadReport:
    info = _extract_playlist(request, output, js_runtimes, factory)
    items, skipped = _select_entries(info.get("entries"), request.limit)
    planned = tuple(item.video_id for item in items)
    if request.dry_run:
        if not items:
            raise DownloadError("playlist has no entries")
        return DownloadReport(0, skipped, (), (), planned)
    if not items and skipped:
        raise DownloadError(f"playlist listing failed for {skipped} entries")
    if not items:
        raise DownloadError("playlist has no entries")
    raw_title = info.get("title")
    title = raw_title.strip() if isinstance(raw_title, str) else ""
    fallback = request.playlist_id or "playlist"
    folder = safe_component(title or fallback, fallback=fallback)
    outputs: list[str] = []
    failures: list[str] = []
    for item in items:
        seen: list[Path] = []
        options = build_video_options(
            output_dir=output,
            template=playlist_template(folder, item.index),
            max_height=request.max_height,
            audio=request.audio,
            subs=request.subs,
            archive=request.archive,
            cookiefile=request.cookiefile,
            sleep_seconds=request.sleep_seconds,
            js_runtimes=js_runtimes,
            noplaylist=True,
            write_infojson=True,
        )
        options["progress_hooks"] = [_hook(output, seen)]
        options["postprocessor_hooks"] = [_hook(output, seen)]
        watch = f"https://www.youtube.com/watch?v={item.video_id}"
        try:
            _run_client(factory, options, [watch])
        except UserError:
            raise
        except Exception as exc:
            failures.append(f"{item.video_id}: {redact(str(exc))}")
            continue
        outputs.extend(_unique_paths(seen))
    succeeded = len(items) - len(failures)
    if failures and succeeded:
        raise PartialDownloadError(
            f"{len(failures)} of {len(items)} items failed\n" + "\n".join(failures),
            outputs=tuple(outputs),
            succeeded=succeeded,
            failed=len(failures),
        )
    if failures:
        raise DownloadError(f"all {len(failures)} items failed\n" + "\n".join(failures))
    return DownloadReport(succeeded, skipped, tuple(outputs), (), planned)


def _playlist_details(
    request: DownloadRequest,
    output: Path,
    js_runtimes: dict[str, dict[str, str]],
    factory: Factory,
) -> PlaylistDetails:
    info = _extract_playlist(request, output, js_runtimes, factory)
    items, _skipped = _select_entries(info.get("entries"), request.limit)
    title = info.get("title")
    return PlaylistDetails(
        playlist_id=request.playlist_id or _text(info.get("id")) or "",
        title=title if isinstance(title, str) else None,
        entries=tuple(PlaylistEntry(item.index, item.video_id, item.title) for item in items),
    )


def _extract_playlist(
    request: DownloadRequest,
    output: Path,
    js_runtimes: dict[str, dict[str, str]],
    factory: Factory,
) -> dict[str, Any]:
    options = build_list_options(
        output_dir=output,
        items=request.items,
        js_runtimes=js_runtimes,
        cookiefile=request.cookiefile,
    )
    info = _extract(factory, options, request.canonical_url)
    if info.get("entries") is None and info.get("_type") not in {"playlist", "url"}:
        raise DownloadError("expected a playlist")
    return info


def _extract_video(
    request: DownloadRequest,
    output: Path,
    js_runtimes: dict[str, dict[str, str]],
    factory: Factory,
) -> dict[str, Any]:
    options = build_video_options(
        output_dir=output,
        template=VIDEO_TEMPLATE,
        max_height=request.max_height,
        audio=None,
        subs=False,
        archive=None,
        cookiefile=request.cookiefile,
        sleep_seconds=0,
        js_runtimes=js_runtimes,
        noplaylist=True,
        write_infojson=False,
    )
    info = _extract(factory, options, request.canonical_url)
    if info.get("entries") is not None or info.get("_type") == "playlist":
        raise DownloadError("expected one video and got a playlist")
    return info


def _extract(factory: Factory, options: dict[str, Any], url: str) -> dict[str, Any]:
    try:
        with factory(options) as client:
            info = client.extract_info(url, download=False)
    except UserError:
        raise
    except Exception as exc:
        raise DownloadError(redact(str(exc))) from exc
    if not isinstance(info, dict):
        raise DownloadError("no metadata returned")
    return info


def _run_client(factory: Factory, options: dict[str, Any], urls: list[str]) -> None:
    try:
        with factory(options) as client:
            client.download(urls)
    except UserError:
        raise
    except Exception as exc:
        raise DownloadError(redact(str(exc))) from exc


def _select_entries(entries: object, limit: int | None) -> tuple[tuple[_Item, ...], int]:
    if entries is None:
        raise DownloadError("playlist response did not include entries")
    if isinstance(entries, str | bytes) or not isinstance(entries, Iterable):
        raise DownloadError("playlist entries were not a list")
    selected: list[_Item] = []
    skipped = 0
    iterator = iter(entries)
    for position, entry in enumerate(iterator, start=1):
        if limit is not None and len(selected) >= limit:
            break
        video_id = _entry_video_id(entry)
        if video_id is None:
            skipped += 1
            continue
        title = entry.get("title") if isinstance(entry, dict) else None
        raw_index = entry.get("playlist_index") if isinstance(entry, dict) else None
        selected.append(
            _Item(
                index=_as_index(raw_index, position),
                video_id=video_id,
                title=title if isinstance(title, str) else None,
            )
        )
    return tuple(selected), skipped


def _entry_video_id(entry: object) -> str | None:
    if isinstance(entry, str):
        return _id_from_text(entry)
    if not isinstance(entry, dict):
        return None
    raw_id = entry.get("id")
    if isinstance(raw_id, str) and VIDEO_ID_RE.fullmatch(raw_id):
        return raw_id
    for key in ("url", "webpage_url"):
        raw_url = entry.get(key)
        if isinstance(raw_url, str):
            found = _id_from_text(raw_url)
            if found is not None:
                return found
    return None


def _id_from_text(value: str) -> str | None:
    if VIDEO_ID_RE.fullmatch(value):
        return value
    try:
        target = parse_media_url(value)
    except UserError:
        return None
    return target.video_id


def _as_index(value: object, fallback: int) -> int:
    if isinstance(value, int) and not isinstance(value, bool) and value > 0:
        return value
    if isinstance(value, str) and value.isdigit() and int(value) > 0:
        return int(value)
    return fallback


def _hook(root: Path, seen: list[Path]) -> Callable[[Mapping[str, Any]], None]:
    def remember(status: Mapping[str, Any]) -> None:
        if status.get("status") != "finished":
            return
        filename = status.get("filename")
        if not isinstance(filename, str) or not filename:
            info = status.get("info_dict")
            if isinstance(info, dict):
                raw = info.get("filepath")
                filename = raw if isinstance(raw, str) else None
        if not isinstance(filename, str) or not filename:
            return
        seen.append(assert_within_root(root, Path(filename)))

    return remember


def _unique_paths(paths: list[Path]) -> tuple[str, ...]:
    ordered: list[str] = []
    for path in paths:
        text = str(path)
        if text not in ordered:
            ordered.append(text)
    return tuple(ordered)


def _video_details(info: Mapping[str, Any], fallback_url: str) -> VideoDetails:
    video_id = _text(info.get("id")) or ""
    channel = _text(info.get("channel")) or _text(info.get("uploader"))
    duration = info.get("duration")
    whole_seconds: int | None
    if isinstance(duration, bool) or not isinstance(duration, int | float):
        whole_seconds = None
    else:
        whole_seconds = int(duration)
    return VideoDetails(
        video_id=video_id,
        title=_text(info.get("title")),
        channel=channel,
        upload_date=_text(info.get("upload_date")),
        duration=whole_seconds,
        license=_text(info.get("license")),
        webpage_url=_text(info.get("webpage_url")) or fallback_url,
        availability=_text(info.get("availability")),
    )


def _format_row(item: Mapping[str, Any]) -> FormatRow:
    height = item.get("height")
    resolution = _text(item.get("resolution"))
    if resolution is None and isinstance(height, int) and not isinstance(height, bool):
        resolution = f"{height}p"
    filesize = item.get("filesize")
    if not isinstance(filesize, int) or isinstance(filesize, bool):
        approx = item.get("filesize_approx")
        filesize = approx if isinstance(approx, int) and not isinstance(approx, bool) else None
    fps = item.get("fps")
    return FormatRow(
        format_id=_text(item.get("format_id")) or "?",
        ext=_text(item.get("ext")),
        resolution=resolution,
        fps=float(fps) if isinstance(fps, int | float) and not isinstance(fps, bool) else None,
        vcodec=_text(item.get("vcodec")),
        acodec=_text(item.get("acodec")),
        filesize=filesize if isinstance(filesize, int) else None,
    )


def _text(value: object) -> str | None:
    if isinstance(value, str) and value:
        return value
    return None


def _validate_request(request: DownloadRequest) -> None:
    validate_height(request.max_height)
    if request.sleep_seconds < 0:
        raise UserError("--sleep must be zero or greater")
    if request.limit is not None and (isinstance(request.limit, bool) or request.limit < 1):
        raise UserError("--limit must be a positive integer")
    if request.mode != "playlist" and request.limit is not None:
        raise UserError("--limit applies to playlists")
    if request.mode != "playlist" and request.items is not None:
        raise UserError("--items applies to playlists")
    if request.items is not None:
        validate_items(request.items)
    if request.audio is not None:
        from ydl.options import AUDIO_FORMATS

        if request.audio not in AUDIO_FORMATS:
            raise UserError("audio format is not supported")
    if request.cookiefile is not None:
        ensure_private_file(request.cookiefile)


def _prepare(request: DownloadRequest) -> Path:
    output = request.output_dir.expanduser()
    if request.dry_run:
        if output.exists() and not output.is_dir():
            raise UserError(f"output path is not a directory: {output}")
        return output
    root = prepare_output(output)
    if request.archive is not None:
        request.archive.parent.mkdir(parents=True, exist_ok=True)
    return root


def _runtimes(request: DownloadRequest, *, need_ffmpeg: bool) -> dict[str, dict[str, str]]:
    if not request.check_dependencies:
        return {"deno": {}}
    if need_ffmpeg:
        return require_download()
    return require_metadata()
