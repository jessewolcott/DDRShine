"""Choose the sort EXTREME's Select Music opens in.

The sort mode is a byte at 0x800f003e (docs/mods.md, "Select Music sorts"). Select Music builds
the wheel in FUN_8007ebc4, which switches on it (jump table 0x80015984):

  1  new  - songs with the "new in EXTREME" flag (0x100) first, then the rest (the stock opening)
  8  version - grouped by the origin bits 0x200..0x8000 (1stMIX..MAX2), then the rest
  2  abc  - by the first letter of the title
  3  bpm  - 9999 - bpm_min
  4  popularity - play counts (FUN_800a9bf0)

Pressing the sort button cycles 1 -> 8 -> 2 -> 3 -> 4 (the 5 words at 0x80015da0). The game sets
mode 1 once per game, at game start in FUN_80026e38:

  0x80027074  addiu v1, zero, 1    ->  addiu v1, zero, MODE
  0x80027078  sb    v1, 0x16(v0)       (v0 = 0x800f0028)

v1 is overwritten by the next instruction (lui v1, 1), so only the stored byte changes. Nonstop
/Oni (FUN_8008bef4's other branch, 0x8008bf6c) keep mode 1. The player can still cycle sorts.

Usage:
  python tools/patch/sortdefault.py check IMAGE
  python tools/patch/sortdefault.py apply IN OUT [--sort version|abc|new|bpm|popular]
"""
import argparse
import struct
import sys

BASE = 0x80010000
FILE0 = 0x80800                      # program address A is at 8GP offset FILE0 + (A - BASE)
ADDR = 0x80027074
STOCK = 0x24030001                   # addiu v1, zero, 1
NEXT = (0x80027078, 0xA0430016)      # sb v1, 0x16(v0): must be unchanged
MODES = {"new": 1, "version": 8, "abc": 2, "bpm": 3, "popular": 4}


def off(a):
    return FILE0 + (a - BASE)


def _word(img, a):
    return struct.unpack_from("<I", img, off(a))[0]


def state(img):
    """'stock', 'patched:<sort>' or 'unknown'."""
    if _word(img, NEXT[0]) != NEXT[1]:
        return "unknown"
    w = _word(img, ADDR)
    if w == STOCK:
        return "stock"
    if w & 0xFFFF0000 == 0x24030000:
        name = next((k for k, v in MODES.items() if v == w & 0xFFFF), None)
        if name:
            return f"patched:{name}"
    return "unknown"


def apply(img, sort):
    """Patch a bytearray in place; returns 1 (words changed) or 0 for the stock sort."""
    st = state(img)
    if st == "unknown":
        raise SystemExit("sortdefault: program not recognised (stock word not found)")
    mode = MODES[sort]
    if mode == 1:
        struct.pack_into("<I", img, off(ADDR), STOCK)
        return 0
    struct.pack_into("<I", img, off(ADDR), 0x24030000 | mode)
    return 1


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("image")
    a = sub.add_parser("apply")
    a.add_argument("src")
    a.add_argument("dst")
    a.add_argument("--sort", choices=list(MODES), default="version")
    args = ap.parse_args(argv)
    img = bytearray(open(args.image if args.cmd == "check" else args.src, "rb").read())
    if args.cmd == "check":
        print(state(img))
        return
    n = apply(img, args.sort)
    open(args.dst, "wb").write(img)
    print(f"{n} word(s) changed; {state(img)}")


if __name__ == "__main__":
    main(sys.argv[1:])
