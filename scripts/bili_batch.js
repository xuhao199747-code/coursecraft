// Batch-read Bilibili AI subtitles through an already-logged-in ego-browser
// session. No cookie export, no media download.
//
// Usage:
//   1. write /tmp/coursecraft-batch.json
//      {"search":"AI 产品经理","limit":10,"out_dir":"/tmp/learn-cache"}
//      or {"items":[{"url":"https://www.bilibili.com/video/BV..."}], "out_dir":"..."}
//   2. ego-browser nodejs < scripts/bili_batch.js
//
// stdout is a compact summary. Full manifests and transcripts go to out_dir.
// Status values: ok | no_subtitles | not_found | error | not_logged_in

const fs = await import("node:fs/promises");
const crypto = await import("node:crypto");

const JOB = "/tmp/coursecraft-batch.json";
const MIXIN = [
  46, 47, 18, 2, 53, 8, 23, 32, 15, 50, 10, 31, 58, 3, 45, 35,
  27, 43, 5, 49, 33, 9, 42, 19, 29, 28, 14, 39, 12, 38, 41, 13,
  37, 48, 7, 16, 24, 55, 40, 61, 26, 17, 0, 1, 60, 51, 30, 4,
  22, 25, 54, 21, 56, 59, 6, 63, 57, 62, 11, 36, 20, 34, 44, 52,
];

const job = JSON.parse(await fs.readFile(JOB, "utf8"));
const outDir = job.out_dir || "/tmp/learn-cache";
await fs.mkdir(outDir, { recursive: true });

let task;
try {
  task = await taskSpace("coursecraft");
} catch (err) {
  task = await takeOverTaskSpace(8);
}
const pages = await task.pages();
const page = pages[0] || (await task.newPage());
await page.goto("https://www.bilibili.com", { timeout: 30000 }).catch(() => {});

const state = await page.evaluate(async () => {
  const get = async (url) => (await fetch(url, { credentials: "include" })).json();
  const nav = await get("https://api.bilibili.com/x/web-interface/nav");
  if (!nav.data || !nav.data.isLogin) return { loggedIn: false };
  return {
    loggedIn: true,
    img: nav.data.wbi_img.img_url.split("/").pop().split(".")[0],
    sub: nav.data.wbi_img.sub_url.split("/").pop().split(".")[0],
  };
});

if (!state.loggedIn) {
  console.log(JSON.stringify({ status: "not_logged_in" }));
  process.exit(4);
}

