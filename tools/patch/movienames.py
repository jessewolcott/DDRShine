"""More background-movie names for the EXTREME PRO program (onboard image 8GP). See docs/movies.md.

The stock program knows a fixed list of 353 clip names (MOV/<NAME>.SBS). At boot, FUN_80073c04
walks a list of pointers to six-letter strings (0x800eb960, 353 pointers + one to an empty
string; the strings are 8-byte slots at 0x800148c0..0x800153c8), looks each name up on the CD and
fills a RAM table at 0x801afbf8: 12-byte entries {u32 packed name, u32 lba, u32 size}, room for
0x162 = 354, immediately followed by the clip cache slots (0x801b0c98). A song's chart names its
clips; song setup (FUN_80067d88) resolves each name with FUN_80073e84, a linear search of that
table (an unknown name gets entry 0's clip). The packed name is 5 bits per letter, a = 0, FIRST
letter in the HIGH bits (the chart's chunk 5 packs them the other way round).

This patch:

  1. Replaces the name list with packed u32 names (the RAM table's key form) in the space the
     strings and pointers used: 706 words at 0x800148c0 and 354 at 0x800eb960 (1,060 in all; a
     zero word ends the list). Nothing else in the program refers to either area (whole-program
     scan for data words and lui/addiu pairs).
  2. Rewrites FUN_80073c04 (0x80073c04..0x80073e84, 160 words; no caller jumps into its middle)
     as a loader for that list. For each name it builds "/MOV/" + NAME + ".SBS" from the same
     strings as the stock code (0x800153c8 "/MOV/", 0x800153d0 ".SBS", so tools/patch/cdfolders.py
     still renames the folder), calls the CD lookup FUN_800d1dcc, stores {name, lba, size}, calls
     FUN_8002a9f0 as the stock loop does, and prints "[%s] not found." for a missing file. Entries
     past the last are zeroed.
  3. Moves the RAM table to 0x801fd000..0x801fffd0 (1,020 entries). 0x801fd000-0x80210000 holds
     boot leftovers (docs/song-cap.md "Free RAM"), except two 24-byte records at 0x801fffd0 and
     0x801fffe8 that the program does use (Ghidra: DAT_801fffd0, DAT_801fffe8; MAME: written during
     a second stage). The file-table patch's CD directory buffer starts at 0x80200000.
  4. Points the lookup FUN_80073e84 and the (uncalled) name-of-entry routine FUN_800746c0 at the
     new table, with the entry bound 0x162 raised to 1,020. Each changed word is checked against
     its stock value first.

    python tools/patch/movienames.py check <8GP image>
    python tools/patch/movienames.py names <8GP image>          # the list the program loads
    python tools/patch/movienames.py apply <in 8GP> <out 8GP> NAME...   (checksums not regenerated)
"""
import struct
import sys

BASE = 0x80010000
FILE0 = 0x80800                        # program address A is at 8GP offset FILE0 + (A - BASE)

STOCK_PTRS = 0x800EB960                # 354 pointers (353 names + an empty string)
STOCK_COUNT = 353
SEG_A = (0x800148C0, 0x800153C8)       # the old 8-byte string slots: 706 words
SEG_B = (0x800EB960, 0x800EBEE8)       # the old pointer list: 354 words
LIST_WORDS = (SEG_A[1] - SEG_A[0] + SEG_B[1] - SEG_B[0]) // 4
OLD_TABLE, OLD_MAX = 0x801AFBF8, 0x162
TABLE = 0x801FD000
TABLE_END = 0x801FFFD0                # DAT_801fffd0 / DAT_801fffe8 follow: in use
MAX_NAMES = (TABLE_END - TABLE) // 12           # 1,020 entries
CAPACITY = min(LIST_WORDS, MAX_NAMES)

LOADER = 0x80073C04
LOADER_END = 0x80073E84                # FUN_80073e84 starts here
STRCAT, CDFIND, TICK, PRINTF = 0x8001C4FC, 0x800D1DCC, 0x8002A9F0, 0x80017DD4
MOV_STR, SBS_STR, NOTFOUND_STR = 0x800153C8, 0x800153D0, 0x800153D8

