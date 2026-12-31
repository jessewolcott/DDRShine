// DDRShine local app (talks to app/server.mjs)
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const file = (p, bust) => p ? `/file?p=${encodeURIComponent(p)}${bust ? "&v=" + bust : ""}` : "";
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const api = async (url, opts) => {
  const r = await fetch(url, opts);
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.error || r.statusText);
  return j;
};
const post = (url, body) => api(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {}) });
function toast(msg, err) {
  const t = document.createElement("div");
  t.className = "toast" + (err ? " err" : ""); t.textContent = msg;
  document.body.append(t); setTimeout(() => t.remove(), err ? 7000 : 3500);
}
const runJob = async (body) => {
  try { await post("/api/jobs", body); $("#drawer").classList.add("open"); }
  catch (e) { toast(e.message, true); }
};

const S = { songs: [], filter: "all", q: "", sel: null, song: null, chart: ["single", "basic"], builds: [], status: {} };
const V = { mode: "label", mix: "extreme", clips: {}, roles: [], pack: {}, packs: [], audio: new Audio(), loaded: false };
const NAMES = { extreme: "EXTREME", max2: "MAX2", max: "MAX", "5th": "5thMIX", "4thplus": "4th PLUS", euromix2: "EuroMIX 2",
  "3rdplus": "3rd PLUS", "3rdkorea": "3rd KOREA", euromix1: "EuroMIX", solo2000: "Solo 2000", dr: "Disney's Rave",
  dct: "DREAMS COME TRUE", tkd: "TRUE KiSS", megamix: "MegaMIX", extremeplus: "EXTREME Plus" };
const SHORT = { extreme: "EXT", max2: "MAX2", max: "MAX", "5th": "5th", "4thplus": "4th+", euromix2: "EM2",
  "3rdplus": "3rd+", "3rdkorea": "3rdK", euromix1: "EM1", solo2000: "Solo", dr: "Rave", dct: "DCT", tkd: "TKD",
  megamix: "MEGA", extremeplus: "EXT+" };
const SLOTS = ["beginner", "basic", "difficult", "expert", "challenge"];
const SLOT_NAMES = { beginner: "Beginner", basic: "Basic", difficult: "Difficult", expert: "Expert", challenge: "Challenge" };

// ------------------------------------------------------------------ tabs
$$("nav button").forEach(b => b.onclick = () => {
  $$("nav button").forEach(x => x.classList.toggle("active", x === b));
  $$(".tab").forEach(t => t.classList.toggle("active", t.id === "tab-" + b.dataset.tab));
  if (b.dataset.tab === "theme") loadTheme();
  if (b.dataset.tab === "pool") loadPool();
  if (b.dataset.tab === "build" || b.dataset.tab === "play") loadBuilds();
  if (b.dataset.tab === "build") { loadRoom(); loadPackOptions(); }
  if (b.dataset.tab === "voice") loadVoice();
  if (b.dataset.tab === "saved") loadBuilds().then(loadSaved);
  if (b.dataset.tab === "disc") { loadSaved(); loadDiscs(); }
});

// ------------------------------------------------------------------ library
async function loadSongs() {
  try {
    const d = await api("/api/songs");
    S.songs = d.songs;
    const pct = Math.min(100, d.count / d.limit * 100);
    $("#cap").innerHTML = `${d.count} / ${d.limit} songs · ${d.added} added · ${d.removed} removed
      <div class="meter"><i style="width:${pct}%"></i></div>`;
    renderGrid(); fillSongSelect();
    suggestLoadingName(d.added || d.removed);
    if ($("#tab-build").classList.contains("active")) loadRoom();
    if (S.sel) openSong(S.sel, true);
  } catch (e) { toast("Couldn't read the workspace: " + e.message, true); }
}
// the boot screen's "EXTREME PRO": suggest OMNI for a changed library until the user types their own
function suggestLoadingName(changed) {
  for (const id of ["#b-loadname", "#b-defname"]) {
    const el = $(id);
    if (!el.dataset.touched) el.value = changed ? "OMNI" : "";
  }
}
for (const id of ["#b-loadname", "#b-defname"]) $(id).oninput = (e) => {
  e.target.value = e.target.value.toUpperCase().replace(/[^\x20-\x5f]/g, "");
  e.target.dataset.touched = "1";
};
$("#b-courses").onchange = (e) => { $("#b-courses-file-l").hidden = e.target.value !== "file"; };
// which engines each option patches (tools/ddrshine.py build --help)
const ENGINE_OPTS = { "#b-speed": ["extreme"], "#b-loadname": ["extreme"], "#b-sort": ["extreme"],
  "#b-defname": ["extreme", "max2"], "#b-artcd": ["extreme"], "#b-courses": ["extreme"], "#b-courses-file": ["extreme"],
  "#b-marvelous": ["max2", "5th"], "#b-filetable": ["extreme"], "#b-openon": ["extreme"],
  "#b-strips": ["extreme"], "#b-banners": ["extreme"] };
const on = (id) => !$(id).disabled;
function visible() {
  const q = S.q.toLowerCase();
  return S.songs.filter(s => (S.filter === "all" || s.status === S.filter) &&
    (!q || s.title.toLowerCase().includes(q) || s.code.includes(q) || (s.artist || "").toLowerCase().includes(q)));
}
function renderGrid() {
  const list = visible();
  $("#grid").innerHTML = list.map(s => `
    <div class="song ${s.status} ${S.sel === s.code ? "sel" : ""}" data-code="${s.code}">
      ${s.banner ? `<img loading="lazy" src="${file(s.banner)}" alt="">` : `<div class="noimg">${esc(s.code)}</div>`}
      ${s.status === "added" ? `<span class="badge added">NEW</span>` : s.status === "removed" ? `<span class="badge removed">OUT</span>` : ""}
      ${s.warnings && s.warnings.some(w => w.startsWith("sync")) ? `<span class="badge warn">SYNC?</span>` : ""}
      <div class="meta"><span class="t">${esc(s.title)}</span><span class="c">${s.code}</span></div>
    </div>`).join("") || `<p class="hint">No songs match.</p>`;
  $$("#grid .song").forEach(el => el.onclick = () => openSong(el.dataset.code));
}
$("#q").oninput = (e) => { S.q = e.target.value; renderGrid(); };
$$("#filter button").forEach(b => b.onclick = () => {
  $$("#filter button").forEach(x => x.classList.toggle("on", x === b)); S.filter = b.dataset.f; renderGrid();
});

async function openSong(code, quiet) {
  S.sel = code;
  $$("#grid .song").forEach(el => el.classList.toggle("sel", el.dataset.code === code));
  const s = S.songs.find(x => x.code === code);
  if (!s) { $("#detail").className = "detail empty"; $("#detail").innerHTML = "<p>Pick a song.</p>"; return; }
  if (!quiet) $("#detail").innerHTML = `<p class="hint">Loading ${esc(code)}…</p>`;
  $("#detail").className = "detail";
  try { S.song = await api("/api/song?code=" + code); } catch (e) { $("#detail").innerHTML = `<p class="hint">${esc(e.message)}</p>`; return; }
  const has = (st, sl) => S.song.charts.some(c => c.style === st && c.difficulty === sl);
  if (!has(...S.chart)) S.chart = has("single", "basic") ? ["single", "basic"] : [S.song.charts[0]?.style, S.song.charts[0]?.difficulty];
  renderDetail(s);
}

