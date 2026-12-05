#!/usr/bin/env python3
"""One read-only entry for videos, articles and local documents.

    python3 scripts/read_source.py "<url-or-path>" --out-dir /tmp/learn-cache

Routing:
  Bilibili -> logged-in browser subtitles, fallback to ingest.py
  YouTube  -> youtube_subs.py (subtitles only)
  Web      -> trafilatura if installed, else built-in webtext.py
  File     -> markitdown if installed; plain text/markdown/html work without it

Never downloads media, never installs dependencies. Missing optional tools
return status "missing_dependency" with the exact install hint.

Exit codes: 0 ok, 2 error, 3 no_subtitles, 4 too_little_text,
5 missing_dependency.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import webtext  # noqa: E402

BILI_RE = re.compile(r"(bilibili\.com|BV[0-9A-Za-z]{10})")
YOUTUBE_RE = re.compile(r"(youtube\.com|youtu\.be)")
TEXT_SUFFIXES = {".md", ".markdown", ".txt"}
HTML_SUFFIXES = {".html", ".htm"}
DOC_SUFFIXES = {".pdf", ".docx", ".pptx", ".xlsx", ".doc", ".ppt", ".xls"}
JOB_FILE = Path("/tmp/coursecraft-job.json")


def detect(source: str) -> str:
    if Path(source).expanduser().exists():
        return "file"
    if BILI_RE.search(source):
        return "bilibili"
    if YOUTUBE_RE.search(source):
        return "youtube"
    return "web"


def available(module: str) -> bool:
    try:
        return importlib.util.find_spec(module) is not None
    except (ImportError, ValueError):
        return False


def last_json(text: str) -> dict | None:
    for line in reversed(text.splitlines()):
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            return json.loads(line)
        except json.JSONDecodeError:
            continue
    return None


def run_json(command: list[str], timeout: int = 240) -> tuple[int, dict | None, str]:
    try:
        proc = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
    except (subprocess.SubprocessError, OSError) as error:
        return 2, None, str(error)
    payload = last_json(proc.stdout)
    detail = (proc.stderr or proc.stdout or "").strip()[-500:]
    return proc.returncode, payload, detail


def transcript_payload(path: Path, platform: str) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    segments = data.get("segments") or []
    return {
        "status": "ok",
        "platform": platform,
        "kind": "segments",
        "title": data.get("title"),
        "source": data.get("source"),
        "lang": data.get("lang"),
        "segment_count": len(segments),
        "chars": sum(len(str(segment.get("text", ""))) for segment in segments),
        "out": str(path),
        "first": segments[0]["text"][:160] if segments else None,
    }


def text_payload(path: Path, platform: str, title: str | None, source: str, text: str) -> dict:
    path.write_text(
        json.dumps(
            {
                "url": None,
                "title": title,
                "source": source,
                "segment_count": 1,
                "chars": len(text),
                "text": text,
            },
            ensure_ascii=False,
            indent=1,
        ),
        encoding="utf-8",
    )
    return {
        "status": "ok",
        "platform": platform,
        "kind": "text",
        "title": title,
        "source": source,
        "chars": len(text),
        "out": str(path),
        "first": text[:160],
    }


def error(status: str, detail: str, hint: str | None = None) -> dict:
    payload = {"status": status, "detail": detail}
    if hint:
        payload["hint"] = hint
    return payload


def read_bilibili(url: str, out_dir: Path) -> dict:
    bvid = (re.search(r"BV[0-9A-Za-z]+", url) or [None])[0]
    ego = shutil.which("ego-browser")
    if ego and bvid:
        out = out_dir / f"{bvid}.json"
        JOB_FILE.write_text(json.dumps({"url": url, "out": str(out)}), encoding="utf-8")
        try:
            with (HERE / "bili_subtitles_browser.js").open("rb") as script:
                proc = subprocess.run(
                    [ego, "nodejs"],
                    stdin=script,
                    capture_output=True,
                    text=True,
                    timeout=180,
                )
            payload = last_json(proc.stdout) or {}
            if payload.get("status") == "ok":
                return transcript_payload(out, "bilibili")
            if payload.get("status") == "not_logged_in":
                return error(
                    "not_logged_in",
                    "浏览器会话没有登录 B 站",
                    "在浏览器里登录 B 站后重试；不会导出 cookie。",
                )
        except (subprocess.SubprocessError, OSError):
            pass

    code, payload, detail = run_json(
        [sys.executable, str(HERE / "ingest.py"), url, "--out-dir", str(out_dir)]
    )
    if code == 0:
        try:
            import ingest
            path = out_dir / f"{ingest.slug_for(url)}.json"
            if path.exists():
                return transcript_payload(path, "bilibili")
        except ImportError:
            pass
    if payload and payload.get("status") == "no_subtitles":
        return error("no_subtitles", "没有可用字幕", "换一个有字幕的视频，不要下载音轨。")
    return error("error", detail or "B 站读取失败")


def read_youtube(url: str, out_dir: Path) -> dict:
    code, payload, detail = run_json(
        [sys.executable, str(HERE / "youtube_subs.py"), url, "--out-dir", str(out_dir)]
    )
    if code == 0 and payload and payload.get("out"):
        return transcript_payload(Path(payload["out"]), "youtube")
    if code == 3 or (payload and payload.get("status") == "no_subtitles"):
        return error("no_subtitles", "这个视频没有字幕", "换一个有字幕的视频。")
    if payload and payload.get("status") == "missing_ytdlp":
        return error("missing_dependency", "没有 yt-dlp", "uv tool install yt-dlp")
    return error("error", detail or "YouTube 读取失败")


def read_web(url: str, out_dir: Path) -> dict:
    try:
        raw = webtext.fetch_html(url)
    except Exception as exc:  # noqa: BLE001 - network errors vary
        return error("error", str(exc))

    title = ""
    text = None
    source = "web-text"
    if available("trafilatura"):
        try:
            import trafilatura

            text = trafilatura.extract(
                raw,
                include_comments=False,
                include_tables=True,
                favor_recall=True,
            )
            metadata = trafilatura.extract_metadata(raw)
            title = getattr(metadata, "title", "") or ""
            source = "trafilatura"
        except Exception:  # noqa: BLE001 - keep the built-in fallback
            text = None
    if not text:
        fallback_title, text = webtext.extract(raw)
        title = title or fallback_title
        source = "web-text"
    if not text or len(text) < 200:
        return error("too_little_text", "正文少于 200 字", "可能需要 JavaScript 或登录，改用 ego-browser 打开。")

    slug = hashlib.sha1(url.encode()).hexdigest()[:10]
    return text_payload(out_dir / f"web-{slug}.json", "web", title, source, text)


def read_file(path: Path, out_dir: Path) -> dict:
    suffix = path.suffix.lower()
    if suffix in TEXT_SUFFIXES:
        return text_payload(
            out_dir / f"file-{hashlib.sha1(str(path).encode()).hexdigest()[:10]}.json",
            "file",
            path.stem,
            "plain-text",
            path.read_text(encoding="utf-8", errors="replace"),
        )
    if suffix in HTML_SUFFIXES:
        title, text = webtext.extract(path.read_text(encoding="utf-8", errors="replace"))
        return text_payload(
            out_dir / f"file-{hashlib.sha1(str(path).encode()).hexdigest()[:10]}.json",
            "file",
            title or path.stem,
            "html",
            text,
        )
    if suffix in DOC_SUFFIXES:
        if not available("markitdown"):
            return error(
                "missing_dependency",
                f"读取 {suffix} 需要 markitdown",
                "pip install markitdown",
            )
        try:
            from markitdown import MarkItDown

            text = MarkItDown().convert(str(path)).text_content or ""
        except Exception as exc:  # noqa: BLE001 - library errors vary
            return error("error", str(exc))
        return text_payload(
            out_dir / f"file-{hashlib.sha1(str(path).encode()).hexdigest()[:10]}.json",
            "file",
            path.stem,
            "markitdown",
            text,
        )
    return error("unsupported", f"不认识的本地文件类型：{suffix}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", help="URL or local file path")
    parser.add_argument("--out-dir", default="/tmp/learn-cache")
    args = parser.parse_args()

    out_dir = Path(args.out_dir).expanduser()
    out_dir.mkdir(parents=True, exist_ok=True)

    kind = detect(args.source)
    if kind == "bilibili":
        result = read_bilibili(args.source, out_dir)
    elif kind == "youtube":
        result = read_youtube(args.source, out_dir)
    elif kind == "file":
        result = read_file(Path(args.source).expanduser(), out_dir)
    else:
        result = read_web(args.source, out_dir)

    print(json.dumps(result, ensure_ascii=False))
    if result.get("status") == "ok":
        return 0
    if result.get("status") == "no_subtitles":
        return 3
    if result.get("status") == "too_little_text":
        return 4
    if result.get("status") == "missing_dependency":
        return 5
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