R = {n: i for i, n in enumerate("zero at v0 v1 a0 a1 a2 a3 t0 t1 t2 t3 t4 t5 t6 t7 "
                                "s0 s1 s2 s3 s4 s5 s6 s7 t8 t9 k0 k1 gp sp fp ra".split())}


def off(a):
    return FILE0 + (a - BASE)


def hi(a):
    return ((a + 0x8000) >> 16) & 0xFFFF


def lo(a):
    return a & 0xFFFF


def _i(op, rs, rt, imm):
    return (op << 26) | (R[rs] << 21) | (R[rt] << 16) | (imm & 0xFFFF)


def _r(rs, rt, rd, sh, fn):
    return (R[rs] << 21) | (R[rt] << 16) | (R[rd] << 11) | (sh << 6) | fn


# lookup FUN_80073e84 and name-of-entry FUN_800746c0: (address, stock word, new word)
SITES = [
    (0x80073EEC, 0x3C02801B, _i(15, "zero", "v0", hi(TABLE))),        # lui  v0, table
    (0x80073EF4, 0x2444FBF8, _i(9, "v0", "a0", lo(TABLE))),          # addiu a0, v0, table
    (0x80073EFC, 0x2C620162, _i(11, "v1", "v0", MAX_NAMES)),         # sltiu v0, v1, MAX
    (0x80073F04, 0x24020162, _i(9, "zero", "v0", MAX_NAMES)),        # addiu v0, zero, MAX
    (0x80073F2C, 0x24020162, _i(9, "zero", "v0", MAX_NAMES)),
    (0x80073F34, 0x3C05801B, _i(15, "zero", "a1", hi(TABLE))),       # lui  a1, table
    (0x80073F3C, 0x24A5FBF8, _i(9, "a1", "a1", lo(TABLE))),          # addiu a1, a1, table
    (0x800746C4, 0x3C02801B, _i(15, "zero", "v0", hi(TABLE))),
    (0x800746C8, 0x2442FBF8, _i(9, "v0", "v0", lo(TABLE))),
    (0x800746F0, 0x2CC20162, _i(11, "a2", "v0", MAX_NAMES)),
]
STOCK_LOADER_HEAD = (0x3C04800F, 0x8C82B960, 0x27BDFF80, 0xAFB10064)


class Asm:
    def __init__(self, base):
        self.base, self.words, self.labels, self.fix = base, [], {}, []

    def pc(self):
        return self.base + 4 * len(self.words)

    def label(self, n):
        self.labels[n] = self.pc()

    def w(self, *ws):
        self.words += ws

    def br(self, op, rs, rt, name):          # beq 4, bne 5, bgez (op 1, rt=1)
        self.fix.append((len(self.words), name))
        self.words.append(_i(op, rs, rt, 0) if op != 1 else (1 << 26) | (R[rs] << 21) | (1 << 16))

    def j(self, name):
        self.fix.append((len(self.words), ("j", name)))
        self.words.append(2 << 26)

    def done(self):
        for k, name in self.fix:
            here = self.base + 4 * k
            if isinstance(name, tuple):
                self.words[k] |= (self.labels[name[1]] >> 2) & 0x3FFFFFF
            else:
                self.words[k] |= ((self.labels[name] - here - 4) >> 2) & 0xFFFF
        return self.words