function renderDetail(s) {
  const d = S.song, im = d.images, m = d.meta || {};
  const ratings = (st) => SLOTS.map(sl => {
    const c = d.charts.find(c => c.style === st && c.difficulty === sl);
    if (!c) return `<td>–</td>`;
    const feet = sl === "beginner" ? 1 : (s.ratings?.[st]?.[sl] ?? "?");
    const on = S.chart[0] === st && S.chart[1] === sl;
    return `<td class="pick ${on ? "on" : ""}" data-st="${st}" data-sl="${sl}" title="${c.notes} steps, ${c.jumps} jumps, ${c.freezes} freezes"><span class="feet">${feet}</span></td>`;
  }).join("");
  const actions = s.status === "stock"
    ? `<button class="ghost danger small" data-act="remove">Remove from build</button>`
    : s.status === "removed" ? `<button class="ghost small" data-act="keep">Put back</button>`
    : `<button class="ghost danger small" data-act="remove">Remove</button><button class="ghost small" data-act="refresh">Re-import</button>`;
  const warns = (s.warnings || []).filter(w => !/chart ignored/.test(w));
  $("#detail").innerHTML = `
    ${im.banner ? `<img class="banner" src="${file(im.banner)}" alt="">` : ""}
    <h3>${esc(s.title)}</h3>
    <div class="sub">${esc(s.artist || "")}${s.artist ? " · " : ""}<span class="c">${s.code}</span>
      · ${s.bpm[0] === s.bpm[1] ? s.bpm[0] : s.bpm.join("–")} BPM · ${d.length.toFixed(0)} s
      ${s.unlock_stage ? ` · locked until stage ${s.unlock_stage}` : ""}</div>
    ${d.audio.preview ? `<audio controls preload="none" src="${file(d.audio.preview)}"></audio>` : ""}
    <div class="actions">${actions}
      ${d.audio.full ? `<a class="ghost small" style="text-decoration:none;padding:3px 10px;border:1px solid var(--line);border-radius:8px;background:var(--panel2);color:var(--text)" href="${file(d.audio.full)}" target="_blank">Full track</a>` : ""}</div>
    ${s.status === "added" ? `<dl class="kv"><dt>Import check</dt><dd>${esc(s.check)}</dd>
       <dt>Beats vs notes</dt><dd>${s.onset_lag_ms == null ? "–" : s.onset_lag_ms + " ms (imports usually about −14)"}</dd>
       <dt>Video</dt><dd>${s.movie ? "own music video" : "template's stock movies"}</dd>
       <dt>Source</dt><dd style="word-break:break-all">${esc(s.source || "")}</dd></dl>` : ""}
    ${warns.length ? `<div class="warns">${warns.map(w => `<div>${esc(w)}</div>`).join("")}</div>` : ""}
    <div class="section-title">Charts</div>
    <table class="ratings"><tr><th></th>${SLOTS.map(x => `<th>${SLOT_NAMES[x]}</th>`).join("")}</tr>
      <tr><th>Single</th>${ratings("single")}</tr><tr><th>Double</th>${ratings("double")}</tr></table>
    <div class="radar-wrap">${radarSvg()}<div id="chart-info" class="kv"></div></div>
    <canvas class="density" id="density" width="800" height="128"></canvas>
    <div class="section-title">Art</div>
    <div class="imgs">
      ${["title", "small", "background"].map(k => im[k] ? `<img src="${file(im[k])}" alt="${k}" title="${k}">` : "").join("")}
    </div>
    <div class="section-title">Background movie · ${d.movie.clips.length} clips</div>
    <div class="timeline">${d.movie.timeline.map(e =>
      `m${e.measure.toFixed(2).padStart(6)} op ${e.op.toString(16)} <b>${esc(e.clip)}</b>${e.arg ? " · " + e.arg : ""}`).join("<br>") || "none"}</div>`;
  $$("#detail td.pick").forEach(td => td.onclick = () => { S.chart = [td.dataset.st, td.dataset.sl]; renderDetail(s); });
  $$("#detail [data-act]").forEach(b => b.onclick = () => {
    const act = b.dataset.act;
    if (act === "remove" && !confirm(`Remove ${s.title} from the build?`)) return;
    runJob({ kind: "library", action: act, items: [s.code] });
  });
  $$("#detail .imgs img, #detail .banner").forEach(img => img.onclick = () => lightbox(img.src));
  drawDensity(); chartInfo();
}

function chartInfo() {
  const c = S.song.charts.find(c => c.style === S.chart[0] && c.difficulty === S.chart[1]);
  if (!c) return;
  $("#chart-info").innerHTML = `<dt>Chart</dt><dd>${c.style} ${SLOT_NAMES[c.difficulty]}</dd>
    <dt>Steps</dt><dd>${c.notes}</dd><dt>Jumps</dt><dd>${c.jumps}</dd><dt>Freezes</dt><dd>${c.freezes}</dd>`;
}

const RADAR_AXES = [["stream", 300], ["chaos", 1600], ["freeze", 5000], ["air", 60], ["voltage", 500]];  // clockwise from top
function radarSvg() {
  const r = S.song.radar?.[S.chart[0]]?.[S.chart[1]];
  const size = 190, c = size / 2, R = 56;
  const pt = (i, f) => { const a = -Math.PI / 2 + i * 2 * Math.PI / 5; return [c + Math.cos(a) * R * f, c + Math.sin(a) * R * f]; };
  const ring = (f) => RADAR_AXES.map((_, i) => pt(i, f).join(",")).join(" ");
  let shape = "";
  if (r && S.chart[1] !== "beginner") {
    shape = `<polygon points="${RADAR_AXES.map(([k, max], i) => pt(i, Math.min(1, (r[k] || 0) / max)).join(",")).join(" ")}"
      fill="#29d8ff44" stroke="#29d8ff" stroke-width="1.5"/>`;
  }
  const labels = RADAR_AXES.map(([k], i) => { const [x, y] = pt(i, 1.22);
    return `<text x="${x}" y="${y}" fill="#8b93ab" font-size="9" text-anchor="middle" dominant-baseline="middle">${k.toUpperCase()}${r ? " " + (r[k] ?? "") : ""}</text>`; }).join("");
  return `<svg width="${size}" height="${size}" viewBox="0 0 ${size} ${size}">
    ${[1, .66, .33].map(f => `<polygon points="${ring(f)}" fill="none" stroke="#2a3047"/>`).join("")}
    ${RADAR_AXES.map((_, i) => `<line x1="${c}" y1="${c}" x2="${pt(i, 1)[0]}" y2="${pt(i, 1)[1]}" stroke="#2a3047"/>`).join("")}
    ${shape}${labels}</svg>`;
}

function drawDensity() {
  const cv = $("#density"); if (!cv) return;
  const g = cv.getContext("2d"), W = cv.width, H = cv.height;
  g.clearRect(0, 0, W, H);
  const c = S.song.charts.find(c => c.style === S.chart[0] && c.difficulty === S.chart[1]);
  if (!c) return;
  const len = Math.max(1, S.song.length), bins = 160, h = new Array(bins).fill(0);
  for (const [t] of c.steps) h[Math.min(bins - 1, Math.floor(t / len * bins))]++;
  const max = Math.max(...h, 1), bw = W / bins;
  const grad = g.createLinearGradient(0, H, 0, 0); grad.addColorStop(0, "#29d8ff"); grad.addColorStop(1, "#ff3d9a");
  g.fillStyle = grad;
  h.forEach((v, i) => { const bh = v / max * (H - 8); g.fillRect(i * bw + 1, H - bh, bw - 2, bh); });
  g.fillStyle = "#8b93ab"; g.font = "18px Segoe UI";
  g.fillText("steps over time", 8, 20);
}

// add songs
$("#btn-add").onclick = async () => {
  $("#src-dir").value = $("#src-dir").value || S.status.songsDir || "";
  $("#dlg-add").showModal(); browseSources();
};
$("#btn-src").onclick = browseSources;
async function browseSources() {
  try {
    const d = await api("/api/sources?dir=" + encodeURIComponent($("#src-dir").value));
    const have = new Set(S.songs.filter(s => s.source).map(s => s.source.toLowerCase()));
    $("#src-list").innerHTML = d.folders.map(f => `<label><input type="checkbox" value="${esc(f.path)}" ${have.has(f.path.toLowerCase()) ? "disabled" : ""}>
      ${esc(f.name)}${have.has(f.path.toLowerCase()) ? ' <span class="v">in library</span>' : f.video ? '<span class="v">video</span>' : ""}</label>`).join("")
      || `<p class="hint" style="padding:10px">No StepMania song folders here.</p>`;
  } catch (e) { $("#src-list").innerHTML = `<p class="hint" style="padding:10px">${esc(e.message)}</p>`; }
}
$("#btn-import").onclick = (e) => {
  const items = $$("#src-list input:checked").map(i => i.value);
  if ($("#src-path").value.trim()) items.push($("#src-path").value.trim());
  if (!items.length) { e.preventDefault(); toast("Pick at least one folder"); return; }
  runJob({ kind: "library", action: "add", items });
};
$("#btn-restore").onclick = () => {
  const from = $("#restore-from").value;
  const what = from ? `the song list of ${$("#restore-from").selectedOptions[0].textContent}` : "this engine's own stock list";
  if (confirm(`Replace the library with ${what}? Added songs are dropped (their converted files are deleted).`))
    runJob({ kind: "library", action: "restore", from: from ? [from] : [] });
};

