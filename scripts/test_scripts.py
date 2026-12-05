#!/usr/bin/env python3
"""Offline tests for coursecraft scripts. No network, no media."""

from __future__ import annotations

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


def load(name: str):
    spec = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


outline = load("outline")
validator = load("validate_course")
youtube = load("youtube_subs")
webtext = load("webtext")
read_source = load("read_source")


class OutlineTests(unittest.TestCase):
    def test_stamp(self):
        self.assertEqual(outline.stamp(0), "00:00")
        self.assertEqual(outline.stamp(65), "01:05")
        self.assertEqual(outline.stamp(3600), "60:00")

    def test_clean(self):
        self.assertEqual(outline.clean(" 你 好 [注] "), "你好（注）")

    def test_build_blocks_splits_on_gap_and_window(self):
        segments = [
            {"start": 0, "end": 2, "text": "第一句。"},
            {"start": 5, "end": 7, "text": "第二句。"},
            {"start": 7, "end": 20, "text": "最后一句。"},
        ]
        blocks = outline.build_blocks(segments, window=10, gap=1)
        self.assertEqual(len(blocks), 3)
        self.assertEqual(blocks[0]["text"], "第一句。")
        self.assertEqual(blocks[-1]["start"], 7)

    def test_empty_segments_are_skipped(self):
        blocks = outline.build_blocks(
            [{"start": 0, "end": 1, "text": "  "}, {"start": 2, "end": 3, "text": "有效。"}],
            window=45,
            gap=1,
        )
        self.assertEqual(len(blocks), 1)
        self.assertEqual(blocks[0]["text"], "有效。")


class ValidatorTests(unittest.TestCase):
    def make_topic(self) -> Path:
        tmp = Path(tempfile.mkdtemp())
        topic = tmp / "主题"
        (topic / "知识库").mkdir(parents=True)
        (topic / "产出").mkdir()
        (topic / "知识库" / "a.md").write_text(
            "# A\n\n> 结论\n\n## 来源与时间戳\n\n- 官方文档\n\n## 待验证\n\n- 无\n",
            encoding="utf-8",
        )
        (topic / "产出" / "M1-表.md").write_text("交付物", encoding="utf-8")
        (topic / "复习.md").write_text("# 复习\n", encoding="utf-8")
        (topic / "学习计划.md").write_text(
            """# 计划

| 模块 | 知识点 | 前置 | 素材 | 知识卡 | 交付物 | 状态 |
|---|---|---|---|---|---|---|
| 1. 模块 | 1.1 点 | — | V-001 | a.md | 表 | 已交付 |
| 1. 模块 | 1.2 点 | 1.1 | V-001 | a.md | 表 | 已出卡 |
""",
            encoding="utf-8",
        )
        return topic

    def test_clean_topic(self):
        topic = self.make_topic()
        errors, warnings = validator.validate_topic(topic)
        self.assertEqual(errors, [])
        self.assertEqual(warnings, [])

    def test_prerequisite_jump_is_error(self):
        topic = self.make_topic()
        plan = topic / "学习计划.md"
        text = plan.read_text(encoding="utf-8")
        text = text.replace("| 1.1 点 | — | V-001 | a.md | 表 | 已交付 |", "| 1.1 点 | — | V-001 | a.md | 表 | 未开始 |")
        text = text.replace("| 1.2 点 | 1.1 | V-001 | a.md | 表 | 已出卡 |", "| 1.2 点 | 1.1 | V-001 | a.md | 表 | 已讲 |")
        plan.write_text(text, encoding="utf-8")
        errors, _ = validator.validate_topic(topic)
        self.assertTrue(any("跳级" in message for message in errors), errors)

    def test_bad_column_count_is_error(self):
        topic = self.make_topic()
        plan = topic / "学习计划.md"
        plan.write_text(
            plan.read_text(encoding="utf-8").replace(
                "| 1. 模块 | 1.2 点 | 1.1 | V-001 | a.md | 表 | 已出卡 |",
                "| 1. 模块 | 1.2 点 | 1.1 | V-001 | a.md | 已出卡 |",
            ),
            encoding="utf-8",
        )
        errors, _ = validator.validate_topic(topic)
        self.assertTrue(any("列" in message for message in errors), errors)

    def test_missing_card_is_error(self):
        topic = self.make_topic()
        (topic / "知识库" / "a.md").unlink()
        errors, _ = validator.validate_topic(topic)
        self.assertTrue(any("知识卡不存在" in message for message in errors), errors)


