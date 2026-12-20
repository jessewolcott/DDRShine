"""MARVELOUS judgments on engines that predate them (build --marvelous).

EXTREME judges a step into MARVELOUS, PERFECT, GREAT, GOOD or BOO from two window tables (early
and late, in 1/120 s ticks: MARVELOUS -2..+2, PERFECT -4..+4, ...). MAX2 has the same judge
without the first tier: its tables at 0x800155dc / 0x800155f4 start at PERFECT (-4..+4), and it
stores the judgment to show as `index + 1` in the player's word at +0xda (1 PERFECT .. 4 BOO,
5 MISS, 6-8 the freeze-arrow O.K./N.G./FreeZe). The judgment sprite is row `(type - 1) * 16` of
gpct/dance/gmob_25, `width[type]` pixels wide (table 0x80013d1c).

This patch adds MARVELOUS as a display judgment, the way EXTREME shows it:

* judge: a PERFECT step hit within -2..+2 ticks of its note (EXTREME's MARVELOUS window) is shown
  as type 10 instead of 1. Score, combo, life and the results counts stay PERFECT's (it is still
  counted as a PERFECT), as in EXTREME's own normal play before the PRO patch.
* draw: type 10 uses row 144 of gmob_25, EXTREME's MARVELOUS row, and that sprite's width; it
  animates with the plain (GOOD-style) pop.
* texture: EXTREME's MARVELOUS!! sprite (from the EXTREME workspace) is copied into the empty
  row 144 of the engine's gmob_25.

The code goes in a 592-byte routine nothing reaches (the same VRAM recolour routine artcd.py uses
in EXTREME). Every word changed is checked against the stock image first.

    python tools/patch/marvelous.py check <onboard image>
"""
import os
import struct
import sys

BASE = 0x80010000
PROG = 0x80800                       # onboard image offset of BASE


def off(addr):
    return PROG + addr - BASE


# ---------------------------------------------------------------- MIPS encoding
R = {n: i for i, n in enumerate("zero at v0 v1 a0 a1 a2 a3 t0 t1 t2 t3 t4 t5 t6 t7 "
                                    "s0 s1 s2 s3 s4 s5 s6 s7 t8 t9 k0 k1 gp sp fp ra".split())}


def _i(op, rs, rt, imm):
    return (op << 26) | (R[rs] << 21) | (R[rt] << 16) | (imm & 0xffff)


def _r(rs, rt, rd, sh, fn):
    return (R[rs] << 21) | (R[rt] << 16) | (R[rd] << 11) | (sh << 6) | fn


def addiu(rt, rs, imm): return _i(9, rs, rt, imm)
def ori(rt, rs, imm): return _i(13, rs, rt, imm)
def sltiu(rt, rs, imm): return _i(11, rs, rt, imm)
def lui(rt, imm): return _i(15, "zero", rt, imm)
def lw(rt, o, rs): return _i(35, rs, rt, o)
def lh(rt, o, rs): return _i(33, rs, rt, o)
def sh(rt, o, rs): return _i(41, rs, rt, o)
def addu(rd, rs, rt): return _r(rs, rt, rd, 0, 0x21)
def subu(rd, rs, rt): return _r(rs, rt, rd, 0, 0x23)
def sll(rd, rt, s): return _r("zero", rt, rd, s, 0)
def j(target): return (2 << 26) | ((target >> 2) & 0x3ffffff)
NOP = 0


def beq(rs, rt, here, target): return _i(4, rs, rt, (target - here - 4) >> 2)
def bne(rs, rt, here, target): return _i(5, rs, rt, (target - here - 4) >> 2)


def hi(a): return ((a + 0x8000) >> 16) & 0xffff
def lo(a): return a & 0xffff


MARV_TYPE = 10
MARV_ROW = (MARV_TYPE - 1) * 16      # 144, EXTREME's MARVELOUS row in gmob_25

# Per engine: hook addresses and the stock words there. Only engines listed here are supported.
ENGINES = {
    "max2": {
        "judge_hook": 0x800748fc, "judge_stock": (0xa64200d8, 0xa65400da),   # sh v0,0xd8(s2); sh s4,0xda(s2)
        "judge_back": 0x80074904,
        "draw_hook": 0x8004fab4, "draw_stock": (0x3c028001, 0x24433d1c),     # lui v0,0x8001; addiu v1,v0,0x3d1c
        "draw_back": 0x8004fad0,
        "widths": 0x80013d1c,
        "best_note_sp": 0xb8,                                                 # the judged note record (sp)
        "cave": 0x8001e494, "cave_size": 592,
    },
}


def _cave_stock_ok(img, e):
    """The cave must still be the stock routine (not ours, not someone else's patch)."""
    w = struct.unpack_from("<4I", img, off(e["cave"]))
    return w[0] >> 16 == 0x27bd          # addiu sp,sp,-N: the routine's prologue


