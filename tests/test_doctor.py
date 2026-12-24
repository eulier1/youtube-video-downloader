import pytest

from ydl.doctor import collect_report, format_report, js_runtimes_param, require_download
from ydl.errors import DependencyError


def test_missing_ffmpeg_is_reported() -> None:
    def which(name: str) -> str | None:
        if name == "node":
            return "/usr/bin/node"
        return None

    report = collect_report(which)
    text = format_report(report)
    assert "ffmpeg: MISSING" in text
    assert "ffprobe: MISSING" in text
    assert "js node: /usr/bin/node" in text
    assert "ffmpeg" in report.download_missing()
    assert js_runtimes_param(report) == {"node": {"path": "/usr/bin/node"}}
    with pytest.raises(DependencyError, match="ffmpeg"):
        require_download(which)
