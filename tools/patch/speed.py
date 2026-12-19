"""Speed x0.25 on EXTREME's Select Option screen (the speed the TRICK course gives MAX 300).

The option word's speed field (bits 7-11, docs/mods.md) is turned into a scroll factor by
`factor = code ? code << 4 : 8` in 1/32 units (FUN_80052d00 and the copy inside the note
drawer): code 2 = 32 = x1, code 1 = 16 = x0.5, and code 0, which only the TRICK course uses
(MAX 300), = 8 = x0.25. No menu choice writes code 0.

Select Option writes the speed code as map[choice], with map = the six words at 0x800ec594
(2 3 4 6 10 16); its x0.5 choice (index 6) reads the next table's first word (the Turn map's 1).
The word just before the map, 0x800ec590, is 0: the last word of the 0x74-byte replacement Step
row that FUN_8009c248 copies out when 0x800f0048 == 2 (read only, never written). So moving the
map's base back one word gives map' = 0 2 3 4 6 10 16 1 with no data change:

  0x8009c690  addiu s6, v0, -0x3a6c -> -0x3a70   screen entry: choice <- index of the current code
  0x8009c6f8  sltiu v0, s0, 6       -> 8         ... scanning all 8 entries (x0.5 now restores too)
  0x8009d03c  addiu s0, v0, -0x3a6c -> -0x3a70   screen exit: code <- map'[choice]

and the speed row's names become x0.25 x1 x1.5 x2 x3 x5 x8 x0.5 (row 0 of the option table at
0x800ebfb0, names at +0x10, ten 10-byte slots; the screen counts the non-empty names).

The song-select speed codes (FUN_80097394/FUN_800973dc, a 6-entry list) leave code 0 as it is.

Usage:
  python tools/patch/speed.py check IMAGE
  python tools/patch/speed.py apply IN OUT
"""
import argparse
import struct
import sys

BASE = 0x80010000
FILE0 = 0x80800                      # program address A is at 8GP offset FILE0 + (A - BASE)
WORDS = [                            # (address, stock, patched)
    (0x8009C690, 0x2456C594, 0x2456C590),
    (0x8009C6F8, 0x2E020006, 0x2E020008),
    (0x8009D03C, 0x2450C594, 0x2450C590),
]
MAP_PREV = 0x800EC590                # must stay 0
ROW = 0x800EBFB0 + 0x10              # speed row's names
SLOT, SLOTS = 10, 10
STOCK_NAMES = ["x1", "x1.5", "x2", "x3", "x5", "x8", "x0.5"]
NEW_NAMES = ["x0.25"] + STOCK_NAMES


def off(a):
    return FILE0 + (a - BASE)


def _names(img):
    out = []
    for i in range(SLOTS):
        s = bytes(img[off(ROW) + i * SLOT: off(ROW) + (i + 1) * SLOT]).split(b"\0")[0]
        if s:
            out.append(s.decode("ascii"))
    return out


def _word(img, a):
    return struct.unpack_from("<I", img, off(a))[0]


def check(img):
    """'stock', 'patched' or 'unknown: <why>'."""
    if _word(img, MAP_PREV) != 0:
        return "unknown: word before the speed map is not 0"
    ws = [_word(img, a) for a, _, _ in WORDS]
    names = _names(img)
    if ws == [s for _, s, _ in WORDS] and names == STOCK_NAMES:
        return "stock"
    if ws == [p for _, _, p in WORDS] and names == NEW_NAMES:
        return "patched"
    return f"unknown: words {[hex(w) for w in ws]}, names {names}"


def apply(img: bytearray):
    """Patch in place; returns the number of words and name slots changed."""
    state = check(img)
    if state == "patched":
        return 0
    if state != "stock":
        raise ValueError(f"speed patch: program is {state}")
    for a, stock, new in WORDS:
        assert _word(img, a) == stock
        struct.pack_into("<I", img, off(a), new)
    row = bytearray(SLOT * SLOTS)
    for i, n in enumerate(NEW_NAMES):
        row[i * SLOT:i * SLOT + len(n)] = n.encode("ascii")
    # keep whatever sits in the slots' unused tail bytes identical except the names themselves
    old = img[off(ROW):off(ROW) + SLOT * SLOTS]
    assert all(b == 0 for i, b in enumerate(old) if (i % SLOT) >= 6), "unexpected data in name slots"
    img[off(ROW):off(ROW) + SLOT * SLOTS] = row
    assert check(img) == "patched"
    return len(WORDS) + len(NEW_NAMES)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check"); c.add_argument("image")
    a = sub.add_parser("apply"); a.add_argument("src"); a.add_argument("dst")
    args = p.parse_args()
    if args.cmd == "check":
        print(check(bytearray(open(args.image, "rb").read())))
    else:
        img = bytearray(open(args.src, "rb").read())
        n = apply(img)
        open(args.dst, "wb").write(img)
        print(f"patched {n} words/names: {check(img)} (checksums not regenerated; use build --speed-menu)")


if __name__ == "__main__":
    sys.exit(main())
