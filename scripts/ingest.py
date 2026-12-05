#!/usr/bin/env python3
"""Read a video's subtitles and produce a timestamped transcript.

Default policy: never touch the media stream. Subtitles only. If the video has
no subtitles, exit with status 3 and tell the caller to pick another video.
Downloading the audio track is opt-in via --allow-audio.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from functools import reduce
from pathlib import Path


BILI_HEADERS = {
    "User-Agent": "Mozilla/5.0",
    "Referer": "https://www.bilibili.com",
    "Origin": "https://www.bilibili.com",
}
BILI_VIEW = "https://api.bilibili.com/x/web-interface/view"
BILI_PLAYER = "https://api.bilibili.com/x/player/wbi/v2"
BILI_NAV = "https://api.bilibili.com/x/web-interface/nav"
_COOKIE = ""
MIXIN_KEY_ENC_TAB = [
    46, 47, 18, 2, 53, 8, 23, 32, 15, 50, 10, 31, 58, 3, 45, 35,
    27, 43, 5, 49, 33, 9, 42, 19, 29, 28, 14, 39, 12, 38, 41, 13,
    37, 48, 7, 16, 24, 55, 40, 61, 26, 17, 0, 1, 60, 51, 30, 4,
    22, 25, 54, 21, 56, 59, 6, 63, 57, 62, 11, 36, 20, 34, 44, 52,
]


def find_ytdlp() -> str | None:
    found = shutil.which("yt-dlp")
    if found:
        return found
    fallback = Path.home() / ".local" / "bin" / "yt-dlp"
    return str(fallback) if fallback.exists() else None


def http_json(url: str, headers: dict | None = None, timeout: int = 20):
    request = urllib.request.Request(url, headers=headers or bili_headers())
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except (ssl.SSLError, urllib.error.URLError):
        context = ssl._create_unverified_context()
        with urllib.request.urlopen(
            request, timeout=timeout, context=context
        ) as response:
            return json.loads(response.read().decode("utf-8"))


def sign_wbi(params: dict, img_key: str, sub_key: str) -> dict:
    mixin_key = "".join((img_key + sub_key)[i] for i in MIXIN_KEY_ENC_TAB)[:32]
    params = dict(params, wts=int(time.time()))
    params = dict(sorted(params.items()))
    params = {
        key: "".join(ch for ch in str(value) if ch not in "!'()*")
        for key, value in params.items()
    }
    query = urllib.parse.urlencode(params)
    params["w_rid"] = hashlib.md5((query + mixin_key).encode()).hexdigest()
    return params


def bili_headers() -> dict:
    headers = dict(BILI_HEADERS)
    if _COOKIE:
        headers["Cookie"] = _COOKIE
    return headers


def bilibili_subtitles(url: str) -> tuple[list[dict] | None, str | None]:
    """Read Bilibili official/AI subtitles without downloading media."""
    match = re.search(r"(BV[0-9A-Za-z]+)", url)
    if not match:
        return None, None
    bvid = match.group(1)
    view = http_json(f"{BILI_VIEW}?bvid={bvid}")
    if view.get("code") != 0:
        return None, None
    data = view["data"]
    title = data.get("title")
    cid = data.get("cid")
    if not cid:
        return None, title
    entries = list(data.get("subtitle", {}).get("list", []))
    if not entries:
        nav = http_json(BILI_NAV)
        wbi = nav.get("data", {}).get("wbi_img", {})
        if wbi.get("img_url") and wbi.get("sub_url"):
            img_key = wbi["img_url"].rsplit("/", 1)[1].split(".")[0]
            sub_key = wbi["sub_url"].rsplit("/", 1)[1].split(".")[0]
            params = sign_wbi({"bvid": bvid, "cid": cid}, img_key, sub_key)
            player = http_json(f"{BILI_PLAYER}?{urllib.parse.urlencode(params)}")
            entries = player.get("data", {}).get("subtitle", {}).get(
                "subtitles", []
            )
    if not entries:
        return None, title
    preferred = ["zh-CN", "zh-Hans", "ai-zh", "zh", "en"]
    ordered = []
    for lang in preferred:
        ordered.extend(
            entry for entry in entries if lang in str(entry.get("lan", ""))
        )
    ordered.extend(entry for entry in entries if entry not in ordered)
    for entry in ordered:
        subtitle_url = str(entry.get("subtitle_url", ""))
        if not subtitle_url:
            continue
        if subtitle_url.startswith("//"):
            subtitle_url = "https:" + subtitle_url
        try:
            payload = http_json(subtitle_url)
        except Exception:
            continue
        segments = [
            {
                "start": float(item.get("from", 0)),
                "end": float(item.get("to", 0)),
                "text": str(item.get("content", "")).strip(),
            }
            for item in payload.get("body", [])
            if str(item.get("content", "")).strip()
        ]
        if segments:
            return segments, title
    return None, title


def run(cmd: list[str]) -> subprocess.CompletedProcess:
    result = subprocess.run(cmd, text=True, capture_output=True)
    if result.returncode != 0:
        sys.stderr.write(result.stdout)
        sys.stderr.write(result.stderr)
        raise RuntimeError(f"command failed: {' '.join(cmd)}")
    return result


def slug_for(url: str) -> str:
    match = re.search(r"(BV[0-9A-Za-z]+)", url)
    if match:
        return match.group(1)
    match = re.search(r"[?&]v=([0-9A-Za-z_-]+)", url)
    if match:
        return match.group(1)
    return hashlib.sha1(url.encode("utf-8")).hexdigest()[:10]


def srt_seconds(value: str) -> float:
    value = value.strip().replace(",", ".")
    hours, minutes, seconds = value.split(":")
    return int(hours) * 3600 + int(minutes) * 60 + float(seconds)


def parse_srt(path: Path) -> list[dict]:
    text = path.read_text(encoding="utf-8", errors="ignore")
    segments = []
    for block in re.split(r"\n\s*\n", text):
        lines = [line.strip() for line in block.strip().splitlines() if line.strip()]
        if len(lines) < 3 or "-->" not in lines[1]:
            continue
        start, end = [part.strip() for part in lines[1].split("-->")[:2]]
        segments.append(
            {
                "start": srt_seconds(start),
                "end": srt_seconds(end),
                "text": " ".join(lines[2:]).strip(),
            }
        )
    return segments


def try_subtitles(ytdlp: str, url: str, out_dir: Path, slug: str) -> Path | None:
    template = str(out_dir / f"{slug}.%(ext)s")
    run(
        [
            ytdlp,
            "--skip-download",
            "--write-subs",
            "--write-auto-subs",
            "--sub-langs",
            "zh-Hans,zh-CN,zh,en",
            "--sub-format",
            "srt/vtt/best",
            "--convert-subs",
            "srt",
            "-o",
            template,
            url,
        ]
    )
    candidates = sorted(out_dir.glob(f"{slug}*.srt"))
    return candidates[0] if candidates else None


def download_audio(
    ytdlp: str, url: str, out_dir: Path, slug: str, cookies: str | None
) -> Path:
    template = str(out_dir / f"{slug}.%(ext)s")
    cmd = [
        ytdlp,
        "-f",
        "bestaudio/best",
        "-x",
        "--audio-format",
        "m4a",
        "-o",
        template,
    ]
    if cookies:
        cmd += ["--cookies-from-browser", cookies]
    cmd.append(url)
    run(cmd)
    for pattern in ("*.m4a", "*.mp3", "*.opus", "*.webm"):
        matches = sorted(out_dir.glob(f"{slug}{pattern[1:]}"))
        if matches:
            return matches[0]
    raise RuntimeError("audio download produced no file")


def transcribe(audio: Path, model: str, language: str | None) -> list[dict]:
    try:
        import mlx_whisper
    except ImportError as exc:
        raise RuntimeError(
            "mlx_whisper is not installed; install it or use a subtitle source"
        ) from exc
    result = mlx_whisper.transcribe(
        str(audio),
        path_or_hf_repo=model,
        language=language,
        verbose=False,
    )
    return [
        {
            "start": float(seg["start"]),
            "end": float(seg["end"]),
            "text": str(seg["text"]).strip(),
        }
        for seg in result["segments"]
    ]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url", nargs="?", help="video or audio page URL")
    parser.add_argument("--audio", help="transcribe an existing local audio file")
    parser.add_argument("--out-dir", default="/tmp/learn-cache")
    parser.add_argument(
        "--model", default="mlx-community/whisper-large-v3-turbo"
    )
    parser.add_argument("--language", default=None)
    parser.add_argument("--cookies-from-browser", default=None)
    parser.add_argument(
        "--sessdata",
        default=os.environ.get("BILI_SESSDATA"),
        help="Bilibili SESSDATA cookie; without it most AI subtitles are hidden",
    )
    parser.add_argument("--no-subs", action="store_true")
    parser.add_argument(
        "--allow-audio",
        action="store_true",
        help="fall back to downloading the audio track when no subtitles exist "
        "(off by default: no media download)",
    )
    parser.add_argument(
        "--keep-audio",
        action="store_true",
        help="keep the downloaded audio after transcription",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="reprocess even if a transcript already exists",
    )
    parser.add_argument(
        "--probe",
        action="store_true",
        help="only check whether Bilibili subtitles are available",
    )
    args = parser.parse_args()

    global _COOKIE
    if args.sessdata:
        _COOKIE = f"SESSDATA={args.sessdata}"

    out_dir = Path(args.out_dir).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    if args.probe:
        if not args.url:
            parser.error("--probe requires a URL")
        segments, title = bilibili_subtitles(args.url)
        print(
            json.dumps(
                {
                    "url": args.url,
                    "title": title,
                    "has_subtitles": bool(segments),
                    "segments": len(segments or []),
                },
                ensure_ascii=False,
            )
        )
        return 0

    if args.audio:
        audio = Path(args.audio).expanduser().resolve()
        slug = audio.stem
        segments = transcribe(audio, args.model, args.language)
        source = "local-audio"
        title = None
    else:
        if not args.url:
            parser.error("provide a URL or --audio")
        ytdlp = find_ytdlp()
        slug = slug_for(args.url)
        cached = out_dir / f"{slug}.json"
        if cached.exists() and not args.force:
            print(f"cached {cached}; use --force to reprocess")
            return 0
        subtitle = None
        title = None
        segments = None
        if not args.no_subs and "bilibili.com" in args.url:
            segments, title = bilibili_subtitles(args.url)
        if segments:
            source = "bilibili-subtitle"
            audio = None
        elif not args.no_subs and ytdlp:
            subtitle = try_subtitles(ytdlp, args.url, out_dir, slug)
        if subtitle:
            segments = parse_srt(subtitle)
            source = "subtitle"
            audio = None
        elif not segments and not args.allow_audio:
            print(
                json.dumps(
                    {
                        "status": "no_subtitles",
                        "url": args.url,
                        "title": title,
                        "action": "pick_another_video",
                        "hint": "该视频没有可用字幕。按默认策略不下载媒体，换一个有字幕的视频。",
                    },
                    ensure_ascii=False,
                )
            )
            return 3
        elif not segments:
            if not ytdlp:
                raise SystemExit(
                    "no subtitles, and yt-dlp is missing; install it or pick "
                    "another video (uv tool install yt-dlp)"
                )
            audio = download_audio(
                ytdlp, args.url, out_dir, slug, args.cookies_from_browser
            )
            segments = transcribe(audio, args.model, args.language)
            source = "asr"
            if audio and not args.keep_audio:
                audio.unlink(missing_ok=True)

    payload = {
        "url": args.url,
        "title": title,
        "source": source,
        "segment_count": len(segments),
        "segments": segments,
    }
    output = out_dir / f"{slug}.json"
    output.write_text(
        json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    print(f"wrote {output} ({len(segments)} segments, source={source})")
    if segments:
        first = segments[0]["text"]
        print(f"first: {first[:120]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
