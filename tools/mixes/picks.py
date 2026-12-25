"""Song picker: make a workspace's library exactly the songs picked in the catalogue, within the limits.

  python tools/ddrshine.py library select [--picks FILE] [--dry-run] [--max-songs N] [--workspace WS]
  python tools/ddrshine.py library select --save-picks [FILE]

The picks come from the `pick` column of Source/catalogue.csv (tools/catalogue.py; any of 1, y, yes,
x picks a row), or from --picks FILE: one song per line, as a catalogue key, a song code, an export
version (mix/code, which also chooses that version) or a title; `#` starts a comment.

--save-picks writes the workspace's current library as picks (into the catalogue's pick column, or
into FILE), so the usual start is: save the omnimix's picks, unpick and pick, then select.

What select does:
1. every picked song the engine has stays stock; every engine song not picked is removed
   (Nonstop/Oni-only records are never removed; songs the catalogue doesn't list are kept);
2. imported songs that are still picked stay as they are; the others are removed;
3. every other picked song is imported from its export (the newest mix's version, or --prefer
   oldest, or the version the pick names). Songs we have no data for (missing, hidden-no-audio) are
   listed and skipped.
Before it changes anything it checks the plan against the song cap (--max-songs, build --songcap),
the flash file table and the PC card, prints the room left on each, and stops if the plan is over.
"""
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, ".."))

import mixprofile  # noqa: E402

PICKED = {"1", "y", "yes", "x", "true"}


def _catalogue():
    import catalogue
    rows = catalogue.rows()
    if not rows:
        raise SystemExit("no Source/catalogue.csv yet: run python tools/catalogue.py build")
    return catalogue, rows


def _index(rows):
    """token -> row index, for keys, codes and export versions."""
    idx = {}
    for i, r in enumerate(rows):
        idx.setdefault(r["key"], i)
        for v in r["versions"].split():
            if "/" in v:
                idx.setdefault(v, i)
        if r["code"]:
            idx.setdefault(r["code"], i)
            if r["status"] == "stock":
                idx.setdefault("extreme/" + r["code"], i)
    return idx


def read_picks(path, rows, catalogue):
    """{row index: version or None}, and the lines that matched nothing."""
    idx = _index(rows)
    picks, unknown = {}, []
    if path is None:
        for i, r in enumerate(rows):
            if (r.get("pick") or "").strip().lower() in PICKED:
                picks[i] = None
        return picks, unknown
    for line in open(path, encoding="utf-8"):
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        tok = line.split()[0]
        i = idx.get(tok)
        if i is None:
            i = idx.get(catalogue.norm(line))
        if i is None:
            unknown.append(line)
            continue
        picks[i] = tok if "/" in tok and not tok.startswith("extreme/") else picks.get(i)
    return picks, unknown


def _engine_rows(ws, rows, idx):
    """[(record, row index or None)] for the engine's stock songs (not the Nonstop/Oni-only ones)."""
    import library
    import mix_import
    P = mixprofile.CURRENT
    out = []
    for r in library.stock_mdb(ws).songs():
        if r.id in library.mdbmod.EXTRA_IDS:
            continue
        i = idx.get(f"{P.id}/{r.code}")
        if i is None:
            i = next((j for j, row in enumerate(rows) if row["code"]
                      and mix_import.same_song(r.code, r.title, row["code"], row["title"])), None)
        out.append((r, i))
    return out


def save_picks(ws, path=None, log=print):
    """Write the workspace's current library as picks: the catalogue's pick column, or a picks file."""
    import library
    catalogue, rows = _catalogue()
    idx = _index(rows)
    lib = library.load(ws)
    chosen = {}
    for rec, i in _engine_rows(ws, rows, idx):
        if i is not None and rec.code not in lib["remove"]:
            chosen[i] = None
    lost = []
    for a in lib["add"]:
        v = f"{a.get('mix')}/{a.get('mix_code')}"
        i = idx.get(v)
        if i is None:
            lost.append(a["code"])
        else:
            chosen[i] = v
    if path:
        with open(path, "w", encoding="utf-8") as f:
            f.write(f"# {len(chosen)} songs: the library of {os.path.abspath(ws)}\n")
            for i in sorted(chosen, key=lambda i: rows[i]["title"].upper()):
                f.write(f"{chosen[i] or rows[i]['key']:28} # {rows[i]['title']} / {rows[i]['artist']}\n")
    else:
        for i, r in enumerate(rows):
            r["pick"] = "1" if i in chosen else ""
        catalogue.write(rows)
    log(f"saved {len(chosen)} picks to {path or catalogue.OUT}"
        + (f"; not in the catalogue: {', '.join(lost)}" if lost else ""))
    return chosen


def _cost_line(left, max_songs):
    return (f"songs {max_songs - left['songs']}/{max_songs} ({left['songs']} free), "
            f"flash files {left['files']} free, PC card {left['card'] // 1024} KB free")


