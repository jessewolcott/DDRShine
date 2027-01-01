"""Every song we have from our own discs, with its wheel art, as JSON for the local app (app/server.mjs).

  python tools/songpool.py [--workspace DIR]

Reads only: Source/catalogue.csv (tools/catalogue.py build), Source/exports/<mix>/<code>/meta.json,
the workspace's library.json, and the generated wheel art under Source/wheelart/generated:

* title strips  <theme>/title_strip/<name>.png      (tools/strips.py)
* banners       banners/{banner,banner_small}/<name>.png  (tools/banners.py)

The <name> of a song's art is worked out the way those tools work it out (the omnimix build's code,
or <mix>_<code> when a second song shares the code), so the app can pass it to
`strips.py --only NAME` / `banners.py --only NAME`. Writes nothing.
"""
import argparse
import csv
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
SOURCE = os.environ.get("DDRSHINE_SOURCE") or os.path.join(REPO, "Source")
EXPORTS = os.path.join(SOURCE, "exports")
GEN = os.path.join(SOURCE, "wheelart", "generated")
sys.path.insert(0, HERE)

import strips  # noqa: E402  (reads its design pages; draws nothing on import)
import banners  # noqa: E402


def _file(p):
    return p if os.path.isfile(p) else None


def _engine(ws):
    """The engine a workspace folder belongs to: workspace -> extreme, workspace-max2 -> max2."""
    b = os.path.basename(os.path.normpath(ws))
    return b.split("-", 1)[1] if "-" in b else "extreme"


def _copies(r):
    """The exported copies a catalogue row lists: [(mix, code)] with a folder on disk."""
    out = []
    for v in r["versions"].split():
        if v.count("/") != 1:
            continue                        # hidden songs' notes ("data/mdb/beat"), mixes with no code
        m, c = v.split("/")
        if os.path.isfile(os.path.join(EXPORTS, m, c, "meta.json")):
            out.append((m, c))
    return out


def strip_names(rows):
    """{theme: [strip name or None per catalogue row]}: tools/strips.song_list's naming, row by row."""
    cat = strips.catalogue_songs()                # (code, mix, title, artist) for rows with a code and title
    keep = []
    for r in rows:                                 # the same rows catalogue_songs keeps, in order
        vers = [(v.split("/", 1)[0], v.rsplit("/", 1)[1]) for v in r["versions"].split() if "/" in v]
        code = (r["code"] or (vers[0][1] if vers else "")).rsplit("/", 1)[-1]
        keep.append(bool(code and r["title"].strip()))
    if sum(keep) != len(cat):
        raise SystemExit("songpool: catalogue rows and strips.catalogue_songs() disagree")
    out = {}
    for th in strips.THEMES:
        page = os.path.join(strips.WA, "design", th, "title-strips.html")
        if not os.path.isfile(page):
            continue
        have = strips.page_songs(open(page, encoding="utf-8").read())
        known = {e[0] for e in have}
        titles = {e[0]: e[1] for e in have}
        used, names, it = set(known), [], iter(cat)
        for k in keep:
            if not k:
                names.append(None)
                continue
            code, mix, title, _ = next(it)
            main, _sub = strips.split_title(title)
            if code in known and titles.get(code) in (main, title):
                names.append(code)
                continue
            name = code if code not in used else f"{mix}_{code}"
            if name in used:
                names.append(None)                 # strips.py skips it too
                continue
            used.add(name)
            names.append(name)
        out[th] = names
    return out


def banner_names():
    """{(title, ((mix, code), ...)): banner name} for every song tools/banners.py draws (non-stock)."""
    return {(t, tuple(v)): code for code, t, _a, v in banners.songs()}


def methods():
    p = os.path.join(GEN, "banners", "sources.csv")
    if not os.path.isfile(p):
        return {}
    return {r["code"]: r["method"] for r in csv.DictReader(open(p, encoding="utf-8"))}


def pool(ws):
    engine = _engine(ws)
    lp = os.path.join(ws, "library.json")
    lib = json.load(open(lp, encoding="utf-8")) if os.path.isfile(lp) else {"remove": [], "add": []}
    removed = set(lib.get("remove", []))
    added = {(a["mix"], a["mix_code"]): a["code"] for a in lib.get("add", []) if a.get("mix")}
    rows = list(csv.DictReader(open(os.path.join(SOURCE, "catalogue.csv"), encoding="utf-8")))
    snames = strip_names(rows)
    bnames, bmeth = banner_names(), methods()
    mix_names = {}
    songs = []
    for i, r in enumerate(rows):
        if not r["title"].strip():
            continue
        copies = _copies(r)
        vers = tuple((v.split("/", 1)[0], v.rsplit("/", 1)[1]) for v in r["versions"].split() if "/" in v)
        code = (r["code"] or (vers[0][1] if vers else "")).rsplit("/", 1)[-1]
        # in the workspace's build: a stock song not removed, or a song the library adds
        stock_here = (r["status"] == "stock") if engine == "extreme" else any(m == engine for m, _ in copies)
        build_code = next((added[c] for c in copies if c in added), None)
        if stock_here and not build_code:
            here = next((c for m, c in copies if m == engine), code) if engine != "extreme" else code
            build_code = None if here in removed else here
        cps = []
        for m, c in copies:
            d = os.path.join(EXPORTS, m, c)
            if m not in mix_names:
                try:
                    mix_names[m] = json.load(open(os.path.join(d, "meta.json"), encoding="utf-8")).get("mix_name", m)
                except (OSError, ValueError):
                    mix_names[m] = m
            cps.append({"mix": m, "code": c, "banner": _file(os.path.join(d, "banner.png")),
                        "title_img": _file(os.path.join(d, "title.png"))})
        strip = {}
        for th, names in snames.items():
            n = names[i]
            strip[th] = {"name": n, "png": _file(os.path.join(GEN, th, "title_strip", f"{n}.png")) if n else None}
        ban = None
        if r["status"] != "stock":
            n = bnames.get((r["title"], vers))
            if n:
                method = bmeth.get(n) or banners.pick(list(vers))[0]
                ban = {"name": n, "method": method,
                       "png": _file(os.path.join(GEN, "banners", "banner", f"{n}.png")),
                       "small": _file(os.path.join(GEN, "banners", "banner_small", f"{n}.png"))}
        # the group: the mix the build takes it from, else the engine for stock, else its first copy
        src = next((m for m, c in copies if (m, c) in added), None) or \
            ("stock" if stock_here else (copies[0][0] if copies else "none"))
        songs.append({"key": r["key"], "code": code, "title": r["title"], "artist": r["artist"],
                      "status": r["status"], "pick": r["pick"] == "1", "games": r["games"].split(),
                      "group": src, "copies": cps, "in_build": bool(build_code), "build_code": build_code,
                      "strips": strip, "banner": ban})
    return {"engine": engine, "workspace": ws, "themes": list(snames), "mix_names": mix_names,
            "dirs": {"strips": {th: os.path.join(GEN, th, "title_strip") for th in snames},
                     "banners": os.path.join(GEN, "banners")},
            "songs": songs}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--workspace", default=os.path.join(SOURCE, "workspace"))
    a = ap.parse_args()
    if not os.path.isfile(os.path.join(SOURCE, "catalogue.csv")):
        r = {"error": "no Source/catalogue.csv yet: run  python tools/catalogue.py build", "songs": []}
    else:
        r = pool(a.workspace)
    sys.stdout.reconfigure(encoding="utf-8")
    json.dump(r, sys.stdout, ensure_ascii=False)


if __name__ == "__main__":
    main()
