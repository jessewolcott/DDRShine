import os from "node:os";
// DDRShine local app: a browser front end for tools/ddrshine.py and friends.
//   node app/server.mjs            then open http://127.0.0.1:5730
// No dependencies. Listens on localhost only. Runs one tool job at a time and streams its log.
// Env: PORT (5730), PYTHON (python), DDRSHINE_SOURCE (<repo>/Source), DDRSHINE_SONGS (song folder to browse).
import http from "node:http";
import fs from "node:fs";
import path from "node:path";
import { spawn, execFile } from "node:child_process";
import { fileURLToPath } from "node:url";

const APP = path.dirname(fileURLToPath(import.meta.url));
const REPO = path.dirname(APP);
const SOURCE = path.resolve(process.env.DDRSHINE_SOURCE || path.join(REPO, "Source"));
const PY = process.env.PYTHON || "python";
const PORT = Number(process.env.PORT || 5730);
const TOOLS = path.join(REPO, "tools");
const ENGINES = ["extreme", "max2", "5th", "4thplus"];
let ENGINE = ENGINES.includes(process.env.DDRSHINE_ENGINE) ? process.env.DDRSHINE_ENGINE : "extreme";
const sfx = () => (ENGINE === "extreme" ? "" : "-" + ENGINE);
const ws = (e = ENGINE) => path.join(SOURCE, "workspace" + (e === "extreme" ? "" : "-" + e));
// mixes whose UI theme build --theme can map onto an engine (tools/mixes/themes.py)
const THEME_MIXES = ["extreme", "max2", "max", "euromix2", "5th", "4thplus", "3rdplus", "3rdkorea", "euromix1", "solo2000",
  "megamix", "extremeplus"];  // the last two: EXTREME bootlegs (docs/theme.md "Bootleg themes")
const BUILDS = path.join(SOURCE, "build");
const VOICEPACKS = path.join(SOURCE, "voicepacks");     // the Voice tab's packs (build --announcer PACK.json)
const SAVED = path.join(SOURCE, "builds");        // saved builds (tools/builds.py)
const DISCS = path.join(SOURCE, "discs");         // bundled SuperDiscs: discs/<name>/<name>.iso + .chd + .json
const STOCK_MIXES = ["3rdkorea", "3rdplus", "4thplus", "5th", "max", "max2", "extreme0", "extreme", "euromix1",
  "euromix2", "dr", "dct", "solo2000"];
const WHEELART = path.join(SOURCE, "wheelart", "generated");   // tools/strips.py and tools/banners.py output
const ART_THEMES = ["extreme", "max2", "max", "5th"];          // themes with title-strip generator pages
const themeDir = () => path.join(SOURCE, "theme" + sfx());
const SONGS_DIR = process.env.DDRSHINE_SONGS || path.resolve(REPO, "..", "TreadmillGenerator", "Source");
const PUBLIC = path.join(APP, "public");
const ENV = { ...process.env, DDRSHINE_SOURCE: SOURCE, PYTHONIOENCODING: "utf-8", PYTHONUNBUFFERED: "1" };

const TYPES = { ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8", ".png": "image/png", ".mp3": "audio/mpeg", ".wav": "audio/wav",
  ".json": "application/json", ".txt": "text/plain; charset=utf-8", ".log": "text/plain; charset=utf-8",
  ".svg": "image/svg+xml" };

// ------------------------------------------------------------------ helpers
const send = (res, code, body, type = "application/json") => {
  res.writeHead(code, { "Content-Type": type, "Cache-Control": "no-store" });
  res.end(typeof body === "string" || Buffer.isBuffer(body) ? body : JSON.stringify(body));
};
const inside = (p, root) => {
  const r = path.resolve(p).toLowerCase(), b = path.resolve(root).toLowerCase();
  return r === b || r.startsWith(b + path.sep);
};
const readBody = (req, limit = 64 << 20) => new Promise((ok, bad) => {
  const chunks = []; let n = 0;
  req.on("data", c => { n += c.length; if (n > limit) { bad(new Error("body too large")); req.destroy(); } else chunks.push(c); });
  req.on("end", () => ok(Buffer.concat(chunks)));
  req.on("error", bad);
});
const pyJson = (args, script = "appdata.py") => new Promise((ok, bad) => {
  execFile(PY, [path.join(TOOLS, script), ...args], { env: ENV, maxBuffer: 256 << 20, windowsHide: true },
    (err, out, errOut) => {
      if (err) return bad(new Error((errOut || err.message).trim().split("\n").slice(-3).join("\n")));
      try { ok(JSON.parse(out)); } catch (e) { bad(e); }
    });
});