def select(ws, picks_path=None, prefer="newest", dry_run=False, max_songs=None, log=print):
    import library
    import mix_import
    import songs
    max_songs = max_songs or mix_import.MAX_SONGS
    catalogue, rows = _catalogue()
    idx = _index(rows)
    picks, unknown = read_picks(picks_path, rows, catalogue)
    if not picks:
        raise SystemExit("nothing picked: fill the catalogue's pick column, give --picks FILE, "
                         "or start from a library with --save-picks")
    for u in unknown:
        log(f"  ? not in the catalogue: {u}")
    exports = {f"{m['mix']}/{m['code']}": (m, d) for root in songs.roots() for m, d in mix_import.find_exports(root)}
    lib = library.load(ws)

    # 1. engine songs: keep the picked ones
    remove, satisfied, unlisted = [], set(), []
    for rec, i in _engine_rows(ws, rows, idx):
        if i is None:
            unlisted.append(rec.code)
        elif i in picks and i not in satisfied:
            satisfied.add(i)
        else:
            remove.append(rec.code)
    # 2. imported songs: keep the picked ones (one per song)
    keep_add, drop_add = [], []
    for a in lib["add"]:
        i = idx.get(f"{a.get('mix')}/{a.get('mix_code')}")
        want = picks.get(i) if i is not None else None
        if i in picks and i not in satisfied and (want is None or want == f"{a['mix']}/{a['mix_code']}"):
            satisfied.add(i)
            keep_add.append(a)
        else:
            drop_add.append(a)
    # 3. the rest: import, or report what we can't
    to_import, no_data = [], []
    for i in sorted(picks, key=lambda i: rows[i]["title"].upper()):
        if i in satisfied:
            continue
        vs = [v for v in ([picks[i]] if picks[i] else rows[i]["versions"].split()) if v in exports]
        if not vs:
            no_data.append(rows[i])
            continue
        vs.sort(key=lambda v: exports[v][0].get("mix_order") or 0, reverse=(prefer == "newest"))
        to_import.append((rows[i], vs[0]))

    # the limits, before anything changes
    target = {"remove": remove, "add": keep_add}
    mix_import.ART_CD = mix_import.ART_CD if mix_import.ART_CD != "off" else library.art_cd_auto(ws, adding=True)
    left = mix_import.limits(ws, target, max_songs)
    left["songs"] -= len(to_import)
    left["files"] -= mix_import.files_per_song() * len(to_import)
    left["card"] -= mix_import.est_song_bytes() * len(to_import)
    total = max_songs - left["songs"]
    log(f"{len(picks)} picked: {total} songs in the build ({total - len(keep_add) - len(to_import)} engine stock, "
        f"{len(keep_add)} already imported, {len(to_import)} to import); removing {len(remove)} engine songs and "
        f"{len(drop_add)} imported ones" + (f"; {len(unlisted)} engine songs not in the catalogue are kept"
                                            if unlisted else ""))
    for r in no_data:
        log(f"  - no game data ({r['status']}): {r['title']} / {r['artist']}")
    for r, v in to_import:
        log(f"  + {v:18} {r['title']}")
    for a in drop_add:
        log(f"  - imported {a['code']} ({a['mix']}/{a['mix_code']})")
    for c in remove:
        log(f"  - engine {c}")
    log("room after: " + _cost_line(left, max_songs) + "  (imports estimated)")
    over = [f"{-left['songs']} songs over the song cap"] if left["songs"] < 0 else []
    if left["files"] < 0:
        over.append(f"{-left['files']} files over the flash file table")
    if left["card"] < 0:
        over.append(f"{-left['card'] // 1024} KB over the PC card")
    if over:
        raise SystemExit("the picks don't fit: " + "; ".join(over) + ". Unpick songs and run select again.")
    if dry_run:
        log("dry run: nothing changed")
        return dict(left=left, import_=to_import, remove=remove, drop=drop_add, no_data=no_data)

    for a in drop_add:
        shutil.rmtree(library.song_dir(ws, a["code"]), ignore_errors=True)
    library.save(ws, target)
    rep = None
    if to_import:
        rep = mix_import.add_mix(ws, songs.roots(), include_stock=True, codes=[v for _, v in to_import],
                                 max_songs=max_songs, log=log)
        done = {a["from_"] for a in rep["added"] if "error" not in a}
        for r, v in to_import:
            if v not in done:
                log(f"  ! not imported: {v} {r['title']} (see {os.path.join(ws, 'mix-import-report.txt')})")
    lib = library.load(ws)
    n = len(library.stock_mdb(ws).songs()) - len(lib["remove"]) + len(lib["add"])
    log(f"library: {n} songs (with any Nonstop/Oni-only records); room now: "
        + _cost_line(mix_import.limits(ws, lib, max_songs), max_songs))
    return dict(left=left, import_=to_import, remove=remove, drop=drop_add, no_data=no_data, report=rep)


if __name__ == "__main__":
    print(__doc__)
