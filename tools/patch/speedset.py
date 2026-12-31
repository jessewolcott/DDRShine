"""Select Option speed row with any set of up to 10 speeds, quarter steps included (EXTREME).

Stock EXTREME turns the option word's 5-bit speed code (bits 7-11, docs/mods.md) into the arrow
scroll factor with `factor = code ? code << 4 : 8` (1/32 units: code 2 = x1), in two places: the
note drawer (FUN_8004d404, at 0x8004d77c) and FUN_80052cd8, which the step judge uses to retire
notes that have scrolled off the top. Every code 0-31 is a valid speed there; only seven have a
menu entry, and steps of x0.5 are the finest the formula gives.

This patch:

1. Replaces `code ? code << 4 : 8` at both places with a lookup in a 32-entry halfword table, so
   a code can mean any factor. Codes 0-16 keep their stock factors (x0.25, x0.5, x1, x1.5 ... x8),
   so stock speeds, courses (TRICK's code 0) and saved option words behave as before. Codes no
   stock data uses (17-21) get the quarter speeds x1.25, x1.75, x0.75, x2.25, x2.75.
2. Moves Select Option's choice-to-code map (stock: six words at 0x800ec594, with x0.5 borrowed
   from the next table) to a new map of up to 10 words, and writes the speed row's names (the
   screen lists however many non-empty names the row holds; the font has every glyph).

Space: the two speed-step helpers for pad codes on Select Music (FUN_80097394, FUN_800973dc; 18
words each) are reached only for code-table actions -3/-4, which no entry in the stock code table
(0x800ebf48 / 0x800162d8) uses. Each keeps a 2-word body that returns the code unchanged
(`jr ra; move v0,a0`), so a call would still be harmless; the map goes in the rest of the first,
the factor table in the rest of the second.

The in-game speed label under the score and the stage-start option icons know only the seven
stock codes; a new speed shows no label there (the drawer itself is unaffected).

Real-hardware notes: plain MIPS-I, each lhu has its load-delay slot filled with a nop, no waits.
Every word is checked against the stock program before it is written; an image already patched by
speed.py (--speed-menu) is refused.

  python tools/patch/speedset.py check IMAGE
  python tools/patch/speedset.py apply IN OUT [--speeds x0.5,x1,x1.25,...]
"""
import argparse
import struct
import sys

BASE = 0x80010000
FILE0 = 0x80800                      # program address A is at 8GP offset FILE0 + (A - BASE)

# code -> (name, factor in 1/32 units)
SPEEDS = {
    "x0.25": (0, 8), "x0.5": (1, 16), "x0.75": (19, 24), "x1": (2, 32), "x1.25": (17, 40),
    "x1.5": (3, 48), "x1.75": (18, 56), "x2": (4, 64), "x2.25": (20, 72), "x2.5": (5, 80),
    "x2.75": (21, 88), "x3": (6, 96), "x3.5": (7, 112), "x4": (8, 128), "x4.5": (9, 144),
    "x5": (10, 160), "x5.5": (11, 176), "x6": (12, 192), "x6.5": (13, 208), "x7": (14, 224),
    "x7.5": (15, 240), "x8": (16, 256),
}
PRESETS = {
    "plus": ["x0.5", "x1", "x1.25", "x1.5", "x1.75", "x2", "x2.5", "x3", "x8"],
    "wide": ["x0.25", "x0.5", "x1", "x1.5", "x2", "x3", "x4", "x5", "x6", "x8"],
}
DEFAULT = "plus"

HELPER1, HELPER2 = 0x80097394, 0x800973DC     # dead speed-step helpers (18 words each)
MAP = HELPER1 + 8                              # 0x8009739c, room for 16 words
TABLE = HELPER2 + 8                            # 0x800973e4, exactly 32 halfwords
assert TABLE + 64 == 0x80097424
STUB = [0x03E00008, 0x00801021]                # jr ra ; move v0, a0
HI = 0x8009                                    # MAP and TABLE = (HI << 16) + a positive 16-bit offset


def _lo(a):
    lo = a - (HI << 16)
    assert 0 <= lo < 0x8000, hex(a)                # addiu/lhu/lw sign-extend their offset
    return lo


