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


def off(addr, e=None):
    """Onboard image offset of program address `addr` (5th's game program sits elsewhere: e["base"])."""
    return (e or {}).get("base", PROG) + addr - BASE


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


class Asm:
    """A few words of MIPS with forward labels (branches and `la`-style loads resolved at the end)."""

    def __init__(self, base):
        self.base, self.words, self.labels, self.fix = base, [], {}, []

    def at(self):
        return self.base + 4 * len(self.words)

    def label(self, name):
        self.labels[name] = self.at()

    def __call__(self, *ws):
        self.words += ws

    def br(self, op, rs, rt, name):
        self.fix.append((len(self.words), "br", op, rs, rt, name))
        self.words.append(0)

    def la_hi(self, rt, name):
        self.fix.append((len(self.words), "hi", rt, name))
        self.words.append(0)

    def lw_lo(self, rt, rs, name):
        self.fix.append((len(self.words), "lw", rt, rs, name))
        self.words.append(0)

    def done(self):
        for f in self.fix:
            i, kind = f[0], f[1]
            here = self.base + 4 * i
            if kind == "br":
                _, _, op, rs, rt, name = f
                self.words[i] = (beq if op == "beq" else bne)(rs, rt, here, self.labels[name])
            elif kind == "hi":
                self.words[i] = lui(f[2], hi(self.labels[f[3]]))
            else:
                self.words[i] = lw(f[2], lo(self.labels[f[4]]), f[3])
        return self.words


def judge_stub(a, e):
    """v1 = index + 1; MARVELOUS (type 10) if PERFECT (index 0) and |hit - note| <= 2 ticks."""
    a.label("judge")
    a(addu("v1", e["type_reg"], "zero") if e["type_reg"] else addiu("v1", "s0", 1), lw("a0", e["best_note_sp"], "sp"), NOP)
    a.br("bne", "s0", "zero", "store")
    a(NOP, lh("v0", 8, "a0"), lh("a0", 0xa, "a0"), NOP, subu("v0", "a0", "v0"), addiu("v0", "v0", 2),
      sltiu("v0", "v0", 5))
    a.br("beq", "v0", "zero", "store")
    a(NOP, addiu("v1", "zero", MARV_TYPE))
    a.label("store")
    a(sh("v1", e["type_off"], "s2"), j(e["judge_back"]), NOP)


def stubs_max2(a, e):
    """MAX2's drawer: type s1, width s5, height s3; its later width read is widths + t9."""
    judge_stub(a, e)
    a.label("draw")
    a(sll("a0", "s1", 2), addiu("v0", "zero", MARV_TYPE))
    a.br("bne", "s1", "v0", "dnorm")
    a(addiu("s3", "zero", 0xf))
    a.la_hi("v1", "width")
    a.lw_lo("s5", "v1", "width")
    a(lui("t9", 0), NOP, j(e["draw_back"]), NOP)
    a.label("dnorm")
    a(lui("v0", hi(e["widths"])), addiu("v1", "v0", lo(e["widths"])), addu("v1", "a0", "v1"),
      lw("s5", 0, "v1"), addu("t9", "a0", "zero"), j(e["draw_back"]), NOP)
    a.label("width")
    a(0)
    # t9 = width word - widths (fixed up in code(): it needs the label address)
    return [("draw_hook", "draw", NOP)]


def stubs_max(a, e):
    """MAX's drawer: type s5, width s7, height s4; the sprite's U/V/width are set again at submit
    (0x8004fb2c), where the MARVELOUS sprite gets its own spot (U, V) in gmob_25."""
    judge_stub(a, e)
    u, v, _ = e["sprite"]
    a.label("draw")
    a(sll("v0", "s5", 2), addiu("s4", "zero", 0xf), addiu("v1", "zero", MARV_TYPE))
    a.br("bne", "s5", "v1", "dnorm")
    a(NOP)
    a.la_hi("v1", "width")
    a.lw_lo("s7", "v1", "width")
    a(j(e["draw_back"]), NOP)
    a.label("dnorm")
    a(lui("v1", hi(e["widths"])), addiu("v1", "v1", lo(e["widths"])), addu("v0", "v0", "v1"),
      lw("s7", 0, "v0"), j(e["draw_back"]), NOP)
    # submit: replaces sll v0,s5,2 .. addiu a3,a3,-16 (v1 = widths, a2 = U, a3 = V of the texture)
    a.label("submit")
    a(lw("a0", 0x50, "sp"), addu("a1", "s6", "zero"), addiu("v0", "zero", MARV_TYPE))
    a.br("bne", "s5", "v0", "snorm")
    a(NOP)
    a.la_hi("v0", "width")
    a.lw_lo("v0", "v0", "width")
    a(addiu("a2", "a2", u), addiu("a3", "a3", v), sw("v0", 0x10, "sp"), j(e["submit_back"]), NOP)
    a.label("snorm")
    a(sll("v0", "s5", 2), addu("v0", "v0", "v1"), lw("v0", 0, "v0"), NOP, sw("v0", 0x10, "sp"),
      sll("v0", "s5", 4), addu("a3", "a3", "v0"), addiu("a3", "a3", -0x10), j(e["submit_back"]), NOP)
    a.label("width")
    a(0)
    return [("draw_hook", "draw", NOP), ("submit_hook", "submit", NOP)]


