"""Nonstop/Oni course files: EXTREME data/course/onimode.bin, MAX2 data/course/onimode.ssq.

Same layout in both (docs/mods.md):
  course: u32 size, u16[8] header (h[1] course number, h[2] song count), u32[4] more header,
          then h[2] entries of 12 bytes, then the course name (NUL-terminated, padded).
  entry:  u32 song   low 24 bits = song code, 6 bits per letter (1..26 = a..z, 27..36 = 0..9),
                     high byte = record variant (e.g. 0x23 for "bril3")
          u32 a      low half 0x1nn, high half chart (0x000 basic, 0x100 difficult, 0x200 expert, ...)
          u32 mods   the player option word (below); 0xc100 = no modifiers

Option word (EXTREME; MAX2 uses the same bits but its boost is one bit):
  bits 0-1 appearance (visible, hidden, sudden, stealth)   bit 2 little
  bits 5-6 boost (off, boost, brake, wave)                 bits 7-11 speed code (x = code/2)
  bits 12-13 scroll (standard, reverse)                    bit 14 freeze arrows on
  bits 15-16 note skin (0 flat, 1 note)                    bits 17-18 solo   bit 19 dark

    python tools/mixes/courses.py FILE        # list courses and the modifiers they use
    python tools/mixes/courses.py --mix max2  # read the file from the SuperDisc DVD
"""
import collections
import os
import struct
import sys

SPEED = {1: "x0.5", 2: "x1", 3: "x1.5", 4: "x2", 6: "x3", 10: "x5", 16: "x8"}


def song_code(w):
    s = ""
    for k in range(4):
        c = (w >> (6 * k)) & 0x3F
        s += chr(c + 0x60) if 1 <= c <= 26 else chr(c - 27 + 0x30) if 27 <= c < 37 else "?"
    return s


def parse(data):
    out, o = [], 0
    while o + 4 <= len(data):
        n = struct.unpack_from("<I", data, o)[0]
        if n == 0 or n > 0x800:
            break
        blk = data[o:o + n]
        h = struct.unpack_from("<8H", blk, 4)
        ents = [struct.unpack_from("<3I", blk, 0x24 + 12 * i) for i in range(h[2])]
        name = blk[0x24 + 12 * h[2]:].split(b"\0")[0].decode("latin1")
        out.append(dict(name=name, number=h[1], songs=[dict(code=song_code(s & 0xFFFFFF), variant=s >> 24,
                                                             chart=a >> 16, mods=w) for s, a, w in ents]))
        o += n
    return out


def describe(w):
    r = [["", "HIDDEN", "SUDDEN", "STEALTH"][w & 3]]
    if w >> 2 & 1:
        r.append("LITTLE")
    r.append(["", "BOOST", "BRAKE", "WAVE"][w >> 5 & 3])
    s = w >> 7 & 0x1F
    r.append("" if s == 2 else SPEED.get(s, f"speed code {s}"))
    r.append(["", "REVERSE", "scroll 2", "scroll 3"][w >> 12 & 3])
    if not w >> 14 & 1:
        r.append("FREEZE OFF")
    ns = w >> 15 & 3
    r.append("FLAT" if ns == 0 else "" if ns == 1 else f"note skin {ns}")
    if w >> 17 & 3:
        r.append("SOLO")
    if w >> 19 & 1:
        r.append("DARK")
    return "+".join(x for x in r if x) or "-"


def main(argv):
    if argv[:1] == ["--mix"]:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import superdisc
        m = superdisc.Mix(argv[1])
        name = next(n for n in ("data/course/onimode.bin", "data/course/onimode.ssq") if m.has(n))
        data = m.read(name)
    else:
        data = open(argv[0], "rb").read()
    cs = parse(data)
    use = collections.Counter(describe(s["mods"]) for c in cs for s in c["songs"])
    print(f"{len(cs)} courses, {sum(len(c['songs']) for c in cs)} entries; modifier sets used:")
    for k, v in use.most_common():
        print(f"  {v:4}  {k}")
    for c in cs:
        mods = [f"{s['code']}:{describe(s['mods'])}" for s in c["songs"] if describe(s["mods"]) != "-"]
        if mods:
            print(f"  {c['name']}: {', '.join(mods)}")


if __name__ == "__main__":
    main(sys.argv[1:])
