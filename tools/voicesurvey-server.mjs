// The hosted voice survey: serves the survey page behind a passphrase, takes friends' reviews when
// they press "Send my review", and gives the owner an admin page (a second passphrase) with the
// votes and who helped. No dependencies; Node 18 or newer. Built into a folder by
// `python tools/voicesurvey.py`, with index.html, admin.html, survey.json and audio/ beside it.
//
//   node server.mjs passphrase survey ["the phrase"]   set the friends' passphrase (made up if left out)
//   node server.mjs passphrase admin  ["the phrase"]   set the admin passphrase (must differ)
//   node server.mjs check survey|admin ["the phrase"]  exit 0 if that's the phrase set
//   node server.mjs                                    serve on 127.0.0.1:5742 (PORT, HOST to change)
// The phrase can come from the VS_PASSPHRASE environment variable instead (setup.sh does that).
//
// Reviews are kept one file per reviewer (by a random token their browser keeps) in reviews/; a
// resubmission replaces that reviewer's previous one. Put nginx in front: see nginx.conf.
import http from "node:http";
import fs from "node:fs";
import path from "node:path";
import crypto from "node:crypto";
import { fileURLToPath } from "node:url";

const DIR = path.dirname(fileURLToPath(import.meta.url));
const CONFIG = path.join(DIR, "config.json");
const REVIEWS = path.join(DIR, "reviews");
const DROPPED = path.join(REVIEWS, "dropped");
const PORT = +(process.env.PORT || 5742), HOST = process.env.HOST || "127.0.0.1";
const DAY = 86400e3;

// ---- config: scrypt hashes of the two passphrases, and the cookie-signing secret
const loadConfig = () => (fs.existsSync(CONFIG) ? JSON.parse(fs.readFileSync(CONFIG, "utf8")) : {});
const hashPhrase = (p, salt = crypto.randomBytes(16).toString("hex")) =>
  `${salt}:${crypto.scryptSync(p.normalize("NFKC").trim(), salt, 32).toString("hex")}`;
const checkPhrase = (p, stored) => {
  if (!stored) return false;
  const [salt, h] = stored.split(":");
  const a = Buffer.from(hashPhrase(String(p), salt).split(":")[1], "hex"), b = Buffer.from(h, "hex");
  return a.length === b.length && crypto.timingSafeEqual(a, b);
};

// `check survey|admin`: exit 0 if the phrase (argument or VS_PASSPHRASE) is the one set (for setup.sh)
if (process.argv[2] === "check") {
  const phrase = process.argv.slice(4).join(" ").trim() || process.env.VS_PASSPHRASE || "";
  process.exit(checkPhrase(phrase, loadConfig()[process.argv[3]]) ? 0 : 1);
}
if (process.argv[2] === "passphrase") {
  const who = process.argv[3];
  if (!["survey", "admin"].includes(who)) { console.error("usage: node server.mjs passphrase survey|admin [phrase]"); process.exit(1); }
  const words = ["amber", "arrow", "bass", "beat", "combo", "dance", "disco", "echo", "flare", "freeze", "groove", "jump",
    "laser", "neon", "panel", "pulse", "rave", "rhythm", "shine", "spin", "step", "strobe", "tempo", "turbo", "vinyl", "wave"];
  const fromEnv = !process.argv[4] && !!process.env.VS_PASSPHRASE;      // setup.sh passes it this way (not in ps)
  const phrase = process.argv.slice(4).join(" ").trim() || (process.env.VS_PASSPHRASE || "").trim() ||
    Array.from({ length: 4 }, () => words[crypto.randomInt(words.length)]).join("-");
  if (phrase.length < 8) { console.error("Use at least 8 characters."); process.exit(1); }
  const cfg = loadConfig();
  const other = who === "survey" ? "admin" : "survey";
  if (checkPhrase(phrase, cfg[other])) { console.error(`That's the ${other} passphrase: pick a different one.`); process.exit(1); }
  const changed = !!cfg[who];
  cfg[who] = hashPhrase(phrase);
  cfg.secret ||= crypto.randomBytes(32).toString("hex");
  fs.writeFileSync(CONFIG, JSON.stringify(cfg, null, 1), { mode: 0o600 });
  console.log(fromEnv ? `${who} passphrase set` : `${who} passphrase set: ${phrase}`);
  if (changed) console.log("People already signed in stay signed in; delete `secret` from config.json and restart to sign everyone out.");
  process.exit(0);
}