def sw(rt, o, rs): return _i(43, rs, rt, o)


def stubs_5th(a, e):
    """5th: as MAX, but the judge's index is s2 and the judged note record s4 (note time +8, hit time
    +0xa), the stock store after the hook keeps v0 (`sh v0,0xce(s1)`); drawer type s3, width s7,
    height s6 (18-pixel rows: V = type * 18 - 18)."""
    u, v, _ = e["sprite"]
    a.label("judge")
    a(addiu("v0", "s2", 1))
    a.br("bne", "s2", "zero", "jback")
    a(NOP, lh("v1", 8, "s4"), lh("a0", 0xa, "s4"), NOP, subu("v1", "a0", "v1"), addiu("v1", "v1", 2),
      sltiu("v1", "v1", 5))
    a.br("beq", "v1", "zero", "jback")
    a(NOP, addiu("v0", "zero", MARV_TYPE))
    a.label("jback")
    a(j(e["judge_back"]), NOP)
    a.label("draw")
    a(sll("v0", "s3", 2), addiu("s6", "zero", 0x11), addiu("v1", "zero", MARV_TYPE))
    a.br("bne", "s3", "v1", "dnorm")
    a(NOP)
    a.la_hi("v1", "width")
    a.lw_lo("s7", "v1", "width")
    a(j(e["draw_back"]), NOP)
    a.label("dnorm")
    a(lui("v1", hi(e["widths"])), addiu("v1", "v1", lo(e["widths"])), addu("v0", "v0", "v1"),
      lw("s7", 0, "v0"), j(e["draw_back"]), NOP)
    # submit: replaces sll v0,s3,2 .. addiu a3,a3,-0x12 (v1 = widths; a2/a3 = texture U/V)
    a.label("submit")
    a(lw("a0", 0x50, "sp"), lw("t0", 0x24, "sp"), addu("a1", "s5", "zero"), addiu("v0", "zero", MARV_TYPE))
    a.br("bne", "s3", "v0", "snorm")
    a(NOP)
    a.la_hi("v0", "width")
    a.lw_lo("v0", "v0", "width")
    a(addiu("a2", "a2", u), addiu("a3", "a3", v - 1), sw("v0", 0x10, "sp"), j(e["submit_back"]), NOP)
    a.label("snorm")
    a(sll("v0", "s3", 2), addu("v0", "v0", "v1"), lw("v0", 0, "v0"), NOP, sw("v0", 0x10, "sp"),
      sll("v0", "s3", 3), addu("v0", "v0", "s3"), sll("v0", "v0", 1), addu("a3", "a3", "v0"),
      addiu("a3", "a3", -0x12), j(e["submit_back"]), NOP)
    a.label("width")
    a(0)
    return [("draw_hook", "draw", NOP), ("submit_hook", "submit", NOP)]


# Per engine: hook addresses and the stock words there. Only engines listed here are supported.
ENGINES = {
    "max2": {
        "judge_hook": 0x800748fc, "judge_stock": (0xa64200d8, 0xa65400da),   # sh v0,0xd8(s2); sh s4,0xda(s2)
        "judge_keep": 0xa64200d8, "judge_back": 0x80074904, "type_off": 0xda, "type_reg": "s4",
        "draw_hook": 0x8004fab4, "draw_stock": (0x3c028001, 0x24433d1c),     # lui v0,0x8001; addiu v1,v0,0x3d1c
        "draw_back": 0x8004fad0,
        "widths": 0x80013d1c,
        "best_note_sp": 0xb8,                                                 # the judged note record (sp)
        "cave": 0x8001e494, "cave_size": 592,
        "sprite": (0, (MARV_TYPE - 1) * 16, 128),     # U, V, max width: EXTREME's own row 144 (empty in MAX2)
        "stubs": stubs_max2,
    },
    "max": {
        "judge_hook": 0x8007124c, "judge_stock": (0xa64200cc, 0x26020001),   # sh v0,0xcc(s2); addiu v0,s0,1
        "judge_keep": 0xa64200cc, "judge_back": 0x80071258, "type_off": 0xce, "type_reg": None,   # stock: addiu v0,s0,1
        "draw_hook": 0x8004f834, "draw_stock": (0x3c038001, 0x24633c8c),     # lui v1,0x8001; addiu v1,v1,0x3c8c
        "draw_back": 0x8004f84c,
        "submit_hook": 0x8004fb2c, "submit_stock": (0x00151080, 0x00431021),  # sll v0,s5,2; addu v0,v0,v1
        "submit_back": 0x8004fb50,
        "widths": 0x80013c8c,
        "best_note_sp": 0xac,
        "cave": 0x80021e88, "cave_size": 592,
        "sprite": (36, 50, 70),       # rows 144-239 hold the difficulty badges: the free 70x16 at (36,50)
        "stubs": stubs_max,
    },
    "5th": {
        # 5G's game program is at flash 0x60000 (PS-X EXE header there), so it sits at 0x60800.
        "base": 0x60800,
        "judge_hook": 0x80080534, "judge_stock": (0xa62200cc, 0x26420001),   # sh v0,0xcc(s1); addiu v0,s2,1
        "judge_keep": 0xa62200cc, "judge_back": 0x8008053c, "type_off": 0xce, "type_reg": None,
        "draw_hook": 0x8005b440, "draw_stock": (0x3c038001, 0x2463415c),     # lui v1,0x8001; addiu v1,v1,0x415c
        "draw_back": 0x8005b458,
        "submit_hook": 0x8005b6d4, "submit_stock": (0x00131080, 0x00431021),  # sll v0,s3,2; addu v0,v0,v1
        "submit_back": 0x8005b704,
        "widths": 0x8001415c,
        "best_note_sp": None,
        "cave": 0x8001ebd0, "cave_size": 592,     # the same unused recolour routine
        "sprite": (0, 219, 128),      # rows 215-239 of gmob_25 are empty (rows are 18 pixels)
        "stubs": stubs_5th,
    },
}


