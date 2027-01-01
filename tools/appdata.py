"""JSON views of the workspace for the local app (app/server.mjs).

  python tools/appdata.py songs   [--workspace DIR]     every song: stock (kept/removed) and added
  python tools/appdata.py song CODE [--workspace DIR]   one song: charts, radar, movie timeline
  python tools/appdata.py builds  [--root DIR]          build folders with their reports and snapshots
  python tools/appdata.py room [--songcap N] [--art-cd MODE] [--library FILE]
                                                        room left in the next build: songs, flash files, PC card

Paths in the output are absolute; the app serves them through its file route.
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
SOURCE = os.environ.get("DDRSHINE_SOURCE") or os.path.join(REPO, "Source")
sys.path.insert(0, os.path.join(HERE, "disc"))
sys.path.insert(0, os.path.join(HERE, "..", "lib", "k573tools", "k573"))   # the shared k573 library (git submodule)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "mixes"))

import csq  # noqa: E402
import mdb as mdbmod  # noqa: E402
import sbs  # noqa: E402
import mixprofile  # noqa: E402

SLOTS = ("basic", "difficult", "expert", "challenge")
STYLES = ("single", "double")
RADAR = ("voltage", "stream", "air", "chaos", "freeze")


def _exists(p):
    return p if p and os.path.isfile(p) else None


def _ratings(rec):
    out = {}
    for si, style in enumerate(STYLES):
        word = rec.rating_single if si == 0 else rec.rating_double
        out[style] = {slot: (word >> (4 * k)) & 0xF for k, slot in enumerate(SLOTS)}
    return out


def _radar(rec):
    return {style: {slot: {RADAR[k]: rec.radar[k][si][di] for k in range(5)}
                    for di, slot in enumerate(SLOTS)} for si, style in enumerate(STYLES)}


def _lib(ws):
    p = os.path.join(ws, "library.json")
    return json.load(open(p, encoding="utf-8")) if os.path.isfile(p) else {"remove": [], "add": []}


def songs(ws):
    m = mdbmod.parse(open(os.path.join(ws, "files", "data", "mdb", "mdb.bin"), "rb").read())
    lib = _lib(ws)
    removed = set(lib["remove"])
    out = []
    for rec in m.songs():
        if rec.id in mdbmod.EXTRA_IDS:     # MAX2 Nonstop/Oni-only records: not on the wheel
            continue
        d = os.path.join(ws, "files", "data", "mdb", rec.code)
        a = os.path.join(ws, "audio", "songs", rec.code)
        out.append({
            "code": rec.code, "status": "removed" if rec.code in removed else "stock",
            "id": rec.id, "title": rec.title, "artist": "", "bpm": [rec.bpm_min, rec.bpm_max],
            "ratings": _ratings(rec), "unlock_stage": rec.unlock_stage, "flags": rec.flags,
            "banner": _exists(os.path.join(d, f"{rec.code}_th.tim.png")),
            "title_img": _exists(os.path.join(d, f"{rec.code}_nm.tim.png")),
            "preview": _exists(os.path.join(a, "preview.mp3")),
        })
    for e in lib["add"]:
        b = os.path.join(ws, "library", e["code"], "built")
        meta = {}
        if os.path.isfile(os.path.join(b, "import.json")):
            meta = json.load(open(os.path.join(b, "import.json"), encoding="utf-8"))
        out.append({
            "code": e["code"], "status": "added", "id": None,
            "title": meta.get("title", e["code"]), "artist": meta.get("artist", ""),
            "bpm": list(meta.get("bpm_display", [0, 0])), "ratings": meta.get("ratings", {}),
            "check": meta.get("check"), "warnings": meta.get("warnings", []),
            "onset_lag_ms": meta.get("onset_lag_ms"), "movie": bool(meta.get("movie")),
            "source": e.get("source"),
            "banner": _exists(os.path.join(b, f"{e['code']}_th.tim.png")),
            "title_img": _exists(os.path.join(b, f"{e['code']}_nm.tim.png")),
            "preview": _exists(os.path.join(b, "preview.mp3")),
        })
    kept = sum(1 for s in out if s["status"] != "removed")
    return {"songs": out, "count": kept, "limit": mdbmod.MAX_SONG_ID, "mix": mixprofile.CURRENT.id,
            "removed": len(removed), "added": len(lib["add"])}


def song(ws, code):
    lib = _lib(ws)
    added = next((e for e in lib["add"] if e["code"] == code), None)
    if added:
        d = os.path.join(ws, "library", code, "built")
        audio = d
    else:
        d = os.path.join(ws, "files", "data", "mdb", code)
        audio = os.path.join(ws, "audio", "songs", code)
    data = open(os.path.join(d, "all.csq"), "rb").read()
    c = csq.parse(data)
    charts = []
    for ch in c.charts:
        notes = [p for p, s in ch.notes if s]
        jumps = sum(1 for p, s in ch.notes if s and bin(s & 0xF).count("1") + bin(s >> 4).count("1") >= 2)
        charts.append({"style": ch.style, "difficulty": ch.difficulty, "notes": len(notes), "jumps": jumps,
                       "freezes": len(ch.freeze_ends),
                       "steps": [[round(csq.position_to_seconds(c, p), 3), s] for p, s in ch.notes if s][:4000]})
    pos, cmd, names = sbs.song_movies(data)
    timeline = [{"measure": p / csq.MEASURE, "op": cmd_ & 0xFF,
                 "clip": sbs.selector_name(cmd_ >> 8 & 0xFF, names), "arg": cmd_ >> 16 & 0xFF}
                for p, cmd_ in zip(pos, cmd)]
    ev = {e: p for p, e in c.events}
    meta = {}
    if added and os.path.isfile(os.path.join(d, "import.json")):
        meta = json.load(open(os.path.join(d, "import.json"), encoding="utf-8"))
    rec = mdbmod.parse(open(os.path.join(ws, "files", "data", "mdb", "mdb.bin"), "rb").read()).find(code)
    return {
        "code": code, "status": "added" if added else "stock", "meta": meta,
        "radar": _radar(rec) if rec else None,
        "length": csq.position_to_seconds(c, ev.get(0x402, 0)),
        "bpms": [[round(csq.position_to_seconds(c, p), 3), round(b, 2)] for p, b in csq.bpm_segments(c)],
        "charts": charts, "movie": {"clips": names, "timeline": timeline},
        "images": {k: _exists(os.path.join(d, f"{code}_{suffix}"))
                   for k, suffix in (("banner", "th.tim.png"), ("small", "ta.tim.png"),
                                     ("title", "nm.tim.png"), ("background", "bk.cmt.png"))},
        "audio": {"preview": _exists(os.path.join(audio, "preview.mp3")),
                  "full": _exists(os.path.join(audio, "full.mp3"))},
    }


def _max_songcap(stock_cap):
    """The highest --songcap the engine's cap patch allows (EXTREME: idcap, MAX2: max2_idcap)."""
    import mix_import
    eng = mixprofile.CURRENT.id
    if eng == "extreme":
        return mix_import.MAX_SONGS
    if eng == "max2":
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "patch"))
        import max2_idcap
        return max2_idcap.nid_to_songs(max2_idcap.NID_MAX)
    return stock_cap


