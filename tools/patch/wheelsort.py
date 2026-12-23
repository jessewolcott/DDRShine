"""Alphabetical order inside EXTREME's ABC sort and version folders, for added songs too.

Select Music's wheel builder (FUN_8007ebc4, docs/mods.md "Select Music sorts") gives every song a
key and bubble-sorts the wheel by it (version sort then re-sorts stably by folder). In the ABC
sort (mode 2) and the version sort (mode 8) that key is `0x21a - id`, so songs come out in id
order. Konami numbered EXTREME's 241 songs in title order (case-insensitive: `.59`, `1998`, ...,
`A`, `ABSOLUTE`, `Abyss`), so stock looks alphabetical; songs we add get ids in import order and
land after Z (ABC) or unsorted at the end of their folder (version).

This patch makes both keys `0x21a - rank`, where rank is the halfword at record +0x1a (`pad_1a`,
0 in every stock record and read by nothing else in the program): the builder writes each song's
1-based position in uppercased-title order there (`ranks`). That order reproduces the stock id
order exactly, so stock songs keep their places.

  0x8007f15c  nop               -> lhu  a1, 0x1a(a0)   record in a0, in lw v0,0x24(a0)'s delay slot
  0x8007f29c  subu v0, v0, s1   -> subu v0, v0, a1     ABC key
  0x8007f2b0  subu v0, v0, s1   -> subu v0, v0, a1     version key

a1 isn't otherwise used in the loop (the ABC case's call FUN_800a886c touches only v0/v1) and is
rewritten before the function reads it after the loop. A song with rank 0 sorts as before ties do:
in id order.

    python tools/patch/wheelsort.py check <8GP image>
"""
import struct
import sys

BASE = 0x80010000
FILE0 = 0x80800
WORDS = [                                   # (address, stock, patched)
    (0x8007F15C, 0x00000000, 0x9485001A),   # nop -> lhu a1, 0x1a(a0)
    (0x8007F29C, 0x00511023, 0x00451023),   # subu v0, v0, s1 -> subu v0, v0, a1
    (0x8007F2B0, 0x00511023, 0x00451023),
]


def off(a):
    return FILE0 + (a - BASE)


def check(img):
    if bytes(img[0x80000:0x80008]) != b"PS-X EXE":
        return "unknown"
    ws = [struct.unpack_from("<I", img, off(a))[0] for a, _, _ in WORDS]
    if ws == [s for _, s, _ in WORDS]:
        return "stock"
    if ws == [p for _, _, p in WORDS]:
        return "patched"
    return "unknown"


def apply(img: bytearray):
    """Patch in place; returns the number of words changed (0 if already patched)."""
    state = check(img)
    if state == "patched":
        return 0
    if state != "stock":
        raise ValueError("wheelsort: the wheel builder isn't EXTREME's stock code")
    for a, _, new in WORDS:
        struct.pack_into("<I", img, off(a), new)
    return len(WORDS)


def sort_key(title):
    """The order Konami numbered EXTREME's songs in."""
    return title.upper()


def ranks(records):
    """{record: rank} for the songs, 1-based, in sort_key order (ties by id)."""
    order = sorted(records, key=lambda r: (sort_key(r.title), r.id))
    return {id(r): i + 1 for i, r in enumerate(order)}


def set_ranks(mdb):
    """Write each song's rank into pad_1a. Returns the number of songs ranked."""
    songs = list(mdb.songs())
    rk = ranks(songs)
    for r in songs:
        r.pad_1a = rk[id(r)]
    return len(songs)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "check":
        print(check(bytearray(open(sys.argv[2], "rb").read())))
    else:
        print(__doc__)
        sys.exit(2)
