"""Report whether the local machine can extract and merge YouTube media."""

from __future__ import annotations

import shutil
import sys
from collections.abc import Callable
from dataclasses import dataclass
from importlib.metadata import PackageNotFoundError, version

from ydl.errors import DependencyError

Which = Callable[[str], str | None]

_JS_BINARIES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("deno", ("deno",)),
    ("node", ("node",)),
    ("quickjs", ("qjs", "quickjs")),
    ("bun", ("bun",)),
)


@dataclass(frozen=True)
class DoctorReport:
    python: str
    yt_dlp: str | None
    yt_dlp_ejs: str | None
    ffmpeg: str | None
    ffprobe: str | None
    js_runtimes: dict[str, str | None]

    def metadata_missing(self) -> list[str]:
        missing: list[str] = []
        if self.yt_dlp is None:
            missing.append("yt-dlp")
        if self.yt_dlp_ejs is None:
            missing.append("yt-dlp-ejs")
        if not any(self.js_runtimes.values()):
            missing.append("a JavaScript runtime (deno, node, bun, or quickjs)")
        return missing

    def download_missing(self) -> list[str]:
        missing = self.metadata_missing()
        if self.ffmpeg is None:
            missing.append("ffmpeg")
        if self.ffprobe is None:
            missing.append("ffprobe")
        return missing


def collect_report(which: Which | None = None) -> DoctorReport:
    finder = shutil.which if which is None else which
    return DoctorReport(
        python=f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
        yt_dlp=_distribution_version("yt-dlp"),
        yt_dlp_ejs=_distribution_version("yt-dlp-ejs"),
        ffmpeg=finder("ffmpeg"),
        ffprobe=finder("ffprobe"),
        js_runtimes={name: _first_binary(finder, binaries) for name, binaries in _JS_BINARIES},
    )


def js_runtimes_param(report: DoctorReport) -> dict[str, dict[str, str]]:
    for name, _binaries in _JS_BINARIES:
        path = report.js_runtimes.get(name)
        if path:
            return {name: {"path": path}}
    return {"deno": {}}


def require_metadata(which: Which | None = None) -> dict[str, dict[str, str]]:
    report = collect_report(which)
    missing = report.metadata_missing()
    if missing:
        raise DependencyError(f"missing {'; '.join(missing)}. Run: ydl doctor")
    return js_runtimes_param(report)


def require_download(which: Which | None = None) -> dict[str, dict[str, str]]:
    report = collect_report(which)
    missing = report.download_missing()
    if missing:
        raise DependencyError(f"missing {'; '.join(missing)}. Run: ydl doctor")
    return js_runtimes_param(report)


def format_report(report: DoctorReport) -> str:
    lines = [
        f"python: {report.python}",
        f"yt-dlp: {_present(report.yt_dlp)}",
        f"yt-dlp-ejs: {_present(report.yt_dlp_ejs)}",
        f"ffmpeg: {_present(report.ffmpeg)}",
        f"ffprobe: {_present(report.ffprobe)}",
    ]
    lines.extend(f"js {name}: {_present(path)}" for name, path in report.js_runtimes.items())
    return "\n".join(lines)


def _present(value: str | None) -> str:
    return value if value else "MISSING"


def _distribution_version(dist_name: str) -> str | None:
    try:
        return version(dist_name)
    except PackageNotFoundError:
        return None


def _first_binary(which: Which, names: tuple[str, ...]) -> str | None:
    for name in names:
        found = which(name)
        if found:
            return found
    return None