def room(ws, songcap=0, art_cd="auto", library_file=""):
    """What the library uses of the build's three limits (tools/mixes/picks.py prints the same)."""
    import library
    import mix_import
    if library_file:
        library.LIBRARY_FILE = os.path.abspath(library_file)
    lib = library.load(ws)
    mix_import.ART_CD = library.art_cd_auto(ws) if art_cd in ("", "auto", None) else art_cd
    stock_cap = mdbmod.MAX_SONG_ID
    cap = songcap or stock_cap
    left = mix_import.limits(ws, lib, cap)
    files_total = min(mix_import.FILE_LIMIT, mix_import.table_files(cap > stock_cap))
    out = {
        "art_cd": mix_import.ART_CD, "songcap": cap, "stock_cap": stock_cap,
        "max_songcap": _max_songcap(stock_cap),
        "songs": {"total": cap, "free": left["songs"], "used": cap - left["songs"]},
        "files": {"total": files_total, "free": left["files"], "used": files_total - left["files"],
                  "per_song": mix_import.files_per_song()},
        "card": {"total": mix_import.CARD_BYTES, "free": left["card"], "used": mix_import.CARD_BYTES - left["card"],
                 "per_song": mix_import.est_song_bytes()},
    }
    out["fits"] = all(out[k]["free"] >= 0 for k in ("songs", "files", "card"))
    # how many more songs fit: the tightest of the three
    out["more_songs"] = max(0, min(left["songs"], left["files"] // out["files"]["per_song"],
                                   left["card"] // out["card"]["per_song"]))
    return out


def builds(root):
    out = []
    if not os.path.isdir(root):
        return {"builds": out}
    for name in sorted(os.listdir(root)):
        d = os.path.join(root, name)
        onboard = next((os.path.join(d, n) for n in {p.onboard for p in mixprofile.PROFILES.values()}
                        if os.path.isfile(os.path.join(d, n))), None)
        if onboard is None:
            continue
        rep = os.path.join(d, "build-report.json")
        snap = os.path.join(d, "snap")
        shots = sorted(os.path.join(snap, f) for f in os.listdir(snap) if f.endswith(".png")) if os.path.isdir(snap) else []
        out.append({
            "name": name, "path": d, "time": os.path.getmtime(onboard),
            "report": json.load(open(rep)) if os.path.isfile(rep) else None,
            "chd": os.path.isfile(os.path.join(d, "ddrshine.chd")),
            "sheet": _exists(os.path.join(d, "boot_sheet.png")),
            "wav": _exists(os.path.join(d, "play.wav")),
            "shots": shots,
        })
    out.sort(key=lambda b: -b["time"])
    return {"builds": out}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("view", choices=("songs", "song", "builds", "room"))
    ap.add_argument("--songcap", type=int, default=0)
    ap.add_argument("--art-cd", default="auto")
    ap.add_argument("--library", default="")
    ap.add_argument("code", nargs="?")
    ap.add_argument("--workspace", default=os.path.join(SOURCE, "workspace"))
    ap.add_argument("--root", default=os.path.join(SOURCE, "build"))
    a = ap.parse_args()
    mixprofile.activate(mixprofile.for_workspace(a.workspace))   # record layout of the workspace's mix
    if a.view == "songs":
        r = songs(a.workspace)
    elif a.view == "room":
        r = room(a.workspace, a.songcap, a.art_cd, a.library)
    elif a.view == "song":
        r = song(a.workspace, a.code)
    else:
        r = builds(a.root)
    sys.stdout.reconfigure(encoding="utf-8")
    json.dump(r, sys.stdout, ensure_ascii=False)


if __name__ == "__main__":
    main()