// ------------------------------------------------------------------ theme
async function loadTheme() {
  const d = await api("/api/theme");
  $("#theme-hint").textContent = d.files.length
    ? `${d.files.length} textures in ${d.dir}. Drop a PNG on a texture to replace it (same size; the check says if the colours fit).`
    : `No theme folder yet. Export the game's UI textures to start.`;
  const groups = {};
  for (const f of d.files) { const g = f.rel.split("/").slice(0, -1).join("/") || "."; (groups[g] ||= []).push(f); }
  $("#theme-groups").innerHTML = Object.entries(groups).map(([g, files]) => `
    <div class="tgroup"><h3>${esc(g)} · ${files.length}</h3><div class="tgrid">
    ${files.map(f => `<div class="tex ${f.edited ? "edited" : ""}" data-rel="${esc(f.rel)}">
      <div class="pic"><img loading="lazy" src="${file(f.path, Math.round(f.mtime))}" alt=""></div>
      <div class="n">${esc(f.rel.split("/").pop())}</div>
      <div class="row"><label class="up">Replace…<input type="file" accept="image/png"></label>
      ${f.edited ? `<button class="ghost small" data-revert>Revert</button>` : ""}</div></div>`).join("")}
    </div></div>`).join("");
  $$(".tex").forEach(el => {
    const rel = el.dataset.rel;
    const up = async (fileObj) => {
      try { await api("/api/theme/upload?rel=" + encodeURIComponent(rel), { method: "POST", body: fileObj }); toast("Replaced " + rel); loadTheme(); }
      catch (e) { toast(e.message, true); }
    };
    $("input[type=file]", el).onchange = (e) => e.target.files[0] && up(e.target.files[0]);
    el.ondragover = (e) => { e.preventDefault(); el.classList.add("drop"); };
    el.ondragleave = () => el.classList.remove("drop");
    el.ondrop = (e) => { e.preventDefault(); el.classList.remove("drop"); e.dataTransfer.files[0] && up(e.dataTransfer.files[0]); };
    $(".pic", el).onclick = () => lightbox($("img", el).src);
    const rv = $("[data-revert]", el);
    if (rv) rv.onclick = async () => { await api("/api/theme/revert?rel=" + encodeURIComponent(rel), { method: "POST" }); loadTheme(); };
  });
}
$("#btn-theme-export").onclick = () => {
  if (!S.status.themeExists || confirm("Export again? Edited PNGs in the theme folder are overwritten."))
    runJob({ kind: "theme-export" });
};
$("#btn-theme-check").onclick = () => runJob({ kind: "theme-check" });

// ------------------------------------------------------------------ builds
async function loadBuilds() {
  try { S.builds = (await api("/api/builds")).builds; } catch (e) { toast(e.message, true); return; }
  $("#builds").innerHTML = S.builds.map(b => {
    const r = b.report || {};
    const items = [...(r.changed || []).map(x => "changed " + x), ...(r.added || []).map(x => "added " + x),
      ...(r.removed || []).map(x => "removed " + x)];
    return `<div class="build"><div class="h"><b>${esc(b.name)}</b>
      <small>${new Date(b.time * 1000).toLocaleString()} · ${b.chd ? "CHD ready" : "no CHD"} · ${b.shots.length} snapshots</small></div>
      ${items.length ? `<ul>${items.slice(0, 60).map(x => `<li>${esc(x)}</li>`).join("")}</ul>` : `<small class="hint">No changes from stock.</small>`}</div>`;
  }).join("") || `<p class="hint">No builds yet.</p>`;
  const sel = $("#p-build"), cur = sel.value || "app";
  sel.innerHTML = S.builds.filter(b => b.chd).map(b => `<option ${b.name === cur ? "selected" : ""}>${esc(b.name)}</option>`).join("");
  renderRun();
}
// room left in the next build: song cap, flash file table, PC card (tools/appdata.py room)
let roomTimer = null;
async function loadRoom() {
  const q = new URLSearchParams({ songcap: Number($("#b-songcap").value) || 0,
    artcd: on("#b-artcd") ? $("#b-artcd").value : "auto", library: $("#b-library").value.trim() });
  let r;
  try { r = await api("/api/room?" + q); } catch (e) { $("#room").innerHTML = `<small class="hint">Room: ${esc(e.message)}</small>`; return; }
  const kb = (n) => Math.round(n / 1024).toLocaleString() + " KB";
  const bar = (label, x, fmt, note) => {
    const pct = Math.max(0, Math.min(100, x.used / x.total * 100)), over = x.free < 0;
    return `<div class="r ${over ? "over" : ""}"><span>${label}</span>
      <div class="meter"><i style="width:${pct}%"></i></div>
      <span>${fmt(x.used)} / ${fmt(x.total)} · ${over ? `<b>${fmt(-x.free)} over</b>` : `${fmt(x.free)} free`}${note ? " · " + note : ""}</span></div>`;
  };
  const n = (v) => v.toLocaleString();
  const capNote = r.songs.free < 0 && r.songcap < r.max_songcap ? `raise the song cap (up to ${r.max_songcap})` : "";
  $("#room").innerHTML = `<h3 class="mini">Room left</h3>
    ${bar("Songs", r.songs, n, capNote || (r.songcap === r.stock_cap ? "stock cap" : "--songcap " + r.songcap))}
    ${bar("Flash files", r.files, n, `${r.files.per_song} per song`)}
    ${bar("PC card", r.card, kb, `~${kb(r.card.per_song)} per song, backgrounds ${r.art_cd === "off" ? "in flash" : "on the CD (" + r.art_cd + ")"}`)}
    <small class="hint">${r.fits ? `Room for ${r.more_songs} more song${r.more_songs === 1 ? "" : "s"}.` :
      "Over a limit: the build will stop. Remove songs or change the options."}
      Pick songs with <code>library select</code> (docs/catalogue.md).</small>`;
}
for (const id of ["#b-songcap", "#b-artcd", "#b-library"]) $(id).addEventListener("input", () => {
  clearTimeout(roomTimer); roomTimer = setTimeout(loadRoom, 400);
});

$("#btn-build").onclick = () => runJob({ kind: "build", name: $("#b-name").value, unlocks: $("#b-unlocks").value,
  theme: $("#b-theme").value, songcap: Number($("#b-songcap").value) || 0, speedMenu: $("#b-speed").checked,
  noChd: $("#b-nochd").checked, loadingName: on("#b-loadname") ? $("#b-loadname").value.trim() : undefined,
  defaultSort: on("#b-sort") ? $("#b-sort").value : undefined,
  defaultName: on("#b-defname") ? $("#b-defname").value.trim() : undefined,
  memcard: $("#b-memcard").value, artCd: on("#b-artcd") ? $("#b-artcd").value : undefined,
  courses: !on("#b-courses") ? undefined : $("#b-courses").value === "file" ? $("#b-courses-file").value.trim() : $("#b-courses").value,
  menuMusic: $("#b-menumusic").value,
  titleStrips: on("#b-strips") ? $("#b-strips").value : "", banners: on("#b-banners") ? $("#b-banners").value : "",
  announcer: $("#b-announcer").value,
  marvelous: on("#b-marvelous") && $("#b-marvelous").checked, filetable: on("#b-filetable") && $("#b-filetable").checked,
  library: $("#b-library").value.trim(), remaster: $("#b-remaster").value.trim(),
  openOn: on("#b-openon") ? $("#b-openon").value.trim() : "", allowStreamedPreviews: $("#b-streamed").checked,
  save: $("#b-save").checked ? ($("#b-save-name").value || $("#b-name").value) : "", title: $("#b-save-title").value });

// ------------------------------------------------------------------ saved builds
const STOCK_TITLES = { "3rdkorea": "DDR 3rdMIX Ver.KOREA2", "3rdplus": "DDR 3rdMIX PLUS", "4thplus": "DDR 4thMIX PLUS",
  "5th": "DDR 5thMIX", max: "DDR MAX", max2: "DDR MAX 2", extreme0: "DDR EXTREME", extreme: "EXTREME PRO",
  euromix1: "DS EuroMIX", euromix2: "DS EuroMIX 2", dr: "DS feat DISNEY'S RAVE", dct: "DS feat DREAMS COME TRUE",
  solo2000: "DDR SOLO 2000" };
