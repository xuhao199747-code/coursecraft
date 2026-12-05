#!/usr/bin/env python3
"""Read YouTube subtitles without downloading media.

Uses yt-dlp with --skip-download to fetch subtitle text only, then converts
VTT into the same transcript JSON shape as ingest.py.

    python3 scripts/youtube_subs.py "<url>" --out-dir /tmp/learn-cache

Exit 3 means no subtitle track; pick another video.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

TIME_RE = re.compile(
    r"(\d{2}):(\d{2}):(\d{2})[.,](\d{3})\s*-->\s*(\d{2}):(\d{2}):(\d{2})[.,](\d{3})"
)
TAG_RE = re.compile(r"<[^>]+>")
LANG_PRIORITY = ["zh-Hans", "zh-CN", "zh-Hant", "zh", "en"]


def seconds(parts: tuple[str, ...]) -> float:
    hour, minute, second, milli = (int(value) for value in parts)
    return hour * 3600 + minute * 60 + second + milli / 1000


def parse_vtt(text: str) -> list[dict]:
    segments: list[dict] = []
    lines = text.replace("\r\n", "\n").split("\n")
    index = 0
    while index < len(lines):
        match = TIME_RE.search(lines[index])
        if not match:
            index += 1
            continue
        start = seconds(match.groups()[:4])
        end = seconds(match.groups()[4:])
        index += 1
        chunk: list[str] = []
        while index < len(lines) and lines[index].strip():
            cleaned = html.unescape(TAG_RE.sub("", lines[index]))
            cleaned = re.sub(r"\s+", " ", cleaned).strip()
            if cleaned and cleaned not in chunk:
                chunk.append(cleaned)
            index += 1
        content = " ".join(chunk).strip()
        if content and (not segments or segments[-1]["text"] != content):
            segments.append({"start": start, "end": end, "text": content})
    return segments


def choose_subtitle(files: list[Path]) -> Path | None:
    if not files:
        return None
    for lang in LANG_PRIORITY:
        for path in files:
            if f".{lang}." in path.name:
                return path
    return files[0]


def ytdlp_title(ytdlp: str, url: str) -> str | None:
    try:
        result = subprocess.run(
            [ytdlp, "--skip-download", "--print", "%(title)s", url],
            capture_output=True,
            text=True,
            timeout=60,
        )
        return result.stdout.strip() or None
    except (subprocess.SubprocessError, OSError):
        return None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url")
    parser.add_argument("--out-dir", default="/tmp/learn-cache")
    parser.add_argument("--langs", default="zh-Hans,zh-CN,zh,en")
    args = parser.parse_args()

    ytdlp = shutil.which("yt-dlp")
    if not ytdlp:
        print(json.dumps({"status": "missing_ytdlp"}))
        return 2

    out_dir = Path(args.out_dir).expanduser()
    out_dir.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="yt-subs-") as tmp:
        template = str(Path(tmp) / "%(id)s.%(ext)s")
        command = [
            ytdlp,
            "--skip-download",
            "--write-subs",
            "--write-auto-subs",
            "--sub-langs",
            args.langs,
            "--sub-format",
            "vtt",
            "-o",
            template,
            args.url,
        ]
        proc = subprocess.run(command, capture_output=True, text=True)
        files = sorted(Path(tmp).glob("*.vtt"))
        if proc.returncode != 0 or not files:
            print(
                json.dumps(
                    {
                        "status": "no_subtitles",
                        "action": "pick_another_video",
                        "detail": (proc.stderr or "").strip()[-300:] or None,
                    },
                    ensure_ascii=False,
                )
            )
            return 3

        chosen = choose_subtitle(files)
        segments = parse_vtt(chosen.read_text(encoding="utf-8", errors="replace"))
        if not segments:
            print(json.dumps({"status": "no_subtitles", "action": "pick_another_video"}))
            return 3

        video_id = chosen.name.split(".")[0]
        payload = {
            "url": args.url,
            "title": ytdlp_title(ytdlp, args.url),
            "source": "youtube-subtitle",
            "lang": next((lang for lang in LANG_PRIORITY if f".{lang}." in chosen.name), None),
            "segment_count": len(segments),
            "segments": segments,
        }
        out = out_dir / f"{video_id}.json"
        out.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")

    print(
        json.dumps(
            {
                "status": "ok",
                "title": payload["title"],
                "segments": payload["segment_count"],
                "out": str(out),
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
