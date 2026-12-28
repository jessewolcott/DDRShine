"""Older mixes' own background clips for songs imported into the EXTREME engine (docs/movies.md).

At import, tools/mixes/mix_import.py repair_movie() swaps every clip name the EXTREME program
doesn't know for a popular stock clip (the timing is kept). At build, this module undoes that
where it can: for each mix-imported song it reads the export's own chart, and for every clip
name that was swapped and whose MOV-format file is on the SuperDisc DVD (6TH/ MAX, 7TH/ MAX2,
E2/ EuroMIX 2) it puts the original name back and takes the file. The build then adds the files
to the disc's MOV/ folder and gives the program the new names (tools/patch/movienames.py).

    plan(ws, lib, add_files, known) -> Result
      add_files: the library plan's {flash path: (data, flags, device)}; changed in place
      known: the clip names the stock program already has
"""
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "disc"))
sys.path.insert(0, os.path.join(HERE, "..", "..", "lib", "k573tools", "k573"))   # the shared k573 library (git submodule)
sys.path.insert(0, HERE)

import csq  # noqa: E402
import sbs  # noqa: E402

# CD folders holding each mix's clips on the SuperDisc DVD, searched in this order after the
# song's own mix (a MAX2 song can name a MAX clip; same names hold the same bytes across folders)
FOLDERS = {"max": "6TH", "max2": "7TH", "euromix2": "E2"}
CLIP_BYTES = sbs.FRAMES * sbs.FRAME_SIZE        # 655,360: what the game loads of a clip


class Result:
    def __init__(self):
        self.clips = {}        # "NAME.SBS" -> bytes, for MOV/
        self.names = []        # new clip names, in first-use order
        self.songs = {}        # code -> [restored names]
        self.notes = []


def _chunk5(data):
    for typ, body in csq.parse(data).raw:
        if typ == 5:
            return body
    return None


def _dvd():
    try:
        import newer_disc
        return newer_disc.iso()
    except SystemExit:
        return None


def plan(ws, lib, add_files, known, folders=FOLDERS):
    r = Result()
    known = set(known)
    dvd = None
    listing = {}
    for a in lib.get("add", []):
        if a.get("kind") != "mix":
            continue
        code = a["code"]
        key = f"data/mdb/{code}/all.csq"
        if key not in add_files:
            continue
        src = a.get("source") or ""
        meta_p, chart_p = os.path.join(src, "meta.json"), os.path.join(src, "all.csq")
        if not (os.path.isfile(meta_p) and os.path.isfile(chart_p)):
            continue
        mix = json.load(open(meta_p, encoding="utf-8")).get("mix")
        if mix not in folders:
            continue
        data, flags, dev = add_files[key]
        body, orig = _chunk5(data), _chunk5(open(chart_p, "rb").read())
        if body is None or orig is None or body[:2] != b"\0\0" or orig[:2] != b"\0\0":
            continue
        try:
            pos, cmd, names = sbs.timeline(body)
            opos, ocmd, onames = sbs.timeline(orig)
        except (ValueError, struct.error):
            continue
        if (pos, cmd) != (opos, ocmd) or len(names) != len(onames):
            r.notes.append(f"{code}: movie script differs from the export's; stock stand-ins kept")
            continue
        want = [k for k, (n, o) in enumerate(zip(names, onames)) if n != o and o not in known]
        if not want:
            continue
        if dvd is None:
            dvd = _dvd()
            if dvd is None:
                r.notes.append("SuperDisc DVD not found (DDRSHINE_DVD): imported songs keep stock stand-in clips")
                return r
        order = [folders[mix]] + [f for f in dict.fromkeys(folders.values()) if f != folders[mix]]
        new = list(names)
        got = []
        for k in want:
            o = onames[k]
            fname = o.upper() + ".SBS"
            if fname not in r.clips:
                for d in order:
                    if d not in listing:
                        try:
                            listing[d] = dvd.listdir(d)
                        except FileNotFoundError:
                            listing[d] = {}
                    if fname in listing[d]:
                        clip = dvd.read_file(f"{d}/{fname}")
                        if len(clip) > CLIP_BYTES:
                            r.notes.append(f"{d}/{fname}: {len(clip)} bytes; the game loads the first "
                                           f"{CLIP_BYTES}")
                        r.clips[fname] = clip
                        r.names.append(o)
                        break
            if fname in r.clips:
                new[k] = o
                got.append(o)
        if not got:
            r.notes.append(f"{code}: none of its own clips are on the DVD; stock stand-ins kept")
            continue
        add_files[key] = (sbs.set_song_clips(data, new), flags, dev)
        r.songs[code] = got
        if len(got) < len(want):
            r.notes.append(f"{code}: {len(want) - len(got)} of its clips aren't on the DVD; stock stand-ins kept for those")
    return r