S.saved = []; S.stock = []; S.menu = [];
const mb = (n) => (n / 1e6).toLocaleString(undefined, { maximumFractionDigits: 0 }) + " MB";
async function loadSaved() {
  try { const r = await api("/api/saved"); S.saved = r.saved; S.stock = r.stock; } catch (e) { toast(e.message, true); return; }
  $("#s-from").innerHTML = S.builds.map(b => `<option>${esc(b.name)}</option>`).join("");
  $("#saved").innerHTML = S.saved.map(r => `<div class="build"><div class="h"><b>${esc(r.name)}</b>
      <small>${esc(r.engine_name)} · ${r.added_songs} added, ${r.removed_songs} removed · ${mb(r.size)} · saved ${esc(r.saved)}</small></div>
      <div class="row"><span class="t">Menu title: <b>${esc(r.title)}</b></span><span class="grow"></span>
      <button class="ghost small" data-retitle="${esc(r.name)}">Retitle</button>
      <button class="ghost small" data-banner="${esc(r.name)}" title="The picture the installer menu shows for it">Banner…</button>
      <button class="ghost small" data-rebuild="${esc(r.name)}" title="Build again from its recipe (current workspace files)">Rebuild</button>
      <button class="ghost small danger" data-del="${esc(r.name)}">Delete</button></div>
      <div class="banner-box" id="bn-${esc(r.name)}" hidden><img alt="menu banner" width="288" height="128">
        <div class="row"><label class="btn ghost small">Use my picture<input type="file" accept="image/*" hidden data-bnup="${esc(r.name)}"></label>
        <button class="ghost small" data-bnreset="${esc(r.name)}">Back to its title screen</button></div></div>
      <small class="hint">${Object.entries(r.options || {}).filter(([, v]) => v !== null && v !== false)
        .map(([k, v]) => esc(k + "=" + v)).join(" · ") || "default options"}</small></div>`).join("")
    || `<p class="hint">Nothing saved yet. Build, then save it here (or tick "Save it" on the Build tab).</p>`;
  $$("[data-del]").forEach(b => b.onclick = () => confirm(`Delete saved build ${b.dataset.del}?`) &&
    runJob({ kind: "saved-remove", name: b.dataset.del }));
  $$("[data-rebuild]").forEach(b => b.onclick = () => runJob({ kind: "rebuild", name: b.dataset.rebuild }));
  const showBanner = (n) => { const box = $("#bn-" + CSS.escape(n)); box.hidden = false;
    box.querySelector("img").src = `/api/banner?name=${encodeURIComponent(n)}&t=${Date.now()}`; };
  $$("[data-banner]").forEach(b => b.onclick = () => showBanner(b.dataset.banner));
  $$("[data-bnup]").forEach(i => i.onchange = async () => {
    if (!i.files[0]) return;
    try { await fetch(`/api/banner?name=${encodeURIComponent(i.dataset.bnup)}`, { method: "POST", body: i.files[0] });
      showBanner(i.dataset.bnup); toast("Banner saved"); } catch (e) { toast(e.message, true); } });
  $$("[data-bnreset]").forEach(b => b.onclick = async () => {
    await fetch(`/api/banner?name=${encodeURIComponent(b.dataset.bnreset)}`, { method: "POST", body: "" });
    showBanner(b.dataset.bnreset); });
  $$("[data-retitle]").forEach(b => b.onclick = () => {
    const t = prompt("Installer menu title (up to 28 characters)", S.saved.find(r => r.name === b.dataset.retitle)?.title || "");
    if (t) runJob({ kind: "saved-title", name: b.dataset.retitle, title: t });
  });
  renderPick();
}
$("#btn-save").onclick = () => {
  if (!$("#s-name").value) return toast("Give the saved build a name", true);
  runJob({ kind: "save", from: $("#s-from").value, name: $("#s-name").value, title: $("#s-title").value });
};

// ------------------------------------------------------------------ disc
function renderPick() {
  const inMenu = new Set(S.menu);
  $("#d-saved").innerHTML = S.saved.map(r => `<button data-add="build:${esc(r.name)}" ${inMenu.has("build:" + r.name) ? "disabled" : ""}>
      <span>${esc(r.title)}</span><small>${esc(r.name)} · ${esc(r.engine)}</small></button>`).join("")
    || `<p class="hint">No saved builds.</p>`;
  $("#d-stock").innerHTML = S.stock.map(m => `<button data-add="stock:${m}" ${inMenu.has("stock:" + m) ? "disabled" : ""}>
      <span>${esc(STOCK_TITLES[m] || m)}</span><small>stock</small></button>`).join("");
  $$("[data-add]").forEach(b => b.onclick = () => { if (S.menu.length < 16) { S.menu.push(b.dataset.add); renderPick(); } });
  const title = (it) => it.startsWith("build:") ? (S.saved.find(r => "build:" + r.name === it)?.title || it.slice(6))
    : STOCK_TITLES[it.slice(6)] || it;
  $("#d-menu").innerHTML = S.menu.map((it, i) => `<li><div class="row"><span><span class="t">${esc(title(it))}</span>
      <small>${it.startsWith("build:") ? "saved build " + esc(it.slice(6)) : "stock"}</small></span>
      <span><button class="ghost small" data-up="${i}" ${i ? "" : "disabled"}>↑</button>
      <button class="ghost small" data-down="${i}" ${i < S.menu.length - 1 ? "" : "disabled"}>↓</button>
      <button class="ghost small danger" data-rm="${i}">✕</button></span></div></li>`).join("")
    || `<p class="hint">Pick builds and mixes on the left.</p>`;
  $("#d-count").textContent = `${S.menu.length} / 16`;
  const mv = (i, j) => { [S.menu[i], S.menu[j]] = [S.menu[j], S.menu[i]]; renderPick(); };
  $$("[data-up]").forEach(b => b.onclick = () => mv(+b.dataset.up, +b.dataset.up - 1));
  $$("[data-down]").forEach(b => b.onclick = () => mv(+b.dataset.down, +b.dataset.down + 1));
  $$("[data-rm]").forEach(b => b.onclick = () => { S.menu.splice(+b.dataset.rm, 1); renderPick(); });
}
async function loadDiscs() {
  let discs = [];
  try { discs = (await api("/api/discs")).discs; } catch (e) { toast(e.message, true); return; }
  $("#discs").innerHTML = discs.map(d => `<div class="build"><div class="h"><b>${esc(d.name)}</b>
      <small>${(d.bytes / 1e9).toFixed(2)} GB · made ${esc(d.made)}</small></div>
      <ol class="menu-list">${d.menu.map(m => `<li><span class="t">${esc(m.title)}</span> <small>${esc(m.onboard)}</small></li>`).join("")}</ol>
      <div class="row"><a class="btn ghost small" href="/download?disc=${encodeURIComponent(d.name)}">Download ISO</a>
      ${d.chd ? `<a class="btn ghost small" href="/download?disc=${encodeURIComponent(d.name)}&type=chd">Download CHD</a>` : ""}
      <button class="ghost small" data-reuse="${esc(d.name)}">Edit menu from this</button></div></div>`).join("")
    || `<p class="hint">No discs yet.</p>`;
  $$("[data-reuse]").forEach(b => b.onclick = () => {
    const d = discs.find(x => x.name === b.dataset.reuse);
    S.menu = [...d.items]; $("#d-name").value = d.name; renderPick();
  });
}
$("#d-style").onchange = $("#d-video").onchange = () => {
  $("#d-video-row").hidden = $("#d-style").value === "text";
  $("#d-video-file").hidden = $("#d-video").value !== "file";
};
$("#btn-disc").onclick = () => {
  if (!S.menu.length) return toast("Add at least one entry to the menu", true);
  const v = $("#d-video").value;
  runJob({ kind: "disc", name: $("#d-name").value, items: S.menu, noChd: $("#d-nochd").checked,
    menuStyle: $("#d-style").value, video: v === "file" ? $("#d-video-file").value : v });
};

// ------------------------------------------------------------------ play
function fillSongSelect() {
  const sel = $("#p-song"), cur = sel.value;
  sel.innerHTML = `<option value="">(just boot to Select Music)</option>` + S.songs.filter(s => s.status !== "removed")
    .sort((a, b) => (a.status === "added" ? 0 : 1) - (b.status === "added" ? 0 : 1) || a.title.localeCompare(b.title))
    .map(s => `<option value="${s.code}" ${s.code === cur ? "selected" : ""}>${s.status === "added" ? "★ " : ""}${esc(s.title)} (${s.code})</option>`).join("");
}
$("#btn-play").onclick = () => runJob({ kind: "test", name: $("#p-build").value, song: $("#p-song").value,
  harder: Number($("#p-harder").value), seconds: Number($("#p-seconds").value), wav: $("#p-wav").checked });
$("#btn-sync").onclick = () => {
  if (!$("#p-song").value) return toast("Pick a song for the sync test", true);
  runJob({ kind: "synctest", name: $("#p-build").value, song: $("#p-song").value });
};
$("#p-build").onchange = renderRun;
function renderRun() {
  const b = S.builds.find(x => x.name === $("#p-build").value);
  if (!b) { $("#run").innerHTML = ""; return; }
  const shots = b.shots.filter(p => /[\\/]play_[^\\/]*$/.test(p));
  $("#run").innerHTML = `
    ${b.wav ? `<h2>Recorded audio</h2><audio controls preload="none" src="${file(b.wav, b.time)}"></audio>` : ""}
    ${shots.length ? `<h2>Snapshots · ${shots.length}</h2><div class="shots">${shots.map(p =>
      `<img loading="lazy" src="${file(p, b.time)}" alt="">`).join("")}</div>` : `<p class="hint">No snapshots for ${esc(b.name)} yet.</p>`}`;
  $$("#run .shots img").forEach(i => i.onclick = () => lightbox(i.src));
}

// ------------------------------------------------------------------ job drawer
$("#btn-log").onclick = () => $("#drawer").classList.toggle("open");
// keep the page clear of the drawer, open or closed: the body's bottom padding follows its height
new ResizeObserver(([e]) => document.body.style.setProperty("--drawer-h", Math.ceil(e.borderBoxSize[0].blockSize) + "px"))
  .observe($("#drawer"));
