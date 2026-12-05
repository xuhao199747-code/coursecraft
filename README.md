# Coursecraft · 课程锻造

把「我想学 X」或一份外部课程，变成一条能持续推进的学习流水线：课程地图 → 素材 → 知识卡 → 讲课 → 复盘。

## 它解决什么

- 不靠收藏夹学习：每个知识点最后都落成一张能独立读的知识卡。
- 不把视频全看一遍：只读平台字幕，视频和音轨都不下载；没字幕就换一个视频。
- 不把讲师的话当事实：知识卡区分事实、观点、推断和未验证。
- 不只给资料：按进度讲课、答疑、复盘，一次一个点。
- 不只攒笔记：每个模块要交一件可验收的产出，没有交付物不算学完。

## 安装

全局技能目录：

```bash
git clone https://github.com/xuhao199747-code/coursecraft.git ~/.agents/skills/coursecraft
```

Multica / Codex 会在新会话中扫描 `~/.agents/skills/`，识别 `SKILL.md` 后即可通过 `$coursecraft` 调用。

依赖：

- `trafilatura`（可选，网页正文更干净）：`pip install trafilatura`
- `markitdown`（可选，读本地 PDF/Word）：`pip install markitdown`
- `yt-dlp`：`uv tool install yt-dlp`
- `ffmpeg` / `mlx_whisper`：仅当用户明确同意下载音轨时才需要

上面的可选项都不装也能用：网页走内置提取，本地只读 md/txt/html，视频只读平台字幕。

## 主提示词只需要三行

不要把流程细节写进 Agent 主提示词，交给 Skill：

```text
你是大王的专属学习教练。
遇到学习、找视频、讲课、答疑、复盘类请求，先使用 $coursecraft，并遵循它的流程。
学习目录固定为 /Users/mac/Documents/vibcoding/学习；每次先读 索引.md 和对应主题的 学习计划.md。
```

只有在 Skill 没被自动触发时，才需要补一句“学习类任务必须先用 `$coursecraft`”。

## 数据放哪

Skill 只放流程和脚本，学习内容不放仓库：

```text
/Users/mac/Documents/vibcoding/学习/
  索引.md
  <主题>/
    学习计划.md
    素材库/视频清单.md
    知识库/<知识点>.md
```

## 怎么用

```text
$coursecraft 我想系统学 Agent 架构，先给我排课
$coursecraft 把这两个视频消化掉，做成知识卡
$coursecraft 给我讲 Agent 和 Workflow 的区别
$coursecraft 继续
$coursecraft 体检，看看整体到哪了
```

## 课程结构

```text
模块（5–8 个能力块）
  └── 知识点（每个模块 3–6 个，带前置）
        └── 知识卡（一个知识点一张，能独立读）
              └── 交付物（一个模块一件，可验收）
```

`学习计划.md` 顶部有课程台账，一行一个知识点，状态从 `未开始` 走到 `已验收`。台账是“整体到哪了”的唯一入口。

复习记在 `复习.md`：错题、掌握度、下次复习日期，按 1 / 3 / 7 / 21 天推进。

“给我讲”会直接讲；没有知识卡时先消化再讲，不会用流程说明代替讲课。

## 怎么更新

已安装的机器：

```bash
git -C ~/.agents/skills/coursecraft pull
```

修改后提交：

```bash
cd ~/.agents/skills/coursecraft
git add -A
git commit -m "feat: ..."
git push
```

发一个可回溯的版本：

```bash
git tag v0.8.0
git push --tags
```

更新后新开一个会话，让 Agent 重新扫描技能。

## 目录

```text
SKILL.md                  入口与硬规则
references/curriculum.md  课程编排
references/source-discovery.md  全网找素材
references/ingest.md      字幕读取与无字幕处理
references/distill.md     知识卡写法
references/coaching.md    讲课与问答
references/audit.md       课程体检
scripts/ingest.py         字幕采集
scripts/read_source.py    统一只读入口：按链接/文件类型分派
scripts/outline.py        逐字稿切段，出骨架
scripts/bili_subtitles_browser.js  单条链接，走已登录浏览器取 B 站字幕
scripts/bili_batch.js     批量搜索/批量取字幕，输出覆盖率清单
scripts/youtube_subs.py   YouTube 只取字幕
scripts/webtext.py        公开长文抓正文
scripts/validate_course.py  课程台账与文件结构校验
scripts/test_scripts.py   离线单元测试
```

## 校验

```bash
python3 scripts/test_scripts.py
python3 scripts/validate_course.py "/path/to/学习/AI产品经理学习路径"
python3 -m py_compile scripts/*.py
```

Skill 结构校验使用 `skill-creator` 的 `quick_validate.py`。
