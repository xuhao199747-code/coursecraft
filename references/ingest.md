# 素材消化

目标：把视频或长文变成可引用的结构化素材，而不是一份逐字稿。

## 顺序

1. 只查平台字幕，不碰媒体流。视频文件、音轨都不下载。
2. 有字幕：先出骨架，再按需展开段落。
3. 没有字幕：直接判定这个视频不可用，换一个有字幕的视频，不要退化成下载。
4. 提炼成知识卡，原始字幕留在缓存，不进工作目录。

用户要的是"老师讲了什么"，字幕就是全部信息，画面不提供额外内容。只有明确要看 PPT 或操作演示时，才单独走抽帧，且要提前说明。

## 三层素材

| 层 | 文件 | 体积参考 | 谁读 |
|---|---|---|---|
| 逐字稿 | `<id>.json` | 14 分钟约 40KB / 7.5k tokens | 只在看不清时回查 |
| 骨架 | `<id>.outline.md` | 同视频约 4KB / 1k tokens | 默认先读这个 |
| 知识卡 | `知识库/<点>.md` | 1–2KB | 讲课时读 |

实测（V-001，14:49）：5010 字原文，21 段骨架，骨架 4.4KB。先读骨架定位，再只展开 3–4 段，读入量大约是全文的 1/5。

```bash
# 出骨架
python3 scripts/outline.py /tmp/learn-cache/<id>.json --out /tmp/learn-cache/<id>.outline.md

# 只展开某几段
python3 scripts/outline.py /tmp/learn-cache/<id>.json --show 3,7-9
```

规则：**先读骨架，再决定展开哪几段**。不要一上来把逐字稿整篇读进来。骨架里的"线索"只是首尾各 26 字，用于定位，不是摘要。

## 用脚本

```bash
python3 scripts/ingest.py "<url>" --out-dir /tmp/learn-cache
```

### 浏览器登录态（推荐，B 站）

不导出 cookie，直接借用已登录的 ego-browser 会话取字幕：

```bash
printf '{"url":"<url>","out":"/tmp/learn-cache/<id>.json"}' > /tmp/coursecraft-job.json
ego-browser nodejs < scripts/bili_subtitles_browser.js
```

输出 `{"status":"ok","segments":N}` 即成功；`not_logged_in` 说明浏览器会话没登录；`no_subtitles` 说明这个视频确实没有 AI 字幕，换一个。

实测（2026-12）：带登录态时 B 站 AI 字幕基本都有，1–2 秒返回，不下载任何媒体。

常用参数：

- `--language zh`：指定语言，默认自动。
- `--model mlx-community/whisper-large-v3-turbo`：Apple Silicon 默认模型。
- `--cookies-from-browser chrome`：需要登录态时使用；先确认用户允许。
- `--sessdata <值>`（或环境变量 `BILI_SESSDATA`）：B 站登录态。**没有它，大多数 AI 字幕拿不到**——实测未登录时 `nav.isLogin=false`，字幕列表为空。
- `--audio <file>`：跳过下载，直接转写本地音频。
- `--allow-audio`：唯一允许下载音轨的开关，默认关闭；只在用户明确同意时使用。
- `--probe`：只检查 B 站是否已有字幕，不下载、不转写。
- `--keep-audio`：转写后保留音频；默认转完即删。
- `--force`：已有转写也重新处理；默认命中缓存直接返回。

输出：

```text
/tmp/learn-cache/
  <id>.json       # 元数据 + 分段转写
  <id>.srt        # 有字幕时保留
```

同一视频默认只处理一次。缓存命中直接返回，不联网。

没有字幕时脚本以退出码 3 结束，并输出：

```json
{"status":"no_subtitles","title":"...","action":"pick_another_video"}
```

看到这个结果就换视频，不要重试，也不要偷偷加 `--allow-audio`。

### YouTube

只取字幕，不下载媒体：

```bash
python3 scripts/youtube_subs.py "<url>" --out-dir /tmp/learn-cache
```

- 优先中文，其次英文；输出与 `ingest.py` 相同的 transcript JSON，可直接接 `outline.py`。
- 退出码 3 表示这个视频没有可用字幕，按 B 站同样的规则换素材。
- 需要登录的视频不处理，不绕过权限。

### 公开长文

```bash
python3 scripts/webtext.py "<url>" --out-dir /tmp/learn-cache
```

输出 `web-<hash>.json`，正文在 `text` 字段。适合官方文档、博客和多数公开文章。

- 正文少于 200 字返回退出码 4，通常是页面需要 JavaScript 或登录，改用 ego-browser 打开。
- 长文提炼顺序：标题与结论 → 小节标题 → 每节要点。不要整篇复制进知识卡。
- 页面里的代码块和表格会变成纯文本，引用时回原文核对。

换视频的动作固定三步：

1. 记下原标题和它缺少的能力点，写进 `素材库/视频清单.md` 的待办。
2. 用同一个知识点换关键词再搜 2–3 个候选。
3. 只对候选做 `--probe`，挑一个 `has_subtitles: true` 的。

如果连续几个候选都无字幕，先检查登录态，再考虑换平台（知乎、公众号图文、官方文档）。

## 有字幕和没字幕的差别（实测，2026-12）

- 未登录 B 站 API：`nav.isLogin=false`，`/x/player/wbi/v2` 返回的 `subtitle.subtitles` 为空，即使页面能看到“AI 字幕”。
- 登录后（带 `SESSDATA`）：该字段通常会出现 `ai-zh` 条目。这条路径只取一个小 JSON，仍然不下载任何媒体。
- 所以“没有字幕”多数不是视频真的没有，而是没带登录态。先补 `SESSDATA`，再判定视频不可用。

## 手动兜底

```bash
yt-dlp --list-subs "<url>"
yt-dlp -f bestaudio/best -x --audio-format m4a -o "/tmp/learn-cache/%(id)s.%(ext)s" "<url>"
```

转写用 `mlx_whisper`（Apple Silicon）或 `faster-whisper`。长视频分段跑，保留时间戳。

## 转写质量

- 专有名词、英文缩写、数字容易错，提炼时按上下文校正并在知识卡里用正确写法。
- 听不清或明显矛盾的地方，标“转写存疑”，不要猜。
- 讲师的个人经验、预测、价值判断，与可验证事实分开。

## 版权与存储

- 完整转写只放临时缓存，不提交到工作目录，不对外分发。
- 工作目录只存：摘要、短引用、时间戳、来源链接。
- 不绕过付费墙、登录限制或平台权限。

## 哪些情况真的不用下载

- B 站官方字幕或 AI 字幕可见时，`--probe` 会显示 `has_subtitles: true`，可直接读取。
- YouTube 有字幕时，`yt-dlp --skip-download --write-subs` 只取字幕文件。
- 没有字幕时默认不做任何下载，换视频。这是取舍：覆盖率换零媒体接触。

## 长文和播客

- 长文：先抽目录和结论，再按小节提炼。
- 播客：同视频流程；没有画面时更依赖转写，注意区分主持人和嘉宾。
- 多来源：同一知识点合并成一张卡，冲突单独列。