def code(e, width):
    """The two stubs and the MARVELOUS width word, placed at the cave."""
    c = e["cave"]
    words = []
    at = lambda: c + 4 * len(words)        # noqa: E731

    # --- judge stub: v1 = s4 (index + 1); MARVELOUS if PERFECT and |hit - note| <= 2
    judge = at()
    store = judge + 4 * 14
    words += [
        addu("v1", "s4", "zero"),
        lw("a0", e["best_note_sp"], "sp"),
        NOP,
    ]
    words += [bne("s0", "zero", at(), store), NOP]
    words += [
        lh("v0", 8, "a0"),                 # note time
        lh("a0", 0xa, "a0"),               # hit time (stored by the judge just before)
        NOP,
        subu("v0", "a0", "v0"),
        addiu("v0", "v0", 2),
        sltiu("v0", "v0", 5),              # -2..+2
    ]
    words += [beq("v0", "zero", at(), store), NOP]
    assert at() == store - 4
    words += [addiu("v1", "zero", MARV_TYPE)]
    assert at() == store
    words += [sh("v1", 0xda, "s2"), j(e["judge_back"]), NOP]

    # --- draw stub (replaces the default path's width lookup): s5 = width, s3 = 15, t9 = offset
    draw = at()
    wword = None
    norm = draw + 4 * 11
    words += [
        sll("a0", "s1", 2),
        addiu("v0", "zero", MARV_TYPE),
    ]
    words += [bne("s1", "v0", at(), norm), addiu("s3", "zero", 0xf)]
    # marvelous: width from our word; t9 = (our word - width table) so the later width read
    # (width table + t9) finds the same word
    wpos = len(words) + 14
    waddr = c + 4 * wpos
    words += [
        lui("v1", hi(waddr)),
        addiu("v1", "v1", lo(waddr)),
        lw("s5", 0, "v1"),
        lui("t9", hi(waddr - e["widths"])),
        addiu("t9", "t9", lo(waddr - e["widths"])),
        j(e["draw_back"]),
        NOP,
    ]
    assert at() == norm
    words += [
        lui("v0", hi(e["widths"])),
        addiu("v1", "v0", lo(e["widths"])),
        addu("v1", "a0", "v1"),
        lw("s5", 0, "v1"),
        addu("t9", "a0", "zero"),
        j(e["draw_back"]),
        NOP,
    ]
    # width word: placed after the norm block
    wpos_real = len(words)
    if wpos_real != wpos:
        # rebuild with the right offset (the layout is fixed; keep it simple)
        raise AssertionError(f"width word at {wpos_real}, expected {wpos}")
    words.append(width)
    assert 4 * len(words) <= e["cave_size"]
    return judge, draw, words


def find_engine(img):
    for mix, e in ENGINES.items():
        jw = struct.unpack_from("<2I", img, off(e["judge_hook"]))
        dw = struct.unpack_from("<2I", img, off(e["draw_hook"]))
        if jw == e["judge_stock"] and dw == e["draw_stock"] and _cave_stock_ok(img, e):
            return mix, "stock"
        if jw[0] == j(e["cave"]) and dw[0] >> 26 == 2:
            return mix, "patched"
    return None, "unknown"


def apply(img, width):
    mix, st = find_engine(img)
    if st != "stock":
        raise ValueError(f"marvelous: no supported stock engine found ({st})")
    e = ENGINES[mix]
    judge, draw, words = code(e, width)
    struct.pack_into(f"<{len(words)}I", img, off(e["cave"]), *words)
    struct.pack_into("<2I", img, off(e["judge_hook"]), j(judge), sh("v0", 0xd8, "s2"))
    struct.pack_into("<2I", img, off(e["draw_hook"]), j(draw), NOP)
    return mix


# ---------------------------------------------------------------- the texture
def _extreme_ws():
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "mixes"))
    import mixprofile
    for p in (os.path.join(mixprofile.SOURCE, "workspace"), os.path.join(mixprofile.SOURCE, "refs", "ws-extreme")):
        if os.path.isfile(os.path.join(p, "manifest.json")):
            return p
    raise SystemExit("--marvelous needs an EXTREME workspace (for its MARVELOUS!! sprite): run "
                     "`ddrshine.py extract` first")


def _gmob(ws):
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
    import theme
    tx = next(t for t in theme.textures(ws) if t["name"] == "gpct/dance/gmob_25")
    return tx["entry"]["path"], open(os.path.join(ws, "files", tx["entry"]["path"]), "rb").read()


def _rgba(tim):
    import theme
    from PIL import Image
    t = theme.parse_tim(tim)
    pal = theme.palettes(t)[0]
    im = Image.new("RGBA", (t["width"], t["h"]))
    im.putdata([theme.to_rgba(pal[i]) for i in theme.indices(t)])
    return im


def atlas(ws, current=None):
    """(flash path, new TIM bytes, sprite width): the engine's gmob_25 with EXTREME's MARVELOUS!!
    row copied into row 144. `current` is the engine's gmob_25 TIM if a theme already changed it."""
    import tempfile
    import theme
    path, stock = _gmob(ws)
    _, ext = _gmob(_extreme_ws())
    eng = _rgba(current or stock)
    marv = _rgba(ext).crop((0, MARV_ROW, 128, MARV_ROW + 16))
    if any(p[3] for p in eng.crop((0, MARV_ROW, 128, MARV_ROW + 16)).getdata()):
        raise SystemExit("--marvelous: row 144 of this engine's gmob_25 isn't empty")
    xs = [x for x in range(128) for y in range(16) if marv.getpixel((x, y))[3]]
    width = (max(xs) + 2) & ~1
    eng.paste(marv, (0, MARV_ROW))
    fd, png = tempfile.mkstemp(suffix=".png")
    os.close(fd)
    try:
        eng.save(png)
        try:
            data = theme.encode(png, current or stock)
        except theme.ThemeError:
            theme.fit(png, current or stock)
            data = theme.encode(png, current or stock)
    finally:
        os.remove(png)
    return path, data, width


def main(argv):
    if len(argv) != 2 or argv[0] != "check":
        raise SystemExit(__doc__)
    img = open(argv[1], "rb").read()
    mix, st = find_engine(img)
    print(f"{mix or '-'}: {st}")


if __name__ == "__main__":
    main(sys.argv[1:])