$("#btn-stop").onclick = () => post("/api/jobs/stop");
function showJob(j) {
  const dot = $("#job-dot");
  dot.className = "dot " + (j ? j.state : "");
  $("#job-title").textContent = j ? `${j.title} · ${j.state}` : "Idle";
  $("#btn-stop").hidden = !(j && j.state === "running");
  $$("button.primary").forEach(b => b.disabled = !!(j && j.state === "running"));
}
function logLine(line) {
  const pre = $("#log"), atEnd = pre.scrollTop + pre.clientHeight >= pre.scrollHeight - 20;
  pre.textContent += line + "\n";
  if (pre.textContent.length > 400000) pre.textContent = pre.textContent.slice(-300000);
  if (atEnd) pre.scrollTop = pre.scrollHeight;
}
let lastJob = null;
const live = !/nolive/.test(location.hash);   // #nolive: no event stream (headless screenshots)
const es = live ? new EventSource("/api/events") : {};
es.onmessage = (ev) => {
  const m = JSON.parse(ev.data);
  if (m.type === "hello") { $("#log").textContent = ""; m.lines.forEach(logLine); showJob(m.job); lastJob = m.job; }
  if (m.type === "log") logLine(m.line);
  if (m.type === "job") {
    if (!lastJob || lastJob.id !== m.job.id) { $("#log").textContent = ""; logLine(`▶ ${m.job.title}`); }
    showJob(m.job); lastJob = m.job;
    if (m.job.state !== "running") {
      toast(`${m.job.title}: ${m.job.state}`, m.job.state !== "done");
      if (m.job.kind === "library") { refreshStatus(); loadSongs(); }
      if (["build", "test", "synctest"].includes(m.job.kind)) loadBuilds();
      if (["build", "saved"].includes(m.job.kind)) loadSaved();
      if (m.job.kind === "disc") loadDiscs();
      if (m.job.kind === "theme") { refreshStatus(); loadTheme(); }
      if (m.job.kind === "art" || m.job.kind === "library") { P.data = null; if ($("#tab-pool").classList.contains("active")) loadPool(); }
    }
  }
};

// ------------------------------------------------------------------ all songs and their wheel art (tools/songpool.py)
const P = { data: null, filter: "have", q: "", mix: "", theme: "extreme", ticked: new Set(), loading: null };
const THEME_NAMES = { extreme: "EXTREME", max2: "MAX2", max: "MAX", "5th": "5thMIX" };
const mixName = (m) => m === "stock" ? `${ENGINE_NAMES[P.data?.engine] || "Engine"} stock` : m === "none" ? "Not ingested (no export)"
  : (P.data?.mix_names[m] || NAMES[m] || m);
const missStrips = (s) => P.data.themes.filter(t => s.strips[t]?.name && !s.strips[t].png);
const missBanner = (s) => !!(s.banner && !s.banner.png);
const hasExport = (s) => s.status === "stock" || s.copies.length > 0;
async function loadPool() {
  if (P.loading) return P.loading;
  P.loading = (async () => {
    if (!P.data) $("#pl-summary").textContent = "Reading the catalogue, exports and wheel art…";
    try { P.data = await api("/api/pool"); }
    catch (e) { $("#pl-summary").textContent = "Couldn't read the song pool: " + e.message; return; }
    finally { P.loading = null; }
    const d = P.data;
    if (d.error) { $("#pl-summary").textContent = d.error; $("#pl-groups").innerHTML = ""; return; }
    if (!d.themes.includes(P.theme)) P.theme = d.themes[0] || "";
    $("#pl-theme").innerHTML = d.themes.map(t => `<option value="${t}" ${t === P.theme ? "selected" : ""}>${THEME_NAMES[t] || t}</option>`).join("")
      || `<option value="">(no generator pages)</option>`;
    const mixes = [...new Set(d.songs.flatMap(s => s.copies.map(c => c.mix)))].sort((a, b) => mixName(a).localeCompare(mixName(b)));
    $("#pl-mix").innerHTML = `<option value="">Any</option>` + mixes.map(m => `<option value="${m}" ${m === P.mix ? "selected" : ""}>`
      + `${esc(mixName(m))} (${d.songs.filter(s => s.copies.some(c => c.mix === m)).length})</option>`).join("");
    const have = d.songs.filter(hasExport);
    const nS = have.filter(s => missStrips(s).length).length, nB = have.filter(missBanner).length;
    $("#pl-summary").innerHTML = `${have.length} songs from your discs (${d.songs.filter(s => s.in_build).length} in the
      ${ENGINE_NAMES[d.engine] || d.engine} build) · ${d.songs.length - have.length} more in the catalogue with no export ·
      ${nS ? `<b class="warn">${nS} missing a title strip</b>` : "every song has its title strips"} ·
      ${nB ? `<b class="warn">${nB} missing a banner</b>` : "every non-stock song has a banner"}.
      Build with them: Build tab, Title strips / Banners.`;
    renderPool();
  })();
  return P.loading;
}
function poolVisible() {
  const q = P.q.toLowerCase();
  return P.data.songs.filter(s => {
    if (P.filter === "none" ? hasExport(s) : !hasExport(s)) return false;
    if (P.filter === "build" && !s.in_build) return false;
    if (P.filter === "out" && s.in_build) return false;
    if (P.filter === "noart" && !missStrips(s).length && !missBanner(s)) return false;
    if (P.mix && !s.copies.some(c => c.mix === P.mix)) return false;
    return !q || s.title.toLowerCase().includes(q) || (s.artist || "").toLowerCase().includes(q) || s.code.includes(q)
      || (s.build_code || "").includes(q);
  });
}
function poolRow(s) {
  const st = s.strips[P.theme], ms = missStrips(s), mb = missBanner(s);
  // generated, else a copy's own, else the workspace's (stock songs with no export)
  const ban = s.banner?.png || s.copies.find(c => c.banner)?.banner || S.songs.find(x => x.code === s.build_code)?.banner;
  const banTitle = s.banner ? (s.banner.png ? `generated banner ${s.banner.name} (${s.banner.method})`
    : `no generated banner yet (would use: ${s.banner.method}); showing ${ban ? "the export's own" : "nothing"}`)
    : s.status === "stock" ? "stock song: keeps its own banner" : "no banner name (not in the catalogue's art list)";
  const name = s.banner?.name || st?.name || s.code;
  return `<tr class="${s.in_build ? "inb" : ""}" data-key="${esc(s.key)}">
    <td><input type="checkbox" class="pl-tick" ${P.ticked.has(s.key) ? "checked" : ""} ${hasExport(s) ? "" : "disabled"}></td>
    <td class="ban ${s.banner && !s.banner.png ? "miss" : ""}" title="${esc(banTitle)}">${ban ? `<img loading="lazy" src="${file(ban)}" alt="">` : `<div class="noimg">${s.status === "stock" ? "stock" : "none"}</div>`}</td>
    <td class="tt"><div class="t">${esc(s.title)}</div><div class="a">${esc(s.artist || "")}</div>
      <div class="cps"><code>${esc(s.build_code || name)}</code>${s.copies.map(c => `<span class="chip" title="${esc(mixName(c.mix))}: exports/${c.mix}/${c.code}">${esc(SHORT[c.mix] || c.mix)}</span>`).join("")}</div></td>
    <td class="inb-cell">${s.in_build ? `<span class="pill in">in build</span>` : hasExport(s) ? `<span class="pill">not in build</span>` : `<span class="pill no">no export</span>`}</td>
    <td class="strip" title="${st?.name ? `${THEME_NAMES[P.theme]} strip ${st.name}.png` : "no strip name"}">${st?.png ? `<img loading="lazy" src="${file(st.png)}" alt="">` : `<div class="noimg">${st?.name ? "missing" : "—"}</div>`}</td>
    <td class="th">${P.data.themes.map(t => `<i class="${!s.strips[t]?.name ? "na" : s.strips[t].png ? "ok" : "no"}" title="${THEME_NAMES[t]}: ${!s.strips[t]?.name ? "no strip name" : s.strips[t].png ? "has a strip" : "missing"}">${(THEME_NAMES[t] || t).slice(0, 3)}</i>`).join("")}
      <i class="${!s.banner ? "na" : s.banner.png ? "ok" : "no"}" title="banner: ${!s.banner ? (s.status === "stock" ? "stock keeps its own" : "none") : s.banner.png ? "generated" : "missing"}">BAN</i></td>
    <td class="act">${hasExport(s) && (ms.length || mb) ? `${ms.length ? `<button class="ghost small pl-mk" data-what="strips">Make strip${ms.length > 1 ? "s" : ""}</button>` : ""}
      ${mb ? `<button class="ghost small pl-mk" data-what="banners">Make banner</button>` : ""}` : ""}</td></tr>`;
}
function renderPool() {
  if (!P.data || P.data.error) return;
  const list = poolVisible(), groups = new Map();
  for (const s of list) { if (!groups.has(s.group)) groups.set(s.group, []); groups.get(s.group).push(s); }
  const order = [...groups.keys()].sort((a, b) => (a === "stock" ? -1 : b === "stock" ? 1 : a === "none" ? 1 : b === "none" ? -1
    : mixName(a).localeCompare(mixName(b))));
  $("#pl-count").textContent = `${list.length} shown`;
  $("#pl-groups").innerHTML = order.map(g => {
    const ss = groups.get(g), inb = ss.filter(s => s.in_build).length;
    const art = ss.filter(s => missStrips(s).length || missBanner(s)).length;
    return `<details class="plg" open data-group="${esc(g)}"><summary><b>${esc(mixName(g))}</b>
      <span class="hint">${ss.length} songs · ${inb} in the build${art ? ` · <b class="warn">${art} missing art</b>` : ""}</span>
      <button class="ghost small pl-tickall" type="button">Tick all</button></summary>
      <table class="pool"><tbody>${ss.map(poolRow).join("")}</tbody></table></details>`;
  }).join("") || `<p class="hint">No songs match.</p>`;
  tickedButtons();
}
const songByKey = (k) => P.data.songs.find(s => s.key === k);
function tickedButtons() {
  const n = P.ticked.size;
  $("#pl-sel-strips").disabled = $("#pl-sel-banners").disabled = !n;
  $("#pl-sel-strips").textContent = `Strips for ticked${n ? ` (${n})` : ""}`;
  $("#pl-sel-banners").textContent = `Banners for ticked${n ? ` (${n})` : ""}`;
}
function makeArt(what, songs, onlyMissing) {
  if (what === "strips") {
    const pick = songs.filter(s => onlyMissing ? missStrips(s).length : P.data.themes.some(t => s.strips[t]?.name));
    const names = [...new Set(pick.flatMap(s => P.data.themes.map(t => s.strips[t]?.name).filter(Boolean)))];
    const themes = onlyMissing ? [...new Set(pick.flatMap(missStrips))] : [];
    if (!names.length) return toast("Nothing to draw: those songs have no strip names", true);
    runJob({ kind: "art", what, names, themes });
  } else {
    const names = songs.filter(s => s.banner && (!onlyMissing || !s.banner.png)).map(s => s.banner.name);
    if (!names.length) return toast("No banner to make: stock songs keep their own banner", true);
    runJob({ kind: "art", what, names });
  }
}
$("#pl-groups").addEventListener("click", (e) => {
  const t = e.target;
  if (t.classList.contains("pl-tickall")) {
    e.preventDefault();
    const rows = $$("tr[data-key]", t.closest("details")).filter(r => !$(".pl-tick", r).disabled);
    const all = rows.every(r => P.ticked.has(r.dataset.key));
    rows.forEach(r => { all ? P.ticked.delete(r.dataset.key) : P.ticked.add(r.dataset.key); $(".pl-tick", r).checked = !all; });
    return tickedButtons();
  }
  const row = t.closest("tr[data-key]");
  if (!row) return;
  if (t.classList.contains("pl-tick")) { t.checked ? P.ticked.add(row.dataset.key) : P.ticked.delete(row.dataset.key); return tickedButtons(); }
  if (t.classList.contains("pl-mk")) return makeArt(t.dataset.what, [songByKey(row.dataset.key)], true);
  const img = t.closest("td.ban, td.strip")?.querySelector("img");
  if (img) lightbox(img.src);
});
$("#pl-q").oninput = (e) => { P.q = e.target.value; renderPool(); };
$("#pl-mix").onchange = (e) => { P.mix = e.target.value; renderPool(); };
$("#pl-theme").onchange = (e) => { P.theme = e.target.value; renderPool(); };
$$("#pl-filter button").forEach(b => b.onclick = () => {
  $$("#pl-filter button").forEach(x => x.classList.toggle("on", x === b)); P.filter = b.dataset.f; renderPool();
});
// ticked songs: draw their art again (missing or not), so a fixed title or a better source shows up
$("#pl-sel-strips").onclick = () => makeArt("strips", [...P.ticked].map(songByKey).filter(Boolean), false);
$("#pl-sel-banners").onclick = () => makeArt("banners", [...P.ticked].map(songByKey).filter(Boolean), false);
$("#pl-all-strips").onclick = () => runJob({ kind: "art", what: "strips", names: [] });
$("#pl-all-banners").onclick = () => runJob({ kind: "art", what: "banners", names: [] });

