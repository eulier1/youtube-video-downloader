"""Prove the options dict against the installed yt-dlp, without contacting YouTube."""

from pathlib import Path

import pytest

from ydl.errors import SecurityError


def test_refuse_when_plugins_were_already_loaded() -> None:
    pytest.importorskip("yt_dlp")
    from yt_dlp.globals import all_plugins_loaded, plugin_dirs

    from ydl.downloader import disable_third_party_plugins

    loaded = all_plugins_loaded.value
    dirs = list(plugin_dirs.value)
    try:
        all_plugins_loaded.value = True
        plugin_dirs.value = ["default"]
        with pytest.raises(SecurityError, match="already loaded"):
            disable_third_party_plugins()
    finally:
        all_plugins_loaded.value = loaded
        plugin_dirs.value = dirs


def test_options_load_only_youtube_extractors(tmp_path: Path) -> None:
    pytest.importorskip("yt_dlp")
    from yt_dlp import YoutubeDL
    from yt_dlp.globals import plugin_dirs

    from ydl.downloader import disable_third_party_plugins
    from ydl.options import build_video_options

    disable_third_party_plugins()
    options = build_video_options(
        output_dir=tmp_path,
        template="%(upload_date)s - %(title)s [%(id)s].%(ext)s",
        max_height=1080,
        audio=None,
        subs=False,
        archive=None,
        cookiefile=None,
        sleep_seconds=0,
        js_runtimes={"deno": {}},
        noplaylist=True,
        write_infojson=False,
    )
    with YoutubeDL(options) as client:
        names = {extractor.IE_NAME.lower() for extractor in client._ies.values()}
        remote = client.params["remote_components"]
        certificates_off = client.params.get("nocheckcertificate")
    assert names == {"youtube", "youtube:tab", "youtube:playlist"}
    assert remote == set()
    assert not certificates_off
    assert plugin_dirs.value == []
