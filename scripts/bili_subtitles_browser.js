// Read Bilibili AI subtitles through an already-logged-in ego-browser session.
//
// No cookie export, no media download. The browser's own login state is used
// for a single JSON request.
//
// Usage:
//   1. write /tmp/coursecraft-job.json  {"url": "...", "out": "..."}
//   2. ego-browser nodejs < scripts/bili_subtitles_browser.js
//
// Output: {"status":"ok","segments":N,"out":"..."} or {"status":"no_subtitles"}
// or {"status":"not_logged_in"}.

const fs = await import("node:fs/promises");
const crypto = await import("node:crypto");

const JOB = "/tmp/coursecraft-job.json";
const MIXIN = [
  46, 47, 18, 2, 53, 8, 23, 32, 15, 50, 10, 31, 58, 3, 45, 35,
  27, 43, 5, 49, 33, 9, 42, 19, 29, 28, 14, 39, 12, 38, 41, 13,
  37, 48, 7, 16, 24, 55, 40, 61, 26, 17, 0, 1, 60, 51, 30, 4,
  22, 25, 54, 21, 56, 59, 6, 63, 57, 62, 11, 36, 20, 34, 44, 52,
];

const job = JSON.parse(await fs.readFile(JOB, "utf8"));
const match = String(job.url || "").match(/BV[0-9A-Za-z]+/);
if (!match) {
  console.log(JSON.stringify({ status: "bad_url" }));
  process.exit(2);
}
const bvid = match[0];

let task;
try {
  task = await taskSpace("coursecraft");
} catch (err) {
  task = await takeOverTaskSpace(8);
}
const pages = await task.pages();
const page = pages[0] || (await task.newPage());
await page.goto("https://www.bilibili.com", { timeout: 30000 }).catch(() => {});

const base = await page.evaluate(async (bvid) => {
  const get = async (url) => (await fetch(url, { credentials: "include" })).json();
  const nav = await get("https://api.bilibili.com/x/web-interface/nav");
  if (!nav.data || !nav.data.isLogin) return { loggedIn: false };
  const view = await get(
    "https://api.bilibili.com/x/web-interface/view?bvid=" + bvid
  );
  if (view.code !== 0) return { loggedIn: true, error: "view " + view.code };
  return {
    loggedIn: true,
    cid: view.data.cid,
    title: view.data.title,
    img: nav.data.wbi_img.img_url.split("/").pop().split(".")[0],
    sub: nav.data.wbi_img.sub_url.split("/").pop().split(".")[0],
  };
}, bvid);

if (!base.loggedIn) {
  console.log(JSON.stringify({ status: "not_logged_in" }));
  process.exit(4);
}
if (!base.cid) {
  console.log(JSON.stringify({ status: "error", detail: base.error }));
  process.exit(5);
}

const mixin = MIXIN.map((i) => (base.img + base.sub)[i]).join("").slice(0, 32);
const params = { bvid, cid: base.cid, wts: Math.floor(Date.now() / 1000) };
const query = Object.keys(params)
  .sort()
  .map((k) => k + "=" + encodeURIComponent(params[k]))
  .join("&");
const wRid = crypto.createHash("md5").update(query + mixin).digest("hex");
const playerUrl =
  "https://api.bilibili.com/x/player/wbi/v2?" + query + "&w_rid=" + wRid;

const subs = await page.evaluate(async (url) => {
  const r = await fetch(url, { credentials: "include" });
  const j = await r.json();
  const list = (j.data && j.data.subtitle && j.data.subtitle.subtitles) || [];
  return list.map((s) => ({ lan: s.lan, url: s.subtitle_url }));
}, playerUrl);

if (!subs.length) {
  console.log(JSON.stringify({ status: "no_subtitles", title: base.title }));
  process.exit(3);
}

const pick =
  subs.find((s) => s.lan === "ai-zh") ||
  subs.find((s) => String(s.lan).startsWith("zh")) ||
  subs[0];
const subUrl = pick.url.startsWith("//") ? "https:" + pick.url : pick.url;

const payload = await page.evaluate(async (url) => {
  const r = await fetch(url);
  return r.json();
}, subUrl);

const segments = (payload.body || [])
  .map((item) => ({
    start: Number(item.from || 0),
    end: Number(item.to || 0),
    text: String(item.content || "").trim(),
  }))
  .filter((item) => item.text);

const out = {
  url: job.url,
  title: base.title,
  source: "bilibili-ai-subtitle",
  lang: pick.lan,
  segment_count: segments.length,
  segments,
};
await fs.writeFile(job.out, JSON.stringify(out, null, 1), "utf8");
console.log(
  JSON.stringify({ status: "ok", title: base.title, segments: segments.length, out: job.out })
);