// ------------------------------------------------------------------ misc
function lightbox(src) { const lb = $("#lightbox"); $("img", lb).src = src; lb.hidden = false; }
$("#lightbox").onclick = () => $("#lightbox").hidden = true;
document.addEventListener("keydown", (e) => { if (e.key === "Escape") $("#lightbox").hidden = true; });
const ENGINE_NAMES = { extreme: "DDR EXTREME", max2: "DDRMAX2", "5th": "DDR 5thMIX", "4thplus": "DDR 4thMIX PLUS" };
async function refreshStatus() {
  S.status = await api("/api/status");
  const st = S.status;
  $("#engine").innerHTML = st.engines.map(e => `<option value="${e.id}" ${e.id === st.engine ? "selected" : ""}>`
    + `${ENGINE_NAMES[e.id] || e.id}${e.exists ? "" : " (not extracted)"}</option>`).join("");
  $("#restore-from").innerHTML = `<option value="">this engine's own</option>` + st.mixes
    .filter(m => m.mix !== st.engine)
    .map(m => `<option value="${m.mix}">${esc(m.mix_name)} (${m.count})</option>`).join("");
  $("#b-theme").innerHTML = `<option value="">None (the engine's own)</option>`
    + `<option value="edited">My edited theme folder (Theme tab)</option>`
    + st.themeMixes.filter(m => m !== st.engine).map(m => `<option value="${m}">${m}'s theme</option>`).join("");
  for (const [id, engines] of Object.entries(ENGINE_OPTS)) $(id).disabled = !engines.includes(st.engine);
}
$("#engine").onchange = async (e) => {
  try { await post("/api/engine", { engine: e.target.value }); } catch (err) { toast(err.message, true); }
  await refreshStatus(); S.sel = null;
  if (!S.status.workspaceExists) {
    if (confirm(`No ${e.target.value} workspace yet. Extract it from the disc now?`)) runJob({ kind: "extract" });
  } else loadSongs();
  loadBuilds();
};

await refreshStatus();
if (!S.status.workspaceExists) toast("No workspace yet: run  python tools/ddrshine.py extract  first", true);
await loadSongs();
// deep links: #song=radu  #tab=theme
const h = new URLSearchParams(location.hash.slice(1));
if (h.get("menu")) S.menu = h.get("menu").split(",");   // #tab=disc&menu=build:a,stock:max2 (screenshots)
if (h.get("tab")) $(`nav button[data-tab="${h.get("tab")}"]`)?.click();
if (h.get("song")) openSong(h.get("song"));

