"""Song coverage audit: every song on our discs, de-duplicated, with where it can come from.

Reads the mix exports (docs/mix-export.md) under one or more roots, Extreme's own song list
from the workspace, and the songs each mix lists but its exporter leaves out (from the
extractors' own `list` output). Songs are grouped with the importer's rule
(mix_import.same_song), so the table matches what `library add-mix` would do.

    python tools/mixes/coverage.py [--root Source/exports ...] [--out Source/exports/coverage.csv]

Status per song:
  extreme    Extreme ships it (the build keeps Extreme's version)
  exported   at least one mix export has it, ready for `library add-mix`
  missing    on a disc but not exportable; the reason says why
"""
import argparse
import csv
import io
import os
import re
import subprocess
import sys
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "..", ".."))
# the data folder (Source/, git-ignored): the current directory's when it has one, so the tool
# also runs from a worktree against the main checkout's data
DATA = os.getcwd() if os.path.isdir(os.path.join(os.getcwd(), "Source")) else REPO
# the extractors find the DVD relative to their own checkout, so run the data checkout's copies
TOOLS = os.path.join(DATA, "tools", "mixes") if os.path.isdir(os.path.join(DATA, "tools", "mixes")) else HERE
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(HERE, "..", "disc"))
sys.path.insert(0, os.path.join(HERE, "..", "..", "lib", "k573tools", "k573"))   # the shared k573 library (git submodule)

import mix_import  # noqa: E402

# newest first: the "best source" is the newest mix that has the song
MIX_NAMES = {
    "extreme": "DDR EXTREME", "max2": "DDRMAX2 7thMIX", "euromix2": "DS EuroMIX 2",
    "max": "DDRMAX 6thMIX", "5th": "DDR 5thMIX", "4thplus": "DDR 4thMIX PLUS",
    "solo2000": "DDR Solo 2000", "3rdplus": "DDR 3rdMIX PLUS", "3rdkorea": "DDR 3rdMIX Ver.KOREA2",
    "euromix1": "DS EuroMIX", "dr": "DS feat. Disney's Rave", "dct": "DS feat. Dreams Come True",
    "tkd": "DS feat. TRUE KiSS DESTiNATiON",
}
SYSTEM = {"titl", "tosh", "sele", "selc", "inst", "name", "netp", "staf", "rand", "scal"}
REASONS = {  # (mix, code) -> reason, from docs/mixes-older.md and docs/mixes-early.md
    ("3rdplus", "stri"): "pulled song: chart only, no matching audio ('* sorry *')",
    ("euromix1", "kicc"): "course, not a song (charts run past the track)",
    ("euromix1", "nons"): "course, not a song (charts run past the track)",
    ("solo2000", "fore"): "no audio track matches the chart",
    ("solo2000", "thin"): "its best audio track belongs to another song",
}
# titles a mix misspells, so the grouping can find the song in other mixes
TITLE_FIX = {("solo2000", "thin"): "think ya better D"}


def listed_older():
    """[(mix, code, title)] every song record of the 3rd-era mixes."""
    out = subprocess.run([sys.executable, os.path.join(TOOLS, "older.py"), "list", "--mix",
                          "3rdplus", "3rdkorea", "euromix1", "solo2000"],
                         capture_output=True, text=True, cwd=DATA, encoding="utf-8", errors="replace").stdout
    rows, mix = [], None
    for line in out.splitlines():
        m = re.match(r"(\w+): \d+ records", line)
        if m:
            mix = m.group(1)
            continue
        m = re.match(r"\s+(\S+)\s+#\s*\d+\s+full \S+ prev \S+ (.*)$", line)
        if m and mix:
            rows.append((mix, m.group(1), m.group(2).strip()))
    return rows