function serveFile(req, res, file) {
  fs.stat(file, (err, st) => {
    if (err || !st.isFile()) return send(res, 404, { error: "not found" });
    const type = TYPES[path.extname(file).toLowerCase()] || "application/octet-stream";
    const range = /bytes=(\d*)-(\d*)/.exec(req.headers.range || "");
    if (range) {   // audio seeking
      const start = range[1] ? Number(range[1]) : 0;
      const end = range[2] ? Math.min(Number(range[2]), st.size - 1) : st.size - 1;
      res.writeHead(206, { "Content-Type": type, "Content-Range": `bytes ${start}-${end}/${st.size}`,
        "Accept-Ranges": "bytes", "Content-Length": end - start + 1 });
      return fs.createReadStream(file, { start, end }).pipe(res);
    }
    res.writeHead(200, { "Content-Type": type, "Content-Length": st.size, "Accept-Ranges": "bytes",
      "Cache-Control": "no-cache" });
    fs.createReadStream(file).pipe(res);
  });
}

// ------------------------------------------------------------------ jobs (one at a time)
let job = null;          // {id, kind, title, args, lines, state, code, started, ended, proc}
let jobSeq = 0;
const listeners = new Set();
const broadcast = (msg) => { const s = `data: ${JSON.stringify(msg)}\n\n`; for (const r of listeners) r.write(s); };
const jobInfo = () => job && { id: job.id, kind: job.kind, title: job.title, state: job.state, code: job.code,
  started: job.started, ended: job.ended, lines: job.lines.length, meta: job.meta };

function startJob(kind, title, args, meta = {}, extraEnv = {}) {
  if (job && job.state === "running") throw new Error(`busy: ${job.title}`);
  job = { id: ++jobSeq, kind, title, args, lines: [], state: "running", code: null, started: Date.now(), meta };
  const p = spawn(PY, args, { cwd: REPO, env: { ...ENV, ...extraEnv }, windowsHide: true });
  job.proc = p;
  const add = (buf) => {
    for (const line of buf.toString("utf8").split(/\r?\n/)) {
      if (!line) continue;
      job.lines.push(line);
      if (job.lines.length > 5000) job.lines.splice(0, 1000);
      broadcast({ type: "log", id: job.id, line });
    }
  };
  p.stdout.on("data", add); p.stderr.on("data", add);
  p.on("close", (code) => {
    job.state = job.state === "stopping" ? "stopped" : code === 0 ? "done" : "failed";
    job.code = code; job.ended = Date.now();
    broadcast({ type: "job", job: jobInfo() });
  });
  p.on("error", (e) => { add(Buffer.from(String(e))); });
  broadcast({ type: "job", job: jobInfo() });
  return jobInfo();
}

function stopJob() {
  if (!job || job.state !== "running") return;
  job.state = "stopping";
  // the tool starts MAME as a child: kill the whole tree
  if (process.platform === "win32") spawn("taskkill", ["/pid", String(job.proc.pid), "/T", "/F"], { windowsHide: true });
  else job.proc.kill("SIGTERM");
}

let mixCache = null;
async function songMixes() {        // mixes with exported songs (tools/mixes/songs.py), for the version selector
  if (mixCache) return mixCache;
  try {
    const out = await new Promise((res, rej) => execFile(PY, [path.join(TOOLS, "mixes", "songs.py"), "mixes", "--json"],
      { env: ENV, maxBuffer: 1 << 24 }, (err, so) => (err ? rej(err) : res(so))));
    mixCache = JSON.parse(out);
  } catch { mixCache = []; }
  return mixCache;
}

