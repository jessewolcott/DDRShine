#!/usr/bin/env python3
"""Dump every mix's song-select art as PNG, one folder per mix, plus a to-do list per theme.

    python tools/wheelart.py dump [--out Source/wheelart] [--songlist docs/songlists/extreme-omnimix.csv]

Reads the art that is already decoded to PNG: the stock workspaces (Source/refs/ws-<mix>,
made by tools/stockcheck.py) for the five engines, and the mix exports (Source/exports/<mix>)
for the mixes that only supply songs. Writes Konami data, so the output goes under Source/.

Layout:
    <out>/<mix>/<kind>/<code>.png      the mix's own art, at its own size
    <out>/<mix>/songs.csv              code, title, artist, and which kinds the song has
                                       (artists from Source/catalogue.csv: tools/catalogue.py build)
    <out>/<mix>/todo.csv               (theme mixes) songs on the song list with no art in this
                                       mix, and which other mixes have art for them
    <out>/kinds.csv                    every kind: size, colours, where the game draws it

Kinds:
    banner        256x80   EXTREME/MAX2/MAX/EuroMIX2 _th: big banner of the highlighted song
    banner_small  128x40   _ta: small banner (stage, result; 5thMIX's Select Music banner)
    title_strip   192x32   _nm: the title/artist row on the wheel, at most 16 colours
    wheel_banner  192x55   4thMIX PLUS / 3rdMIX / EuroMIX _ta.cmt: the slanted wheel banner
    solo_logo     192x96   Solo 2000 _ta.cmt
    disc_label    112x40   DS featuring TRUE KiSS DESTiNATiON mussel_label_NN.lz
"""
import argparse
import csv
import glob
import json
import os
import shutil

from PIL import Image

sys_path = os.path.dirname(os.path.abspath(__file__))

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCE = os.environ.get("DDRSHINE_SOURCE") or os.path.join(REPO, "Source")

KINDS = {
    "banner": ((256, 80), 256, "big banner of the highlighted song (EXTREME, MAX2, MAX)"),
    "banner_small": ((128, 40), 256, "small banner: stage and result; 5thMIX's Select Music banner"),
    "title_strip": ((192, 32), 16, "title/artist row on the song wheel; black background, 16 colours"),
    "wheel_banner": ((192, 55), 256, "slanted banner on the song wheel (4thMIX PLUS, 3rdMIX, EuroMIX)"),
    "solo_logo": ((192, 96), 256, "Solo 2000 song logo"),
    "disc_label": ((112, 40), 256, "DS featuring TRUE KiSS DESTiNATiON: the song's disc label on the select wheel"),
}

# engines: (workspace, {file suffix: kind}); the theme mixes, which get a to-do list
ENGINES = {
    "extreme": ("ws-extreme", {"_th.tim": "banner", "_ta.tim": "banner_small", "_nm.tim": "title_strip"}),
    "max2": ("ws-max2", {"_th.tim": "banner", "_ta.tim": "banner_small", "_nm.tim": "title_strip"}),
    "max": ("ws-max", {"_th.tim": "banner", "_ta.tim": "banner_small", "_nm.tim": "title_strip"}),
    "5th": ("ws-5th", {"_ta.cmt": "banner_small", "_nm.cmt": "title_strip"}),
    "4thplus": ("ws-4thplus", {"_ta.cmt": "wheel_banner"}),
}
# export-only mixes: {export file: kind}; only files decoded from the mix's own art
EXPORTS = {
    "euromix2": {"banner.png": "banner", "banner_small.png": "banner_small", "title.png": "title_strip"},
    "3rdplus": {"logo.png": "wheel_banner"},
    "3rdkorea": {"logo.png": "wheel_banner"},
    "euromix1": {"logo.png": "wheel_banner"},
    "solo2000": {"logo.png": "solo_logo"},
    "dr": {},
    "dct": {},
    "tkd": {"label.png": "disc_label"},
}


def titles(mix):
    """code -> title from the mix's export (every song of the mix is exported)."""
    out = {}
    for f in glob.glob(os.path.join(SOURCE, "exports", mix, "*", "meta.json")):
        m = json.load(open(f, encoding="utf-8"))
        out[m["code"]] = m["title"]
    return out


def native_art(mix, export_files):
    """code -> {kind: native file path} for an export-only mix; skips art the exporter made."""
    art = {}
    for d in glob.glob(os.path.join(SOURCE, "exports", mix, "*", "")):
        meta = os.path.join(d, "meta.json")
        if not os.path.exists(meta):
            continue
        m = json.load(open(meta, encoding="utf-8"))
        src = (m.get("source") or {}).get("files", {})
        for fn, kind in export_files.items():
            p = os.path.join(d, fn)
            if os.path.exists(p) and fn in src:          # listed in source.files = decoded, not generated
                art.setdefault(m["code"], {})[kind] = p
    return art


