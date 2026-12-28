"""Every mix's songs in one place: export roots, the combined catalogue, and the Extreme exporter.

Songs from any mix live in the shared export format (docs/mix-export.md). The builder looks for
them in these export roots, in order:

  1. the folders in DDRSHINE_EXPORTS (separated by os.pathsep), if set;
  2. Source/songs/                 the canonical place (Extreme's own songs are exported here);
  3. Source/agents/*/export/       where the extraction streams wrote theirs.

  python tools/mixes/songs.py export-workspace [--workspace WS] [--out Source/songs]
        export a workspace's stock songs (Extreme by default; any engine's workspace works)
  python tools/mixes/songs.py catalogue [--out Source/songs/catalogue.json]
        list every mix and its songs across all roots
  python tools/mixes/songs.py mixes
        one line per mix: songs, roots
"""
import argparse
import glob
import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "disc"))
sys.path.insert(0, os.path.join(HERE, "..", "..", "lib", "k573tools", "k573"))   # the shared k573 library (git submodule)
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, HERE)

import csq  # noqa: E402
import mdb as mdbmod  # noqa: E402
import mixprofile  # noqa: E402

SOURCE = mixprofile.SOURCE
SONGS = os.path.join(SOURCE, "songs")
# release order (docs/mix-export.md `mix_order`) and display names of the engines' own lists
ENGINE_ORDER = {"extreme": 8, "max2": 7, "5th": 5, "4thplus": 4}


def roots():
    """Export roots that exist, in priority order (an earlier root wins for the same mix/code)."""
    out = []
    env = os.environ.get("DDRSHINE_EXPORTS")
    if env:
        out += [p for p in env.split(os.pathsep) if p]
    out.append(SONGS)
    out.append(os.path.join(SOURCE, "exports"))
    seen, res = set(), []
    for p in out:
        k = os.path.normcase(os.path.abspath(p))
        if os.path.isdir(p) and k not in seen:
            seen.add(k)
            res.append(p)
    return res


def exports(mixes=None):
    """[(meta, folder)] across every root; the first root that has a mix/code wins."""
    import mix_import
    seen, out = set(), []
    for r in roots():
        for meta, d in mix_import.find_exports(r, mixes):
            k = (meta["mix"], meta["code"])
            if k not in seen:
                seen.add(k)
                out.append((meta, d))
    return out


def catalogue():
    mixes = {}
    for meta, d in exports():
        m = mixes.setdefault(meta["mix"], {"mix": meta["mix"], "mix_name": meta.get("mix_name", meta["mix"]),
                                           "mix_order": meta.get("mix_order"), "songs": []})
        m["songs"].append({"code": meta["code"], "title": meta["title"], "dir": d,
                           "charts": meta.get("charts", []), "notes": len(meta.get("notes", []))})
    for m in mixes.values():
        m["count"] = len(m["songs"])
        m["songs"].sort(key=lambda s: s["title"].lower())
    return {"format": 1, "roots": roots(),
            "mixes": sorted(mixes.values(), key=lambda m: (-(m["mix_order"] or 0), m["mix"]))}


# ------------------------------------------------------------------ exporting a workspace's stock list
def _ratings(rec, slots):
    out = {}
    for style, word in (("single", rec.rating_single), ("double", rec.rating_double)):
        out[style] = {s: (word >> (4 * k)) & 0xF for k, s in enumerate(slots)}
    return out