class YoutubeTests(unittest.TestCase):
    def test_parse_vtt(self):
        sample = """WEBVTT

00:00:00.000 --> 00:00:02.500 align:start
<c>第一句</c>

00:00:02.500 --> 00:00:05.000
第一句
第二句
"""
        segments = youtube.parse_vtt(sample)
        self.assertEqual(len(segments), 2)
        self.assertEqual(segments[0]["text"], "第一句")
        self.assertEqual(segments[1]["start"], 2.5)
        self.assertEqual(segments[1]["end"], 5.0)

    def test_choose_subtitle_prefers_chinese(self):
        paths = [Path("a.en.vtt"), Path("a.zh-Hans.vtt")]
        self.assertEqual(youtube.choose_subtitle(paths).name, "a.zh-Hans.vtt")


class WebtextTests(unittest.TestCase):
    def test_extract_drops_script_and_keeps_blocks(self):
        raw = """<html><head><title>标题</title></head><body>
        <script>var x = 1;</script>
        <h1>小节</h1><p>第一段。</p><p>第二段。</p>
        </body></html>"""
        title, text = webtext.extract(raw)
        self.assertEqual(title, "标题")
        self.assertIn("第一段。", text)
        self.assertNotIn("var x", text)


class ReadSourceTests(unittest.TestCase):
    def test_detect_routes_by_type(self):
        self.assertEqual(read_source.detect("https://www.bilibili.com/video/BV1xx411c7mD"), "bilibili")
        self.assertEqual(read_source.detect("BV1xx411c7mD"), "bilibili")
        self.assertEqual(read_source.detect("https://youtu.be/jNQXAC9IVRw"), "youtube")
        self.assertEqual(read_source.detect("https://example.com/post"), "web")

    def test_detect_existing_path_is_file(self):
        handle = tempfile.NamedTemporaryFile(suffix=".md", delete=False)
        handle.write(b"# hi")
        handle.close()
        self.assertEqual(read_source.detect(handle.name), "file")
        Path(handle.name).unlink()

    def test_last_json_reads_trailing_object(self):
        output = "log line\n{\"status\": \"ok\"}\nnoise\n"
        self.assertEqual(read_source.last_json(output), {"status": "ok"})
        self.assertIsNone(read_source.last_json("nothing here"))

    def test_read_text_file(self):
        tmp = Path(tempfile.mkdtemp())
        source = tmp / "笔记.md"
        source.write_text("# 标题\n\n正文内容。", encoding="utf-8")
        out_dir = tmp / "out"
        out_dir.mkdir()
        result = read_source.read_file(source, out_dir)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["kind"], "text")
        self.assertEqual(result["title"], "笔记")
        self.assertEqual(result["chars"], len("# 标题\n\n正文内容。"))
        self.assertTrue(Path(result["out"]).exists())

    def test_read_html_file(self):
        tmp = Path(tempfile.mkdtemp())
        source = tmp / "page.html"
        source.write_text("<html><head><title>页面</title></head><body><p>正文。</p></body></html>", encoding="utf-8")
        out_dir = tmp / "out"
        out_dir.mkdir()
        result = read_source.read_file(source, out_dir)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["title"], "页面")
        self.assertIn("正文。", result["first"])

    def test_unknown_suffix_is_unsupported(self):
        tmp = Path(tempfile.mkdtemp())
        source = tmp / "data.bin"
        source.write_bytes(b"\x00\x01")
        result = read_source.read_file(source, tmp)
        self.assertEqual(result["status"], "unsupported")

    def test_doc_without_markitdown_reports_dependency(self):
        if read_source.available("markitdown"):
            self.skipTest("markitdown installed")
        tmp = Path(tempfile.mkdtemp())
        source = tmp / "paper.pdf"
        source.write_bytes(b"%PDF-1.4")
        result = read_source.read_file(source, tmp)
        self.assertEqual(result["status"], "missing_dependency")
        self.assertIn("markitdown", result["hint"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