const ddr = (...a) => [path.join(TOOLS, "ddrshine.py"), ...a];
const safeName = (s, d) => (String(s || d).replace(/[^A-Za-z0-9_.-]/g, "_").slice(0, 60) || d);

function jobFromRequest(b) {
  switch (b.kind) {
    case "library": {
      const action = String(b.action);
      if (!["add", "remove", "keep", "refresh", "restore"].includes(action)) throw new Error("bad action");
      const items = (b.items || []).map(String);
      const args = ddr("library", action, ...items, "--workspace", ws());
      if (b.code && action === "add") args.push("--code", String(b.code));
      const from = (b.from || []).map(x => safeName(x, "")).filter(Boolean);
      if (action === "restore" && from.length) args.push("--from", ...from);
      if (action === "restore" && b.maxSongs) args.push("--max-songs", String(Number(b.maxSongs) | 0));
      return startJob("library", `library ${action} ${items.map(i => path.basename(i)).join(", ")}`.trim(), args);
    }
    case "build": {
      const out = path.join(BUILDS, safeName(b.name, "app"));
      const args = ddr("build", "--workspace", ws(), "--out", out);
      if (b.unlocks === "stock") args.push("--unlocks", "stock");
      if (b.theme === "edited") args.push("--theme", themeDir());
      else if (b.theme && THEME_MIXES.includes(b.theme)) args.push("--theme", b.theme);
      if (Number(b.songcap) > 0) args.push("--songcap", String(Number(b.songcap) | 0));
      if (b.speedMenu) args.push("--speed-menu");
      const pick = (v, ok) => ok.includes(v) ? v : null;
      if (pick(b.defaultSort, ["new", "version", "abc", "bpm", "popular"])) args.push("--default-sort", b.defaultSort);
      if (typeof b.defaultName === "string") args.push("--default-name", b.defaultName.trim().toUpperCase().slice(0, 4) || "stock");
      if (pick(b.memcard, ["off", "stock"])) args.push("--memcard", b.memcard);
      if (pick(b.artCd, ["off", "added", "all"])) args.push("--art-cd", b.artCd);
      if (typeof b.courses === "string" && b.courses && b.courses !== "stock") {
        if (b.courses !== "omni" && !fs.existsSync(b.courses)) throw new Error(`no course file ${b.courses}`);
        args.push("--courses", b.courses);
      }
      if (b.marvelous) args.push("--marvelous");
      if (b.filetable) args.push("--filetable");
      if (typeof b.menuMusic === "string" && b.menuMusic) {     // MIX, MIX:code,code or theme
        if (!/^(theme|extreme|max2|max|5th|4thplus)(:[a-z]{4}(,[a-z]{4})*)?$/.test(b.menuMusic))
          throw new Error(`bad menu music ${b.menuMusic}`);
        args.push("--menu-music", b.menuMusic);
      }
      if (typeof b.announcer === "string" && b.announcer) {     // MIX or theme
        if (!/^(theme|[a-z0-9]{2,12})$/.test(b.announcer) &&
            !(b.announcer.endsWith(".json") && inside(b.announcer, VOICEPACKS) && fs.existsSync(b.announcer)))
          throw new Error(`bad announcer ${b.announcer}`);
        args.push("--announcer", b.announcer);
      }
      for (const [key, flag] of [["library", "--library"], ["remaster", "--remaster"]]) {
        if (!b[key]) continue;
        if (!fs.existsSync(String(b[key]))) throw new Error(`no ${key} ${b[key]}`);
        args.push(flag, String(b[key]));
      }
      if (b.openOn) args.push("--open-on", safeName(b.openOn, ""));
      if (typeof b.loadingName === "string") {      // "" keeps EXTREME PRO; the tool checks the characters
        const n = b.loadingName.trim().toUpperCase().slice(0, 11);
        args.push("--loading-name", n || "stock");
      }
      if (typeof b.titleStrips === "string" && b.titleStrips) {   // theme, or one theme's generated strips (tools/strips.py)
        if (b.titleStrips === "theme") {
          if (!b.theme || !ART_THEMES.includes(b.theme)) throw new Error("title strips 'follow the theme' needs a theme with strips: " + ART_THEMES.join(", "));
          args.push("--title-strips", "theme");
        } else if (ART_THEMES.includes(b.titleStrips)) {
          const d = path.join(WHEELART, b.titleStrips, "title_strip");
          if (!fs.existsSync(d)) throw new Error(`no title strips for ${b.titleStrips} yet: generate them in All songs`);
          args.push("--title-strips", d);
        } else throw new Error(`bad title strips ${b.titleStrips}`);
      }
      if (b.banners === "generated") {                            // tools/banners.py output
        if (!fs.existsSync(path.join(WHEELART, "banners", "banner"))) throw new Error("no generated banners yet: generate them in All songs");
        args.push("--banners", "generated");
      }
      if (b.noChd) args.push("--no-chd");
      if (b.allowStreamedPreviews) args.push("--allow-streamed-previews");
      if (b.save) args.push("--save", safeName(b.save, "build"));
      if (b.save && b.title) args.push("--title", String(b.title).slice(0, 28));
      return startJob("build", `build ${path.basename(out)}${b.save ? " and save as " + b.save : ""}`, args,
        { out: path.basename(out) });
    }
    case "save": {          // keep an existing build folder as a saved build
      const out = path.join(BUILDS, safeName(b.from, "app"));
      const args = ddr("builds", "save", safeName(b.name, "build"), "--out", out);
      if (b.title) args.splice(4, 0, String(b.title).slice(0, 28));
      return startJob("saved", `save ${path.basename(out)} as ${b.name}`, args);
    }
    case "saved-remove":
      return startJob("saved", `remove saved build ${b.name}`, ddr("builds", "remove", safeName(b.name, "")));
    case "saved-title":
      return startJob("saved", `retitle ${b.name}`, ddr("builds", "title", safeName(b.name, ""), String(b.title || "").slice(0, 28)));
    case "rebuild":
      return startJob("saved", `rebuild ${b.name}`, ddr("builds", "rebuild", safeName(b.name, ""),
        "--out", path.join(BUILDS, "rebuild-" + safeName(b.name, ""))));
    case "disc": {
      const name = safeName(b.name, "superdisc");
      const items = (b.items || []).map(String).filter(x => /^(build:[A-Za-z0-9_. -]{1,40}|stock:[a-z0-9]+)$/.test(x));
      if (!items.length) throw new Error("pick at least one build or stock mix");
      const out = path.join(DISCS, name, name + ".iso");
      const args = ddr("disc", "--out", out, "--order", ...items);
      if (b.noChd) args.push("--no-chd");
      if (b.menuStyle === "text") args.push("--text-menu");
      else if (b.video && b.video !== "default") {
        if (b.video !== "none" && !fs.existsSync(String(b.video))) throw new Error(`no video file ${b.video}`);
        args.push("--video", String(b.video));
      }
      return startJob("disc", `disc ${name} (${items.length} entries)`, args, { disc: name });
    }
    case "test": {
      const out = path.join(BUILDS, safeName(b.name, "app"));
      if (!fs.existsSync(path.join(out, "ddrshine.chd"))) throw new Error(`build ${path.basename(out)} has no CHD: build it first`);
      const args = ddr("test", "--out", out, "--seconds", String(Math.min(900, Math.max(60, Number(b.seconds) || 330))));
      if (b.song) args.push("--song", safeName(b.song, ""));
      if (b.wav) args.push("--wav");
      const env = {};
      if (b.harder) env.DDRS_HARDER = String(Math.min(4, Number(b.harder)));
      env.DDRS_SHOT_FROM = String(b.shotFrom || 140); env.DDRS_SHOT_EVERY = String(b.shotEvery || 4);
      // read by navigate.lua through the tool's environment
      return startJob("test", `MAME ${b.song ? "play " + b.song : "boot"} on ${path.basename(out)}`, args,
        { out: path.basename(out) }, env);
    }
    case "art": {           // wheel art for the All songs tab: tools/strips.py / tools/banners.py
      const names = (b.names || []).map(String);
      if (names.length > 2000 || !names.every(n => /^[A-Za-z0-9_-]{1,40}$/.test(n))) throw new Error("bad song names");
      if (b.what === "strips") {
        const themes = (b.themes || []).filter(t => ART_THEMES.includes(t));
        const args = [path.join(TOOLS, "strips.py")];
        if (themes.length) args.push("--theme", ...themes);
        if (names.length) args.push("--only", ...names);
        return startJob("art", `title strips ${names.length ? names.length + " song(s)" : "every missing"}` +
          `${themes.length ? " (" + themes.join(", ") + ")" : ""}`, args);
      }
      if (b.what === "banners") {
        const args = [path.join(TOOLS, "banners.py")];
        if (names.length) args.push("--only", ...names);
        return startJob("art", `banners ${names.length ? names.length + " song(s)" : "every missing"}`, args);
      }
      throw new Error("art: strips or banners");
    }
    case "extract":
      return startJob("library", `extract ${ENGINE}`, ddr("extract", "--mix", ENGINE, "--workspace", ws()));
    case "theme-export":
      return startJob("theme", "theme export", [path.join(TOOLS, "theme.py"), "export", themeDir(), "--workspace", ws()]);
    case "theme-check":
      return startJob("theme", "theme check", [path.join(TOOLS, "theme.py"), "check", themeDir(), "--workspace", ws()]);
    case "synctest": {
      const out = path.join(BUILDS, safeName(b.name, "app"));
      return startJob("synctest", `sync test ${b.song} on ${path.basename(out)}`,
        [path.join(TOOLS, "synctest.py"), "--build", out, "--song", safeName(b.song, ""), "--workspace", ws()], { out: path.basename(out) });
    }
    default: throw new Error("unknown job kind");
  }
}

