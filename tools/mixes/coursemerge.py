"""Port Nonstop and Oni courses from other mixes into EXTREME's data/course/onimode.bin.

docs/courses.md has the file layout, EXTREME's limits and what each field means. In short:

  course block: u32 size, u16 h[8], u16 x[8], h[2] entries of 12 bytes, name (NUL, padded to 4)
    h[1] course number: 1-31 Oni (Challenge), 32-63 Nonstop (split at 0x20, FUN_800a1980)
    h[2], h[4] song count     h[6] unlock bit (1-based, 0 = always open)     h[7] menu order
    x[0] 3 (MAX2/EXTREME) or 2 (EuroMIX2)   x[1] course type (2-12 random/ranking, else fixed)
    x[2], x[3] banner textures (0 = none: the menu shows the name)   x[4], x[5] times (single,
    double)   x[6] name offset from x[6]'s own address (4 + 12 * songs)
  entry: u32 song (6-bit packed code, high byte = variant: 0x21 + digit, so 0x23 = "para2"),
         u32 chart word, u32 option word

MAX2 -> EXTREME (checked on the 12 courses EXTREME itself took over from MAX2, every byte):
  chart word low byte n (one chart slot) becomes n * 0x11 (single and double slots); the high
  half is unchanged. Option words are the same. The header gets x = (3, 17, 0, 0, t1, t2, off, 0),
  h[6] = 0 (always open).

    python tools/mixes/coursemerge.py list [--workspace WS]   # every candidate and its status
    python tools/mixes/coursemerge.py build OUT [--spec FILE]   # FILE: {"add": [...]}
"""
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "disc"))
sys.path.insert(0, os.path.join(HERE, "..", "..", "lib", "k573tools", "k573"))   # the shared k573 library (git submodule)

ONI_MAX = 31          # numbers 1..31, and the menu shows at most 31 per mode
NONSTOP_FIRST = 32
NONSTOP_LAST = 62     # 32..63 exist, but the menu builder stops after 31 entries
SOURCES = {"max2": "data/course/onimode.ssq", "euromix2": "data/course/onimode.ssq"}
PORTED_TYPE = 17      # what EXTREME uses for the MAX2 courses Konami ported


def song_code(w):
    s = ""
    for k in range(4):
        c = (w >> (6 * k)) & 0x3F
        s += chr(c + 0x60) if 1 <= c <= 26 else chr(c - 27 + 0x30) if 27 <= c < 37 else "?"
    v = w >> 24
    return s + (chr(0x30 + v - 0x21) if v else "")


def parse(data):
    out, o = [], 0
    while o + 4 <= len(data):
        n = struct.unpack_from("<I", data, o)[0]
        if n == 0 or n > 0x800:
            break
        b = data[o:o + n]
        h = list(struct.unpack_from("<8H", b, 4))
        x = list(struct.unpack_from("<8H", b, 20))
        ents = [list(struct.unpack_from("<3I", b, 0x24 + 12 * i)) for i in range(h[2])]
        name = b[0x24 + 12 * h[2]:].split(b"\0")[0].decode("latin1")
        out.append(dict(h=h, x=x, ents=ents, name=name))
        o += n
    return out


def block(c):
    n = len(c["ents"])
    body = struct.pack("<8H", *c["h"]) + struct.pack("<8H", *c["x"])
    body += b"".join(struct.pack("<3I", *e) for e in c["ents"])
    name = c["name"].encode("latin1") + b"\0"
    name += b"\0" * (-(len(body) + 4 + len(name)) % 4)
    body += name
    return struct.pack("<I", len(body) + 4) + body


def write(courses):
    return b"".join(block(c) for c in courses) + b"\0\0\0\0"


def mode(c):
    return "oni" if c["h"][1] < 0x20 else "nonstop"


def to_extreme(c, src):
    """A MAX2 or EuroMIX2 course in EXTREME's form (see the module docstring)."""
    n = len(c["ents"])
    ents = []
    for s, a, w in c["ents"]:
        lo = a & 0xFF
        if lo < 0x10:
            lo *= 0x11
        ents.append([s, (a & ~0xFF) | lo, w])
    x = [3, PORTED_TYPE, 0, 0, c["x"][2], c["x"][4], 4 + 12 * n, 0]
    kind = "nonstop" if src == "euromix2" else mode(c)
    return dict(h=[9, 0, n, 0, n, 0, 0, 0], x=x, ents=ents, name=c["name"], kind=kind, src=src)


def songs_of(c):
    return [song_code(e[0]) for e in c["ents"]]


def candidates(extreme, read):
    """Every course from the other mixes, translated, with a status:
    'same' (EXTREME already has it), 'new', or 'skip: reason'."""
    have = {(tuple(songs_of(c)), tuple(e[1] & 0xFFFF for e in c["ents"])) for c in extreme}
    names = {c["name"].upper() for c in extreme}
    out = []
    for src, path in SOURCES.items():
        for c in parse(read(src, path)):
            t = to_extreme(c, src)
            key = (tuple(songs_of(t)), tuple(e[1] & 0xFFFF for e in t["ents"]))
            if c["x"][0] == 3 and 2 <= c["x"][1] <= 12:
                t["status"] = "skip: random/ranking course"
            elif key in have:
                t["status"] = "same"
            else:
                t["status"] = "new"
                if t["name"].upper() == "COURSE NAME":
                    t["name"] = f"EURO2 NONSTOP {c['h'][1]}"
                if t["name"].upper() in names:
                    t["name"] = f"{t['name']} ({src.upper()})"
            names.add(t["name"].upper())
            out.append(t)
    return out


