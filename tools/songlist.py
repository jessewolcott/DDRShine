"""Song list of a finished build: every song on the wheel, with where it came from.

Reads the song database out of the build's own flash images, so it lists exactly what the
game will show. Titles come from the database; the origin of an added song from the library.

    python tools/songlist.py BUILD_DIR [--md FILE] [--csv FILE] [--title TEXT]

Columns: id, code, title, origin (the mix the song was imported from, or "stock <engine>"),
version folder (EXTREME only: its version-sort group, from the record's series bits). The disc
data carries no artist names for most mixes, so there is no artist column.
"""
import argparse
import csv
import io
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCE = os.environ.get("DDRSHINE_SOURCE", os.path.join(ROOT, "Source"))
sys.path.insert(0, os.path.join(ROOT, "tools", "disc"))
sys.path.insert(0, os.path.join(ROOT, "lib", "k573tools", "k573"))   # the shared k573 library (git submodule)
sys.path.insert(0, os.path.join(ROOT, "tools", "mixes"))

import mdb as mdbmod  # noqa: E402
import mixprofile  # noqa: E402
from ddrfs import FlashFS  # noqa: E402

MIX_NAMES = {"extreme": "EXTREME", "max2": "MAX2", "max": "MAX", "5th": "5thMIX", "4thplus": "4thMIX PLUS",
             "euromix2": "EuroMIX 2", "euromix1": "EuroMIX", "3rdplus": "3rdMIX PLUS",
             "3rdkorea": "3rdMIX Ver.KOREA2", "solo2000": "Solo 2000", "dr": "Disney's Rave",
             "dct": "Dreams Come True", "tkd": "TRUE KiSS DESTiNATiON"}


def rows(build):
    rep = json.load(open(os.path.join(build, "build-report.json")))
    mix = rep.get("mix", "extreme")
    p = mixprofile.get(mix)
    mixprofile.activate(p)
    mdbmod.configure(rep.get("recipe", {}).get("options", {}).get("songcap"))
    m = mdbmod.parse(FlashFS(os.path.join(build, p.onboard), os.path.join(build, p.card)).read("data/mdb/mdb.bin"))
    lib = {}
    # tools/battery.py keeps each case's library next to its build; the recipe's workspace file
    # may have changed since
    libfile = os.path.join(os.path.dirname(os.path.abspath(build)), "library.json")
    if not os.path.exists(libfile):
        libfile = rep.get("recipe", {}).get("library")
    if libfile and os.path.exists(libfile):
        for e in json.load(open(libfile)).get("add", []):
            lib[e["code"]] = e
    artists = {}
    cov = os.path.join(SOURCE, "exports", "coverage.csv")
    if os.path.exists(cov):
        for r in csv.DictReader(open(cov, encoding="utf-8")):
            artists.setdefault(r.get("title", "").strip().lower(), r.get("artist", ""))
    out = []
    for r in sorted((r for r in m.songs() if r.is_song and r.id and r.id not in mdbmod.EXTRA_IDS),
                    key=lambda r: r.id):
        e = lib.get(r.code)
        artist, origin = "", f"stock {MIX_NAMES.get(mix, mix)}"
        if e:
            origin = MIX_NAMES.get(e.get("mix"), e.get("mix") or e.get("kind", "added"))
            meta = os.path.join(e.get("source", ""), "meta.json")
            if os.path.exists(meta):
                artist = json.load(open(meta, encoding="utf-8")).get("artist", "")
        artist = artist or artists.get(r.title.strip().lower(), "")
        series = r.series() if mix == "extreme" else []    # the series bits are EXTREME's version folders
        folder = next((s for s in series if s != "new in EXTREME"), series[0] if series else "")
        out.append(dict(id=r.id, code=r.code, title=r.title, artist=artist, origin=origin, folder=folder))
    return mix, out


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("build")
    ap.add_argument("--md")
    ap.add_argument("--csv")
    ap.add_argument("--title")
    a = ap.parse_args(argv)
    mix, rs = rows(a.build)
    cols = ["id", "code", "title", "origin", "folder"]
    if a.csv:
        with open(a.csv, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, cols, extrasaction="ignore")
            w.writeheader()
            w.writerows(rs)
    if a.md:
        by = {}
        for r in rs:
            by[r["origin"]] = by.get(r["origin"], 0) + 1
        md = [f"# {a.title or 'Song list'}", "",
              f"{len(rs)} songs on the {MIX_NAMES.get(mix, mix)} engine. By origin: " +
              ", ".join(f"{k} {v}" for k, v in sorted(by.items(), key=lambda kv: -kv[1])) + ".", "",
              "| Id | Code | Title | Origin | Version folder |", "|---|---|---|---|---|"]
        esc = lambda s: str(s).replace("|", "\\|")  # noqa: E731
        md += [f"| {r['id']} | `{r['code']}` | {esc(r['title'])} | {r['origin']} | {r['folder'] or '-'} |"
               for r in rs]
        open(a.md, "w", encoding="utf-8").write("\n".join(md) + "\n")
    if not (a.md or a.csv):
        buf = io.StringIO()
        for r in rs:
            buf.write(f"{r['id']:4} {r['code']:6} {r['title'][:40]:40} {r['origin']}\n")
        sys.stdout.write(buf.getvalue())


if __name__ == "__main__":
    main(sys.argv[1:])
