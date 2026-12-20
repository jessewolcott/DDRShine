"""Version selector: make a workspace's library one or more mixes' stock song lists.

  python tools/ddrshine.py library restore [--from MIX ...] [--workspace WS] [--max-songs N] [--dry-run]

Without --from: the engine's own stock list (plain restore). With --from MIX (repeatable):
1. the library is restored, then every engine stock song that isn't in any of the chosen lists is
   removed (matched by code, then title: mix_import.same_song). Songs the engine already has keep
   the engine's own chart, audio and art; the engine's own mix id ("extreme" on Extreme) keeps them all;
2. the chosen mixes' other songs are imported from the export roots (tools/mixes/songs.py) with
   `add-mix`, in its fill order and within its limits (song cap, flash files, card space). What
   didn't fit is in <workspace>/mix-import-report.txt.

Nonstop/Oni-only records (MAX2) are never removed.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, ".."))

import mixprofile  # noqa: E402


def restore_from(ws, mixes, prefer="newest", dry_run=False, max_songs=None, log=print):
    import library
    import mix_import
    import songs
    P = mixprofile.CURRENT
    mdb = library.mdbmod
    original = library.load(ws)
    if dry_run:
        library.save(ws, {"remove": [], "add": []})     # plan from the stock list; put `original` back after
    else:
        library.restore(ws)
    own = P.id in mixes
    others = [x for x in mixes if x != P.id]
    target = songs.exports(others) if others else []
    known = {meta["mix"] for meta, _ in target}
    missing = [x for x in others if x not in known]
    if missing:
        raise SystemExit(f"no exported songs for {', '.join(missing)}; mixes with songs: "
                         f"{', '.join(sorted({m['mix'] for m in songs.catalogue()['mixes']}))}")
    lib = library.load(ws)
    m = library.stock_mdb(ws)
    kept, removed = [], []
    for r in m.songs():
        if r.id in mdb.EXTRA_IDS:
            continue
        if own or any(mix_import.same_song(r.code, r.title, mt["code"], mt["title"]) for mt, _ in target):
            kept.append(r.code)
        else:
            removed.append(r.code)
    lib["remove"] = removed
    library.save(ws, lib)
    log(f"{P.name}: keeping {len(kept)} of its stock songs, removing {len(removed)}"
        + (" (dry run)" if dry_run else ""))
    rep = None
    if others:
        if max_songs is None:
            max_songs = mdb.MAX_SONG_ID
        rep = mix_import.add_mix(ws, songs.roots(), mixes=others, prefer=prefer, dry_run=dry_run,
                                 max_songs=max_songs, log=log)
        if dry_run:                      # leave the workspace as it was
            library.save(ws, original)
        n_add = sum(1 for x in rep["decisions"] if x["action"].startswith("add"))
        log(f"{', '.join(others)}: {rep['songs']} distinct songs, {n_add} to add, "
            f"{len(rep['left_out'])} left out by the limits"
            + ("" if dry_run else f", {len(rep['added'])} imported")
            + f"; report: {os.path.join(ws, 'mix-import-report.txt')}")
    elif dry_run:
        library.save(ws, original)
    return {"kept": kept, "removed": removed, "import": rep}
