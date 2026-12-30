"""Title strips for every song, in every theme: plug the holes left by the omnimix pick.

  python tools/strips.py [--theme extreme max2 max 5th] [--check] [--force]

The 192x32 title strips in Source/wheelart/generated/<theme>/title_strip come from the Claude
Design generator pages (Source/wheelart/design/<theme>/title-strips.html, made from wheelart.py
design packs). Those pages draw only the songs they were given: the 446 picked for the omnimix.
This drives the same page headless (Chrome) with every song in Source/catalogue.csv, so a build
with any song list, in any of the four themes, has a strip in the same style for every song.

* The song text: an entry the page already has is kept as it is (titles and spellings fixed by
  hand stay fixed). Every other song comes from the catalogue: its title (split into title and
  small subtitle at a trailing "(...)"), its artist after the theme's own slash, and any override
  in Source/wheelart/strip-titles.tsv.
* The code: picked songs use the code the omnimix build gives them (Source/workspace/library.json,
  so clashing codes renamed by the library match); other songs use their catalogue code. A code
  two different songs share is written once for each, the second as <mix>_<code>.png.
* Only strips that don't exist yet are written; --force rewrites them all. --check draws every song
  the page already had and compares it with the strip on disk (it should match pixel for pixel).

Writes Konami-derived text only into Source/ (git-ignored).
"""
import argparse
import csv
import http.server
import io
import json
import os
import re
import socketserver
import subprocess
import sys
import tempfile
import threading
import time
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
SOURCE = os.environ.get("DDRSHINE_SOURCE") or os.path.join(REPO, "Source")
WA = os.path.join(SOURCE, "wheelart")
THEMES = ("extreme", "max2", "max", "5th")
CHROME = next((p for p in (r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                           r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
               if os.path.exists(p)), "chrome")
sys.path.insert(0, HERE)
from wheelart import split_title  # noqa: E402

SONGS_RE = re.compile(r"const SONGS=\[\n(.*?)\n\]\.map\(", re.S)


def page_songs(html):
    """The SONGS list of a generator page: [[code, title, sub, artist, file], ...]."""
    m = SONGS_RE.search(html)
    if not m:
        raise SystemExit("no SONGS list in the generator page")
    return json.loads("[" + m.group(1).rstrip().rstrip(",") + "]")


def norm(t):
    return re.sub(r"[^A-Z0-9]", "", t.upper())


def remy_artists():
    """Artists by normalised title from the RemyWiki files in Source/remywiki, for catalogue rows
    with no artist (mostly console songs)."""
    d, out = os.path.join(SOURCE, "remywiki"), {}
    for f in ("jp-console-songs.tsv", "na-console-songs.tsv", "eu-console-songs.tsv", "cs-songs.tsv"):
        p = os.path.join(d, f)
        if os.path.exists(p):
            for r in csv.DictReader(open(p, encoding="utf-8"), delimiter="\t"):
                if r.get("title") and r.get("artist") and r["artist"].strip() != "(J-POP)":   # a genre, not an artist
                    out.setdefault(norm(r["title"]), r["artist"].strip())
    p = os.path.join(d, "artists.json")
    if os.path.exists(p):
        for k, v in json.load(open(p, encoding="utf-8")).items():
            if v:
                out[norm(k)] = v.strip()
    return out


def catalogue_songs():
    """Every catalogue song: (code, mix, title, artist), code as the omnimix build has it."""
    built = {}
    lp = os.path.join(SOURCE, "workspace", "library.json")
    if os.path.exists(lp):
        lib = json.load(open(lp, encoding="utf-8"))
        built = {(a["mix"], a["mix_code"]): a["code"] for a in lib.get("add", []) if a.get("mix")}
    over = {}
    op = os.path.join(WA, "strip-titles.tsv")
    if os.path.exists(op):
        with open(op, encoding="utf-8") as f:
            for r in csv.DictReader((l for l in f if not l.startswith("#")), delimiter="\t"):
                over[r["code"]] = (r["title"], r.get("artist") or "")
    remy = remy_artists()
    out = []
    for r in csv.DictReader(open(os.path.join(SOURCE, "catalogue.csv"), encoding="utf-8")):
        vers = [(v.split("/", 1)[0], v.rsplit("/", 1)[1]) for v in r["versions"].split()
                if "/" in v]                     # "mix" alone: no code known; "mix/mdb/code": the code
        code = (r["code"] or (vers[0][1] if vers else "")).rsplit("/", 1)[-1]
        if not code or not r["title"].strip():
            continue
        if r["status"] != "stock":
            code = next((built[v] for v in vers if v in built), code)
        title, artist = r["title"], r["artist"] or remy.get(norm(r["title"]), "")
        if code in over:
            title, artist = over[code][0], over[code][1] or artist
        out.append((code, vers[0][0] if vers else "x", title, artist))
    return out


def song_list(theme):
    """The generator page's own entries, then one entry for every other catalogue song."""
    html = open(os.path.join(WA, "design", theme, "title-strips.html"), encoding="utf-8").read()
    have = page_songs(html)
    slash = "/ " if sum(e[3].startswith("/ ") for e in have) > len(have) / 2 else "/"
    known = {e[0] for e in have}
    titles = {e[0]: e[1] for e in have}
    rows, used = [list(e) for e in have], set(known)
    for code, mix, title, artist in catalogue_songs():
        main, sub = split_title(title)
        if code in known and titles.get(code) in (main, title):
            continue                                    # the page has this song
        name = code if code not in used else f"{mix}_{code}"
        if name in used:
            continue
        used.add(name)
        rows.append([name, main, sub, (slash + artist) if artist else "", name + ".png"])
    return html, rows, known


class _Upload(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body = self.server.page.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        n = int(self.headers["Content-Length"])
        self.server.data = self.rfile.read(n)
        self.send_response(200)
        self.end_headers()

    def log_message(self, *a):
        pass


def render(html, rows, timeout=900):
    """Run the page in headless Chrome with `rows` as its SONGS; returns {file: png bytes}."""
    songs = "\n" + ",\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n"
    page = SONGS_RE.sub(lambda m: "const SONGS=[" + songs + "].map(", html, count=1)
    hook = "$('msg').textContent='Ready';$('zip').disabled=false;"
    if page.count(hook) != 1:
        raise SystemExit("the generator page has changed: no single 'Ready' hook to export from")
    page = page.replace(hook, hook + "makeZip().then(b=>fetch('/upload',{method:'POST',body:b}));")
    # the page compares a few real strips with redrawn ones at start: skip those not in this list
    real = "for(const[code,src]of Object.entries(REAL)){"
    page = page.replace(real, real + "if(!SONGS.find(s=>s.code===code))continue;", 1)
    page = page.replace("start().catch(e=>{$('msg').textContent='Could not draw: '+e.message});",
                        "start().catch(e=>{$('msg').textContent='Could not draw: '+e.message;"
                        "fetch('/upload',{method:'POST',body:'ERROR '+e.message})});", 1)
    srv = socketserver.TCPServer(("127.0.0.1", 0), _Upload)
    srv.page, srv.data = page, None
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    prof = tempfile.mkdtemp()
    chrome = subprocess.Popen([CHROME, "--headless=new", "--disable-gpu", f"--user-data-dir={prof}",
                               "--remote-debugging-port=0", f"http://127.0.0.1:{srv.server_address[1]}/"],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        t0 = time.time()
        while srv.data is None:
            if time.time() - t0 > timeout:
                raise SystemExit(f"no strips from the page after {timeout} s")
            if chrome.poll() is not None:
                raise SystemExit("Chrome exited before the page sent its strips")
            time.sleep(0.5)
    finally:
        chrome.kill()
        srv.shutdown()
    if srv.data.startswith(b"ERROR "):
        raise SystemExit("the generator page failed: " + srv.data[6:].decode("utf-8", "replace"))
    z = zipfile.ZipFile(io.BytesIO(srv.data))
    return {n: z.read(n) for n in z.namelist()}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--theme", nargs="*", default=list(THEMES), choices=THEMES)
    ap.add_argument("--force", action="store_true", help="rewrite strips that already exist")
    ap.add_argument("--check", action="store_true", help="redraw the page's own songs and compare with disk")
    ap.add_argument("--only", nargs="*", help="(re)draw only these codes")
    a = ap.parse_args()
    from PIL import Image, ImageChops
    for th in a.theme:
        html, rows, known = song_list(th)
        out = os.path.join(WA, "generated", th, "title_strip")
        os.makedirs(out, exist_ok=True)
        if a.check:
            want = [r for r in rows if r[0] in known]
        elif a.only:
            want = [r for r in rows if r[0] in a.only]
        else:
            want = [r for r in rows if a.force or not os.path.exists(os.path.join(out, r[4]))]
        if not want:
            print(f"{th}: every song has a strip ({len(rows)})")
            continue
        print(f"{th}: drawing {len(want)} strips...", flush=True)
        pngs = render(html, want)
        if a.check:
            diff = [f for f, d in pngs.items() if os.path.exists(os.path.join(out, f)) and ImageChops.difference(
                Image.open(io.BytesIO(d)).convert("RGB"), Image.open(os.path.join(out, f)).convert("RGB")).getbbox()]
            print(f"{th}: {len(pngs) - len(diff)} match the strips on disk, {len(diff)} differ: {' '.join(diff[:20])}")
            continue
        for f, d in pngs.items():
            open(os.path.join(out, f), "wb").write(d)
        print(f"{th}: wrote {len(pngs)} -> {out} ({len(rows)} songs in all)")
        with open(os.path.join(out, "..", "songs-all.csv"), "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["code", "title", "subtitle", "artist_line", "file"])
            w.writerows(rows)


if __name__ == "__main__":
    main()
