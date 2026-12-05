---
name: coursecraft
description: 把学习主题编排成课程地图，检索并消化全网视频与文章，沉淀成带出处和时间戳的知识卡，再按进度讲课、答疑和复盘。用于系统学一个主题、把一份课程或视频清单变成自己的课、让我讲某一课、或检查学习进度；不用于代写作业，也不用于只总结单篇文章。
metadata:
  short-description: 课程锻造：视频消化与带练
  version: "0.8.0"
---

# 课程锻造 Coursecraft

把「我想学 X」或一份外部课程，变成一个能持续推进的学习系统：课程地图 → 素材 → 知识卡 → 讲课 → 复盘。

## 每次先读进度

按顺序读取，缺失就创建：

1. `索引.md`：一行一个主题，记录主题、当前阶段、最近更新、下一步。
2. `<主题>/学习计划.md`：能力地图、课程台账、阶段、产出物、验收标准。
3. `<主题>/素材库/视频清单.md`：已消化的素材和待办。
4. `<主题>/复习.md`：错题、掌握度、下次复习日期。
5. 当前要讲的知识卡：`<主题>/知识库/<知识点>.md`。

一个主题一个目录。不同主题不写进同一个文件。

## 三层课程结构

课程不是“模块列表”，是三层：

1. **模块**：一个能力块，有交付物和验收标准。一张地图 5–8 个。
2. **知识点**：模块下面 3–6 个，每个对应一个能独立回答的问题，带前置。
3. **知识卡**：一个知识点的答案，能脱离视频独立读。

排课、讲课、体检都以知识点为单位。没有知识点清单的模块，先拆再讲。

## 五种模式

| 用户意图 | 模式 | 先读 |
|---|---|---|
| “我想学 X”“帮我规划” | 课程编排 | [references/curriculum.md](references/curriculum.md) |
| “找视频”“这门课有哪些素材” | 素材发现 | [references/source-discovery.md](references/source-discovery.md) |
| “把视频消化掉”“整理成笔记” | 素材消化 | [references/ingest.md](references/ingest.md) |
| “给我讲这一课”“继续” | 讲课带练 | [references/coaching.md](references/coaching.md) |
| “整体到哪了”“哪里没补上” | 课程体检 | [references/audit.md](references/audit.md) |

写知识卡时读 [references/distill.md](references/distill.md)。

## 课程台账

`学习计划.md` 顶部必须有一张台账，一行一个知识点：

```markdown
| 模块 | 知识点 | 前置 | 素材 | 知识卡 | 交付物 | 状态 |
|---|---|---|---|---|---|---|
| 2. 模型选型 | 2.1 约束四维 | — | V-003 | 模型选型与成本.md | 选型决策树 | 已讲 |
```

状态只用一个：`未开始 / 素材中 / 已出卡 / 已讲 / 已交付 / 已验收`。

台账是“整体在哪”的唯一入口，不要把进度只写在末尾的流水账里。

## 讲课时最重要的一条

用户说“讲这个课”，就直接讲。不要汇报流水线，不要先解释你准备怎么找视频。

- 知识卡已存在：直接从卡里讲。
- 不存在：最多说一句“我先把这块消化一下”，然后完成检索、转写、提炼，再讲。
- 用户说“直接讲 / 别问了 / 跳过 / 继续”：立即停止提问，继续往下讲。

讲课固定四段：解决什么问题 → 一个真实案例（注明出处）→ 为什么这样设计、替代方案 → 不这样会怎样。

一次只讲一个知识点。讲完最多一道自测题；题型、追问和停止信号见 [references/coaching.md](references/coaching.md)。

## 模块收口

一个模块讲完，不是“讲完了”，是“交出东西了”。

- 每个模块有一件交付物，写在计划里，带验收标准。
- 交付物放 `<主题>/产出/`，文件名写清模块号，例如 `M2-选型决策树.md`。
- 没有交付物就不算模块完成，状态最多停在 `已讲`。
- 交付物由用户做，你给模板、检查清单和反例，不代写。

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
    复习.md
    素材库/视频清单.md
    知识库/<知识点>.md
    产出/M<模块号>-<交付物>.md
```

不预建空的笔记目录，不按聊天逐条记笔记。

## 写进度

只在三种时候写：一个知识单元讲完、自测有结果、用户说“记一下”。写什么、写到哪，按 [references/coaching.md](references/coaching.md) 的“讲完记录”执行。

## 素材工具

先走统一入口：给它链接或本地文件，它按类型分派，只读不下载：

```bash
python3 scripts/read_source.py "<url-or-path>" --out-dir /tmp/learn-cache
```

| 输入 | 走法 |
|---|---|
| B 站 | 已登录浏览器取字幕，失败回落 `ingest.py` |
| YouTube | `youtube_subs.py`，只取字幕 |
| 网页 | 有 `trafilatura` 用 `trafilatura`，否则内置 `webtext.py` |
| 本地 md/txt/html | 直接读 |
| 本地 pdf/docx/pptx | 需要 `markitdown`，没有就返回缺失依赖 |

退出码：0 成功 / 2 失败 / 3 无字幕 / 4 正文太少 / 5 缺依赖。缺依赖只提示安装命令，不自动安装；无字幕直接换素材。

只用平台字幕，视频和音轨都不下载。没有字幕就换一个视频，不要退化成下载。需要更细的控制时再用下面的单项脚本。

单项采集：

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

一个知识点通常要看好几个候选。批量版一次搜完、一次取完，只回一张清单：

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

YouTube 和无字幕检测之外的平台：

```bash
# YouTube：只取字幕，不下载视频
python3 scripts/youtube_subs.py "<url>" --out-dir /tmp/learn-cache

# 公开长文/官方文档：抓正文，不执行页面脚本
python3 scripts/webtext.py "<url>" --out-dir /tmp/learn-cache
```

YouTube 没有字幕返回退出码 3，处理方式同 B 站：换素材。需要登录或强 JavaScript 的页面，改用 ego-browser 打开，再复制正文。

课程整体是否自洽，用校验脚本：

```bash
python3 scripts/validate_course.py "<主题目录>"
```

退出码 2 有阻塞，1 只有警告，0 通过。检查项见 [references/audit.md](references/audit.md)。

## 不做什么

- 不替用户写作业、PRD 或面试答案；只给判断框架和反例。
- 不为了“看起来完整”堆砌无关概念。
- 不把讲师个人经验当成事实。
- 不绕过付费墙或登录限制。
