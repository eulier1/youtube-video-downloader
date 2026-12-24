import ydl.downloader as downloader
from ydl.cli import main
from ydl.command import CommandDiagnosis, CommandVisibility
from ydl.doctor import DoctorReport
from ydl.downloader import DownloadReport

EXAMPLE = "https://www.youtube.com/watch?v=Nc6KKSv_Ljc&list=PLacuG5pysFbDQU8kKxbUh4K5c1iL5_k7k"
VIDEO = "https://www.youtube.com/watch?v=Nc6KKSv_Ljc"
PLAYLIST = "https://www.youtube.com/playlist?list=PLacuG5pysFbDQU8kKxbUh4K5c1iL5_k7k"


def _report() -> DownloadReport:
    return DownloadReport(
        succeeded=1,
        failed=0,
        outputs=("/library/Nc6KKSv_Ljc.mp4",),
        failures=(),
        planned=("Nc6KKSv_Ljc",),
    )


def test_help_and_usage() -> None:
    assert main(["--help"]) == 0
    assert main(["download", "--help"]) == 0
    assert main([]) == 1
    assert main(["download"]) == 1


def test_example_url_defaults_to_the_video(monkeypatch, capsys) -> None:
    seen: dict[str, object] = {}

    def fake_run(request: downloader.DownloadRequest) -> DownloadReport:
        seen["mode"] = request.mode
        seen["url"] = request.canonical_url
        return _report()

    monkeypatch.setattr(downloader, "run_download", fake_run)
    assert main(["download", EXAMPLE]) == 0
    captured = capsys.readouterr()
    assert seen == {
        "mode": "video",
        "url": "https://www.youtube.com/watch?v=Nc6KKSv_Ljc",
    }
    assert "/library/Nc6KKSv_Ljc.mp4" in captured.out
    assert "PLacuG5pysFbDQU8kKxbUh4K5c1iL5_k7k" in captured.err
    assert "--playlist" in captured.err


def test_playlist_flag_and_playlist_url(monkeypatch, capsys) -> None:
    seen: list[tuple[str, str]] = []

    def fake_run(request: downloader.DownloadRequest) -> DownloadReport:
        seen.append((request.mode, request.canonical_url))
        return DownloadReport(0, 0, (), (), ("Nc6KKSv_Ljc",))

    monkeypatch.setattr(downloader, "run_download", fake_run)
    assert main(["download", "--playlist", EXAMPLE]) == 0
    assert main(["download", PLAYLIST]) == 0
    assert seen == [
        ("playlist", "https://www.youtube.com/playlist?list=PLacuG5pysFbDQU8kKxbUh4K5c1iL5_k7k"),
        ("playlist", "https://www.youtube.com/playlist?list=PLacuG5pysFbDQU8kKxbUh4K5c1iL5_k7k"),
    ]
    capsys.readouterr()


def test_playlist_flag_rejected_for_a_single_video() -> None:
    assert main(["download", "--playlist", VIDEO]) == 1


def test_foreign_host_exits_1() -> None:
    assert main(["info", "https://example.com/watch?v=Nc6KKSv_Ljc"]) == 1


def test_items_rejected_on_a_video() -> None:
    assert main(["download", "--items", "1:2", VIDEO]) == 1


def test_doctor_prints_the_shell_command_status(monkeypatch, capsys) -> None:
    monkeypatch.setattr("ydl.cli.collect_report", lambda which=None: _ready_report())
    monkeypatch.setattr(
        "ydl.cli._command_diagnosis",
        lambda: CommandDiagnosis(
            visibility=CommandVisibility.VENV_ONLY,
            location=None,
            message="zsh reports 'command not found: ydl'",
        ),
    )

    assert main(["doctor"]) == 0
    assert "command: zsh reports 'command not found: ydl'" in capsys.readouterr().out


def _ready_report() -> DoctorReport:
    return DoctorReport(
        python="3.14.0",
        yt_dlp="2026.12.12",
        yt_dlp_ejs="0.9.0",
        ffmpeg="/usr/bin/ffmpeg",
        ffprobe="/usr/bin/ffprobe",
        js_runtimes={"deno": "/usr/bin/deno", "node": None, "quickjs": None, "bun": None},
    )
