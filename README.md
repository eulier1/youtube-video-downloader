# ydl

Local command-line archiver for YouTube media you have the rights to keep. It calls [yt-dlp](https://github.com/yt-dlp/yt-dlp) in-process. It does not shell out, and it does not talk to any site except YouTube.

YouTube's [Terms of Service](https://www.youtube.com/t/terms) (15 December 2023) prohibit downloading content except where the service allows it or you have permission from the rights holder. You are responsible for what you download.

A watch URL that also contains a playlist id downloads **that video only**. Pass `--playlist` to download the list. yt-dlp does the opposite unless you pass `--no-playlist`.

```bash
ydl download "https://www.youtube.com/watch?v=Nc6KKSv_Ljc&list=PLacuG5pysFbDQU8kKxbUh4K5c1iL5_k7k"

ydl download --playlist --items 1:5 \
  "https://www.youtube.com/watch?v=Nc6KKSv_Ljc&list=PLacuG5pysFbDQU8kKxbUh4K5c1iL5_k7k"
```

## Install

Python 3.11 or newer. ffmpeg, ffprobe, and a JavaScript runtime (Deno preferred) have to be on `PATH`. yt-dlp uses ffmpeg to merge video and audio, and Deno (or Node, QuickJS, or Bun) to run YouTube's player scripts.

`uv sync` installs the `ydl` console script in `.venv/bin`. A login shell does not search that directory, so zsh reports `command not found: ydl`. `uv run ydl` hides this: it puts the virtualenv on `PATH` for one process.

Install the command into [uv's executable directory](https://docs.astral.sh/uv/reference/storage/) (`~/.local/bin`, or `UV_TOOL_BIN_DIR` / `XDG_BIN_HOME` when those are set). uv's installer puts that directory on `PATH`:

```bash
uv run python -m ydl.install
ydl doctor
```

That runs `uv tool install --editable --force` on this checkout, so later edits apply without another install. The installer stops when that executable directory is not on `PATH`.

`ydl doctor` exits 2 while ffmpeg, ffprobe, yt-dlp, yt-dlp-ejs, or a JS runtime is missing. It also prints whether a login shell can run `ydl`. A missing ffmpeg binary is a different failure: the shell never starts Python.

## Commands

```text
ydl download URL [--playlist] [--items SPEC] [--limit N] [--max-height N]
                 [--audio {mp3,m4a,opus,flac}] [--subs] [--output DIR]
                 [--archive FILE] [--no-archive] [--sleep SECONDS]
                 [--cookies FILE] [--dry-run]
ydl info URL [--playlist] [--items SPEC] [--limit N]
ydl formats URL
ydl doctor
```

Saved files go to `~/Movies/ydl` unless you set `--output`, `YDL_OUTPUT`, or `output` in the config file. The download archive defaults to `archive.txt` in that directory so a later run skips finished ids. `--no-archive` turns that off.

Config file: `$XDG_CONFIG_HOME/ydl/config.toml` (otherwise `~/.config/ydl/config.toml`).

```toml
output = "~/Movies/ydl"
max_height = 1080
sleep_seconds = 1.0
archive = "~/Movies/ydl/archive.txt"  # or false
```

Command-line flags override environment variables (`YDL_OUTPUT`, `YDL_ARCHIVE`, `YDL_NO_ARCHIVE=1`, `YDL_MAX_HEIGHT`, `YDL_SLEEP`), which override the file.

Exit codes: `0` success, `1` bad arguments or a safety check, `2` missing dependency, `3` download failed, `4` a playlist finished with at least one failure.

## Safety limits

- Hosts: `youtube.com`, `www.youtube.com`, `m.youtube.com`, `music.youtube.com`, `youtu.be`, and `youtube-nocookie.com`.
- Extractors: `youtube`, `youtube:tab`, `youtube:playlist`.
- Third-party yt-dlp plugins are not loaded.
- Remote yt-dlp components are not fetched.
- Output templates are fixed. A finished path that resolves outside the output directory aborts the run and leaves the file where it was written.
- Cookie files must be regular files in mode `0600` or stricter. Cookie and Authorization header values are redacted from logs.
- TLS certificate checks stay on.

## Develop

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest
```

Tests do not contact YouTube. They use a fake yt-dlp client. A separate test constructs `YoutubeDL` only to prove the options dict loads the three YouTube extractors and rejects the generic extractor.