def engine_art(ws, suffixes):
    art = {}
    for suf, kind in suffixes.items():
        for p in glob.glob(os.path.join(SOURCE, "refs", ws, "files", "data", "mdb", "*", "*" + suf + ".png")):
            code = os.path.basename(p)[: -len(suf + ".png")]
            art.setdefault(code, {})[kind] = p
    return art


def songlist(path):
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def artists():
    """(mix, code) and code -> artist, from Source/catalogue.csv (tools/catalogue.py build)."""
    import sys
    sys.path.insert(0, sys_path)
    import catalogue
    out = {}
    for r in catalogue.rows():                     # every row: spin-offs reuse codes (DCT's them, snow)
        if not r["code"]:
            continue
        out.setdefault(r["code"], r["artist"])
        out["title:" + catalogue.norm(r["title"])] = r["artist"]
        for v in r["versions"].split():
            out[tuple(v.split("/", 1))] = r["artist"]
    return out, catalogue.norm


def cmd_dump(args):
    out = os.path.abspath(args.out)
    os.makedirs(out, exist_ok=True)
    mixes = {}
    for mix, (ws, sufs) in ENGINES.items():
        if not os.path.isdir(os.path.join(SOURCE, "refs", ws)):
            print(f"  {mix}: no {ws} (run tools/stockcheck.py {mix} once); skipped")
            continue
        mixes[mix] = engine_art(ws, sufs)
    for mix, files in EXPORTS.items():
        if os.path.isdir(os.path.join(SOURCE, "exports", mix)):
            mixes[mix] = native_art(mix, files)

    sl = songlist(args.songlist)
    art_of, tnorm = artists()
    title_of = {r["code"]: r["title"] for r in sl}

    def who(mix, code):                # the importer renames a code that clashes (maka, puta): by title then
        return (art_of.get((mix, code)) or art_of.get(code)
                or art_of.get("title:" + tnorm(title_of.get(code, ""))) or "")
    ext_titles = {r["code"]: r["title"] for r in sl}
    for mix, art in mixes.items():
        d = os.path.join(out, mix)
        shutil.rmtree(d, ignore_errors=True)
        names = titles(mix) or {}
        if mix == "extreme":
            names = {r["code"]: r["title"] for r in sl if r["origin"] == "stock EXTREME"}
        kinds = sorted({k for a in art.values() for k in a})
        for code, a in art.items():
            for kind, p in a.items():
                os.makedirs(os.path.join(d, kind), exist_ok=True)
                Image.open(p).convert("RGBA").save(os.path.join(d, kind, code + ".png"))
        codes = sorted(set(art) | set(names))
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "songs.csv"), "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["code", "title", "artist"] + kinds)
            for c in codes:
                w.writerow([c, names.get(c, ""), who(mix, c)] + ["y" if k in art.get(c, {}) else "" for k in kinds])
        n = sum(len(a) for a in art.values())
        print(f"  {mix}: {len(codes)} songs, {n} images ({', '.join(kinds) or 'no art decoded'})")

    # to-do per theme: every song on the list without this mix's art, and where other art exists
    for mix in ENGINES:
        if mix not in mixes:
            continue
        need = sorted({k for a in mixes[mix].values() for k in a})
        rows = []
        for r in sl:
            have = mixes[mix].get(r["code"], {})
            missing = [k for k in need if k not in have]
            if not missing:
                continue
            elsewhere = [m for m, a in mixes.items() if m != mix and r["code"] in a]
            rows.append([r["id"], r["code"], r["title"], who("extreme", r["code"]), r["origin"], " ".join(missing),
                         " ".join(elsewhere)])
        with open(os.path.join(out, mix, "todo.csv"), "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["id", "code", "title", "artist", "origin", "missing", "art_in_other_mixes"])
            w.writerows(rows)
        print(f"  {mix} theme: {len(rows)} of {len(sl)} songs need art ({' '.join(need)})")

    with open(os.path.join(out, "kinds.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["kind", "width", "height", "max_colours", "where"])
        for k, ((wd, ht), cols, where) in KINDS.items():
            w.writerow([k, wd, ht, cols, where])
    print("wrote", out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("dump")
    d.add_argument("--out", default=os.path.join(SOURCE, "wheelart"))
    d.add_argument("--songlist", default=os.path.join(REPO, "docs", "songlists", "extreme-omnimix.csv"),
                   help="songs the to-do lists are checked against (default: the 444-song EXTREME omnimix)")
    args = ap.parse_args()
    {"dump": cmd_dump}[args.cmd](args)


if __name__ == "__main__":
    main()