// ------------------------------------------------------------------ theme files
function walkPngs(dir, base = dir, out = []) {
  if (!fs.existsSync(dir)) return out;
  for (const e of fs.readdirSync(dir, { withFileTypes: true })) {
    const p = path.join(dir, e.name);
    if (e.isDirectory()) walkPngs(p, base, out);
    else if (e.name.toLowerCase().endsWith(".png")) {
      const st = fs.statSync(p);
      out.push({ rel: path.relative(base, p).split(path.sep).join("/"), path: p, mtime: st.mtimeMs,
        edited: fs.existsSync(p + ".orig") });
    }
  }
  return out;
}

// StepMania folders to offer for import: subfolders (one level, or two for packs) with a .sm/.ssc
function songFolders(root) {
  const out = [];
  const hasSm = (d) => { try { return fs.readdirSync(d).some(f => /\.(sm|ssc)$/i.test(f)); } catch { return false; } };
  const hasVideo = (d) => { try { return fs.readdirSync(d).some(f => /\.(avi|mp4|mpg|mpeg|wmv|webm|mkv)$/i.test(f)); } catch { return false; } };
  const visit = (d, depth) => {
    let entries = [];
    try { entries = fs.readdirSync(d, { withFileTypes: true }); } catch { return; }
    for (const e of entries) {
      if (!e.isDirectory()) continue;
      const p = path.join(d, e.name);
      if (hasSm(p)) out.push({ name: e.name, path: p, video: hasVideo(p) });
      else if (depth < 1) visit(p, depth + 1);
    }
  };
  visit(root, 0);
  return out.sort((a, b) => a.name.localeCompare(b.name));
}