def _cave_stock_ok(img, e):
    """The cave must still be the stock routine (not ours, not someone else's patch)."""
    w = struct.unpack_from("<4I", img, off(e["cave"], e))
    return w[0] == 0x27bdfd78            # addiu sp,sp,-0x288: the recolour routine's prologue


def code(e, width):
    """(hooks [(hook key, stub address)], words at the cave)."""
    a = Asm(e["cave"])
    hooks = e["stubs"](a, e)
    words = a.done()
    words[-1] = width
    if e["stubs"] is stubs_max2:          # t9 = width word - widths, so `widths + t9` reads it
        i = (a.labels["draw"] - a.base) // 4 + 6
        assert words[i] == lui("t9", 0)
        d = a.labels["width"] - e["widths"]
        words[i], words[i + 1] = lui("t9", hi(d)), addiu("t9", "t9", lo(d))
    assert 4 * len(words) <= e["cave_size"]
    return [(k, a.labels[lab], d) for k, lab, d in hooks], a.labels["judge"], words


def _hooks(e):
    return [k[:-5] for k in e if k.endswith("_hook")]


def find_engine(img):
    for mix, e in ENGINES.items():
        names = _hooks(e)
        cur = {n: struct.unpack_from("<2I", img, off(e[n + "_hook"], e)) for n in names}
        if all(cur[n] == e[n + "_stock"] for n in names) and _cave_stock_ok(img, e):
            return mix, "stock"
        if all(cur[n][0] >> 26 == 2 and (((cur[n][0] & 0x3ffffff) << 2) | 0x80000000) - e["cave"] in
               range(e["cave_size"]) for n in names):
            return mix, "patched"
    return None, "unknown"


def apply(img, width):
    mix, st = find_engine(img)
    if st != "stock":
        raise ValueError(f"marvelous: no supported stock engine found ({st})")
    e = ENGINES[mix]
    hooks, judge, words = code(e, width)
    struct.pack_into(f"<{len(words)}I", img, off(e["cave"], e), *words)
    struct.pack_into("<2I", img, off(e["judge_hook"], e), j(judge), e["judge_keep"])
    for key, addr, delay in hooks:
        struct.pack_into("<2I", img, off(e[key], e), j(addr), delay)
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


def atlas(ws, mix, current=None):
    """(flash path, new TIM bytes, sprite width): the engine's gmob_25 with EXTREME's MARVELOUS!!
    sprite at the engine's spot (ENGINES[mix]["sprite"]), narrowed if the spot is smaller.
    `current` is the engine's gmob_25 TIM if a theme already changed it."""
    import tempfile
    import theme
    from PIL import Image
    u, v, maxw = ENGINES[mix]["sprite"]
    path, stock = _gmob(ws)
    _, ext = _gmob(_extreme_ws())
    eng = _rgba(current or stock)
    row = (MARV_TYPE - 1) * 16                       # EXTREME's MARVELOUS row
    marv = _rgba(ext).crop((0, row, 128, row + 16))
    xs = [x for x in range(128) for y in range(16) if marv.getpixel((x, y))[3]]
    width = (max(xs) + 2) & ~1
    marv = marv.crop((0, 0, width, 16))
    if width > maxw:
        marv = marv.resize((maxw, 16), Image.BOX)
        width = maxw
    if any(p[3] for p in eng.crop((u, v, u + width, v + 16)).getdata()):
        raise SystemExit(f"--marvelous: the MARVELOUS spot ({u},{v}) of this engine's gmob_25 isn't empty")
    eng.paste(marv, (u, v))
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
