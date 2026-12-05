#!/usr/bin/env python3
"""Turn a transcript JSON into a coarse, timestamped outline.

This is the middle layer: mechanical structure only, no summarising. The agent
reads the outline (not the full transcript) and compresses each block into one
or two sentences.

Usage:
    python3 scripts/outline.py /tmp/learn-cache/BVxxxx.json
    python3 scripts/outline.py /tmp/learn-cache/BVxxxx.json --window 40

Output goes to stdout as markdown, or to --out.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path


SENTENCE_END = "。！？!?；;…"


def stamp(seconds: float) -> str:
    total = int(seconds)
    return f"{total // 60:02d}:{total % 60:02d}"


def clean(text: str) -> str:
    text = re.sub(r"\s+", "", text)
    text = text.replace("[", "（").replace("]", "）")
    return text.strip()


def build_blocks(segments: list[dict], window: float, gap: float) -> list[dict]:
    blocks: list[dict] = []
    current: dict | None = None
    for seg in segments:
        start = float(seg.get("start", 0))
        end = float(seg.get("end", start))
        text = clean(str(seg.get("text", "")))
        if not text:
            continue
        if current is None:
            current = {"start": start, "end": end, "text": text}
            continue
        silent = start - current["end"] >= gap
        long_enough = end - current["start"] >= window
        sentence_done = current["text"][-1:] in SENTENCE_END
        if long_enough or (silent and sentence_done):
            blocks.append(current)
            current = {"start": start, "end": end, "text": text}
        else:
            current["text"] += text
            current["end"] = end
    if current:
        blocks.append(current)
    return blocks


def render(payload: dict, blocks: list[dict], window: float) -> str:
    full = "".join(b["text"] for b in blocks)
    lines = [
        f"# 骨架：{payload.get('title') or '未命名'}",
        "",
        f"- 来源：{payload.get('url') or ''}",
        f"- 字幕来源：{payload.get('source') or ''}",
        f"- 总时长：{stamp(blocks[-1]['end']) if blocks else '00:00'}",
        f"- 分段：{len(blocks)} 段（窗口 {int(window)} 秒）",
        f"- 原文：{len(full)} 字，约 {round(len(full) * 1.5)} tokens（估算）",
        "",
        "> 用法：只读这个骨架，把每段压成 1–2 句。不要回读逐字稿，除非某段看不懂。",
        "",
    ]
    for index, block in enumerate(blocks, 1):
        text = clean(block["text"])
        clue = text[:26] if len(text) <= 60 else f"{text[:26]}……{text[-26:]}"
        lines.append(
            f"## {index:02d} [{stamp(block['start'])}–{stamp(block['end'])}] "
            f"{len(block['text'])} 字"
        )
        lines.append(f"线索：{clue}")
        lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("transcript", help="transcript JSON produced by ingest")
    parser.add_argument("--window", type=float, default=45.0, help="target seconds per block")
    parser.add_argument("--gap", type=float, default=1.2, help="pause that can split a block")
    parser.add_argument("--out", help="write markdown here instead of stdout")
    parser.add_argument(
        "--show",
        help="print full text of blocks, e.g. 3,7 or 5-9 (one-based)",
    )
    args = parser.parse_args()

    path = Path(args.transcript).expanduser().resolve()
    payload = json.loads(path.read_text(encoding="utf-8"))
    segments = payload.get("segments") or []
    if not segments:
        sys.exit("transcript has no segments")

    blocks = build_blocks(segments, args.window, args.gap)

    if args.show:
        wanted: set[int] = set()
        for part in args.show.split(","):
            part = part.strip()
            if not part:
                continue
            if "-" in part:
                low, high = part.split("-", 1)
                wanted.update(range(int(low), int(high) + 1))
            else:
                wanted.add(int(part))
        chunks = []
        for index, block in enumerate(blocks, 1):
            if index not in wanted:
                continue
            chunks.append(
                f"### {index:02d} [{stamp(block['start'])}–{stamp(block['end'])}]\n"
                f"{clean(block['text'])}\n"
            )
        print("\n".join(chunks) if chunks else "no matching blocks")
        return 0

    markdown = render(payload, blocks, args.window)

    if args.out:
        Path(args.out).expanduser().resolve().write_text(markdown, encoding="utf-8")
        print(f"wrote {args.out} ({len(blocks)} blocks)")
    else:
        print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
