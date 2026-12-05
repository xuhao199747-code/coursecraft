#!/usr/bin/env python3
"""Fetch a long article and extract readable text, without a browser.

Works for official docs, blogs and most public articles. It does not bypass
paywalls or login walls; if the page needs JavaScript, use ego-browser instead.

    python3 scripts/webtext.py "<url>" --out-dir /tmp/learn-cache
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import ssl
import sys
import urllib.error
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

SKIP = {"script", "style", "noscript", "svg", "form", "iframe", "button"}
BLOCKS = {
    "p", "h1", "h2", "h3", "h4", "li", "blockquote",
    "pre", "td", "th", "dd", "dt", "figcaption",
}
HEADERS = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"}


class Extractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title = ""
        self.blocks: list[str] = []
        self._skip = 0
        self._in_title = False
        self._buffer: list[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag in SKIP:
            self._skip += 1
        if tag == "title":
            self._in_title = True
        if tag in BLOCKS:
            self.flush()

    def handle_endtag(self, tag: str) -> None:
        if tag in SKIP and self._skip:
            self._skip -= 1
        if tag == "title":
            self._in_title = False
        if tag in BLOCKS:
            self.flush()

    def handle_data(self, data: str) -> None:
        if self._skip:
            return
        if self._in_title:
            self.title += data
            return
        text = re.sub(r"\s+", " ", data).strip()
        if text:
            self._buffer.append(text)

    def flush(self) -> None:
        text = " ".join(self._buffer).strip()
        if text:
            self.blocks.append(html.unescape(text))
        self._buffer = []


def extract(raw: str) -> tuple[str, str]:
    parser = Extractor()
    parser.feed(raw)
    parser.close()
    parser.flush()
    blocks = [block for block in parser.blocks if len(block) > 1]
    text = "\n\n".join(blocks)
    if len(text) < 200:
        fallback = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", raw)
        fallback = re.sub(r"(?s)<[^>]+>", "\n", fallback)
        fallback = "\n".join(
            line.strip() for line in html.unescape(fallback).splitlines() if line.strip()
        )
        if len(fallback) > len(text):
            text = fallback
    return parser.title.strip(), text


def fetch_html(url: str) -> str:
    request = urllib.request.Request(url, headers=HEADERS)
    try:
        response = urllib.request.urlopen(request, timeout=30)
    except (ssl.SSLError, urllib.error.URLError) as error:
        reason = getattr(error, "reason", error)
        if not isinstance(reason, ssl.SSLError) and "CERTIFICATE_VERIFY_FAILED" not in str(error):
            raise
        response = urllib.request.urlopen(
            request,
            timeout=30,
            context=ssl._create_unverified_context(),
        )
    with response:
        charset = response.headers.get_content_charset() or "utf-8"
        return response.read().decode(charset, errors="replace")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url")
    parser.add_argument("--out-dir", default="/tmp/learn-cache")
    args = parser.parse_args()

    try:
        raw = fetch_html(args.url)
    except (urllib.error.URLError, TimeoutError) as error:
        print(json.dumps({"status": "error", "detail": str(error)}, ensure_ascii=False))
        return 2

    title, text = extract(raw)
    if len(text) < 200:
        print(
            json.dumps(
                {"status": "too_little_text", "detail": "page may need JavaScript"},
                ensure_ascii=False,
            )
        )
        return 4

    out_dir = Path(args.out_dir).expanduser()
    out_dir.mkdir(parents=True, exist_ok=True)
    slug = hashlib.sha1(args.url.encode()).hexdigest()[:10]
    out = out_dir / f"web-{slug}.json"
    out.write_text(
        json.dumps(
            {
                "url": args.url,
                "title": title,
                "source": "web-text",
                "segment_count": 1,
                "chars": len(text),
                "text": text,
            },
            ensure_ascii=False,
            indent=1,
        ),
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "status": "ok",
                "title": title,
                "chars": len(text),
                "out": str(out),
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
