import pytest

from ydl.errors import UserError
from ydl.urls import parse_media_url, resolve_download

EXAMPLE = "https://www.youtube.com/watch?v=Nc6KKSv_Ljc&list=PLacuG5pysFbDQU8kKxbUh4K5c1iL5_k7k"
VIDEO = "Nc6KKSv_Ljc"
PLAYLIST = "PLacuG5pysFbDQU8kKxbUh4K5c1iL5_k7k"


def test_example_url_defaults_to_the_video() -> None:
    resolved = resolve_download(parse_media_url(EXAMPLE), playlist=False)
    assert resolved.mode == "video"
    assert resolved.target.video_id == VIDEO
    assert resolved.target.playlist_id == PLAYLIST
    assert resolved.target.kind == "video_with_playlist"
    assert resolved.canonical_url == f"https://www.youtube.com/watch?v={VIDEO}"
    assert resolved.hint is not None
    assert PLAYLIST in resolved.hint
    assert "--playlist" in resolved.hint


def test_example_url_playlist_flag_drops_the_video() -> None:
    resolved = resolve_download(parse_media_url(EXAMPLE), playlist=True)
    assert resolved.mode == "playlist"
    assert resolved.canonical_url == f"https://www.youtube.com/playlist?list={PLAYLIST}"
    assert resolved.hint is None


@pytest.mark.parametrize(
    ("url", "video", "playlist", "kind"),
    [
        ("https://youtu.be/Nc6KKSv_Ljc", VIDEO, None, "video"),
        (f"https://youtu.be/{VIDEO}?list={PLAYLIST}", VIDEO, PLAYLIST, "video_with_playlist"),
        (f"https://www.youtube.com/shorts/{VIDEO}", VIDEO, None, "video"),
        (f"https://www.youtube.com/embed/{VIDEO}", VIDEO, None, "video"),
        (f"https://www.youtube.com/live/{VIDEO}", VIDEO, None, "video"),
        (f"https://music.youtube.com/watch?v={VIDEO}", VIDEO, None, "video"),
        (f"https://www.youtube.com/playlist?list={PLAYLIST}", None, PLAYLIST, "playlist"),
        ("https://www.youtube.com/playlist?list=WL", None, "WL", "playlist"),
        ("https://www.youtube-nocookie.com/embed/Nc6KKSv_Ljc", VIDEO, None, "video"),
    ],
)
def test_accepted_urls(url: str, video: str | None, playlist: str | None, kind: str) -> None:
    target = parse_media_url(url)
    assert target.video_id == video
    assert target.playlist_id == playlist
    assert target.kind == kind


def test_playlist_only_url_does_not_require_the_flag() -> None:
    resolved = resolve_download(
        parse_media_url(f"https://www.youtube.com/playlist?list={PLAYLIST}"),
        playlist=False,
    )
    assert resolved.mode == "playlist"


def test_playlist_flag_on_a_plain_video_is_an_error() -> None:
    with pytest.raises(UserError, match="no playlist"):
        resolve_download(parse_media_url(f"https://www.youtube.com/watch?v={VIDEO}"), playlist=True)


@pytest.mark.parametrize(
    "url",
    [
        "https://example.com/watch?v=Nc6KKSv_Ljc",
        "https://www.youtube.com.evil.com/watch?v=Nc6KKSv_Ljc",
        "https://evil.youtube.com.evil.com/watch?v=Nc6KKSv_Ljc",
        "https://user:pass@www.youtube.com/watch?v=Nc6KKSv_Ljc",
        "https://www.youtube.com:8443/watch?v=Nc6KKSv_Ljc",
        "http://www.youtube.com/watch?v=Nc6KKSv_Ljc",
        "file:///etc/passwd",
        "javascript:alert(1)",
        "https://www.youtube.com/results?search_query=kittens",
        "https://www.youtube.com/watch?v=short",
        "https://www.youtube.com/watch?v=../../../../etc",
        "https://www.youtube.com/feed/library",
        "https://youtu.be/Nc6KKSv_Ljc/extra",
        f"https://www.youtube.com/shorts/{VIDEO}?v=aaaaaaaaaaa",
        "Nc6KKSv_Ljc",
        "",
    ],
)
def test_rejected_urls(url: str) -> None:
    with pytest.raises(UserError):
        parse_media_url(url)