def loader_words():
    nop = 0
    addiu = lambda rt, rs, imm: _i(9, rs, rt, imm)          # noqa: E731
    lui = lambda rt, imm: _i(15, "zero", rt, imm)           # noqa: E731
    sw = lambda rt, o, rs: _i(43, rs, rt, o)                # noqa: E731
    lw = lambda rt, o, rs: _i(35, rs, rt, o)                # noqa: E731
    jal = lambda t: (3 << 26) | ((t >> 2) & 0x3FFFFFF)      # noqa: E731
    a = Asm(LOADER)
    a.w(addiu("sp", "sp", -0x40), sw("ra", 0x3C, "sp"), sw("s0", 0x28, "sp"), sw("s1", 0x2C, "sp"),
        sw("s2", 0x30, "sp"), sw("s3", 0x34, "sp"), sw("s4", 0x38, "sp"),
        lui("s0", hi(TABLE)), addiu("s0", "s0", lo(TABLE)),            # s0: next table entry
        _r("zero", "zero", "s1", 0, 0x21),                                # s1: entries stored
        lui("s2", hi(SEG_A[0])), addiu("s2", "s2", lo(SEG_A[0])),      # s2: list word
        lui("s3", hi(SEG_A[1])), addiu("s3", "s3", lo(SEG_A[1])),      # s3: segment end
        _r("zero", "zero", "s4", 0, 0x21))                                # s4: segment 0 or 1
    a.label("loop")
    a.br(4, "s2", "s3", "segend")
    a.w(nop, lw("t0", 0, "s2"), nop)
    a.br(4, "t0", "zero", "fill")
    a.w(nop,
        lui("t1", hi(MOV_STR)), lw("t2", lo(MOV_STR), "t1"), _i(37, "t1", "t3", lo(MOV_STR) + 4),  # lhu
        sw("t2", 0x10, "sp"), _i(41, "sp", "t3", 0x14),                  # "/MOV/" at sp+0x10 (sh)
        addiu("t3", "zero", 25), addiu("t4", "sp", 0x15))
    a.label("chr")                                                        # 6 letters, first = high bits
    a.w(_r("t3", "t0", "t5", 0, 0x06),                                    # srlv t5, t0, t3
        _i(12, "t5", "t5", 0x1F), addiu("t5", "t5", 0x41), _i(40, "t4", "t5", 0),   # andi; +'A'; sb
        addiu("t3", "t3", -5))
    a.br(1, "t3", None, "chr")
    a.w(addiu("t4", "t4", 1),
        _i(40, "sp", "zero", 0x1B),                                       # sb zero, 0x1b(sp)
        addiu("a0", "sp", 0x10), lui("a1", hi(SBS_STR)), jal(STRCAT), addiu("a1", "a1", lo(SBS_STR)),
        addiu("a0", "sp", 0x20), jal(CDFIND), addiu("a1", "sp", 0x10))
    a.br(5, "v0", "zero", "nf")
    a.w(nop, lw("t0", 0, "s2"), lw("t1", 0x20, "sp"), lw("t2", 0x24, "sp"),
        sw("t0", 0, "s0"), sw("t1", 4, "s0"), sw("t2", 8, "s0"), addiu("s0", "s0", 12),
        jal(TICK), addiu("s1", "s1", 1))
    a.j("next")
    a.w(nop)
    a.label("nf")
    a.w(lui("a0", hi(NOTFOUND_STR)), addiu("a0", "a0", lo(NOTFOUND_STR)), jal(PRINTF), addiu("a1", "sp", 0x10))
    a.label("next")
    a.j("loop")
    a.w(addiu("s2", "s2", 4))
    a.label("segend")
    a.br(5, "s4", "zero", "fill")
    a.w(nop, addiu("s4", "zero", 1),
        lui("s2", hi(SEG_B[0])), addiu("s2", "s2", lo(SEG_B[0])),
        lui("s3", hi(SEG_B[1])), addiu("s3", "s3", lo(SEG_B[1])))
    a.j("loop")
    a.w(nop)
    a.label("fill")                                                       # zero the unused entries
    a.w(_i(11, "s1", "t0", MAX_NAMES))
    a.br(4, "t0", "zero", "ret")
    a.w(nop, sw("zero", 0, "s0"), sw("zero", 4, "s0"), sw("zero", 8, "s0"), addiu("s1", "s1", 1))
    a.j("fill")
    a.w(addiu("s0", "s0", 12))
    a.label("ret")
    a.w(lw("ra", 0x3C, "sp"), lw("s0", 0x28, "sp"), lw("s1", 0x2C, "sp"), lw("s2", 0x30, "sp"),
        lw("s3", 0x34, "sp"), lw("s4", 0x38, "sp"), _r("zero", "zero", "v0", 0, 0x21),
        0x03E00008, addiu("sp", "sp", 0x40))                              # jr ra; delay: pop
    words = a.done()
    assert 4 * len(words) <= LOADER_END - LOADER, len(words)
    return words + [0] * ((LOADER_END - LOADER) // 4 - len(words))


def pack(name: str) -> int:
    """RAM-table key: first letter in the high bits (not the chart's order; see sbs.pack_name)."""
    name = name.lower()
    if len(name) != 6 or not name.isalpha() or not name.isascii():
        raise ValueError(f"movie clip names are 6 letters a-z, not {name!r}")
    v = 0
    for ch in name:
        v = v * 32 + ord(ch) - 97
    return v


def unpack(v: int) -> str:
    return "".join(chr(97 + (v >> (25 - 5 * k) & 31)) for k in range(6))


def _word(img, a):
    return struct.unpack_from("<I", img, off(a))[0]


def state(img) -> str:
    """'stock', 'patched' or 'unknown'."""
    if bytes(img[0x80000:0x80008]) != b"PS-X EXE":
        return "unknown"
    head = tuple(_word(img, LOADER + 4 * k) for k in range(4))
    sites = [_word(img, a) for a, _, _ in SITES]
    if head == STOCK_LOADER_HEAD and sites == [s for _, s, _ in SITES]:
        return "stock"
    if list(head) == loader_words()[:4] and sites == [n for _, _, n in SITES]:
        return "patched"
    return "unknown"


def names(img) -> list:
    """The clip names the program loads at boot, in order."""
    st = state(img)
    if st == "stock":
        out = []
        for k in range(STOCK_COUNT + 1):
            p = _word(img, STOCK_PTRS + 4 * k)
            s = bytes(img[off(p):off(p) + 6])
            if not s[:1].strip(b"\0"):
                break
            out.append(s.decode("ascii").lower())
        return out
    if st == "patched":
        out = []
        for a0, a1 in (SEG_A, SEG_B):
            for a in range(a0, a1, 4):
                v = _word(img, a)
                if v == 0:
                    return out
                out.append(unpack(v))
        return out
    raise ValueError("movienames: not a stock or patched EXTREME PRO program")


def apply(img: bytearray, extra) -> list:
    """Give the program the stock names plus `extra` (names it hasn't got are appended, in order).
    Returns the full list. The stock list comes first, so entry 0 (the fallback clip) is unchanged."""
    current = names(img)
    if state(img) == "patched":
        current = current[:STOCK_COUNT]          # re-applying: start again from the stock names
    full = list(current)
    seen = set(full)
    for n in extra:
        n = n.lower()
        pack(n)
        if n not in seen:
            seen.add(n)
            full.append(n)
    if len(full) > CAPACITY:
        raise ValueError(f"movienames: {len(full)} clip names; the patch holds {CAPACITY}")
    words = [pack(n) for n in full] + [0] * (LIST_WORDS - len(full))
    na = (SEG_A[1] - SEG_A[0]) // 4
    struct.pack_into(f"<{na}I", img, off(SEG_A[0]), *words[:na])
    struct.pack_into(f"<{len(words) - na}I", img, off(SEG_B[0]), *words[na:])
    lw = loader_words()
    struct.pack_into(f"<{len(lw)}I", img, off(LOADER), *lw)
    for a, stock, new in SITES:
        w = _word(img, a)
        if w not in (stock, new):
            raise ValueError(f"movienames: unexpected word {w:#010x} at {a:#x}")
        struct.pack_into("<I", img, off(a), new)
    return full


def main(argv):
    if len(argv) >= 2 and argv[0] == "check":
        img = open(argv[1], "rb").read()
        st = state(img)
        print(st, f"({len(names(img))} names)" if st != "unknown" else "")
    elif len(argv) >= 2 and argv[0] == "names":
        print(" ".join(names(open(argv[1], "rb").read())))
    elif len(argv) >= 3 and argv[0] == "apply":
        img = bytearray(open(argv[1], "rb").read())
        full = apply(img, argv[3:])
        open(argv[2], "wb").write(img)
        print(f"{len(full)} names ({len(full) - STOCK_COUNT} added)")
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
