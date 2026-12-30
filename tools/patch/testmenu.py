"""Bring back LAMP CHECK and DIP SWITCH CHECK in EXTREME PRO's (Clarity's) operator menu.

In stock EXTREME PRO both items crash the machine. Clarity stored its own code at
0x8003b268..0x8003ba04, where the original EXTREME program (8G) keeps four routines:

  0x8003b268  the DIP SWITCH CHECK screen (draws the switch states; a0 = the DIP port value)
  0x8003b69c  DIP SWITCH CHECK, the menu's handler (reads 0x1f400004, calls 0x8003b268)
  0x8003b6cc  LAMP CHECK, the menu's handler (calls its helper 0x8003b8f4 to draw the lamp list)
  0x8003b8f4  that helper; it runs on to 0x8003bc4c, and Clarity left its tail in place

The menu's jump table still calls 0x8003b69c and 0x8003b6cc (the cases at 0x80030838 and
0x800308b8), so both now run the middle of Clarity's code. LAMP CHECK lands on a scene set-up
that takes a0 (the case address, 0x800308b8) as its object and clears 52 bytes over the menu's
own code at 0x800308c0. The menu then returns into those bytes, the CPU takes a
reserved-instruction exception, and the BIOS parks in its halt loop (0x9fc20190). The game stops
kicking the watchdog, so a cabinet resets about 0.4 s later. DIP SWITCH CHECK halts the same way.

The fix copies the original 2532 bytes (0x8003b268..0x8003bc4c) from the 8G program (IN/8G on
the Clarity disc, which the build already reads) into a cave and points the two menu cases at
the copy:

  cave 0x8005c880..0x8005d2a4 (2596 bytes): three text-drawing routines
  (FUN_8005c880, FUN_8005cbe0, FUN_8005cfc4). Nothing in the program jumps, branches or points
  anywhere inside them, in 8G or 8GP. Their code also never ran in MAME during the attract loop,
  two played stages with results, or a tour of the operator menu, with a breakpoint on every
  word (a control breakpoint on the menu loop fired 2455 times).

j/jal targets inside the copied range are moved with it. Branches are PC-relative and need
nothing. Every other address the routines use (the functions they call and the strings and
tables at 0x8001xxxx) must be byte-identical in 8G and 8GP; apply() checks that before writing.

Usage:
  python tools/patch/testmenu.py check IMAGE
  python tools/patch/testmenu.py apply IN OUT ORIG_8G
"""
import argparse
import struct
import sys

BASE = 0x80010000
FILE0 = 0x80800                  # program address A is at flash offset FILE0 + (A - BASE), in 8G and 8GP
LO, HI = 0x8003b268, 0x8003bc4c  # the original routines in 8G (HI: after the helper's jr ra)
CAVE = 0x8005c880
CAVE_END = 0x8005d2a4
DELTA = CAVE - LO
CASES = {                        # menu case address: original target
    0x80030838: 0x8003b69c,      # DIP SWITCH CHECK
    0x800308b8: 0x8003b6cc,      # LAMP CHECK
}
CAVE_STOCK = (0x27bdff70, 0xafb70084)   # first words of FUN_8005c880 in 8GP: addiu sp,sp,-0x90; sw s7,0x84(sp)
# Data the routines read (strings, the lamp name table): compared between 8G and 8GP.
DATA_SPAN = 0x40


def off(a):
    return FILE0 + (a - BASE)


def _w(img, a):
    return struct.unpack_from("<I", img, off(a))[0]


def jal(target):
    return (3 << 26) | ((target >> 2) & 0x3FFFFFF)


def _code(orig):
    """The original routines, relocated to the cave, as a list of words."""
    out = []
    for a in range(LO, HI, 4):
        w = _w(orig, a)
        if w >> 26 in (2, 3):
            t = 0x80000000 | ((w & 0x3FFFFFF) << 2)
            if LO <= t < HI:
                w = (w & 0xFC000000) | (((t + DELTA) >> 2) & 0x3FFFFFF)
        out.append(w)
    return out


def _external(orig):
    """(called functions, data addresses) the routines use outside their own range."""
    calls, data = set(), set()
    words = [_w(orig, a) for a in range(LO, HI, 4)]
    for i, w in enumerate(words):
        if w >> 26 in (2, 3):
            t = 0x80000000 | ((w & 0x3FFFFFF) << 2)
            if not LO <= t < HI:
                calls.add(t)
        if w >> 26 == 0xF and (w & 0xFFFF) in (0x8000, 0x8001):     # lui rX, 0x8001 (+ addiu/ori/lw later)
            reg, hi = (w >> 16) & 0x1F, (w & 0xFFFF) << 16
            for w2 in words[i + 1:i + 8]:
                op = w2 >> 26
                if op in (0x09, 0x0D, 0x23, 0x21, 0x25, 0x20, 0x24) and (w2 >> 21) & 0x1F == reg:
                    imm = w2 & 0xFFFF
                    data.add((hi + (imm - 0x10000 if op != 0x0D and imm & 0x8000 else imm)) & 0xFFFFFFFF)
                    break
    return calls, data


def _same(img, orig, a, n):
    return img[off(a):off(a) + n] == orig[off(a):off(a) + n]


def state(img):
    """'stock', 'patched' or 'unknown' for an 8GP image."""
    cases = {a: _w(img, a) for a in CASES}
    if all(cases[a] == jal(t) for a, t in CASES.items()):
        return "stock" if tuple(_w(img, CAVE + 4 * i) for i in range(2)) == CAVE_STOCK else "unknown"
    if all(cases[a] == jal(t + DELTA) for a, t in CASES.items()):
        return "patched"
    return "unknown"


def apply(img, orig):
    """Patch an 8GP flash image (bytearray) in place from the 8G image `orig`; returns words written."""
    st = state(img)
    if st == "patched":
        code = _code(orig)
        if all(_w(img, CAVE + 4 * i) == w for i, w in enumerate(code)):
            return 0
        raise ValueError("testmenu: the cave holds something else")
    if st != "stock":
        raise ValueError("testmenu: the menu cases or the cave are not stock EXTREME PRO")
    # the original routines must be what we expect: the two menu targets start functions
    for t in CASES.values():
        if _w(orig, t) >> 16 != 0x27BD:              # addiu sp, sp, -N
            raise ValueError(f"testmenu: {t:08x} in the 8G image is not a function start")
    calls, data = _external(orig)
    for t in sorted(calls):
        if not _same(img, orig, t, 0x20):
            raise ValueError(f"testmenu: function {t:08x} differs between 8G and 8GP")
    for d in sorted(data):
        if not _same(img, orig, d, DATA_SPAN):
            raise ValueError(f"testmenu: data at {d:08x} differs between 8G and 8GP")
    code = _code(orig)
    assert CAVE + 4 * len(code) <= CAVE_END
    for i, w in enumerate(code):
        struct.pack_into("<I", img, off(CAVE + 4 * i), w)
    for a, t in CASES.items():
        struct.pack_into("<I", img, off(a), jal(t + DELTA))
    return len(code) + len(CASES)


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("image")
    a = sub.add_parser("apply")
    a.add_argument("inp")
    a.add_argument("out")
    a.add_argument("orig")
    args = p.parse_args()
    if args.cmd == "check":
        print(state(open(args.image, "rb").read()))
        return
    img = bytearray(open(args.inp, "rb").read())
    n = apply(img, open(args.orig, "rb").read())
    open(args.out, "wb").write(img)
    print(f"{n} words")


if __name__ == "__main__":
    sys.exit(main())