// ------------------------------------------------------------------ voice (announcer labels, voice packs)
function playClip(wav, row) {
  $$(".playing").forEach(r => r.classList.remove("playing"));
  V.audio.src = file(wav); V.audio.play().catch(() => {});
  if (row) { row.classList.add("playing"); V.audio.onended = () => row.classList.remove("playing"); }
}
async function voiceMixes() {
  if (!V.mixes) {
    const j = await api("/api/voice/mixes");
    V.mixes = j.mixes;
    const opts = V.mixes.map(m => `<option value="${m}">${esc(NAMES[m] || m)}</option>`).join("");
    $("#v-mix").innerHTML = opts; $("#v-mix").value = V.mix;
    $("#vp-fillmix").innerHTML = V.mixes.filter(m => m !== "extreme").map(m => `<option value="${m}">${esc(NAMES[m] || m)}</option>`).join("");
    const saved = JSON.parse(localStorage.getItem("ddrs-matrix-cols") || "null");
    V.cols = saved ? saved.filter(m => V.mixes.includes(m)) : [...V.mixes];
    $("#vm-cols").innerHTML = V.mixes.map(m => `<label class="inl check"><input type="checkbox" value="${m}" ${V.cols.includes(m) ? "checked" : ""}> ${esc(NAMES[m] || m)}</label>`).join("");
    $$("#vm-cols input").forEach(i => i.onchange = () => {
      V.cols = $$("#vm-cols input").filter(x => x.checked).map(x => x.value);
      localStorage.setItem("ddrs-matrix-cols", JSON.stringify(V.cols)); drawMatrix();
    });
  }
  return V.mixes;
}
async function voiceClips(mix) {
  if (!V.clips[mix]) {
    $("#v-hint").textContent = `Reading the ${NAMES[mix] || mix} sound bank...`;
    const j = await api(`/api/voice/clips?mix=${mix}`);
    V.clips[mix] = j.clips; V.roles = j.roles;
    $("#v-roles").innerHTML = V.roles.map(r => `<option value="${esc(r)}">`).join("");
    $("#v-hint").textContent = "";
  }
  return V.clips[mix];
}
async function loadVoice() {
  if (!V.loaded) {
    V.loaded = true;
    $$("#v-mode button").forEach(b => b.onclick = () => {
      $$("#v-mode button").forEach(x => x.classList.toggle("on", x === b));
      V.mode = b.dataset.m; $("#v-label").hidden = V.mode !== "label"; $("#v-pack").hidden = V.mode !== "pack";
      $("#v-matrix").hidden = V.mode !== "matrix";
      loadVoice();
    });
    $("#v-mix").onchange = () => { V.mix = $("#v-mix").value; drawLabels(); };
    $("#v-todo").onchange = drawLabels; $("#v-q").oninput = drawLabels;
    $("#vm-q").oninput = drawMatrix; $("#vm-flagged").onchange = drawMatrix; $("#vm-unused").onchange = drawMatrix;
    $("#vm-todo").onchange = drawMatrix;
    $("#vp-fill").onclick = fillPack; $("#vp-clear").onclick = () => { V.pack = {}; drawPack(); };
    $("#vp-save").onclick = savePack;
    $("#vp-pick").onchange = () => {
      const p = V.packs.find(x => x.path === $("#vp-pick").value);
      V.pack = p ? { ...p.slots } : {}; $("#vp-name").value = p ? p.name : ""; drawPack();
    };
  }
  try {
    await voiceMixes();
    V.mode === "label" ? await drawLabels() : V.mode === "matrix" ? await drawMatrix() : await drawPack();
  }
  catch (e) { toast(e.message, true); }
}
async function drawLabels() {
  const clips = await voiceClips(V.mix);
  const q = $("#v-q").value.toLowerCase(), todo = $("#v-todo").checked;
  const shown = clips.filter(c => (!todo || c.by !== "ear") &&
    (!q || `${c.role || ""} ${c.guess || ""} ${c.says || ""}`.toLowerCase().includes(q)));
  const ear = clips.filter(c => c.by === "ear").length;
  $("#v-hint").textContent = `${NAMES[V.mix] || V.mix}: ${clips.length} voice clips, ${ear} labelled by ear`;
  const t = $("#v-clips");
  t.innerHTML = `<tr><th></th><th>#</th><th>Length</th><th>Role</th><th>Says</th><th></th></tr>` + shown.map(c =>
    `<tr data-slot="${c.slot}"><td><button class="play" title="Play">&#9654;</button></td><td class="n">${c.slot}</td>
     <td class="s">${c.secs.toFixed(1)} s</td>
     <td><input class="role" list="v-roles" value="${esc(c.role || "")}" placeholder="${esc(c.guess || "role")}" title="${esc(c.guess ? "guess from the program: " + c.guess + (c.also ? " (also " + c.also.join(", ") + ")" : "") + " · " + (c.where || "") : "")}"></td>
     <td><input class="says" value="${esc(c.says || "")}" placeholder="${esc(c.twin ? "≈ " + c.twin.says + " (same as " + (NAMES[c.twin.mix] || c.twin.mix) + " " + c.twin.slot + ")" : "what it says")}"></td>
     <td>${c.by === "ear" ? '<span class="by ear">ear</span> ' : ""}${c.guess && !c.role ? `<span class="by guess" title="${esc(c.where || "")}">guess${c.conf ? " · " + c.conf : ""}</span>` : ""}</td></tr>`).join("");
  $$("tr[data-slot]", t).forEach(row => {
    const c = clips.find(x => x.slot === +row.dataset.slot);
    $(".play", row).onclick = () => playClip(c.wav, row);
    const save = async (next) => {
      const role = $(".role", row).value.trim(), says = $(".says", row).value.trim();
      if (role === (c.role || "") && says === (c.says || "") && c.by === "ear") { if (next) goNext(row); return; }
      try {
        const e = await post("/api/voice/label", { mix: V.mix, slot: c.slot, role, says });
        Object.assign(c, e);
        if (role && !V.roles.includes(role)) { V.roles.push(role); V.roles.sort(); $("#v-roles").innerHTML = V.roles.map(r => `<option value="${esc(r)}">`).join(""); }
        row.lastElementChild.innerHTML = '<span class="by saved">saved</span>';
        delete V.fillCache;
        if (next) goNext(row);
      } catch (e) { toast(e.message, true); }
    };
    $$("input", row).forEach(i => i.onkeydown = (ev) => { if (ev.key === "Enter") { ev.preventDefault(); save(true); } });
    $(".says", row).onchange = () => save(false); $(".role", row).onchange = () => save(false);
    $(".says", row).onfocus = () => { if (!row.classList.contains("playing")) playClip(c.wav, row); };
  });
}
function goNext(row) {
  const n = row.nextElementSibling;
  if (n) { $(".says", n).focus(); }
}
async function loadPacks() {
  const j = await api("/api/voicepacks");
  V.packs = j.packs;
  return j;
}
async function loadPackOptions() {
  try {
    await loadPacks();
    const vm = await api("/api/voice/mixes");
    const cur = $("#b-announcer").value;
    $("#b-announcer-mixes").innerHTML = vm.roles.filter(m => m !== "extreme").map(m => `<option value="${m}">${esc(NAMES[m] || m)}</option>`).join("");
    $("#b-announcer").value = cur;
    $("#b-announcer-packs").innerHTML = V.packs.map(p => `<option value="${esc(p.path)}">${esc(p.name)} (${Object.keys(p.slots).length} lines)</option>`).join("");
  } catch (e) { /* the build tab works without packs */ }
}
async function drawPack() {
  const ext = await voiceClips("extreme");
  if (!V.packsLoaded) {
    V.packsLoaded = true; await loadPacks();
    $("#vp-pick").innerHTML = '<option value="">New pack</option>' + V.packs.map(p => `<option value="${esc(p.path)}">${esc(p.name)}</option>`).join("");
  }
  const used = [...new Set(Object.values(V.pack).map(v => v[0]))];
  await Promise.all(used.map(voiceClips));
  const label = (c) => [c.role || c.guess || "", c.says ? `"${c.says}"` : ""].filter(Boolean).join(" ") || "?";
  const mixOpts = (cur) => `<option value="">keep EXTREME's</option>` + V.mixes.map(m => `<option value="${m}" ${cur === m ? "selected" : ""}>${esc(NAMES[m] || m)}</option>`).join("");
  const clipOpts = (m, cur) => (V.clips[m] || []).map(c => `<option value="${c.slot}" ${cur === c.slot ? "selected" : ""}>${c.slot} · ${c.secs.toFixed(1)} s · ${esc(label(c))}</option>`).join("");
  const n = Object.keys(V.pack).length;
  $("#v-hint").textContent = `${n} of ${ext.length} EXTREME lines replaced`;
  const t = $("#vp-slots");
  t.innerHTML = `<tr><th></th><th>#</th><th>EXTREME line</th><th>From</th><th>Clip</th><th></th></tr>` + ext.map(c => {
    const cur = V.pack[c.slot];
    return `<tr data-slot="${c.slot}"><td><button class="play a" title="Play EXTREME's">&#9654;</button></td><td class="n">${c.slot}</td>
      <td>${esc(label(c))} <span class="hint">${c.secs.toFixed(1)} s</span></td>
      <td><select class="m">${mixOpts(cur ? cur[0] : "")}</select></td>
      <td><select class="k" ${cur ? "" : "hidden"}>${cur ? clipOpts(cur[0], cur[1]) : ""}</select></td>
      <td><button class="play b" title="Play the replacement" ${cur ? "" : "disabled"}>&#9654;</button></td></tr>`;
  }).join("");
  $$("tr[data-slot]", t).forEach(row => {
    const slot = +row.dataset.slot, c = ext.find(x => x.slot === slot);
    const ms = $(".m", row), ks = $(".k", row), pb = $(".play.b", row);
    $(".play.a", row).onclick = () => playClip(c.wav, row);
    const pick = () => V.pack[slot] && (V.clips[V.pack[slot][0]] || []).find(x => x.slot === V.pack[slot][1]);
    const update = () => {
      pb.disabled = !V.pack[slot];
      $("#v-hint").textContent = `${Object.keys(V.pack).length} of ${ext.length} EXTREME lines replaced`;
      const p = pick(); if (p) playClip(p.wav, row);
    };
    pb.onclick = () => { const p = pick(); if (p) playClip(p.wav, row); };
    ms.onchange = async () => {
      const m = ms.value;
      if (!m) { delete V.pack[slot]; ks.hidden = true; return update(); }
      const list = await voiceClips(m);
      const same = list.find(x => roleOf(x) && roleOf(x) === roleOf(c)) || list[0];
      ks.innerHTML = clipOpts(m, same.slot); ks.hidden = false;
      V.pack[slot] = [m, same.slot]; update();
    };
    ks.onchange = () => { V.pack[slot] = [ms.value, +ks.value]; update(); };
  });
}
async function fillPack() {
  const mix = $("#vp-fillmix").value;
  try {
    const j = await api(`/api/voice/fill?mix=${mix}`);
    for (const [k, v] of Object.entries(j.slots)) if (!V.pack[k]) V.pack[k] = v;
    toast(j.lines[0]);
    drawPack();
  } catch (e) { toast(e.message, true); }
}
async function savePack() {
  const name = $("#vp-name").value.trim();
  if (!name) return toast("Name the pack first", true);
  try {
    const j = await post("/api/voicepacks", { name, slots: V.pack });
    toast(`Saved ${j.slots} lines to ${j.path}`);
    V.packsLoaded = false; loadPackOptions();
  } catch (e) { toast(e.message, true); }
}

