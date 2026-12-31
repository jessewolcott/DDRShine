"""Song-id capacity patch for the DDRMAX2 7thMIX game program: more than 119 wheel songs.

The stock MAX2 program sizes everything indexed by song id for ids 0..119 (0x78 slots): the
id -> record table, the per-id status bytes, seven arrays inside the song-select object, the
song list of scene 0x17, and every "is this a wheel song" test (value < 0x78). Ids 120..138
are the Nonstop/Oni-only versions (stil3, sprs3 ...): the loader leaves them out of the id
table and two course checks treat id >= 0x78 as "course-only". This patch, for NID id slots
(ids 0..NID-1, songs 1..NID-1), with 121 <= NID <= 180:

  * raises every song-id bound 0x78 -> NID (0x77 -> NID-1),
  * moves the id table, the status bytes and the mp3 table to free RAM (0x802d0000..),
  * moves the song-select object (0x2604 bytes at 0x80110aa0) to W = 0x802d0000 and gives its
    per-id arrays NID-sized room past its old end (only immediate offsets change),
  * moves the song list's count from +0x1f0 to past NID + 1 pointers,
  * raises the mp3 table's copy limit from 320 to MP3_CAP entries,
  * moves the RAM copy of the flash file table (16 KB at 0x801393d0, 1,024 entries) to FTAB
    and reads 2,048 entries. Each added song adds 5 flash files to the stock 829, so the stock
    table is full at 155 songs; past that the files whose hashes sort last (Select Music's
    gpct/select/mslta_25.cmt among them) are not found, the loader reads garbage with "encrypted"
    flags and overwrites RAM from 0x801213d0 up, and the game crashes into the BIOS on the
    "Go for it!" screen.

The library renumbers the Nonstop/Oni-only records to ids NID..NID+18 (still >= NID, so they
stay out of the wheel and keep their course-only meaning); NID + 19 <= 199 (ROULETTE) is why
NID stops at 180. Display values 199 (ROULETTE), 200+k (group header k) and 0xff (filler) do
not move: they are all >= NID.

Memory cards are not widened: card saves stay limited to ids 1..119 (FUN_800a4508) and save
slots 0..119; songs with ids >= 120 get save_index 0xffff, like the Nonstop/Oni-only records.

Every patched word is listed below with its stock value and asserted before it is changed.
See docs/mix-max2.md ("Raising the song cap") for the evidence per site.

Usage:
  python tools/patch/max2_idcap.py layout --songs N          # memory layout for N songs
  python tools/patch/max2_idcap.py check  IMAGE              # stock / patched (NID) / unknown
  python tools/patch/max2_idcap.py apply  IN OUT --songs N [--card 7C]
"""
import argparse
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))

EXE_OFFSET = 0x80000          # PS-X EXE header in IN/7G
TEXT_OFFSET = EXE_OFFSET + 0x800
TEXT_ADDR = 0x80010000
TEXT_SIZE = 0xD5800

OP_SPECIAL, OP_LUI, OP_ADDIU, OP_SLTI, OP_SLTIU, OP_ORI = 0, 0x0F, 0x09, 0x0A, 0x0B, 0x0D
MEM_OPS = (0x20, 0x21, 0x23, 0x24, 0x25, 0x28, 0x29, 0x2B)
R_A0 = 4

OLD_NID = 0x78
NID_MIN, NID_MAX = OLD_NID + 1, 180
EXTRAS = 19                   # Nonstop/Oni-only records (stock ids 120..138)
GAME = 0x800E68D8             # game state; stock status bytes at GAME + 0x284f0
W_OLD_SIZE = 0x2604
TAIL = 0x2608                 # per-id arrays start past the old object
# free RAM: no static references, all zero in a MAME attract -> select -> play -> results run
FREE = (0x802D0000, 0x802F0000)
W = 0x802D0000                # new home of the song-select object (stock 0x80110aa0)
IDTAB = 0x802D8000            # id -> record pointers (stock 0x801aa758, 120 entries)
STATUS = 0x802D8400           # per-id status bytes, 256 (Nonstop ids write status[id] too)
MP3 = 0x802D8800              # mp3 table (stock 0x801b76f8, 320 entries)
MP3_OLD, MP3_OLD_CAP, MP3_CAP = 0x801B76F8, 0x140, 640
IDTAB_OLD = 0x801AA758
SL_OLD_SIZE, SL_OLD_COUNT = 0x1F4, 0x1F0
# flash file table (FUN_8002ab3c loads 8 sectors from onboard sector 0x1fc8 and counts up to 0x400
# entries; FUN_8002a660 binary-searches it). 2,048 entries end at onboard 0xFEC000, below the
# checksum spare bytes (0xFEF000) and the boot loader's own table (0xFF0000).
FTAB = 0x802E0000             # 0x8000 bytes (stock 0x801393d0, 0x4000)
FTAB_OLD = 0x801393D0
FTAB_OLD_MAX, FTAB_MAX = 0x400, 0x800   # entries the loader reads and counts (the build's limits)

# arrays inside the song-select object: stock offset, bytes per element
ARRAYS = {"l16": (0x16, 2), "l106": (0x106, 2), "f49e": (0x49E, 2), "b810": (0x810, 1),
          "a888": (0x888, 12), "e28": (0xE28, 0x30), "b2534": (0x2534, 1)}