def listed_early(mix):
    out = subprocess.run([sys.executable, os.path.join(TOOLS, "early.py"), "list", mix],
                         capture_output=True, text=True, cwd=DATA, encoding="utf-8", errors="replace").stdout
    rows = []
    for line in out.splitlines():
        m = re.match(r"\s*\d+\s+\d+\s+(.+?)\s{2,}preview .*?(placeholder)?$", line)
        if m:
            rows.append((mix, None, m.group(1).strip(), bool(m.group(2))))
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", action="append", help="export root (repeatable; default Source/exports)")
    ap.add_argument("--workspace", default=os.path.join(DATA, "Source", "workspace"))
    ap.add_argument("--out", default=os.path.join(DATA, "Source", "exports", "coverage.csv"))
    a = ap.parse_args(argv)
    roots = a.root or [os.path.join(DATA, "Source", "exports")]

    exports, seen = [], set()
    for r in roots:
        for meta, d in mix_import.find_exports(r, mixes=list(MIX_NAMES)):
            key = (meta["mix"], meta["code"])
            if key in seen:
                continue
            seen.add(key)
            complete = all(os.path.exists(os.path.join(d, f)) for f in ("all.csq", "full.mp3"))
            exports.append((dict(meta, _complete=complete), d))

    sys.path.insert(0, os.path.join(REPO, "tools"))
    import library  # noqa: E402
    stock = [(r.code, r.title) for r in library.stock_mdb(a.workspace).songs()]

    # every listed-but-not-exported song becomes a pseudo-entry with a reason
    exported_codes = {(m["mix"], m["code"]) for m, _ in exports}
    exported_titles = {(m["mix"], mix_import.norm(m["title"])) for m, _ in exports}
    missing = []
    for mix, code, title in listed_older():
        if code in SYSTEM or (mix, code) in exported_codes:
            continue
        if mix == "solo2000" and re.match(r"^[A-I]:", title):
            reason = "Solo nonstop medley (plays several tracks)"
        else:
            reason = REASONS.get((mix, code), "listed by the mix but not exported")
        missing.append(dict(mix=mix, code=code, title=TITLE_FIX.get((mix, code), title), reason=reason))
    for mix in ("dr", "dct"):
        for _, _, title, placeholder in listed_early(mix):
            if (mix, mix_import.norm(title)) in exported_titles:
                continue
            reason = ("disabled in this release (placeholder chart; its audio slot serves another song)"
                      if placeholder else "shares another song's audio; its chart doesn't fit it")
            missing.append(dict(mix=mix, code="", title=title, reason=reason))

    # group with the importer's rule; Extreme's own list included
    order = {m: i for i, m in enumerate(MIX_NAMES)}          # 0 = newest
    groups = []
    for c, t in stock:
        groups.append(dict(title=t, artist="", mixes=["extreme"], codes=[c], best="extreme",
                           status="extreme", reason="", complete=True))

    def place(mix, code, title, artist, status, reason, complete):
        for g in groups:
            if any(mix_import.same_song(code or "????", title, gc or "????", g["title"]) for gc in g["codes"]):
                if mix not in g["mixes"]:
                    g["mixes"].append(mix)
                g["codes"].append(code)
                if g["status"] == "missing" and status == "exported":
                    g.update(status="exported", reason="", best=mix, complete=complete)
                elif status == g["status"] == "exported" and order[mix] < order[g["best"]]:
                    g.update(best=mix, complete=complete)
                if artist and not g["artist"]:
                    g["artist"] = artist
                return
        groups.append(dict(title=title, artist=artist, mixes=[mix], codes=[code], best=mix,
                           status=status, reason=reason, complete=complete))

    for meta, _ in sorted(exports, key=lambda x: order[x[0]["mix"]]):
        place(meta["mix"], meta["code"], meta["title"], meta.get("artist", ""), "exported", "", meta["_complete"])
    for m in missing:
        place(m["mix"], m["code"], m["title"], "", "missing", m["reason"], False)

    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with open(a.out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["title", "artist", "mixes", "best_source", "status", "files_present", "reason"])
        for g in sorted(groups, key=lambda g: (g["status"], g["title"].lower())):
            mixes = sorted(set(g["mixes"]), key=lambda m: order[m])
            w.writerow([g["title"], g["artist"], " ".join(mixes), g["best"], g["status"],
                        "yes" if g["complete"] else "no", g["reason"]])

    from collections import Counter
    st = Counter(g["status"] for g in groups)
    print(f"{len(groups)} unique songs: {st['extreme']} in Extreme, {st['exported']} exported, "
          f"{st['missing']} missing -> {a.out}")
    incomplete = [g for g in groups if g["status"] == "exported" and not g["complete"]]
    if incomplete:
        print(f"  {len(incomplete)} exported songs lack all.csq/full.mp3 under the given roots (re-export)")
    for g in groups:
        if g["status"] == "missing":
            print(f"  missing  {g['title']!r:45} {' '.join(g['mixes']):10} {g['reason']}")
    per = Counter(m for g in groups for m in set(g["mixes"]))
    print("  per mix:", ", ".join(f"{m} {per[m]}" for m in MIX_NAMES if per[m]))


if __name__ == "__main__":
    main()
