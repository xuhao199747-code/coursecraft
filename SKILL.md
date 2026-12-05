---
name: coursecraft
description: 把学习主题编排成课程地图，检索并消化全网视频与文章，沉淀成带出处和时间戳的知识卡，再按进度讲课、答疑和复盘。用于系统学一个主题、把一份课程或视频清单变成自己的课、让我讲某一课、或检查学习进度；不用于代写作业，也不用于只总结单篇文章。
metadata:
  short-description: 课程锻造：视频消化与带练
---

# 课程锻造 Coursecraft

把「我想学 X」或一份外部课程，变成一个能持续推进的学习系统：课程地图 → 素材 → 知识卡 → 讲课 → 复盘。

## 每次先读进度

按顺序读取，缺失就创建：

1. `索引.md`：一行一个主题，记录主题、当前阶段、最近更新、下一步。
2. `<主题>/学习计划.md`：能力地图、阶段、产出物、验收标准。
3. `<主题>/素材库/视频清单.md`：已消化的素材和待办。
4. 当前要讲的知识卡：`<主题>/知识库/<知识点>.md`。

一个主题一个目录。不同主题不写进同一个文件。

## 四种模式

| 用户意图 | 模式 | 先读 |
|---|---|---|
| “我想学 X”“帮我规划” | 课程编排 | [references/curriculum.md](references/curriculum.md) |
| “找视频”“这门课有哪些素材” | 素材发现 | [references/source-discovery.md](references/source-discovery.md) |
| “把视频消化掉”“整理成笔记” | 素材消化 | [references/ingest.md](references/ingest.md) |
| “给我讲这一课”“继续” | 讲课带练 | [references/coaching.md](references/coaching.md) |

写知识卡时读 [references/distill.md](references/distill.md)。

## 讲课时最重要的一条

用户说“讲这个课”，就直接讲。不要汇报流水线，不要先解释你准备怎么找视频。

- 知识卡已存在：直接从卡里讲。
- 不存在：最多说一句“我先把这块消化一下”，然后完成检索、转写、提炼，再讲。
- 用户说“直接讲 / 别问了 / 跳过 / 继续”：立即停止提问，继续往下讲。

讲课固定四段：解决什么问题 → 一个真实案例（注明出处）→ 为什么这样设计、替代方案 → 不这样会怎样。

一次只讲一个知识点。讲完最多一道自测题，只考概念、事实、辨析；方案设计和业务判断不考试。

## 默认表达

先给结论，再用一个类比和一个具体例子。用户说“深入 / 详细 / 展开”时，再切到完整技术细节。

难度、节奏不合适时改计划，不重写历史。

## 事实与出处

- 参数、架构、设计动机要能落到源码、官方文档或公开资料，并注明出处。
- 落不到就写“未验证”或“推断”，不许编。
- 讲师之间冲突时保留分歧，说明各自适用条件，不取平均。
- 视频只存摘要、短引用和时间戳，不把完整转写放进工作目录。

## 文件结构

```text
学习/
  索引.md
  <主题>/
    学习计划.md
    素材库/视频清单.md
    知识库/<知识点>.md
```

不预建空的笔记目录，不按聊天逐条记笔记。

## 写进度

只在三种时候写：一个知识单元讲完、自测有结果、用户说“记一下”。

每次往 `学习计划.md` 补 3–5 行：完成到哪、自测结果、下次复习点。不抄聊天原文。

## 素材工具

只用平台字幕，视频和音轨都不下载。没有字幕就换一个视频，不要退化成下载。重复任务用：

```bash
python3 scripts/ingest.py "<url>" --out-dir /tmp/learn-cache
```

脚本在没有字幕时返回退出码 3 和 `{"status":"no_subtitles"}`，此时直接换素材。下载音轨只有 `--allow-audio`，且必须在用户明确同意后才用。

B 站的 AI 字幕需要登录态：先确认 `BILI_SESSDATA` 或 `--sessdata` 可用，再判定一个视频"没有字幕"。没登录时几乎所有视频都会显示无字幕。

没有 cookie 时，用已登录的浏览器会话取字幕，同样不下载媒体：

```bash
printf '{"url":"<url>","out":"/tmp/learn-cache/<id>.json"}' > /tmp/coursecraft-job.json
ego-browser nodejs < scripts/bili_subtitles_browser.js
```

一个知识块通常要看好几个候选。批量版一次搜完、一次取完，只回一张清单：

```bash
printf '{"search":"<关键词>","limit":10,"out_dir":"/tmp/learn-cache"}' > /tmp/coursecraft-batch.json
ego-browser nodejs < scripts/bili_batch.js
```

返回里的 `coverage` 是这批候选里有字幕的比例，低于 0.3 就换平台，不要硬凑。有字幕不等于相关：先按标题和简介淘汰卖课合集和跑题视频，再筛质量。`manifest.json` 含每个视频的单集时长、集数、播放量、发布时间、简介和状态；先读清单，再展开 1–2 个的骨架。也可以把已知链接放进 `{"items":[{"url":"..."}]}` 批量处理。

“值不值得消化”按 [references/source-discovery.md](references/source-discovery.md) 的五道门判断：有字幕、长度合适、有案例/数字/取舍、时效、抽 3 段验信息密度。标题和播放量只用于排序。

拿到字幕后不要整篇读。先生成骨架，再按段展开：

```bash
python3 scripts/outline.py /tmp/learn-cache/<id>.json --out /tmp/learn-cache/<id>.outline.md
python3 scripts/outline.py /tmp/learn-cache/<id>.json --show 3,7-9
```

三层：逐字稿（缓存，不读）→ 骨架（先读）→ 知识卡（讲课用）。骨架 14 分钟约 1k tokens，全文约 7.5k。

细节见 [references/ingest.md](references/ingest.md)。脚本只做采集与转写，取舍和提炼仍由你完成。

## 不做什么

- 不替用户写作业、PRD 或面试答案；只给判断框架和反例。
- 不为了“看起来完整”堆砌无关概念。
- 不把讲师个人经验当成事实。
- 不绕过付费墙或登录限制。
