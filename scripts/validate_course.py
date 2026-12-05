#!/usr/bin/env python3
"""Validate a coursecraft topic against its ledger and file layout.

Usage:
    python3 scripts/validate_course.py <主题目录>
    python3 scripts/validate_course.py <工作目录> --json

Exit codes: 0 clean, 1 warnings only, 2 errors.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

STATUS_ORDER = {
    "未开始": 0,
    "素材中": 1,
    "已出卡": 2,
    "已讲": 3,
    "已交付": 4,
    "已验收": 5,
}
EMPTY = {"", "—", "-", "–", "无"}
ID_RE = re.compile(r"^\d+\.\d+$")
POINT_RE = re.compile(r"^(\d+\.\d+)(?:\s+(.*))?$")
MODULE_RE = re.compile(r"^(\d+)\.")


def cells(line: str) -> list[str]:
    parts = [part.strip() for part in line.strip().strip("|").split("|")]
    return parts


def parse_ledger(plan_text: str) -> tuple[list[dict], list[str]]:
    rows: list[dict] = []
    problems: list[str] = []
    header_seen = False
    for number, line in enumerate(plan_text.splitlines(), 1):
        if not line.strip().startswith("|"):
            continue
        parts = cells(line)
        if "知识点" in parts and "状态" in parts:
            header_seen = True
            if len(parts) != 7:
                problems.append(f"台账表头第 {number} 行有 {len(parts)} 列，应为 7 列")
            continue
        if not header_seen:
            continue
        if all(set(part) <= set("-: ") for part in parts):
            continue
        point_match = POINT_RE.match(parts[1]) if len(parts) > 1 else None
        if not point_match:
            continue
        if len(parts) != 7:
            problems.append(f"第 {number} 行有 {len(parts)} 列，应为 7 列：{line.strip()}")
            continue
        module, point_label, prereq, source, card, deliverable, status = parts
        point = point_match.group(1)
        rows.append(
            {
                "line": number,
                "module": module,
                "point": point,
                "label": point_label,
                "prereq": prereq,
                "source": source,
                "card": card,
                "deliverable": deliverable,
                "status": status,
            }
        )
    if not header_seen:
        problems.append("没有找到课程台账表头（需要包含 知识点 和 状态 两列）")
    if not rows:
        problems.append("课程台账没有知识点行")
    return rows, problems


def card_path(topic: Path, name: str) -> Path:
    return topic / "知识库" / name


def validate_topic(topic: Path) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    plan = topic / "学习计划.md"
    if not plan.exists():
        return [f"缺少 {plan}"], warnings

    rows, problems = parse_ledger(plan.read_text(encoding="utf-8"))
    errors.extend(problems)

    seen: dict[str, dict] = {}
    for row in rows:
        point = row["point"]
        if point in seen:
            errors.append(f"{point} 在台账里重复（第 {seen[point]['line']} 行和第 {row['line']} 行）")
        seen[point] = row

    for row in rows:
        point, status = row["point"], row["status"]
        if status not in STATUS_ORDER:
            errors.append(f"{point} 的状态 `{status}` 不在允许值里")
            continue

        prereq = row["prereq"]
        if prereq not in EMPTY:
            for token in re.split(r"[、,，/ ]+", prereq):
                token = token.strip()
                if not token or token in EMPTY or not ID_RE.match(token):
                    continue
                other = seen.get(token)
                if other is None:
                    errors.append(f"{point} 的前置 {token} 不在台账里")
                    continue
                other_status = other["status"]
                if other_status not in STATUS_ORDER:
                    continue
                if STATUS_ORDER[status] >= STATUS_ORDER["已讲"] and STATUS_ORDER[other_status] < STATUS_ORDER["已讲"]:
                    errors.append(
                        f"{point} 已是 {status}，前置 {token} 仍是 {other_status}（跳级）"
                    )
                elif STATUS_ORDER[status] >= STATUS_ORDER["已出卡"] and STATUS_ORDER[other_status] < STATUS_ORDER["已出卡"]:
                    warnings.append(f"{point} 已有卡，前置 {token} 仍停在 {other_status}")

        if STATUS_ORDER[status] >= STATUS_ORDER["已出卡"]:
            if row["source"] in EMPTY:
                warnings.append(f"{point} 已出卡但没有登记素材")
            name = row["card"]
            if name in EMPTY:
                errors.append(f"{point} 已出卡但台账没写知识卡文件名")
            elif not card_path(topic, name).exists():
                errors.append(f"{point} 的知识卡不存在：知识库/{name}")

        if STATUS_ORDER[status] >= STATUS_ORDER["已交付"]:
            module_match = MODULE_RE.match(row["module"])
            if not module_match:
                errors.append(f"{point} 的模块名不成格式：{row['module']}")
            else:
                prefix = f"M{module_match.group(1)}-"
                outputs = topic / "产出"
                if not outputs.exists() or not any(
                    path.name.startswith(prefix) for path in outputs.iterdir()
                ):
                    errors.append(f"{point} 已标 {status}，但 产出/ 下没有 {prefix}* 文件")

    if not (topic / "复习.md").exists():
        warnings.append("缺少 复习.md，答错的内容没有地方沉淀")

    card_dir = topic / "知识库"
    if card_dir.exists():
        for path in sorted(card_dir.glob("*.md")):
            text = path.read_text(encoding="utf-8")
            if "## 来源" not in text and "来源与时间戳" not in text:
                warnings.append(f"{path.name} 缺少来源/时间戳")
            if "待验证" not in text:
                warnings.append(f"{path.name} 没有“待验证”段，检查是否把推断写成了事实")

    missing_deliverable = [
        row["point"] for row in rows
        if row["deliverable"] in EMPTY and row["status"] != "未开始"
    ]
    if missing_deliverable:
        warnings.append(
            "以下已开始的知识点没有模块交付物：" + "、".join(missing_deliverable)
        )

    return errors, warnings


def topic_dirs(path: Path) -> list[Path]:
    if (path / "学习计划.md").exists():
        return [path]
    return sorted(
        child for child in path.iterdir()
        if child.is_dir() and (child / "学习计划.md").exists()
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", help="主题目录，或包含多个主题的工作目录")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    args = parser.parse_args()

    root = Path(args.path).expanduser().resolve()
    if not root.exists():
        print(f"路径不存在：{root}", file=sys.stderr)
        return 2

    report = []
    total_errors = 0
    total_warnings = 0
    for topic in topic_dirs(root):
        errors, warnings = validate_topic(topic)
        total_errors += len(errors)
        total_warnings += len(warnings)
        report.append(
            {"topic": str(topic), "errors": errors, "warnings": warnings}
        )

    if not report:
        print("没有找到包含 学习计划.md 的主题目录", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps({"topics": report, "errors": total_errors, "warnings": total_warnings}, ensure_ascii=False, indent=1))
    else:
        for item in report:
            print(f"\n## {item['topic']}")
            if not item["errors"] and not item["warnings"]:
                print("通过")
            for message in item["errors"]:
                print(f"阻塞：{message}")
            for message in item["warnings"]:
                print(f"警告：{message}")
        print(f"\n合计：{total_errors} 个阻塞，{total_warnings} 个警告")

    if total_errors:
        return 2
    if total_warnings:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