def _s16(v):
    v &= 0xFFFF
    return v - 0x10000 if v & 0x8000 else v


def _imm(w, v):
    assert -0x8000 <= v <= 0xFFFF, f"immediate {v:#x} does not fit"
    return (w & 0xFFFF0000) | (v & 0xFFFF)


def _hi_lo(addr):
    hi = ((addr + 0x8000) >> 16) & 0xFFFF
    return hi, _s16(addr - (hi << 16))


def songs_to_nid(songs):
    return songs + 1


def nid_to_songs(nid):
    return nid - 1


def _al(v, n):
    return (v + n - 1) & ~(n - 1)


class Layout:
    """Where everything goes for NID id slots (ids 0..NID-1)."""
    def __init__(self, nid):
        if not NID_MIN <= nid <= NID_MAX:
            raise ValueError(f"MAX2 song cap {nid_to_songs(nid)}: must be {nid_to_songs(NID_MIN)}.."
                             f"{nid_to_songs(NID_MAX)} (the Nonstop/Oni-only ids NID..NID+18 must stay "
                             "below ROULETTE's 199)")
        self.nid = nid
        self.lsz = nid + 32                      # wheel lists: songs + up to 30 group headers + specials
        n, o = {}, TAIL
        for name, size in (("l16", 2 * self.lsz), ("l106", 2 * self.lsz), ("f49e", 2 * nid),
                           ("b810", nid), ("a888", 12 * nid), ("e28", 0x30 * nid), ("b2534", nid)):
            o = _al(o, 8)
            n[name], o = o, o + size
        self.new = n
        self.w_size = _al(o, 8)
        self.sl_count = 0x10 + 4 * (nid + 1)     # song list: NID pointers + terminator, then count
        problems = []
        if self.w_size > 0x7FF8 or W + self.w_size > IDTAB:
            problems.append(f"song-select object ends at W+{self.w_size:#x}")
        if IDTAB + 4 * 0x100 > STATUS or STATUS + 0x100 > MP3 or MP3 + 24 * MP3_CAP > FTAB \
                or FTAB + 16 * FTAB_MAX > FREE[1]:
            problems.append("tables overflow their slots")
        if problems:
            raise ValueError(f"NID {nid} does not fit: " + "; ".join(problems))

    @property
    def songs(self):
        return nid_to_songs(self.nid)

    def newpos(self, off):
        """Offset in the moved object for stock offset `off`."""
        for name, (o, s) in ARRAYS.items():
            if o <= off < o + OLD_NID * s:
                return self.new[name] + off - o
        return off

    def describe(self):
        rows = [("id slots (NID)", f"{self.nid} (song ids 1..{self.nid - 1}; Nonstop/Oni-only ids "
                                   f"{self.nid}..{self.nid + EXTRAS - 1})"),
                ("id -> record table", f"{IDTAB:#010x} ({4 * self.nid} bytes)"),
                ("status bytes", f"{STATUS:#010x} (256 bytes)"),
                ("mp3 table", f"{MP3:#010x} ({MP3_CAP} entries)"),
                ("flash file table", f"{FTAB:#010x} ({FTAB_MAX} entries; stock {FTAB_OLD:#010x}, {FTAB_OLD_MAX})"),
                ("song-select object W", f"{W:#010x}..{W + self.w_size:#010x}"),
                ("song list count", f"+{self.sl_count:#x} (stock +0x1f0)")]
        for name, (o, s) in ARRAYS.items():
            rows.append((f"  W.{name}", f"W+{self.new[name]:#x} (stock +{o:#x})"))
        return "\n".join(f"{k:22} {v}" for k, v in rows)