def export_workspace(ws, out_root=SONGS, log=print):
    """Export the workspace's stock songs (its engine's own list) in the shared format."""
    P = mixprofile.for_workspace(ws)
    mixprofile.activate(P)
    m = mdbmod.parse(open(os.path.join(ws, "files", "data", "mdb", "mdb.bin"), "rb").read())
    mdb_dir = os.path.join(ws, "files", "data", "mdb")
    out_mix = os.path.join(out_root, P.id)
    os.makedirs(out_mix, exist_ok=True)
    cat = {"format": 1, "mix": P.id, "mix_name": P.name, "mix_order": ENGINE_ORDER.get(P.id), "songs": [],
           "skipped": []}
    for rec in m.songs():
        if rec.id in mdbmod.EXTRA_IDS:
            cat["skipped"].append({"code": rec.code, "reason": "Nonstop/Oni-only record"})
            continue
        src = os.path.join(mdb_dir, rec.code)
        audio = os.path.join(ws, "audio", "songs", rec.code)
        chart = os.path.join(src, "all.csq")
        full = os.path.join(audio, "full.mp3")
        if not (os.path.isfile(chart) and os.path.isfile(full)):
            cat["skipped"].append({"code": rec.code, "reason": "no chart or audio in the workspace"})
            continue
        data = open(chart, "rb").read()
        c = csq.parse(data)
        if c.tick_rate != 150:              # older engines store 75 ticks/s: Extreme's format is 150
            c.tempo = [(pos, round(t * 150 / c.tick_rate)) for pos, t in c.tempo]
            c.tick_rate = 150
            data = csq.build(c)
            c = csq.parse(data)
        keep = [ch for ch in c.charts if ch.style in ("single", "double")]
        charts = [f"{ch.style}/{ch.difficulty}" for ch in keep if ch.notes]
        dropped = [f"{ch.style}/{ch.difficulty}" for ch in c.charts if ch not in keep]
        d = os.path.join(out_mix, rec.code)
        os.makedirs(os.path.join(d, "extreme"), exist_ok=True)
        if dropped:
            c.charts = keep
            data = csq.build(c)
        open(os.path.join(d, "all.csq"), "wb").write(data)
        shutil.copyfile(full, os.path.join(d, "full.mp3"))
        if os.path.isfile(os.path.join(audio, "preview.mp3")):
            shutil.copyfile(os.path.join(audio, "preview.mp3"), os.path.join(d, "preview.mp3"))
        art = {}
        for f, key, size, _flags in P.song_files:
            if not key:
                continue
            name = f.format(c=rec.code)
            p = os.path.join(src, name)
            if os.path.isfile(p) and P.id in ("extreme", "max2"):     # Extreme's art files and formats
                shutil.copyfile(p, os.path.join(d, "extreme", name))
                art[key] = name
        ratings = _ratings(rec, P.rating_slots)
        have = {tuple(x.split("/")) for x in charts}
        ratings = {st: {sl: v for sl, v in r.items() if (st, sl) in have and v} for st, r in ratings.items()}
        try:
            import sbs
            clips = sorted(set(sbs.song_movies(data)[2]))
        except Exception:  # noqa: BLE001
            clips = []
        meta = {"format": 1, "code": rec.code, "mix": P.id, "mix_name": P.name,
                "mix_order": ENGINE_ORDER.get(P.id), "title": rec.title, "title_alt": rec.title_alt or rec.title,
                "artist": "", "bpm_min": rec.bpm_min, "bpm_max": rec.bpm_max, "ratings": ratings,
                "charts": charts, "dropped_charts": dropped, "movie_clips": clips,
                "long": bool(rec.flags & P.long_flag), "series_flags": rec.flags & mdbmod.F_SERIES_MASK,
                "notes": [f"exported from the {P.name} workspace's stock list"],
                "source": {"workspace": os.path.abspath(ws), "files": {
                    "all.csq": f"data/mdb/{rec.code}/all.csq", "full.mp3": f"audio/songs/{rec.code}/full.mp3",
                    **{k: f"data/mdb/{rec.code}/{v}" for k, v in art.items()}}}}
        json.dump(meta, open(os.path.join(d, "meta.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
        cat["songs"].append({"code": rec.code, "title": rec.title, "dir": rec.code})
    json.dump(cat, open(os.path.join(out_mix, "catalogue.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    log(f"exported {len(cat['songs'])} {P.name} songs to {out_mix} ({len(cat['skipped'])} skipped)")
    return cat


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("export-workspace")
    e.add_argument("--workspace", default=os.path.join(SOURCE, "workspace"))
    e.add_argument("--out", default=SONGS)
    c = sub.add_parser("catalogue")
    c.add_argument("--out", default=os.path.join(SONGS, "catalogue.json"))
    mx = sub.add_parser("mixes")
    mx.add_argument("--json", action="store_true")
    a = ap.parse_args()
    if a.cmd == "export-workspace":
        export_workspace(a.workspace, a.out)
    elif a.cmd == "catalogue":
        cat = catalogue()
        os.makedirs(os.path.dirname(a.out), exist_ok=True)
        json.dump(cat, open(a.out, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
        print(f"{sum(m['count'] for m in cat['mixes'])} songs in {len(cat['mixes'])} mixes -> {a.out}")
    elif a.json:
        print(json.dumps([{k: m[k] for k in ("mix", "mix_name", "mix_order", "count")} for m in catalogue()["mixes"]]))
    else:
        for m in catalogue()["mixes"]:
            print(f"{m['mix']:10} {m['count']:4}  {m['mix_name']}")
        print("roots:", *roots(), sep="\n  ")


if __name__ == "__main__":
    main()