# The order ports are tried in (docs/courses.md): MAX2's named courses first.
OMNI_ORDER = ["NEARLY = 130", "TEMPO CHANGER", "FINE CHOISE", "SOUL6", "COOL7", "POP8", "ONIDOU",
              "IR11", "IR12", "IR13", "IR14", "IR15", "IR1"]

# Stock EXTREME courses are never dropped or replaced. A port may only take a free course number
# whose menu slot has been verified safe in MAME. Stock fills Oni menu slots 1-30 and Nonstop 1-25;
# a 31st Oni course blanked the Challenge course screen, and Nonstop slots 26-31 are untested.
# Adding past the stock count is a hard limit until a slot is verified and listed here.
VERIFIED_SAFE_SLOTS = {"oni": [], "nonstop": []}   # menu slots (h[7]) known to work


def merge(extreme, cands, spec, library_codes):
    """spec: {"add": [names]}. Returns (courses, report). Every stock course is kept unchanged.

    A new course gets a free course number and a menu slot from VERIFIED_SAFE_SLOTS; with none
    verified, every port is refused with the reason reported."""
    if spec.get("drop"):
        raise SystemExit("--courses: \"drop\" is not supported; stock EXTREME courses are never "
                         "dropped or replaced (docs/courses.md)")
    report = []
    keep = [dict(c) for c in extreme]
    used = {c["h"][1] for c in keep}
    slots = {k: [s for s in v if s not in {c["h"][7] for c in keep if mode(c) == k}]
             for k, v in VERIFIED_SAFE_SLOTS.items()}
    by_name = {c["name"]: c for c in cands}
    for name in spec.get("add", []):
        c = by_name.get(name)
        if c is None:
            report.append(f"skip {name}: no such course")
            continue
        if c["status"] != "new":
            report.append(f"skip {name}: {c['status']}")
            continue
        missing = [s for s in songs_of(c) if library_codes is not None and s not in library_codes]
        if missing:
            report.append(f"skip {name}: songs not in the library: {', '.join(missing)}")
            continue
        if not slots[c["kind"]]:
            report.append(f"refused {name}: EXTREME's {c['kind']} courses are at the stock count and no "
                          f"slot past it is verified safe (hard limit; stock courses are never replaced)")
            continue
        lo, hi = (1, ONI_MAX) if c["kind"] == "oni" else (NONSTOP_FIRST, NONSTOP_LAST)
        free = [k for k in range(lo, hi + 1) if k not in used]
        if not free:
            report.append(f"refused {name}: no free {c['kind']} course number")
            continue
        c = dict(c, h=list(c["h"]))
        c["h"][1] = free[0]
        c["h"][7] = slots[c["kind"]].pop(0)
        used.add(free[0])
        keep.append(c)
        report.append(f"added {name} as {c['kind']} course {c['h'][1]} (menu slot {c['h'][7]})")
    keep.sort(key=lambda c: c["h"][1])
    return keep, report


def spec_for(arg, cands):
    if arg in (None, "stock"):
        return None
    if arg == "omni":
        # every new course, MAX2's named ones first; each needs a verified-safe free slot
        new = [c["name"] for c in cands if c["status"] == "new"]
        return {"add": [n for n in OMNI_ORDER if n in new] + [n for n in new if n not in OMNI_ORDER]}
    return json.load(open(arg, encoding="utf-8"))


def reader():
    import superdisc
    mixes = {}

    def read(src, path):
        if src not in mixes:
            mixes[src] = superdisc.Mix(src)
        return mixes[src].read(path)
    return read


def onimode_for(stock_bytes, arg, library_codes):
    """The build's onimode.bin for --courses ARG, or None for stock."""
    extreme = parse(stock_bytes)
    if write(extreme) != stock_bytes:
        raise SystemExit("onimode.bin: the course parser doesn't round-trip this file")
    cands = candidates(extreme, reader())
    spec = spec_for(arg, cands)
    if spec is None:
        return None, []
    courses, report = merge(extreme, cands, spec, library_codes)
    if len(courses) == len(extreme):
        return None, report + ["no course added; onimode.bin stays stock"]
    return write(courses), report


def main(argv):
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["list", "build"])
    ap.add_argument("out", nargs="?")
    ap.add_argument("--spec", default="omni")
    a = ap.parse_args(argv)
    read = reader()
    stock = read("extreme", "data/course/onimode.bin")
    extreme = parse(stock)
    assert write(extreme) == stock, "round trip"
    cands = candidates(extreme, read)
    if a.cmd == "list":
        free_oni = ONI_MAX - sum(1 for c in extreme if mode(c) == "oni")
        free_ns = NONSTOP_LAST - NONSTOP_FIRST + 1 - sum(1 for c in extreme if mode(c) == "nonstop")
        print(f"EXTREME: {len(extreme)} courses; free slots: {free_oni} Oni, {free_ns} Nonstop")
        for c in cands:
            print(f"  {c['src']:9} {c['kind']:8} {c['status']:28} {c['name']:24} {' '.join(songs_of(c))}")
        return
    data, report = onimode_for(stock, a.spec, None)
    print("\n".join(report))
    if data is not None and a.out:
        open(a.out, "wb").write(data)


if __name__ == "__main__":
    main(sys.argv[1:])
