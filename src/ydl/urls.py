"""Classify YouTube URLs and choose video or playlist mode.

A watch URL that also carries ``list=`` downloads the video unless the
caller opts into the playlist. That is the opposite of yt-dlp's default.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal
from urllib.parse import parse_qs, urlparse

from ydl.errors import UserError

Kind = Literal["video", "playlist", "video_with_playlist"]
Mode = Literal["video", "playlist"]

ALLOWED_HOSTS = frozenset(
    {
        "youtube.com",
        "www.youtube.com",
        "m.youtube.com",
        "music.youtube.com",
        "youtube-nocookie.com",
        "www.youtube-nocookie.com",
        "youtu.be",
    }
)

# Same shape yt-dlp uses for YouTube playlist ids.
PLAYLIST_ID_RE = re.compile(
    r"(?:(?:PL|LL|EC|UU|FL|RD|UL|TL|PU|OLAK5uy_)[0-9A-Za-z_-]{10,}|RDMM|WL|LL|LM)\Z"
)
VIDEO_ID_RE = re.compile(r"[0-9A-Za-z_-]{11}\Z")
_PATH_VIDEO = frozenset({"shorts", "embed", "live", "v"})
_MAX_URL_LENGTH = 2048


@dataclass(frozen=True)
class MediaTarget:
    """Identifiers found in one accepted URL."""

    video_id: str | None
    playlist_id: str | None
    kind: Kind


@dataclass(frozen=True)
class ResolvedMedia:
    """The download mode and the canonical URL passed to yt-dlp."""

    target: MediaTarget
    mode: Mode
    canonical_url: str
    hint: str | None


def parse_media_url(value: str) -> MediaTarget:
    """Accept a YouTube watch, short, or playlist URL and reject everything else."""
    raw = value.strip()
    if not raw or len(raw) > _MAX_URL_LENGTH or any(char in raw for char in "\r\n\t "):
        raise UserError("URL is empty, too long, or contains whitespace")
    parsed = urlparse(raw)
    if parsed.scheme != "https":
        raise UserError("URL must use https")
    if parsed.username is not None or parsed.password is not None:
        raise UserError("URLs with credentials are not allowed")
    if parsed.port not in (None, 443):
        raise UserError("URL must use the default HTTPS port")
    host = (parsed.hostname or "").rstrip(".").lower()
    if host not in ALLOWED_HOSTS:
        raise UserError(f"host is not allowed: {host or '(missing)'}")
    path_video = _video_id_from_path(host, parsed.path)
    query_video, playlist_id = _ids_from_query(parsed.query)
    video_id = _one_video_id(path_video, query_video)
    if video_id is None and playlist_id is None:
        raise UserError("URL has neither a video id nor a playlist id")
    if video_id is not None and playlist_id is not None:
        kind: Kind = "video_with_playlist"
    elif playlist_id is not None:
        kind = "playlist"
    else:
        kind = "video"
    return MediaTarget(video_id=video_id, playlist_id=playlist_id, kind=kind)


def resolve_download(target: MediaTarget, *, playlist: bool) -> ResolvedMedia:
    """Choose video or playlist mode and build a tracking-free canonical URL."""
    if target.kind == "video" and playlist:
        raise UserError("URL has no playlist id. Remove --playlist.")
    if target.kind == "playlist" or playlist:
        if target.playlist_id is None:
            raise UserError("URL has no playlist id. Remove --playlist.")
        return ResolvedMedia(
            target=target,
            mode="playlist",
            canonical_url=f"https://www.youtube.com/playlist?list={target.playlist_id}",
            hint=None,
        )
    if target.video_id is None:
        raise UserError("URL has no video id")
    hint = None
    if target.kind == "video_with_playlist":
        hint = (
            f"playlist {target.playlist_id} is attached; downloading video {target.video_id} only. "
            "Pass --playlist to download the list."
        )
    return ResolvedMedia(
        target=target,
        mode="video",
        canonical_url=f"https://www.youtube.com/watch?v={target.video_id}",
        hint=hint,
    )


def _ids_from_query(query: str) -> tuple[str | None, str | None]:
    parsed = parse_qs(query, keep_blank_values=False, strict_parsing=False)
    video_values = parsed.get("v", [])
    playlist_values = parsed.get("list", [])
    if len(video_values) > 1:
        raise UserError("URL contains more than one video id")
    if len(playlist_values) > 1:
        raise UserError("URL contains more than one playlist id")
    video_id = video_values[0] if video_values else None
    playlist_id = playlist_values[0] if playlist_values else None
    if video_id is not None and VIDEO_ID_RE.fullmatch(video_id) is None:
        raise UserError("video id is invalid")
    if playlist_id is not None and PLAYLIST_ID_RE.fullmatch(playlist_id) is None:
        raise UserError("playlist id is invalid")
    return video_id, playlist_id


def _video_id_from_path(host: str, path: str) -> str | None:
    parts = [part for part in path.split("/") if part]
    if host == "youtu.be":
        if len(parts) == 1 and VIDEO_ID_RE.fullmatch(parts[0]):
            return parts[0]
        if parts:
            raise UserError("youtu.be URL must be a single video id")
        return None
    if not parts:
        return None
    if parts[0] in _PATH_VIDEO:
        if len(parts) < 2 or VIDEO_ID_RE.fullmatch(parts[1]) is None:
            raise UserError(f"/{parts[0]}/ URL is missing a video id")
        return parts[1]
    if parts[0] not in {"watch", "playlist"}:
        raise UserError(f"path is not a video or playlist: /{parts[0]}")
    return None


def _one_video_id(path_video: str | None, query_video: str | None) -> str | None:
    if path_video is not None and query_video is not None and path_video != query_video:
        raise UserError("path and query name different videos")
    return path_video or query_video