const mixin = MIXIN.map((i) => (state.img + state.sub)[i]).join("").slice(0, 32);
const signed = (params) => {
  const all = { ...params, wts: Math.floor(Date.now() / 1000) };
  const query = Object.keys(all)
    .sort()
    .map((k) => k + "=" + encodeURIComponent(String(all[k]).replace(/[!'()*]/g, "")))
    .join("&");
  const wRid = crypto.createHash("md5").update(query + mixin).digest("hex");
  return { query, wRid };
};

const clean = (text) =>
  String(text || "")
    .replace(/<[^>]+>/g, "")
    .replace(/&quot;/g, '"')
    .replace(/&amp;/g, "&")
    .trim();

const parseDuration = (value) => {
  const parts = String(value || "0").split(":").map(Number);
  if (parts.length === 3) return parts[0] * 3600 + parts[1] * 60 + parts[2];
  if (parts.length === 2) return parts[0] * 60 + parts[1];
  return parts[0] || 0;
};

let candidates = Array.isArray(job.items) ? job.items : [];

if (job.search) {
  const limit = Math.min(Number(job.limit) || 10, 30);
  const { query, wRid } = signed({
    search_type: "video",
    keyword: job.search,
    page: 1,
    page_size: limit,
  });
  const found = await page.evaluate(
    async (url) => (await fetch(url, { credentials: "include" })).json(),
    `https://api.bilibili.com/x/web-interface/wbi/search/type?${query}&w_rid=${wRid}`
  );
  const rows = (found.data && found.data.result) || [];
  candidates = rows
    .filter((row) => row.bvid)
    .slice(0, limit)
    .map((row) => ({
      url: `https://www.bilibili.com/video/${row.bvid}`,
      title: clean(row.title),
      author: row.author,
      duration: parseDuration(row.duration),
      play: row.play,
      pubdate: row.pubdate,
      description: clean(row.description).slice(0, 200),
    }));
}

if (!candidates.length) {
  console.log(JSON.stringify({ status: "empty", detail: "no candidates" }));
  process.exit(5);
}

const results = [];
const started = Date.now();

for (const item of candidates) {
  const match = String(item.url || item.bvid || "").match(/BV[0-9A-Za-z]+/);
  const record = {
    url: item.url,
    search_title: item.title || null,
    author: item.author || null,
    search_duration: item.duration || null,
    search_description: item.description || null,
    play: item.play || null,
    pubdate: item.pubdate || null,
    status: "error",
  };

  if (!match) {
    record.status = "not_found";
    record.detail = "no BV id";
    results.push(record);
    continue;
  }

  const bvid = match[0];
  record.bvid = bvid;
  try {
    const view = await page.evaluate(
      async (url) => (await fetch(url, { credentials: "include" })).json(),
      `https://api.bilibili.com/x/web-interface/view?bvid=${bvid}`
    );
    if (view.code !== 0 || !view.data) {
      record.status = "not_found";
      record.detail = `view ${view.code}`;
      results.push(record);
      continue;
    }
    const pages = view.data.pages || [];
    record.title = view.data.title;
    record.parts = pages.length || 1;
    record.duration =
      (pages[0] && pages[0].duration) || view.data.duration;
    record.pubdate = record.pubdate || view.data.pubdate;
    const cid = view.data.cid;

    const { query, wRid } = signed({ bvid, cid });
    const player = await page.evaluate(
      async (url) => (await fetch(url, { credentials: "include" })).json(),
      `https://api.bilibili.com/x/player/wbi/v2?${query}&w_rid=${wRid}`
    );
    const subs =
      (player.data && player.data.subtitle && player.data.subtitle.subtitles) || [];
    record.subtitle_langs = subs.map((s) => s.lan);

    if (!subs.length) {
      record.status = "no_subtitles";
      results.push(record);
      continue;
    }

    const pick =
      subs.find((s) => s.lan === "ai-zh") ||
      subs.find((s) => String(s.lan).startsWith("zh")) ||
      subs[0];
    const subUrl = pick.subtitle_url.startsWith("//")
      ? "https:" + pick.subtitle_url
      : pick.subtitle_url;
    const payload = await page.evaluate(
      async (url) => (await fetch(url)).json(),
      subUrl
    );
    const segments = (payload.body || [])
      .map((seg) => ({
        start: Number(seg.from || 0),
        end: Number(seg.to || 0),
        text: String(seg.content || "").trim(),
      }))
      .filter((seg) => seg.text);

    if (!segments.length) {
      record.status = "no_subtitles";
      record.detail = "empty body";
      results.push(record);
      continue;
    }

    const out = `${outDir}/${bvid}.json`;
    await fs.writeFile(
      out,
      JSON.stringify(
        {
          url: item.url,
          title: view.data.title,
          author: view.data.owner && view.data.owner.name,
          pubdate: view.data.pubdate,
          duration: view.data.duration,
          source: "bilibili-ai-subtitle",
          lang: pick.lan,
          segment_count: segments.length,
          segments,
        },
        null,
        1
      ),
      "utf8"
    );
    record.status = "ok";
    record.lang = pick.lan;
    record.segments = segments.length;
    record.out = out;
  } catch (err) {
    record.status = "error";
    record.detail = String((err && err.message) || err);
  }

  results.push(record);
  await new Promise((resolve) => setTimeout(resolve, 400));
}

const ok = results.filter((r) => r.status === "ok").length;
const noSubs = results.filter((r) => r.status === "no_subtitles").length;
const manifest = {
  query: job.search || null,
  generated_at: new Date().toISOString(),
  elapsed_seconds: Math.round((Date.now() - started) / 100) / 10,
  counts: { total: results.length, ok, no_subtitles: noSubs, other: results.length - ok - noSubs },
  coverage: results.length ? Math.round((100 * ok) / results.length) / 100 : 0,
  items: results,
};
const manifestPath = `${outDir}/manifest.json`;
await fs.writeFile(manifestPath, JSON.stringify(manifest, null, 1), "utf8");

console.log(
  JSON.stringify({
    status: "done",
    counts: manifest.counts,
    coverage: manifest.coverage,
    elapsed_seconds: manifest.elapsed_seconds,
    manifest: manifestPath,
    items: results.map((r) => ({
      bvid: r.bvid,
      title: r.title || r.search_title,
      status: r.status,
      duration: r.duration || r.search_duration,
      parts: r.parts || null,
      play: r.play,
      out: r.out || null,
    })),
  })
);