# (address, stock, patched)
WORDS = [
    # note drawer FUN_8004d404: lw v0,0x90(v1) at 0x8004d778 stays; sw v0,0x84(sp) at 0x8004d794 stays
    (0x8004D77C, 0x24030008, 0x3C030000 | HI),               # addiu v1,zero,8   -> lui v1,0x8009
    (0x8004D780, 0x000211C2, 0x00021182),                    # srl v0,v0,7       -> srl v0,v0,6
    (0x8004D784, 0x3042001F, 0x3042003E),                    # andi v0,v0,0x1f   -> andi v0,v0,0x3e (code*2)
    (0x8004D788, 0x10400003, 0x00621821),                    # beqz v0,+3        -> addu v1,v1,v0
    (0x8004D78C, 0xAFA30084, 0x94620000 | _lo(TABLE)),       # sw v1,0x84(sp)    -> lhu v0,table(v1)
    (0x8004D790, 0x00021100, 0x00000000),                    # sll v0,v0,4       -> nop (load delay)
    # FUN_80052cd8 (judge's scroll factor): lw v1,0x90(v0) at 0x80052d1c and jr ra/move v0,a0 stay
    (0x80052D20, 0x00000000, 0x3C020000 | HI),               # nop               -> lui v0,0x8009
    (0x80052D24, 0x000319C2, 0x00031982),                    # srl v1,v1,7       -> srl v1,v1,6
    (0x80052D28, 0x3062001F, 0x3063003E),                    # andi v0,v1,0x1f   -> andi v1,v1,0x3e
    (0x80052D2C, 0x10400002, 0x00621821),                    # beqz v0,+2        -> addu v1,v1,v0
    (0x80052D30, 0x24040008, 0x94640000 | _lo(TABLE)),       # addiu a0,zero,8   -> lhu a0,table(v1)
    (0x80052D34, 0x00022100, 0x00000000),                    # sll a0,v0,4       -> nop (load delay)
    # Select Option entry (FUN_8009c248): s6 = map, scanned for the current code
    (0x8009C68C, 0x3C02800F, 0x3C020000 | HI),               # lui v0,0x800f     -> lui v0,0x8009
    (0x8009C690, 0x2456C594, 0x24560000 | _lo(MAP)),         # addiu s6,v0,-0x3a6c -> addiu s6,v0,map
    (0x8009C6F8, 0x2E020006, None),                          # sltiu v0,s0,6     -> sltiu v0,s0,N
    # Select Option exit (FUN_8009d020): code = map[choice]; s0 is used only here
    (0x8009D03C, 0x2450C594, 0x3C100000 | HI),               # addiu s0,v0,-0x3a6c -> lui s0,0x8009
    (0x8009D0AC, 0x8C430000, 0x8C430000 | _lo(MAP)),         # lw v1,0(v0)       -> lw v1,map(v0)
]
# unchanged neighbours the rewrite relies on
KEEP = [(0x8004D778, 0x8C620090), (0x8004D794, 0xAFA20084), (0x80052D1C, 0x8C430090),
        (0x80052D38, 0x03E00008), (0x80052D3C, 0x00801021), (0x8009D0A8, 0x00501021)]
# the two helpers' first words in stock, to make sure the space is what we think
HELPER_STOCK = {HELPER1: [0x00003021, 0x00002821, 0x3C02800F, 0x2443BF98],
                HELPER2: [0x00003021, 0x24050005, 0x3C02800F, 0x2442BF98]}
HELPER_WORDS = 18
ROW = 0x800EBFB0 + 0x10               # speed row's names: ten 10-byte slots
SLOT, SLOTS = 10, 10
STOCK_NAMES = ["x1", "x1.5", "x2", "x3", "x5", "x8", "x0.5"]


def off(a):
    return FILE0 + (a - BASE)


def _w(img, a):
    return struct.unpack_from("<I", img, off(a))[0]


def _names(img):
    out = []
    for i in range(SLOTS):
        s = bytes(img[off(ROW) + i * SLOT: off(ROW) + (i + 1) * SLOT]).split(b"\0")[0]
        if s:
            out.append(s.decode("ascii", "replace"))
    return out