// matrix: roles x mixes, with approvals
const roleOf = (c) => c.role || c.guess || "";
const NOROLE = (r) => !r || r === "unknown" || r === "unused" || r.startsWith("sfx");
const isOk = (c, role) => !!(c.ok && c.ok[role]);
function approvalState(role, rows, mixes) {     // every clip shown in the row approved for this role?
  const cs = mixes.flatMap(m => (rows[role][m] || []).map(x => x.c));
  const n = cs.filter(c => isOk(c, role)).length;
  return !cs.length || !n ? "none" : n === cs.length ? "ok" : "part";
}
async function drawMatrix() {
  const mixes = V.cols.length ? V.cols : ["extreme"];
  const all = Object.fromEntries(await Promise.all(V.mixes.map(async m => [m, await voiceClips(m)])));
  const q = $("#vm-q").value.toLowerCase(), flaggedOnly = $("#vm-flagged").checked, showUnused = $("#vm-unused").checked;
  const todo = $("#vm-todo").checked;
  const rows = {};
  for (const m of V.mixes) for (const c of all[m]) {
    const roles = [roleOf(c) || "unused", ...(!c.role && c.also ? c.also : [])];
    roles.forEach((r, k) => (((rows[r] ??= {})[m] ??= []).push({ c, also: k > 0 })));
  }
  const fallback = (role, m) => {          // what tools/announcer.py does for a role the mix lacks
    const parts = role.split(".");
    while (parts.length > 1) { parts.pop(); const p = parts.join("."); if (rows[p] && (rows[p][m] || []).length) return p; }
    return null;
  };
  let names = Object.keys(rows).sort((a, b) => (NOROLE(a) - NOROLE(b)) || a.localeCompare(b));
  if (!showUnused && !flaggedOnly) names = names.filter(r => !NOROLE(r));
  names = names.filter(r => {
    const cs = mixes.flatMap(m => (rows[r][m] || []).map(x => x.c));
    if (!cs.length) return false;
    if (flaggedOnly && !cs.some(c => c.flag)) return false;
    if (todo && approvalState(r, rows, mixes) === "ok") return false;
    return !q || r.toLowerCase().includes(q) || cs.some(c => (c.says || "").toLowerCase().includes(q));
  });
  const nflag = V.mixes.reduce((n, m) => n + all[m].filter(c => c.flag).length, 0);
  const shown = Object.keys(rows).filter(r => !NOROLE(r)).flatMap(r => mixes.flatMap(m => (rows[r][m] || []).map(x => isOk(x.c, r))));
  const nok = shown.filter(Boolean).length;
  $("#v-hint").textContent = `${names.length} roles shown · ${nok} of ${shown.length} clips approved · ${nflag} clip${nflag === 1 ? "" : "s"} flagged`;
  const clipHtml = (r, m, { c, also }) => {
    const note = typeof c.flag === "string" ? c.flag : "";
    const words = c.says || (c.twin ? `≈ ${c.twin.says} (= ${NAMES[c.twin.mix] || c.twin.mix} ${c.twin.slot})` : "not labelled");
    const how = c.by === "ear" ? "labelled by ear" : "guess" + (c.conf ? " (" + c.conf + ")" : "") + (c.where ? ": " + c.where : "");
    const tip = `${NAMES[m] || m} ${c.slot}: ${words}\n${how}${also ? "\n(also this role)" : ""}`;
    const ok = isOk(c, r);
    const apTip = NOROLE(r) ? "" : ok ? `Approved ${c.ok[r]} as ${r} — click to withdraw` : `Approve: ${NAMES[m] || m} ${c.slot} fits ${r}`;
    return `<span class="clip${c.flag ? " flagged" : ""}${ok ? " ok" : ""}${c.says ? "" : " nolabel"}" data-mix="${m}" data-slot="${c.slot}" data-role="${esc(r)}">` +
      `<button class="play" title="${esc(tip)}">&#9654; ${c.slot}</button>` +
      (NOROLE(r) ? "" : `<button class="ap" title="${esc(apTip)}">&#10003;</button>`) +
      `<button class="fl" title="${esc(c.flag ? "Flagged" + (note ? ": " + note : "") + " — click to clear" : "Flag to check")}">&#9873;</button></span>`;
  };
  const allButton = (r) => {
    if (NOROLE(r)) return "";
    const st = approvalState(r, rows, mixes);
    return `<button class="apall ${st}" title="${st === "ok" ? "Withdraw the approvals in this row" : "Approve every clip shown in this row (flagged clips are skipped)"}">${st === "ok" ? "&#10003; all" : "approve all"}</button>`;
  };
  const cell = (r, m) => {
    const list = rows[r][m] || [];
    if (list.length) return list.map(x => clipHtml(r, m, x)).join("");
    if (m === "extreme" || NOROLE(r) || !(rows[r].extreme || []).length) return "";
    const fb = fallback(r, m);
    return fb ? `<span class="none" title="No clip: uses ${esc(fb)}">&#8593;</span>`
              : `<span class="none keep" title="No clip: keeps EXTREME's">&middot;</span>`;
  };
  const setOk = async (role, on, clips) => {
    const res = await post("/api/voice/approve", { role, on, clips });
    for (const [m, bySlot] of Object.entries(res))
      for (const [slot, ok] of Object.entries(bySlot)) {
        const c = all[m].find(x => x.slot === +slot);
        if (Object.keys(ok).length) c.ok = ok; else delete c.ok;
      }
    drawMatrix();
  };
  const t = $("#vm-table");
  t.innerHTML = `<thead><tr><th>Role</th>${mixes.map(m => `<th title="${esc(NAMES[m] || m)}">${esc(SHORT[m] || m)}</th>`).join("")}</tr></thead><tbody>` +
    names.map(r => `<tr class="ap-${approvalState(r, rows, mixes)}" data-role="${esc(r)}"><td class="role">${esc(r)}${allButton(r)}</td>${mixes.map(m => `<td>${cell(r, m)}</td>`).join("")}</tr>`).join("") + "</tbody>";
  t.style.setProperty("--th-top", $(".top").offsetHeight + "px");
  $$("button.apall", t).forEach(b => b.onclick = async () => {
    const role = b.closest("tr").dataset.role, on = approvalState(role, rows, mixes) !== "ok";
    const clips = mixes.flatMap(m => (rows[role][m] || []).filter(x => !(on && x.c.flag)).map(x => [m, x.c.slot]));
    if (!clips.length) return;
    try { await setOk(role, on, clips); } catch (err) { toast(err.message, true); }
  });
  $$(".clip", t).forEach(el => {
    const m = el.dataset.mix, c = all[m].find(x => x.slot === +el.dataset.slot);
    $(".play", el).onclick = () => playClip(c.wav, el);
    const ap = $(".ap", el);
    if (ap) ap.onclick = async () => {
      const role = el.dataset.role, on = !isOk(c, role);
      if (on && c.flag && !confirm(`${NAMES[m] || m} ${c.slot} is flagged. Approve it as ${role} anyway?`)) return;
      try {
        await setOk(role, on, [[m, c.slot]]);
      } catch (err) { toast(err.message, true); }
    };
    $(".fl", el).onclick = async () => {
      let flag = !c.flag, note = "";
      if (flag) { note = prompt(`Flag ${NAMES[m] || m} ${c.slot}: it leaves its role until the flag is cleared. Note (optional)`, ""); if (note === null) return; }
      try {
        const e = await post("/api/voice/flag", { mix: m, slot: c.slot, flag, note });
        for (const k of ["flag", "role", "was_role", "ok"]) if (k in e) c[k] = e[k]; else delete c[k];
        drawMatrix();
      } catch (err) { toast(err.message, true); }
    };
  });
}
