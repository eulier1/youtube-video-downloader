from pathlib import Path
from typing import Self

import pytest

from ydl.downloader import DownloadRequest, run_download, run_formats, run_info
from ydl.errors import DownloadError, PartialDownloadError, SecurityError, UserError

VIDEO = "Nc6KKSv_Ljc"
SECOND = "aaaaaaaaaaa"
THIRD = "bbbbbbbbbbb"
PLAYLIST = "PLacuG5pysFbDQU8kKxbUh4K5c1iL5_k7k"


class Script:
    def __init__(self, outside: Path) -> None:
        self.outside = outside
        self.downloads: list[str] = []
        self.created: list[FakeYDL] = []
        self.fail: set[str] = set()
        self.escape: set[str] = set()
        self.entries = [
            {"id": VIDEO, "title": "One", "playlist_index": 1},
            {"id": SECOND, "title": "Two", "playlist_index": 2},
            {"id": THIRD, "title": "Three / ../x", "playlist_index": 3},
        ]

    def extract(self, url: str, _params: dict[str, object]) -> dict[str, object]:
        if "playlist?list=" in url:
            return {
                "_type": "playlist",
                "id": PLAYLIST,
                "title": "Demo playlist",
                "entries": list(self.entries),
            }
        video_id = url.split("v=", 1)[-1]
        return {
            "id": video_id,
            "title": "Demo title",
            "channel": "Demo channel",
            "upload_date": "20200101",
            "duration": 12,
            "license": "Creative Commons Attribution license (reuse allowed)",
            "webpage_url": url,
            "availability": "public",
            "formats": [
                {
                    "format_id": "18",
                    "ext": "mp4",
                    "resolution": "640x360",
                    "height": 360,
                    "fps": 30,
                    "vcodec": "avc1",
                    "acodec": "mp4a",
                    "filesize": 1000,
                }
            ],
        }

    def action(self, url: str) -> str:
        video_id = url.split("v=", 1)[-1]
        if video_id in self.escape:
            return "escape"
        if video_id in self.fail:
            return "fail"
        return "ok"


class FakeYDL:
    def __init__(self, params: dict[str, object], script: Script) -> None:
        self.params = params
        self.script = script
        script.created.append(self)

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_args: object) -> bool:
        return False

    def extract_info(self, url: str, download: bool = False) -> dict[str, object]:
        assert download is False
        return self.script.extract(url, self.params)

    def download(self, urls: list[str]) -> None:
        self.script.downloads.extend(urls)
        for url in urls:
            action = self.script.action(url)
            if action == "fail":
                raise RuntimeError("simulated failure")
            if action == "escape":
                filename = str(self.script.outside)
            else:
                video_id = url.split("v=", 1)[-1]
                root = Path(str(self.params["paths"]["home"]))  # type: ignore[index]
                filename = str(root / f"{video_id}.mp4")
            for hook in self.params.get("progress_hooks", []):  # type: ignore[union-attr]
                hook({"status": "finished", "filename": filename})


def _factory(script: Script):
    def factory(params: dict[str, object]) -> FakeYDL:
        return FakeYDL(params, script)

    return factory


def _request(tmp_path: Path, **overrides: object) -> DownloadRequest:
    base = {
        "canonical_url": f"https://www.youtube.com/watch?v={VIDEO}",
        "mode": "video",
        "video_id": VIDEO,
        "playlist_id": None,
        "output_dir": tmp_path / "library",
        "archive": None,
        "max_height": 1080,
        "sleep_seconds": 1,
        "items": None,
        "limit": None,
        "audio": None,
        "subs": False,
        "dry_run": False,
        "cookiefile": None,
        "check_dependencies": False,
    }
    base.update(overrides)
    return DownloadRequest(**base)  # type: ignore[arg-type]


def test_single_video_uses_the_canonical_watch_url(tmp_path: Path) -> None:
    script = Script(tmp_path / "escaped.mp4")
    report = run_download(_request(tmp_path), factory=_factory(script))
    assert script.downloads == [f"https://www.youtube.com/watch?v={VIDEO}"]
    assert report.outputs == (str((tmp_path / "library").resolve() / f"{VIDEO}.mp4"),)
    assert report.succeeded == 1
    options = script.created[0].params
    assert options["noplaylist"] is True
    assert "sleep_interval" not in options
    assert (tmp_path / "library").is_dir()


def test_dry_run_does_not_write_the_library(tmp_path: Path) -> None:
    script = Script(tmp_path / "escaped.mp4")
    output = tmp_path / "library"
    report = run_download(
        _request(tmp_path, dry_run=True, output_dir=output),
        factory=_factory(script),
    )
    assert script.downloads == []
    assert report.planned == (VIDEO,)
    assert report.outputs == ()
    assert not output.exists()