def parse(spec):
    """'plus' / 'wide' / 'x1,x1.25,...' -> list of names (validated)."""
    names = PRESETS[spec] if spec in PRESETS else [s.strip() for s in spec.split(",") if s.strip()]
    bad = [n for n in names if n not in SPEEDS]
    if bad:
        raise ValueError(f"unknown speeds {bad}; choose from {', '.join(SPEEDS)}")
    if len(set(names)) != len(names):
        raise ValueError("a speed is listed twice")
    if not 2 <= len(names) <= SLOTS:
        raise ValueError(f"give 2 to {SLOTS} speeds")
    if row_width(names) > ROW_WIDTH:
        raise ValueError(f"speed row too wide for the screen ({row_width(names)} > {ROW_WIDTH} px): "
                         f"use fewer or shorter names")
    if "x1" not in names:
        raise ValueError("the set must include x1 (the default speed)")
    return names


# Select Option draws the names left to right from x = 171 on a 640-pixel screen and doesn't wrap or
# clip: the stock-width row is about 460 pixels. Measured in MAME (x0.5 x1 x1.25 x1.5 x1.75 x2 x2.5
# x3 x5 filled 171..617 and a tenth name, x8, ran off the right edge): ~13 px per glyph, ~8 per '.',
# ~12 between names.
ROW_WIDTH = 462


def row_width(names):
    return sum(13 * len(n.replace(".", "")) + 8 * n.count(".") for n in names) + 12 * (len(names) - 1)


def table():
    t = [c << 4 if c else 8 for c in range(32)]
    for code, factor in SPEEDS.values():
        t[code] = factor
    return t


def check(img):
    """'stock', 'patched <names>' or 'unknown: <why>'."""
    ws = [_w(img, a) for a, _, _ in WORDS]
    if any(_w(img, a) != v for a, v in KEEP):
        return "unknown: neighbouring words differ"
    if ws == [s for _, s, _ in WORDS]:
        if any(_w(img, h + 4 * i) != v for h, vs in HELPER_STOCK.items() for i, v in enumerate(vs)):
            return "unknown: speed-step helpers differ"
        return "stock"
    n = _w(img, 0x8009C6F8)
    if (n & 0xFFFF0000) == 0x2E020000 and all(w == p for w, (_, _, p) in zip(ws, WORDS) if p is not None):
        return "patched " + ",".join(_names(img))
    return "unknown: words " + " ".join(f"{w:08x}" for w in ws)


def apply(img: bytearray, spec=DEFAULT):
    """Patch in place; returns the list of speed names on the row."""
    names = parse(spec)
    state = check(img)
    if state != "stock":
        raise ValueError(f"speedset: program is {state} (not combinable with --speed-menu)")
    if _names(img) != STOCK_NAMES:
        raise ValueError(f"speedset: speed row names are {_names(img)}")
    old = img[off(ROW):off(ROW) + SLOT * SLOTS]
    if any(b for i, b in enumerate(old) if i % SLOT >= 6):
        raise ValueError("speedset: unexpected data in the speed row's name slots")
    for a, stock, new in WORDS:
        assert _w(img, a) == stock
        struct.pack_into("<I", img, off(a), new if new is not None else (0x2E020000 | len(names)))
    # helpers: 2-word stub + data
    for h in (HELPER1, HELPER2):
        struct.pack_into("<2I", img, off(h), *STUB)
        struct.pack_into(f"<{HELPER_WORDS - 2}I", img, off(h + 8), *([0] * (HELPER_WORDS - 2)))
    struct.pack_into(f"<{len(names)}I", img, off(MAP), *[SPEEDS[n][0] for n in names])
    struct.pack_into("<32H", img, off(TABLE), *table())
    row = bytearray(SLOT * SLOTS)
    for i, n in enumerate(names):
        row[i * SLOT:i * SLOT + len(n)] = n.encode("ascii")
    img[off(ROW):off(ROW) + SLOT * SLOTS] = row
    assert check(img).startswith("patched"), check(img)
    return names


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check"); c.add_argument("image")
    a = sub.add_parser("apply"); a.add_argument("src"); a.add_argument("dst")
    a.add_argument("--speeds", default=DEFAULT, help="preset (plus, wide) or comma list")
    args = p.parse_args()
    if args.cmd == "check":
        print(check(bytearray(open(args.image, "rb").read())))
    else:
        img = bytearray(open(args.src, "rb").read())
        names = apply(img, args.speeds)
        open(args.dst, "wb").write(img)
        print(f"speed row: {' '.join(names)} (checksums not regenerated; use build --speeds)")


if __name__ == "__main__":
    sys.exit(main())