const cfg = loadConfig();
if (cfg.survey && cfg.admin && !cfg.secret) {                      // a new secret signs everyone out
  cfg.secret = crypto.randomBytes(32).toString("hex");
  fs.writeFileSync(CONFIG, JSON.stringify(cfg, null, 1), { mode: 0o600 });
}
if (!cfg.survey || !cfg.admin) {
  console.error("Set both passphrases first:\n  node server.mjs passphrase survey\n  node server.mjs passphrase admin");
  process.exit(1);
}
const SURVEY = JSON.parse(fs.readFileSync(path.join(DIR, "survey.json"), "utf8"));
const CLIPS = new Set(SURVEY.mixes.flatMap(m => m.clips.map(c => `${m.id}:${c.slot}`)));
fs.mkdirSync(DROPPED, { recursive: true });

// ---- signed cookies: vs_s (friends) and vs_a (admin), 30 days
const sign = (v) => crypto.createHmac("sha256", cfg.secret).update(v).digest("base64url");
const makeCookie = (role) => { const v = `${role}.${Date.now() + 30 * DAY}`; return `${v}.${sign(v)}`; };
function cookies(req) {
  const out = {};
  for (const part of (req.headers.cookie || "").split(";")) {
    const i = part.indexOf("=");
    if (i > 0) out[part.slice(0, i).trim()] = part.slice(i + 1).trim();
  }
  return out;
}
function hasRole(req, role) {
  const v = cookies(req)[role === "admin" ? "vs_a" : "vs_s"];
  if (!v) return false;
  const [r, exp, sig] = v.split(".");
  const want = Buffer.from(sign(`${r}.${exp}`)), got = Buffer.from(sig || "");
  return r === role && +exp > Date.now() && want.length === got.length && crypto.timingSafeEqual(want, got);
}
const isFriend = (req) => hasRole(req, "survey") || hasRole(req, "admin");
const secure = (req) => req.headers["x-forwarded-proto"] === "https";
const setCookie = (req, name, val, age) =>
  `${name}=${val}; Max-Age=${age}; HttpOnly; SameSite=Lax${secure(req) ? "; Secure" : ""}`;

// ---- login throttling: 8 wrong passphrases per address per 15 minutes
const fails = new Map();
const ip = (req) => req.headers["x-real-ip"] || req.socket.remoteAddress;
function throttled(req) {
  const f = fails.get(ip(req));
  return f && f.until > Date.now() && f.n >= 8;
}
function failed(req) {
  const k = ip(req), f = fails.get(k);
  if (!f || f.until < Date.now()) fails.set(k, { n: 1, until: Date.now() + 15 * 60e3 });
  else f.n++;
}

// ---- responses
const HEAD = { "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "X-Frame-Options": "DENY",
  "X-Robots-Tag": "noindex, nofollow" };