// ------------------------------------------------------------------ routes
const DEBUG = !!process.env.DDRSHINE_DEBUG;
const server = http.createServer(async (req, res) => {
  const url = new URL(req.url, "http://localhost");
  if (DEBUG) { const t = Date.now(); res.on("finish", () => console.log(req.method, url.pathname, res.statusCode, Date.now() - t + "ms")); }
  const q = url.searchParams;
  try {
    if (url.pathname === "/api/events") {
      res.writeHead(200, { "Content-Type": "text/event-stream", "Cache-Control": "no-store", Connection: "keep-alive" });
      res.write(`data: ${JSON.stringify({ type: "hello", job: jobInfo(), lines: job ? job.lines.slice(-400) : [] })}\n\n`);
      listeners.add(res);
      const ping = setInterval(() => res.write(": ping\n\n"), 20000);
      req.on("close", () => { clearInterval(ping); listeners.delete(res); });
      return;
    }
    if (url.pathname === "/api/status") {
      return send(res, 200, { source: SOURCE, engine: ENGINE,
        engines: ENGINES.map(e => ({ id: e, exists: fs.existsSync(path.join(ws(e), "manifest.json")) })),
        themeMixes: THEME_MIXES, mixes: await songMixes(),
        workspace: ws(), workspaceExists: fs.existsSync(path.join(ws(), "manifest.json")),
        theme: themeDir(), themeExists: fs.existsSync(themeDir()), songsDir: SONGS_DIR, job: jobInfo() });
    }
    if (url.pathname === "/api/engine" && req.method === "POST") {
      if (job && job.state === "running") return send(res, 409, { error: "a job is running" });
      const e = JSON.parse((await readBody(req)).toString() || "{}").engine;
      if (!ENGINES.includes(e)) return send(res, 400, { error: "unknown engine" });
      ENGINE = e; mixCache = null;
      return send(res, 200, { engine: ENGINE });
    }
    if (url.pathname === "/api/songs") return send(res, 200, await pyJson(["songs", "--workspace", ws()]));
    if (url.pathname === "/api/pool") return send(res, 200, await pyJson(["--workspace", ws()], "songpool.py"));
    if (url.pathname === "/api/song") return send(res, 200, await pyJson(["song", safeName(q.get("code"), ""), "--workspace", ws()]));
    if (url.pathname === "/api/room") {     // room left in the next build (tools/appdata.py room)
      const args = ["room", "--workspace", ws(), "--songcap", String(Number(q.get("songcap")) || 0),
        "--art-cd", ["auto", "off", "added", "all"].includes(q.get("artcd")) ? q.get("artcd") : "auto"];
      if (q.get("library")) args.push("--library", q.get("library"));
      return send(res, 200, await pyJson(args));
    }
    // Voice tab: announcer clips, labels and voice packs (tools/announcer.py)
    const isMix = (m) => typeof m === "string" && /^[a-z0-9]{2,12}$/.test(m);   // tools/announcer.py checks it has a source
    const VOICE_MIXES = { includes: isMix };
    if (url.pathname === "/api/voice/mixes") return send(res, 200, await pyJson(["json-mixes"], "announcer.py"));
    if (url.pathname === "/api/voice/approve" && req.method === "POST") {
      const b = JSON.parse((await readBody(req)).toString() || "{}");
      if (typeof b.role !== "string" || !/^[a-z0-9_.]{1,60}$/.test(b.role)) return send(res, 400, { error: "role" });
      const clips = Array.isArray(b.clips) ? b.clips : [];
      if (!clips.length || clips.length > 400 || !clips.every(c => Array.isArray(c) && isMix(c[0]) && Number.isInteger(c[1]) && c[1] >= 0 && c[1] <= 4095))
        return send(res, 400, { error: "clips" });
      return send(res, 200, await pyJson(["json-approve", b.role, b.on ? "1" : "0", ...clips.map(c => `${c[0]}:${c[1]}`)], "announcer.py"));
    }
    if (url.pathname === "/api/voice/clips") {
      const mix = q.get("mix");
      if (!VOICE_MIXES.includes(mix)) return send(res, 400, { error: "mix id" });
      return send(res, 200, await pyJson(["json-clips", mix], "announcer.py"));
    }
    if (url.pathname === "/api/voice/label" && req.method === "POST") {
      const b = JSON.parse((await readBody(req)).toString() || "{}");
      if (!VOICE_MIXES.includes(b.mix) || !Number.isInteger(b.slot)) return send(res, 400, { error: "mix and slot" });
      return send(res, 200, await pyJson(["json-label", b.mix, String(b.slot), String(b.role || "").slice(0, 60),
        String(b.says || "").slice(0, 200)], "announcer.py"));
    }
    if (url.pathname === "/api/voice/flag" && req.method === "POST") {
      const b = JSON.parse((await readBody(req)).toString() || "{}");
      if (!VOICE_MIXES.includes(b.mix) || !Number.isInteger(b.slot)) return send(res, 400, { error: "mix and slot" });
      return send(res, 200, await pyJson(["json-flag", b.mix, String(b.slot), b.flag ? "1" : "0",
        String(b.note || "").slice(0, 200)], "announcer.py"));
    }
    if (url.pathname === "/api/voice/fill") {
      const mix = q.get("mix");
      if (!VOICE_MIXES.includes(mix)) return send(res, 400, { error: "mix id" });
      return send(res, 200, await pyJson(["json-fill", mix], "announcer.py"));
    }
    if (url.pathname === "/api/voicepacks" && req.method === "GET") {
      fs.mkdirSync(VOICEPACKS, { recursive: true });
      const packs = fs.readdirSync(VOICEPACKS).filter(f => f.endsWith(".json")).map(f => {
        const p = path.join(VOICEPACKS, f);
        try { const j = JSON.parse(fs.readFileSync(p, "utf8")); return { name: j.name || f.slice(0, -5), path: p, slots: j.slots || {} }; }
        catch { return null; }
      }).filter(Boolean);
      return send(res, 200, { dir: VOICEPACKS, packs });
    }
    if (url.pathname === "/api/voicepacks" && req.method === "POST") {
      const b = JSON.parse((await readBody(req)).toString() || "{}");
      const name = safeName(b.name, "");
      if (!name) return send(res, 400, { error: "name the pack" });
      const slots = {};
      for (const [k, v] of Object.entries(b.slots || {}))
        if (/^\d+$/.test(k) && Array.isArray(v) && VOICE_MIXES.includes(v[0]) && Number.isInteger(v[1])) slots[k] = v;
      fs.mkdirSync(VOICEPACKS, { recursive: true });
      const p = path.join(VOICEPACKS, name + ".json");
      fs.writeFileSync(p, JSON.stringify({ name, engine: "extreme", slots }, null, 1));
      return send(res, 200, { path: p, slots: Object.keys(slots).length });
    }
    if (url.pathname === "/api/builds") return send(res, 200, await pyJson(["builds", "--root", BUILDS]));
    if (url.pathname === "/api/saved") {
      const out = await new Promise((ok, bad) => execFile(PY, ddr("builds", "list", "--json"),
        { env: ENV, maxBuffer: 1 << 26, windowsHide: true }, (e, so, se) => (e ? bad(new Error(se || e.message)) : ok(so))));
      return send(res, 200, { saved: JSON.parse(out), stock: STOCK_MIXES });
    }
    if (url.pathname === "/api/banner" && req.method === "GET") {     // a saved build's menu banner (PNG)
      const name = safeName(q.get("name"), "");
      const out = path.join(os.tmpdir(), `ddrs-banner-${name}.png`);
      await new Promise((ok, bad) => execFile(PY, ddr("builds", "banner", name, "--out", out),
        { env: ENV, windowsHide: true }, (e, so, se) => (e ? bad(new Error(se || e.message)) : ok(so))));
      res.setHeader("Cache-Control", "no-store");
      return serveFile(req, res, out);
    }
    if (url.pathname === "/api/banner" && req.method === "POST") {    // body: a picture, or empty to reset
      const name = safeName(q.get("name"), "");
      const body = await readBody(req, 16 << 20);
      const tmp = path.join(os.tmpdir(), `ddrs-banner-up-${name}.img`);
      if (body.length) fs.writeFileSync(tmp, body);
      await new Promise((ok, bad) => execFile(PY, ddr("builds", "banner", name, body.length ? tmp : "none"),
        { env: ENV, windowsHide: true }, (e, so, se) => (e ? bad(new Error(se || e.message)) : ok(so))));
      return send(res, 200, { ok: true });
    }
    if (url.pathname === "/api/discs") {
      const discs = [];
      if (fs.existsSync(DISCS)) for (const d of fs.readdirSync(DISCS)) {
        const meta = path.join(DISCS, d, d + ".json");
        if (fs.existsSync(meta)) try { discs.push({ name: d, ...JSON.parse(fs.readFileSync(meta, "utf8")) }); } catch {}
      }
      return send(res, 200, { discs });
    }
    if (url.pathname === "/download") {      // a disc's ISO or CHD as an attachment
      const name = safeName(q.get("disc"), ""), ext = q.get("type") === "chd" ? ".chd" : ".iso";
      const p = path.join(DISCS, name, name + ext);
      if (!name || !fs.existsSync(p)) return send(res, 404, { error: "no such disc" });
      res.setHeader("Content-Disposition", `attachment; filename="${name}${ext}"`);
      return serveFile(req, res, p);
    }
    if (url.pathname === "/api/sources") {
      const dir = q.get("dir") || SONGS_DIR;
      return send(res, 200, { dir, folders: songFolders(dir) });
    }
    if (url.pathname === "/api/theme") return send(res, 200, { dir: themeDir(), files: walkPngs(themeDir()) });
    if (url.pathname === "/api/theme/upload" && req.method === "POST") {
      const rel = q.get("rel") || "";
      const target = path.resolve(themeDir(), rel);
      if (!inside(target, themeDir()) || !target.toLowerCase().endsWith(".png") || !fs.existsSync(target))
        return send(res, 400, { error: "upload must replace an exported PNG" });
      const body = await readBody(req);
      if (body.subarray(0, 8).toString("hex") !== "89504e470d0a1a0a") return send(res, 400, { error: "not a PNG" });
      const orig = target + ".orig";
      if (!fs.existsSync(orig)) fs.copyFileSync(target, orig);
      fs.writeFileSync(target, body);
      return send(res, 200, { ok: true });
    }
    if (url.pathname === "/api/theme/revert" && req.method === "POST") {
      const target = path.resolve(themeDir(), q.get("rel") || "");
      if (!inside(target, themeDir()) || !fs.existsSync(target + ".orig")) return send(res, 400, { error: "nothing to revert" });
      fs.copyFileSync(target + ".orig", target); fs.unlinkSync(target + ".orig");
      return send(res, 200, { ok: true });
    }
    if (url.pathname === "/api/jobs" && req.method === "POST") {
      const b = JSON.parse((await readBody(req, 1 << 20)).toString("utf8") || "{}");
      return send(res, 200, jobFromRequest(b));
    }
    if (url.pathname === "/api/jobs/stop" && req.method === "POST") { stopJob(); return send(res, 200, { ok: true }); }
    if (url.pathname === "/file") {
      const p = path.resolve(q.get("p") || "");
      if (!inside(p, SOURCE) && !inside(p, SONGS_DIR)) return send(res, 403, { error: "outside the data folder" });
      return serveFile(req, res, p);
    }
    // static
    let p = path.join(PUBLIC, url.pathname === "/" ? "index.html" : url.pathname);
    if (!inside(p, PUBLIC)) return send(res, 403, { error: "no" });
    return serveFile(req, res, p);
  } catch (e) {
    return send(res, /busy/.test(e.message) ? 409 : 500, { error: e.message });
  }
});

server.listen(PORT, "127.0.0.1", () => {
  console.log(`DDRShine app: http://127.0.0.1:${PORT}`);
  console.log(`  data folder ${SOURCE}`);
  if (!fs.existsSync(path.join(ws(), "manifest.json")))
    console.log("  no workspace yet: run  python tools/ddrshine.py extract  first");
});