def _rule(rule, w, L, a):
    op, imm = w >> 26, _s16(w)
    if rule in ("N", "N1"):
        assert op in (OP_ADDIU, OP_SLTI, OP_SLTIU) and imm == (OLD_NID if rule == "N" else OLD_NID - 1), rule
        return _imm(w, L.nid if rule == "N" else L.nid - 1)
    if rule == "A":                              # W + stock offset -> W + new offset
        assert (op in MEM_OPS or op == OP_ADDIU) and L.newpos(imm) != imm, rule
        return _imm(w, L.newpos(imm))
    if rule == "gap":                            # sh v1, -0xf0(a1): l106[i] -> l16[i]
        assert op == 0x29 and imm == -0xF0
        return _imm(w, L.new["l16"] - L.new["l106"])
    if rule == "l106_fill":                      # addiu s1, zero, 0x77: fill count
        assert op == OP_ADDIU and imm == OLD_NID - 1
        return _imm(w, L.lsz - 1)
    if rule == "l106_top":                       # addiu v0, s3, 0x1f4: last l106 slot
        assert op == OP_ADDIU and imm == 0x1F4
        return _imm(w, L.new["l106"] + 2 * (L.lsz - 1))
    if rule == "w_ptr":                          # addiu a0, X, 8 -> lui a0, hi(W)
        assert op == OP_ADDIU and imm == 8 and (w >> 16) & 31 == R_A0 and W & 0xFFFF == 0
        return (OP_LUI << 26) | (R_A0 << 16) | (W >> 16)
    if rule == "w_size":
        assert op == OP_ADDIU and imm == W_OLD_SIZE
        return _imm(w, L.w_size)
    if rule in ("idt_hi", "idt_lo", "mp3_hi", "mp3_lo"):
        old, new = (IDTAB_OLD, IDTAB) if rule.startswith("idt") else (MP3_OLD, MP3)
        ohi, olo = _hi_lo(old)
        nhi, _ = _hi_lo(new)
        if rule.endswith("_hi"):
            assert op == OP_LUI and imm & 0xFFFF == ohi, rule
            return _imm(w, nhi)
        eff = (ohi << 16) + imm
        assert op == OP_ADDIU and old <= eff < old + 24, rule
        neff = new + eff - old
        assert _hi_lo(neff)[0] == nhi
        return _imm(w, neff - (nhi << 16))
    if rule == "idt_end":                        # addiu v0, v0, 4*0x77
        assert op == OP_ADDIU and imm == 4 * (OLD_NID - 1)
        return _imm(w, 4 * (L.nid - 1))
    if rule in ("st_hi", "st_lo", "st_last_hi", "st_last_lo"):
        old = 0x284F0 + (OLD_NID - 1 if "last" in rule else 0)
        new = STATUS - GAME + (L.nid - 1 if "last" in rule else 0)
        if rule.endswith("_hi"):
            assert op == OP_LUI and imm == old >> 16, rule
            return _imm(w, new >> 16)
        assert op == OP_ORI and w & 0xFFFF == old & 0xFFFF, rule
        return _imm(w, new & 0xFFFF)
    if rule == "sl_size":
        assert op == OP_ADDIU and imm == SL_OLD_SIZE
        return _imm(w, L.sl_count + 4)
    if rule == "sl_cnt":
        assert op in MEM_OPS and imm == SL_OLD_COUNT
        return _imm(w, L.sl_count)
    if rule == "mp3_cap":
        assert op == OP_SLTI and imm == MP3_OLD_CAP
        return _imm(w, MP3_CAP)
    if rule in ("ft_hi", "ft_lo"):                # flash file table base, FTAB & 0xffff == 0
        ohi, olo = _hi_lo(FTAB_OLD)
        nhi, nlo = _hi_lo(FTAB)
        if rule == "ft_hi":
            assert op == OP_LUI and imm & 0xFFFF == ohi, rule
            return _imm(w, nhi)
        assert (op == OP_ADDIU or op in MEM_OPS) and imm == olo, rule
        return _imm(w, nlo)
    if rule == "ft_secs":                        # addiu a1, zero, 8: sectors read (128 entries each)
        assert op == OP_ADDIU and imm == FTAB_OLD_MAX * 16 // 0x800
        return _imm(w, FTAB_MAX * 16 // 0x800)
    if rule == "ft_max":                         # sltiu v0, a1, 0x400: entries counted
        assert op == OP_SLTIU and imm == FTAB_OLD_MAX
        return _imm(w, FTAB_MAX)
    raise KeyError(rule)


class Program:
    """View of the game text inside an IN/7G image."""
    def __init__(self, img: bytearray):
        assert img[EXE_OFFSET:EXE_OFFSET + 8] == b"PS-X EXE", "no PS-X EXE at 0x80000"
        t_addr, t_size = struct.unpack_from("<II", img, EXE_OFFSET + 0x18)
        assert (t_addr, t_size) == (TEXT_ADDR, TEXT_SIZE), f"not the MAX2 program ({t_addr:08x}/{t_size:x})"
        self.img = img

    def read(self, a):
        return struct.unpack_from("<I", self.img, TEXT_OFFSET + a - TEXT_ADDR)[0]

    def write(self, a, w):
        struct.pack_into("<I", self.img, TEXT_OFFSET + a - TEXT_ADDR, w)


def words(read, nid):
    """[(address, stock word, new word)] for NID id slots; asserts every stock word."""
    L = Layout(nid)
    out = []
    for a, old, rule in SITES:
        w = read(a)
        assert w == old, f"{a:08x} ({rule}): expected {old:08x}, got {w:08x}"
        out.append((a, w, _rule(rule, w, L, a)))
    addrs = [a for a, _, _ in out]
    assert len(addrs) == len(set(addrs)), "a site is listed twice"
    return out


def apply(img: bytearray, nid):
    prog = Program(img)
    ws = words(prog.read, nid)
    for a, old, new in ws:
        prog.write(a, new)
    return len(ws)


def check(img):
    """'stock', ('patched', nid) or 'unknown'."""
    prog = Program(img)
    try:
        words(prog.read, NID_MIN)
        return "stock"
    except AssertionError:
        pass
    nid = _s16(prog.read(0x8009F2BC)) // 4 + 1       # idt_end: addiu v0, v0, 4*(NID-1)
    try:
        L = Layout(nid)
    except ValueError:
        return "unknown"
    for a, old, rule in SITES:
        if prog.read(a) != _rule(rule, old, L, a):
            return "unknown"
    return ("patched", nid)


# ---------------------------------------------------------------- sites
# (address, stock word, rule). Rules are explained in _rule().
SITES = [
    # bounds: song id < 0x78 -> NID, last id 0x77 -> NID-1
    (0x8001F938, 0x24040077, 'N1'        ),  # addiu $a0, $zero, 0x77  [FUN_8001f8d8]
    (0x80025C8C, 0x24040077, 'N1'        ),  # addiu $a0, $zero, 0x77  [FUN_80025c44]
    (0x80067934, 0x2A420078, 'N'         ),  # slti $v0, $s2, 0x78  [FUN_80067854]
    (0x8007B760, 0x28420078, 'N'         ),  # slti $v0, $v0, 0x78  [FUN_8007b254]
    (0x8007B76C, 0x24020077, 'N1'        ),  # addiu $v0, $zero, 0x77  [FUN_8007b254]
    (0x8007B8F0, 0x24020078, 'N'         ),  # addiu $v0, $zero, 0x78  [FUN_8007b254]
    (0x8007B998, 0x24020078, 'N'         ),  # addiu $v0, $zero, 0x78  [FUN_8007b254]
    (0x8007B9C0, 0x2A220078, 'N'         ),  # slti $v0, $s1, 0x78  [FUN_8007b254]
    (0x8007BCAC, 0x2A020078, 'N'         ),  # slti $v0, $s0, 0x78  [FUN_8007b254]
    (0x8007C968, 0x2C820078, 'N'         ),  # sltiu $v0, $a0, 0x78  [FUN_8007c870]
    (0x8007D568, 0x28820078, 'N'         ),  # slti $v0, $a0, 0x78  [FUN_8007d4a4]
    (0x8007D640, 0x28820078, 'N'         ),  # slti $v0, $a0, 0x78  [FUN_8007d4a4]
    (0x8007D8CC, 0x28820078, 'N'         ),  # slti $v0, $a0, 0x78  [FUN_8007d734]
    (0x8007DCF4, 0x28420078, 'N'         ),  # slti $v0, $v0, 0x78  [FUN_8007dbd8]
    (0x8007E114, 0x28420078, 'N'         ),  # slti $v0, $v0, 0x78  [FUN_8007df34]
    (0x8007F884, 0x28420078, 'N'         ),  # slti $v0, $v0, 0x78  [FUN_8007df34]
    (0x80080A28, 0x28420078, 'N'         ),  # slti $v0, $v0, 0x78  [FUN_80080744]
    (0x80080E5C, 0x2AC20078, 'N'         ),  # slti $v0, $s6, 0x78  [FUN_80080a88]
    (0x80080E8C, 0x2A420078, 'N'         ),  # slti $v0, $s2, 0x78  [FUN_80080a88]
    (0x80081D1C, 0x28420078, 'N'         ),  # slti $v0, $v0, 0x78  [FUN_800811d4]
    (0x8008232C, 0x28420078, 'N'         ),  # slti $v0, $v0, 0x78  [FUN_800811d4]
    (0x8008288C, 0x28420078, 'N'         ),  # slti $v0, $v0, 0x78  [FUN_8008277c]
    (0x80083C50, 0x2C820078, 'N'         ),  # sltiu $v0, $a0, 0x78  [FUN_80083bf4]
    (0x80083CDC, 0x2C820078, 'N'         ),  # sltiu $v0, $a0, 0x78  [FUN_80083bf4]
    (0x8008451C, 0x28C20078, 'N'         ),  # slti $v0, $a2, 0x78  [FUN_800841bc]
    (0x800845D8, 0x2A420078, 'N'         ),  # slti $v0, $s2, 0x78  [FUN_800841bc]
    (0x80085B94, 0x28420078, 'N'         ),  # slti $v0, $v0, 0x78  [FUN_80085b28]
    (0x80085F40, 0x2AC20078, 'N'         ),  # slti $v0, $s6, 0x78  [FUN_80085d2c]
    (0x80086090, 0x2A220078, 'N'         ),  # slti $v0, $s1, 0x78  [FUN_80085f7c]
    (0x80086544, 0x2A020078, 'N'         ),  # slti $v0, $s0, 0x78  [FUN_800860b4]
    (0x80086674, 0x28420078, 'N'         ),  # slti $v0, $v0, 0x78  [FUN_800860b4]
    (0x800878D4, 0x28420078, 'N'         ),  # slti $v0, $v0, 0x78  [FUN_80086a4c]
    (0x80087D6C, 0x28820078, 'N'         ),  # slti $v0, $a0, 0x78  [FUN_80086a4c]
    (0x80087E60, 0x28420078, 'N'         ),  # slti $v0, $v0, 0x78  [FUN_80086a4c]
    (0x80088294, 0x2E030078, 'N'         ),  # sltiu $v1, $s0, 0x78  [FUN_80086a4c]
    (0x80088DC4, 0x28620078, 'N'         ),  # slti $v0, $v1, 0x78  [FUN_80086a4c]
    (0x8009F2B0, 0x24110077, 'N1'        ),  # addiu $s1, $zero, 0x77  [FUN_8009f198]
    (0x8009F30C, 0x2CC20078, 'N'         ),  # sltiu $v0, $a2, 0x78  [FUN_8009f198]
    (0x8009F7F4, 0x2E820078, 'N'         ),  # sltiu $v0, $s4, 0x78  [FUN_8009f7a0]
    (0x8009F944, 0x2A820078, 'N'         ),  # slti $v0, $s4, 0x78  [FUN_8009f7a0]
    (0x8009F9B4, 0x2C820078, 'N'         ),  # sltiu $v0, $a0, 0x78  [FUN_8009f9b4]
    (0x800A0500, 0x2A020078, 'N'         ),  # slti $v0, $s0, 0x78  [FUN_800a04b8]
    (0x800A056C, 0x2A020078, 'N'         ),  # slti $v0, $s0, 0x78  [FUN_800a0524]
    # song-select object W: moved; per-id arrays to its tail
    (0x80027590, 0x26040008, 'w_ptr'     ),  # addiu $a0, $s0, 8
    (0x8002759C, 0x26040008, 'w_ptr'     ),  # addiu $a0, $s0, 8
    (0x80027634, 0x26040008, 'w_ptr'     ),  # addiu $a0, $s0, 8
    (0x800276D4, 0x24840008, 'w_ptr'     ),  # addiu $a0, $a0, 8
    (0x800860C4, 0x24062604, 'w_size'    ),  # addiu $a2, $zero, 0x2604
    (0x8007B2A8, 0x24110077, 'l106_fill' ),  # addiu $s1, $zero, 0x77
    (0x8007B2AC, 0x266201F4, 'l106_top'  ),  # addiu $v0, $s3, 0x1f4
    (0x8007B298, 0x26750106, 'A'         ),  # addiu $s5, $s3, 0x106  [FUN_8007b254 L106]
    (0x8007B43C, 0xA6630106, 'A'         ),  # sh $v1, 0x106($s3)  [FUN_8007b254 L106]
    (0x8007B454, 0xA6640108, 'A'         ),  # sh $a0, 0x108($s3)  [FUN_8007b254 L106]
    (0x8007B62C, 0x26710106, 'A'         ),  # addiu $s1, $s3, 0x106  [FUN_8007b254 L106]
    (0x8007B834, 0xA4510106, 'A'         ),  # sh $s1, 0x106($v0)  [FUN_8007b254 L106]
    (0x8007B840, 0xA460049E, 'A'         ),  # sh $zero, 0x49e($v1)  [FUN_8007b254 F49E]
    (0x8007B9F0, 0x266B0106, 'A'         ),  # addiu $t3, $s3, 0x106  [FUN_8007b254 L106]
    (0x8007BAD0, 0xA4510106, 'A'         ),  # sh $s1, 0x106($v0)  [FUN_8007b254 L106]
    (0x8007BC3C, 0x26750106, 'A'         ),  # addiu $s5, $s3, 0x106  [FUN_8007b254 L106]
    (0x8007BC54, 0x2663049E, 'A'         ),  # addiu $v1, $s3, 0x49e  [FUN_8007b254 F49E]
    (0x8007BD68, 0x266A0016, 'A'         ),  # addiu $t2, $s3, 0x16  [FUN_8007b254 L16]
    (0x8007BD6C, 0x26650106, 'A'         ),  # addiu $a1, $s3, 0x106  [FUN_8007b254 L106]
    (0x8007BE38, 0xA4A3FF10, 'gap'       ),  # sh $v1, -0xf0($a1)  [FUN_8007b254 L16]
    (0x8007BEEC, 0x84830016, 'A'         ),  # lh $v1, 0x16($a0)  [FUN_8007be98 L16]
    (0x8007BEF8, 0x24880016, 'A'         ),  # addiu $t0, $a0, 0x16  [FUN_8007be98 L16]
    (0x8007BF94, 0x24820106, 'A'         ),  # addiu $v0, $a0, 0x106  [FUN_8007be98 L106]
    (0x8007C380, 0x844A0016, 'A'         ),  # lh $t2, 0x16($v0)  [FUN_8007c2ac L16]
    (0x8007C404, 0x80620888, 'A'         ),  # lb $v0, 0x888($v1)  [FUN_8007c2ac A888]
    (0x8007C480, 0x8C430E28, 'A'         ),  # lw $v1, 0xe28($v0)  [FUN_8007c2ac E28]
    (0x8007C600, 0x84430016, 'A'         ),  # lh $v1, 0x16($v0)  [FUN_8007c4d0 L16]
    (0x8007C94C, 0x84440016, 'A'         ),  # lh $a0, 0x16($v0)  [FUN_8007c870 L16]
    (0x8007C974, 0x80422534, 'A'         ),  # lb $v0, 0x2534($v0)  [FUN_8007c870 B2534]
    (0x8007D538, 0x26020016, 'A'         ),  # addiu $v0, $s0, 0x16  [FUN_8007d4a4 L16]
    (0x8007D7F0, 0x24420016, 'A'         ),  # addiu $v0, $v0, 0x16  [FUN_8007d734 L16]
    (0x8007DCE4, 0x26040016, 'A'         ),  # addiu $a0, $s0, 0x16  [FUN_8007dbd8 L16]
    (0x8007E048, 0x84430016, 'A'         ),  # lh $v1, 0x16($v0)  [FUN_8007df34 L16]
    (0x8007E1DC, 0x84640106, 'A'         ),  # lh $a0, 0x106($v1)  [FUN_8007df34 L106]
    (0x800802F0, 0x80502534, 'A'         ),  # lb $s0, 0x2534($v0)  [FUN_80080220 B2534]
    (0x8008035C, 0x84440106, 'A'         ),  # lh $a0, 0x106($v0)  [FUN_80080220 L106]
    (0x80080898, 0x26040016, 'A'         ),  # addiu $a0, $s0, 0x16  [FUN_80080744 L16]
    (0x80080BD4, 0x26A20016, 'A'         ),  # addiu $v0, $s5, 0x16  [FUN_80080a88 L16]
    (0x80080C9C, 0x26A20016, 'A'         ),  # addiu $v0, $s5, 0x16  [FUN_80080a88 L16]
    (0x80081708, 0x84440106, 'A'         ),  # lh $a0, 0x106($v0)  [FUN_800811d4 L106]
    (0x80081714, 0x26E80016, 'A'         ),  # addiu $t0, $s7, 0x16  [FUN_800811d4 L16]
    (0x8008171C, 0x26E70016, 'A'         ),  # addiu $a3, $s7, 0x16  [FUN_800811d4 L16]
    (0x80081B68, 0x84440016, 'A'         ),  # lh $a0, 0x16($v0)  [FUN_800811d4 L16]
    (0x80081DCC, 0x80620810, 'A'         ),  # lb $v0, 0x810($v1)  [FUN_800811d4 B810]
    (0x800823A8, 0x80430888, 'A'         ),  # lb $v1, 0x888($v0)  [FUN_800811d4 A888]
    (0x80083CD4, 0x84440016, 'A'         ),  # lh $a0, 0x16($v0)  [FUN_80083bf4 L16]
    (0x800842E8, 0x26A40016, 'A'         ),  # addiu $a0, $s5, 0x16  [FUN_800841bc L16]
    (0x80084CF8, 0x26D50016, 'A'         ),  # addiu $s5, $s6, 0x16  [FUN_80084b5c L16]
    (0x80085B60, 0x84440106, 'A'         ),  # lh $a0, 0x106($v0)  [FUN_80085b28 L106]
    (0x80085BF4, 0x86230106, 'A'         ),  # lh $v1, 0x106($s1)  [FUN_80085b28 L106]
    (0x80085C28, 0x84450106, 'A'         ),  # lh $a1, 0x106($v0)  [FUN_80085b28 L106]
    (0x80085CD4, 0x26240016, 'A'         ),  # addiu $a0, $s1, 0x16  [FUN_80085b28 L16]
    (0x80085E0C, 0x24C80888, 'A'         ),  # addiu $t0, $a2, 0x888  [FUN_80085d2c A888]
    (0x80085E10, 0x24C60E28, 'A'         ),  # addiu $a2, $a2, 0xe28  [FUN_80085d2c E28]
    (0x80086054, 0x26100810, 'A'         ),  # addiu $s0, $s0, 0x810  [FUN_80085f7c B810]
    (0x80086134, 0x26222534, 'A'         ),  # addiu $v0, $s1, 0x2534  [FUN_800860b4 B2534]
    (0x800861C0, 0x26242534, 'A'         ),  # addiu $a0, $s1, 0x2534  [FUN_800860b4 B2534]
    (0x80086298, 0x94430016, 'A'         ),  # lhu $v1, 0x16($v0)  [FUN_800860b4 L16]
    (0x80086638, 0x90430106, 'A'         ),  # lbu $v1, 0x106($v0)  [FUN_800860b4 L106]
    (0x80086FA0, 0x84430016, 'A'         ),  # lh $v1, 0x16($v0)  [FUN_80086a4c L16]
    (0x80087178, 0x94430016, 'A'         ),  # lhu $v1, 0x16($v0)  [FUN_80086a4c L16]
    (0x800873F4, 0x26490016, 'A'         ),  # addiu $t1, $s2, 0x16  [FUN_80086a4c L16]
    (0x80087508, 0x86420016, 'A'         ),  # lh $v0, 0x16($s2)  [FUN_80086a4c L16]
    (0x800878E0, 0x96420106, 'A'         ),  # lhu $v0, 0x106($s2)  [FUN_80086a4c L106]
    (0x80087928, 0x265E0016, 'A'         ),  # addiu $fp, $s2, 0x16  [FUN_80086a4c L16]
    (0x80087E6C, 0x96420106, 'A'         ),  # lhu $v0, 0x106($s2)  [FUN_80086a4c L106]
    (0x800882B4, 0x8443049E, 'A'         ),  # lh $v1, 0x49e($v0)  [FUN_80086a4c F49E]
    (0x80088FE0, 0x86420016, 'A'         ),  # lh $v0, 0x16($s2)  [FUN_80086a4c L16]
    (0x8008910C, 0x86420016, 'A'         ),  # lh $v0, 0x16($s2)  [FUN_80086a4c L16]
    (0x800893EC, 0x26020016, 'A'         ),  # addiu $v0, $s0, 0x16  [FUN_80089304 L16]
    # id -> record table
    (0x8009F2B4, 0x3C02801B, 'idt_hi'    ),  # lui $v0, 0x801b
    (0x8009F2B8, 0x2442A758, 'idt_lo'    ),  # addiu $v0, $v0, -0x58a8
    (0x8009F2BC, 0x244201DC, 'idt_end'   ),  # addiu $v0, $v0, 0x1dc
    (0x8009F330, 0x3C03801B, 'idt_hi'    ),  # lui $v1, 0x801b
    (0x8009F334, 0x2463A758, 'idt_lo'    ),  # addiu $v1, $v1, -0x58a8
    (0x8009F7D8, 0x3C02801B, 'idt_hi'    ),  # lui $v0, 0x801b
    (0x8009F7E0, 0x2455A758, 'idt_lo'    ),  # addiu $s5, $v0, -0x58a8
    (0x8009F9BC, 0x3C02801B, 'idt_hi'    ),  # lui $v0, 0x801b
    (0x8009F9C0, 0x2442A758, 'idt_lo'    ),  # addiu $v0, $v0, -0x58a8
    # per-id status bytes (GAME + 0x284f0)
    (0x8001F93C, 0x3C030002, 'st_last_hi'),  # lui $v1, 2
    (0x8001F940, 0x34638567, 'st_last_lo'),  # ori $v1, $v1, 0x8567
    (0x80025C90, 0x3C020002, 'st_last_hi'),  # lui $v0, 2
    (0x80025C94, 0x34428567, 'st_last_lo'),  # ori $v0, $v0, 0x8567
    (0x80026450, 0x3C050002, 'st_hi'     ),  # lui $a1, 2
    (0x80026454, 0x34A584F0, 'st_lo'     ),  # ori $a1, $a1, 0x84f0
    (0x800265C0, 0x3C030002, 'st_hi'     ),  # lui $v1, 2
    (0x800265C4, 0x346384F0, 'st_lo'     ),  # ori $v1, $v1, 0x84f0
    (0x8007B78C, 0x3C020002, 'st_hi'     ),  # lui $v0, 2
    (0x8007B790, 0x344284F0, 'st_lo'     ),  # ori $v0, $v0, 0x84f0
    (0x8007B9C8, 0x3C020002, 'st_hi'     ),  # lui $v0, 2  [delay slot of the loop's back branch to 0x8007b790]
    (0x8009F7AC, 0x3C020002, 'st_hi'     ),  # lui $v0, 2
    (0x8009F7B0, 0x344284F0, 'st_lo'     ),  # ori $v0, $v0, 0x84f0
    # song-list object (FUN_80067854, scene 0x17): 120 record pointers at +0x10, count at +0x1f0
    (0x80067864, 0x240601F4, 'sl_size'   ),  # addiu $a2, $zero, 0x1f4
    (0x80067650, 0x8C6201F0, 'sl_cnt'    ),  # lw $v0, 0x1f0($v1)
    (0x8006772C, 0x8C4401F0, 'sl_cnt'    ),  # lw $a0, 0x1f0($v0)
    (0x80067894, 0xAE2001F0, 'sl_cnt'    ),  # sw $zero, 0x1f0($s1)
    (0x8006790C, 0x8E2201F0, 'sl_cnt'    ),  # lw $v0, 0x1f0($s1)
    (0x80067920, 0x8E2301F0, 'sl_cnt'    ),  # lw $v1, 0x1f0($s1)
    (0x8006792C, 0xAE2301F0, 'sl_cnt'    ),  # sw $v1, 0x1f0($s1)
    (0x80067944, 0x8E2201F0, 'sl_cnt'    ),  # lw $v0, 0x1f0($s1)
    # mp3 table
    (0x800A6460, 0x3C06801B, 'mp3_hi'    ),  # lui $a2, 0x801b
    (0x800A6530, 0x3C0A801B, 'mp3_hi'    ),  # lui $t2, 0x801b
    (0x800A65B8, 0x3C02801B, 'mp3_hi'    ),  # lui $v0, 0x801b
    (0x800A65E4, 0x3C05801B, 'mp3_hi'    ),  # lui $a1, 0x801b
    (0x800A65F4, 0x3C0A801B, 'mp3_hi'    ),  # lui $t2, 0x801b
    (0x800A662C, 0x3C05801B, 'mp3_hi'    ),  # lui $a1, 0x801b
    (0x800A66D4, 0x3C06801B, 'mp3_hi'    ),  # lui $a2, 0x801b
    (0x800A6708, 0x3C05801B, 'mp3_hi'    ),  # lui $a1, 0x801b
    (0x800A6A9C, 0x3C03801B, 'mp3_hi'    ),  # lui $v1, 0x801b
    (0x800A6B10, 0x3C03801B, 'mp3_hi'    ),  # lui $v1, 0x801b
    (0x800A6CA0, 0x3C04801B, 'mp3_hi'    ),  # lui $a0, 0x801b
    (0x800A6D60, 0x3C07801B, 'mp3_hi'    ),  # lui $a3, 0x801b
    (0x800A6EF0, 0x3C08801B, 'mp3_hi'    ),  # lui $t0, 0x801b
    (0x800A7160, 0x3C02801B, 'mp3_hi'    ),  # lui $v0, 0x801b
    (0x800A72B8, 0x3C02801B, 'mp3_hi'    ),  # lui $v0, 0x801b
    (0x800A76E8, 0x3C02801B, 'mp3_hi'    ),  # lui $v0, 0x801b
    (0x800A77BC, 0x3C02801B, 'mp3_hi'    ),  # lui $v0, 0x801b
    (0x800A78D4, 0x3C02801B, 'mp3_hi'    ),  # lui $v0, 0x801b
    (0x800A7918, 0x3C02801B, 'mp3_hi'    ),  # lui $v0, 0x801b
    (0x800A6464, 0x24C476F8, 'mp3_lo'    ),  # addiu $a0, $a2, 0x76f8
    (0x800A64D0, 0x24C376F8, 'mp3_lo'    ),  # addiu $v1, $a2, 0x76f8
    (0x800A6534, 0x254A76F8, 'mp3_lo'    ),  # addiu $t2, $t2, 0x76f8
    (0x800A65BC, 0x244276FD, 'mp3_lo'    ),  # addiu $v0, $v0, 0x76fd
    (0x800A65E8, 0x24A57708, 'mp3_lo'    ),  # addiu $a1, $a1, 0x7708
    (0x800A65F8, 0x254A770C, 'mp3_lo'    ),  # addiu $t2, $t2, 0x770c
    (0x800A6630, 0x24B376F8, 'mp3_lo'    ),  # addiu $s3, $a1, 0x76f8
    (0x800A66D8, 0x24C676FD, 'mp3_lo'    ),  # addiu $a2, $a2, 0x76fd
    (0x800A670C, 0x24A57708, 'mp3_lo'    ),  # addiu $a1, $a1, 0x7708
    (0x800A6AA0, 0x246376F8, 'mp3_lo'    ),  # addiu $v1, $v1, 0x76f8
    (0x800A6B14, 0x246376F8, 'mp3_lo'    ),  # addiu $v1, $v1, 0x76f8
    (0x800A6CA4, 0x248476F8, 'mp3_lo'    ),  # addiu $a0, $a0, 0x76f8
    (0x800A6D64, 0x24E276F8, 'mp3_lo'    ),  # addiu $v0, $a3, 0x76f8
    (0x800A6E08, 0x24E476F8, 'mp3_lo'    ),  # addiu $a0, $a3, 0x76f8
    (0x800A6EF4, 0x250276F8, 'mp3_lo'    ),  # addiu $v0, $t0, 0x76f8
    (0x800A7038, 0x250376F8, 'mp3_lo'    ),  # addiu $v1, $t0, 0x76f8
    (0x800A7164, 0x244C76F8, 'mp3_lo'    ),  # addiu $t4, $v0, 0x76f8
    (0x800A72C0, 0x245076F8, 'mp3_lo'    ),  # addiu $s0, $v0, 0x76f8
    (0x800A76EC, 0x244276F8, 'mp3_lo'    ),  # addiu $v0, $v0, 0x76f8
    (0x800A77C0, 0x244276F8, 'mp3_lo'    ),  # addiu $v0, $v0, 0x76f8
    (0x800A78D8, 0x244276F8, 'mp3_lo'    ),  # addiu $v0, $v0, 0x76f8
    (0x800A791C, 0x244276FD, 'mp3_lo'    ),  # addiu $v0, $v0, 0x76fd
    (0x800A64C0, 0x2A420140, 'mp3_cap'   ),  # slti $v0, $s2, 0x140
    # flash file table: every static reference to 0x801393d0..0x8013d3d0 (lui/addiu pairs and data
    # words, whole-program scan) plus the loader's sector count and entry limit
    (0x8002A6D4, 0x3C0E8014, 'ft_hi'     ),  # lui $t6, 0x8014  [FUN_8002a660 lookup]
    (0x8002A6EC, 0x25CA93D0, 'ft_lo'     ),  # addiu $t2, $t6, -0x6c30
    (0x8002AB50, 0x3C108014, 'ft_hi'     ),  # lui $s0, 0x8014  [FUN_8002ab3c loader]
    (0x8002AB58, 0x261293D0, 'ft_lo'     ),  # addiu $s2, $s0, -0x6c30
    (0x8002AB78, 0x8E0393D0, 'ft_lo'     ),  # lw $v1, -0x6c30($s0)
    (0x8002AB5C, 0x24050008, 'ft_secs'   ),  # addiu $a1, $zero, 8
    (0x8002ABA4, 0x2CA20400, 'ft_max'    ),  # sltiu $v0, $a1, 0x400
]


# ---------------------------------------------------------------- CLI
def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("layout").add_argument("--songs", type=int, required=True)
    sub.add_parser("check").add_argument("image")
    ap = sub.add_parser("apply")
    ap.add_argument("input")
    ap.add_argument("output")
    ap.add_argument("--songs", type=int, required=True)
    ap.add_argument("--card", help="IN/7C image, to regenerate the checksum file (omit: no checksum update)")
    a = p.parse_args()
    if a.cmd == "layout":
        print(Layout(songs_to_nid(a.songs)).describe())
    elif a.cmd == "check":
        print(check(bytearray(open(a.image, "rb").read())))
    else:
        img = bytearray(open(a.input, "rb").read())
        print(f"max2_idcap: {apply(img, songs_to_nid(a.songs))} words")
        if a.card:
            print("note: run through `ddrshine.py build --mix max2 --songcap N` to regenerate checksums")
        open(a.output, "wb").write(img)
        print(f"wrote {a.output}")


if __name__ == "__main__":
    main()