function send(res, code, body, type = "text/plain; charset=utf-8", extra = {}) {
  res.writeHead(code, { ...HEAD, "Content-Type": type, "Cache-Control": "no-store", ...extra });
  res.end(body);
}
const json = (res, code, obj) => send(res, code, JSON.stringify(obj), "application/json");
function file(req, res, name, type) {
  const p = path.join(DIR, name);
  let st;
  try { st = fs.statSync(p); } catch { return send(res, 404, "Not found"); }
  const tag = `"${st.size.toString(36)}-${st.mtimeMs.toString(36)}"`;
  if (req.headers["if-none-match"] === tag) { res.writeHead(304, { ...HEAD, ETag: tag }); return res.end(); }
  res.writeHead(200, { ...HEAD, "Content-Type": type, "Content-Length": st.size, ETag: tag, "Cache-Control": "private, no-cache" });
  fs.createReadStream(p).pipe(res);
}
const esc = (s) => String(s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
function loginPage(res, as, msg = "", code = 200) {
  const admin = as === "admin";
  send(res, code, `<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex"><title>${admin ? "Voice survey admin" : "DDRShine voice survey"}</title>
<style>body{margin:0;min-height:100vh;display:grid;place-items:center;background:#0d1017;color:#e6e9f0;font:15px/1.5 system-ui,sans-serif}
form{background:#151a24;border:1px solid #252c3a;border-radius:10px;padding:28px;width:min(360px,88vw)}
h1{font-size:20px;margin:0 0 4px}h1 span{color:#ff4fa3}p{color:#8b93a7;margin:0 0 18px;font-size:14px}
input{box-sizing:border-box;width:100%;padding:10px 12px;border-radius:6px;border:1px solid #2c3446;background:#0d1017;color:inherit;font:inherit}
button{margin-top:12px;width:100%;padding:10px;border:0;border-radius:6px;background:#ff4fa3;color:#fff;font:600 15px system-ui,sans-serif;cursor:pointer}
.err{color:#ff7b7b;margin:10px 0 0;font-size:14px}</style></head><body>
<form method="post" action="login"><h1>DDR<span>SHINE</span> ${admin ? "survey admin" : "voice survey"}</h1>
<p>${admin ? "The admin passphrase, please." : "Enter the passphrase you were sent to start helping."}</p>
<input type="hidden" name="as" value="${as}"><input type="password" name="pass" autofocus autocomplete="current-password" placeholder="Passphrase" required>
<button>Go</button>${msg ? `<p class="err">${esc(msg)}</p>` : ""}</form></body></html>`, "text/html; charset=utf-8");
}

function body(req, max) {
  return new Promise((ok, bad) => {
    let n = 0; const parts = [];
    req.on("data", d => { n += d.length; if (n > max) { bad(Object.assign(new Error("too big"), { code: 413 })); req.destroy(); } else parts.push(d); });
    req.on("end", () => ok(Buffer.concat(parts).toString("utf8")));
    req.on("error", bad);
  });
}

// ---- reviews
const ROLE_RE = /^[A-Za-z0-9_.\-]{0,80}$/;
const clean = (s, n) => String(s ?? "").replace(/[\u0000-\u001f\u007f]/g, " ").trim().slice(0, n);
function validate(j) {
  if (!j || j.survey !== "ddrshine-voice" || !Array.isArray(j.changes)) throw new Error("not a voice review");
  if (typeof j.token !== "string" || !/^[A-Za-z0-9-]{16,64}$/.test(j.token)) throw new Error("missing token");
  if (j.changes.length > 5000) throw new Error("too many clips");
  const changes = [];
  for (const c of j.changes) {
    if (!c || !CLIPS.has(`${c.mix}:${c.slot}`)) continue;            // clips from an older page: drop
    const e = { mix: c.mix, slot: c.slot };
    if ("says" in c) e.says = clean(c.says, 200);
    if ("role" in c && ROLE_RE.test(String(c.role ?? ""))) e.role = String(c.role ?? "");
    if (c.flag) e.flag = typeof c.flag === "string" ? clean(c.flag, 300) || true : true;
    if (c.flagRole && ROLE_RE.test(c.flagRole)) e.flagRole = c.flagRole;
    if (c.ok && typeof c.ok === "object") {
      const ok = {};
      for (const [r, d] of Object.entries(c.ok).slice(0, 20)) if (ROLE_RE.test(r) && r) ok[r] = clean(d, 10);
      if (Object.keys(ok).length) e.ok = ok;
    }
    if (Object.keys(e).length > 2) changes.push(e);
  }
  return { reviewer: clean(j.reviewer, 40) || "anonymous", token: j.token, data: clean(j.data, 20), changes };
}
const reviewPath = (token) => path.join(REVIEWS, token + ".json");
function readReviews(dir = REVIEWS) {
  return fs.readdirSync(dir).filter(f => f.endsWith(".json")).map(f => {
    try { return JSON.parse(fs.readFileSync(path.join(dir, f), "utf8")); } catch { return null; }
  }).filter(Boolean);
}
function save(r) {
  const p = reviewPath(r.token);
  const old = fs.existsSync(p) ? JSON.parse(fs.readFileSync(p, "utf8")) : null;
  const now = new Date().toISOString();
  const out = { ...r, first: old?.first || now, submitted: now, sends: (old?.sends || 0) + 1 };
  fs.writeFileSync(p + ".tmp", JSON.stringify(out));
  fs.renameSync(p + ".tmp", p);
  return out;
}

// ---- routes
const server = http.createServer(async (req, res) => {
  try {
    const url = new URL(req.url, "http://x");
    const p = url.pathname.replace(/\/+$/, "") || "/";
    const M = req.method;

    if (M === "POST" && p === "/login") {
      const f = new URLSearchParams(await body(req, 4096));
      const as = f.get("as") === "admin" ? "admin" : "survey";
      if (throttled(req)) return loginPage(res, as, "Too many tries. Wait a few minutes.", 429);
      if (!checkPhrase(f.get("pass") || "", cfg[as])) { failed(req); return loginPage(res, as, "That's not it.", 401); }
      fails.delete(ip(req));
      res.writeHead(303, { ...HEAD, "Set-Cookie": setCookie(req, as === "admin" ? "vs_a" : "vs_s", makeCookie(as), 30 * 86400),
        Location: as === "admin" ? "admin" : "./" });
      return res.end();
    }
    if (M === "POST" && p === "/logout") {
      res.writeHead(303, { ...HEAD, "Set-Cookie": [setCookie(req, "vs_a", "", 0), setCookie(req, "vs_s", "", 0)], Location: "./" });
      return res.end();
    }
    if (M === "GET" && p === "/robots.txt") return send(res, 200, "User-agent: *\nDisallow: /\n");

    // friends
    if (M === "GET" && (p === "/" || p === "/index.html"))
      return isFriend(req) ? file(req, res, "index.html", "text/html; charset=utf-8") : loginPage(res, "survey");
    if (p === "/api/ping") return isFriend(req) ? json(res, 200, { ok: true, data: SURVEY.id }) : json(res, 401, { error: "sign in" });
    if (M === "POST" && p === "/api/submit") {
      if (!isFriend(req)) return json(res, 401, { error: "Signed out: reload the page and enter the passphrase again (your work is kept)." });
      const r = validate(JSON.parse(await body(req, 4 << 20)));
      const out = save(r);
      console.log(`${out.submitted} review from ${r.reviewer}: ${r.changes.length} clips (send ${out.sends})`);
      return json(res, 200, { ok: true, clips: r.changes.length, sends: out.sends, submitted: out.submitted });
    }
    if (M === "GET" && p === "/api/mine") {                           // what the server has for this browser
      if (!isFriend(req)) return json(res, 401, { error: "sign in" });
      const t = url.searchParams.get("token") || "";
      if (!/^[A-Za-z0-9-]{16,64}$/.test(t) || !fs.existsSync(reviewPath(t))) return json(res, 200, { none: true });
      const r = JSON.parse(fs.readFileSync(reviewPath(t), "utf8"));
      return json(res, 200, { submitted: r.submitted, clips: r.changes.length, sends: r.sends });
    }

    // admin
    if (M === "GET" && p === "/admin") return hasRole(req, "admin") ? file(req, res, "admin.html", "text/html; charset=utf-8") : loginPage(res, "admin");
    if (p.startsWith("/api/admin/") || p.startsWith("/audio/")) {
      if (!hasRole(req, "admin")) return json(res, 401, { error: "sign in" });
      if (M === "GET" && p === "/api/admin/data")
        return json(res, 200, { survey: SURVEY, reviews: readReviews(), dropped: readReviews(DROPPED) });
      if (M === "GET" && p === "/api/admin/bundle") {
        const used = {};
        const reviews = readReviews().map(r => {                       // two friends called Sam: Sam, Sam (2)
          used[r.reviewer] = (used[r.reviewer] || 0) + 1;
          return { ...r, reviewer: used[r.reviewer] > 1 ? `${r.reviewer} (${used[r.reviewer]})` : r.reviewer };
        });
        return send(res, 200, JSON.stringify({ survey: "ddrshine-voice-bundle", data: SURVEY.id, exported: new Date().toISOString(), reviews }, null, 1),
          "application/json", { "Content-Disposition": `attachment; filename="voice-reviews-${new Date().toISOString().slice(0, 10)}.json"` });
      }
      if (M === "POST" && (p === "/api/admin/drop" || p === "/api/admin/restore")) {
        const { token } = JSON.parse(await body(req, 1024));
        if (!/^[A-Za-z0-9-]{16,64}$/.test(token || "")) return json(res, 400, { error: "bad token" });
        const [from, to] = p.endsWith("drop") ? [REVIEWS, DROPPED] : [DROPPED, REVIEWS];
        if (!fs.existsSync(path.join(from, token + ".json"))) return json(res, 404, { error: "no such review" });
        fs.renameSync(path.join(from, token + ".json"), path.join(to, token + ".json"));
        return json(res, 200, { ok: true });
      }
      const a = p.match(/^\/audio\/([0-9a-f]{16})\.mp3$/);
      if (M === "GET" && a) return file(req, res, path.join("audio", a[1] + ".mp3"), "audio/mpeg");
      return json(res, 404, { error: "not found" });
    }
    send(res, 404, "Not found");
  } catch (e) {
    if (!res.headersSent) json(res, e.code === 413 ? 413 : 400, { error: e.code === 413 ? "too big" : String(e.message || e) });
  }
});
server.listen(PORT, HOST, () => console.log(`voice survey on http://${HOST}:${PORT}/ (${CLIPS.size} clips, ${readReviews().length} reviews)`));