def test_playlist_limit_stops_early(tmp_path: Path) -> None:
    script = Script(tmp_path / "escaped.mp4")
    report = run_download(
        _request(
            tmp_path,
            mode="playlist",
            canonical_url=f"https://www.youtube.com/playlist?list={PLAYLIST}",
            video_id=None,
            playlist_id=PLAYLIST,
            limit=2,
        ),
        factory=_factory(script),
    )
    assert script.downloads == [
        f"https://www.youtube.com/watch?v={VIDEO}",
        f"https://www.youtube.com/watch?v={SECOND}",
    ]
    assert report.succeeded == 2
    item_options = [client.params for client in script.created if "progress_hooks" in client.params]
    assert item_options[0]["sleep_interval"] == 1
    assert item_options[0]["noplaylist"] is True
    assert "playlist_items" not in item_options[0]
    assert str(item_options[0]["outtmpl"]).startswith("Demo playlist/001 - ")


def test_items_spec_is_passed_to_the_listing_client(tmp_path: Path) -> None:
    script = Script(tmp_path / "escaped.mp4")
    run_download(
        _request(
            tmp_path,
            mode="playlist",
            canonical_url=f"https://www.youtube.com/playlist?list={PLAYLIST}",
            video_id=None,
            playlist_id=PLAYLIST,
            items="1:2",
            dry_run=True,
        ),
        factory=_factory(script),
    )
    assert script.created[0].params["playlist_items"] == "1:2"
    assert script.downloads == []


def test_partial_playlist_failure(tmp_path: Path) -> None:
    script = Script(tmp_path / "escaped.mp4")
    script.fail.add(SECOND)
    with pytest.raises(PartialDownloadError) as caught:
        run_download(
            _request(
                tmp_path,
                mode="playlist",
                canonical_url=f"https://www.youtube.com/playlist?list={PLAYLIST}",
                video_id=None,
                playlist_id=PLAYLIST,
            ),
            factory=_factory(script),
        )
    assert caught.value.succeeded == 2
    assert caught.value.failed == 1
    assert len(caught.value.outputs) == 2
    assert script.downloads == [
        f"https://www.youtube.com/watch?v={VIDEO}",
        f"https://www.youtube.com/watch?v={SECOND}",
        f"https://www.youtube.com/watch?v={THIRD}",
    ]


def test_total_playlist_failure(tmp_path: Path) -> None:
    script = Script(tmp_path / "escaped.mp4")
    script.entries = script.entries[:1]
    script.fail.add(VIDEO)
    with pytest.raises(DownloadError, match="all 1"):
        run_download(
            _request(
                tmp_path,
                mode="playlist",
                canonical_url=f"https://www.youtube.com/playlist?list={PLAYLIST}",
                video_id=None,
                playlist_id=PLAYLIST,
            ),
            factory=_factory(script),
        )


def test_path_escape_is_refused_and_the_file_is_kept(tmp_path: Path) -> None:
    outside = tmp_path / "escaped.mp4"
    outside.write_bytes(b"keep")
    script = Script(outside)
    script.escape.add(VIDEO)
    with pytest.raises(SecurityError, match="outside"):
        run_download(_request(tmp_path), factory=_factory(script))
    assert outside.read_bytes() == b"keep"


def test_items_do_not_apply_to_a_single_video(tmp_path: Path) -> None:
    script = Script(tmp_path / "escaped.mp4")
    with pytest.raises(UserError, match="--items"):
        run_download(_request(tmp_path, items="1:2"), factory=_factory(script))


def test_info_and_formats(tmp_path: Path) -> None:
    script = Script(tmp_path / "escaped.mp4")
    info = run_info(_request(tmp_path, dry_run=True), factory=_factory(script))
    assert info.video is not None
    assert info.video.video_id == VIDEO
    assert info.video.license is not None
    rows = run_formats(_request(tmp_path, dry_run=True), factory=_factory(script))
    assert rows[0].format_id == "18"
    assert rows[0].filesize == 1000


def test_playlist_info_lists_entries_without_downloading(tmp_path: Path) -> None:
    script = Script(tmp_path / "escaped.mp4")
    info = run_info(
        _request(
            tmp_path,
            mode="playlist",
            canonical_url=f"https://www.youtube.com/playlist?list={PLAYLIST}",
            video_id=None,
            playlist_id=PLAYLIST,
            limit=1,
            dry_run=True,
        ),
        factory=_factory(script),
    )
    assert info.playlist is not None
    assert [entry.video_id for entry in info.playlist.entries] == [VIDEO]
    assert script.downloads == []
