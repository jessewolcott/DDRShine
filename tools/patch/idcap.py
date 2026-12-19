"""Song-id capacity patch for the EXTREME PRO game program: more than 248 songs.

The stock program sizes everything that is indexed by song id for ids 0..248 (0xf9 slots):
the id -> record table, the per-id status bytes, the song wheel's arrays, a banner cache that
stores ids in bytes, and the wheel's "special" display values 0xf9 (none), 0xfa (extra entry) and
0xfb + k (group header k, k < 30). This patch, for a chosen number of id slots NID:

  * moves the per-id tables to free RAM and sizes them for NID ids,
  * moves the song-select object (0x48ec bytes at 0x8011a2b0) to W = 0x80230000, where its
    per-id arrays get NID-sized room (below W and past its old end),
  * shifts the wheel's sentinels by S = NID - 0xf9 (0xf9 -> NID, 0xfa -> NID+1, 0xfb -> NID+2),
  * moves mdb.bin's buffer to 0x80210400 (97,280 bytes; stock 51,200),
  * widens the banner cache's ids from u8 to u16,
  * grows two stack arrays (random / ranking song lists).

Song ids 0xf9..0x118 stay unused (the library never assigns them), so the course-mode 0xff
filler and any old sentinel compare left in code we did not touch can never match a real song.
Valid song ids are then 1..248 and 0x119..NID-1: NID = songs + 33.

Memory cards are not widened: the card score save (FUN_800ad5ec) still only stores ids 1..248,
and play counts / edit data are guarded by save_index < 0x100. Songs past the card limit get
save_index >= 0x100 and simply do not save scores (graceful, no card corruption).

The mp3 table must also grow (two entries per song); idcap moves it, through songcap.py's
mp3tab patch, into the old mdb buffer (0x801b4800, 1500 entries).

Every patched word is listed below with its stock value and asserted before it is changed.
See docs/song-cap.md for the evidence per site.

Usage:
  python tools/patch/idcap.py layout --songs N          # print the memory layout for N songs
  python tools/patch/idcap.py check  IMAGE              # stock / patched (NID) / unknown
  python tools/patch/idcap.py apply  IN OUT --songs N [--card 8C]
"""
import argparse
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import songcap  # noqa: E402

GAME = 0x800F0028            # game state struct; stock status bytes at GAME + 0x28528
OLD_NID = 0xF9
HOLE = (0xF9, 0x118)         # ids the library never assigns (0xfb + 29 = 0x118 is the last header)
STOCK_IDS = 248              # ids 1..248 below the hole
NID_MIN = HOLE[1] + 1        # 0x119: smallest NID that keeps the hole
W = 0x80230000               # new home of the song-select object
W_OLD_SIZE = 0x48EC
TAIL = 0x48F0                # per-id arrays start past the old object
MDB = 0x80210400             # mdb.bin buffer
MDB_END = 0x80228000
IDTAB = 0x801B3000           # id -> record pointer table (old mdb buffer area, 0x801b2f58..0x801bf758)
STATUS = 0x801B4000          # per-id status bytes
BCACHE = 0x801B4400          # banner cache, 4-byte entries {u16 loaded, u16 requested}
MP3 = 0x801B4800             # mp3 table (songcap mp3tab) when idcap is applied
MP3_CAP = 1500
OLD_AREA = (0x801B2F58, 0x801BF758)
SUNS_REC, SUNS_FIELD = 141, 0x1C   # Clarity's boot hook writes mdb record 141 +0x1c

OP_SPECIAL, OP_LUI, OP_ADDIU, OP_SLTI, OP_SLTIU, OP_ORI = 0, 0x0F, 0x09, 0x0A, 0x0B, 0x0D
OP_LB, OP_LH, OP_LW, OP_LBU, OP_LHU, OP_SB, OP_SH, OP_SW = 0x20, 0x21, 0x23, 0x24, 0x25, 0x28, 0x29, 0x2B
R_SP, R_S5, R_A0 = 29, 21, 4


def _s16(v):
    v &= 0xFFFF
    return v - 0x10000 if v & 0x8000 else v


def _imm(w, v):
    assert -0x8000 <= v <= 0xFFFF, f"immediate {v:#x} does not fit"
    return (w & 0xFFFF0000) | (v & 0xFFFF)


def _hi_lo(addr):
    """lui/addiu pair (signed low half)."""
    hi = ((addr + 0x8000) >> 16) & 0xFFFF
    return hi, _s16(addr - (hi << 16))


def songs_to_nid(songs):
    return max(songs, STOCK_IDS) + (NID_MIN - STOCK_IDS)


def nid_to_songs(nid):
    return nid - (NID_MIN - STOCK_IDS)


class Layout:
    """Where everything goes for NID id slots (ids 0..NID-1)."""
    def __init__(self, nid):
        if nid < NID_MIN:
            raise ValueError(f"NID {nid} < {NID_MIN}: ids 0xf9..0x118 must stay unused")
        self.nid = nid
        self.shift = nid - OLD_NID
        c1 = nid + 8                                   # card grades / scores, below W
        self.ca1 = -12 * c1                            # 12 bytes per id (stock W+0xca1)
        self.sc = self.ca1 - 48 * c1                   # 48 bytes per id (stock W+0x1850)
        c2 = (nid + 64 + 7) & ~7                       # display values reach NID+2+29
        o = TAIL
        self.sl, o = o, o + 2 * c2                     # song list (s16), stock +0x20a
        self.seen, o = o, o + 2 * c2                   # per display value (s16), stock +0x478
        self.fl, o = o, o + 2 * c2                     # per id (s16), stock +0x6e6
        self.ec, o = o, o + c2                         # edit counts (u8), stock +0x478c
        self.ba8, o = o, o + c2                        # per id (u8), stock +0xba8
        self.keys, o = o, o + 4 * c2                   # FUN_8007ebc4 sort keys, stock sp+0x10
        self.grp, o = o, o + 4 * c2                    # FUN_8007ebc4 per-id group, stock sp+0x4f0
        self.tail_end = o
        self.list_bytes = (2 * nid + 7) & ~7           # FUN_800a8008 / FUN_800a8334 stack lists
        self.mdb_cap = (MDB_END - MDB) // 0x80
        problems = []
        if W + self.sc < MDB_END or self.sc < -0x8000:
            problems.append(f"card arrays below W reach {W + self.sc:#x} (limit {MDB_END:#x})")
        if self.tail_end > 0x7FF8:
            problems.append(f"per-id arrays end at W+{self.tail_end:#x} (> 0x7ff8)")
        if IDTAB + 4 * nid > STATUS or STATUS + nid > BCACHE:
            problems.append("id table / status bytes overflow their slots")
        if problems:
            raise ValueError(f"NID {nid} ({nid_to_songs(nid)} songs) does not fit: " + "; ".join(problems))

    @property
    def songs(self):
        return nid_to_songs(self.nid)

    def describe(self):
        L = self
        rows = [
            ("id slots (NID)", f"{L.nid} (ids 1..248 and 0x119..{L.nid - 1:#x}; {L.songs} songs)"),
            ("sentinel shift", f"+{L.shift} (0xf9 -> {L.nid:#x}, 0xfa -> {L.nid + 1:#x}, 0xfb -> {L.nid + 2:#x})"),
            ("mdb.bin buffer", f"{MDB:#010x}..{MDB_END:#010x} ({MDB_END - MDB} bytes, {L.mdb_cap} records)"),
            ("id -> record table", f"{IDTAB:#010x} ({4 * L.nid} bytes)"),
            ("status bytes", f"{STATUS:#010x} ({L.nid} bytes)"),
            ("banner cache", f"{BCACHE:#010x} (0x90 bytes)"),
            ("mp3 table", f"{MP3:#010x} ({MP3_CAP} entries)"),
            ("song-select object W", f"{W:#010x}: W{L.sc:+#x}..W+{L.tail_end:#x}"),
        ]
        for n in ("sc", "ca1", "sl", "seen", "fl", "ec", "ba8", "keys", "grp"):
            rows.append((f"  W.{n}", f"W{getattr(L, n):+#x}"))
        return "\n".join(f"{k:22} {v}" for k, v in rows)


# ---------------------------------------------------------------- rules
_ARRAY_OLD = {"SL": 0x20A, "SEEN": 0x478, "FL": 0x6E6, "EC": 0x478C, "BA8": 0xBA8, "CA1": 0xCA1, "SC": 0x1850}
_ARRAY_NEW = {"SL": "sl", "SEEN": "seen", "FL": "fl", "EC": "ec", "BA8": "ba8", "CA1": "ca1", "SC": "sc"}
_BC_OLD = {0x2AF0: 0x00, 0x2B00: 0x20, 0x2B20: 0x50, 0x2B38: 0x80}
_BC_OP = {OP_LB: OP_LH, OP_LBU: OP_LHU, OP_SB: OP_SH}


def _rule(rule, w, L):
    """New word for one site. Asserts the instruction shape the rule expects."""
    op, imm = w >> 26, _s16(w)
    status_off = STATUS - GAME
    if rule == "S" or rule == "N":
        assert op in (OP_ADDIU, OP_SLTI, OP_SLTIU), rule
        return _imm(w, imm + (L.shift if rule == "S" else -L.shift))
    if rule in _ARRAY_OLD:
        assert op in (OP_LB, OP_LH, OP_LW, OP_LBU, OP_LHU, OP_SB, OP_SH, OP_SW) and imm == _ARRAY_OLD[rule], rule
        return _imm(w, getattr(L, _ARRAY_NEW[rule]))
    if rule == "sl_init":                        # addiu v1, s5, 2*0xf8: last song-list slot
        assert op == OP_ADDIU and imm == 2 * (OLD_NID - 1)
        return _imm(w, 2 * (L.nid - 1))
    if rule == "w_ptr":                          # addiu a0, X, 8 -> lui a0, hi(W)
        assert op == OP_ADDIU and imm == 8 and (w >> 16) & 31 == R_A0 and W & 0xFFFF == 0
        return (OP_LUI << 26) | (R_A0 << 16) | (W >> 16)
    if rule == "w_memset":
        assert op == OP_ADDIU and imm == W_OLD_SIZE
        return _imm(w, L.tail_end)
    if rule == "sp_to_s5":                       # addu rd, sp, rt -> addu rd, s5, rt
        assert op == OP_SPECIAL and w & 0x3F == 0x21 and (w >> 21) & 31 == R_SP
        return (w & ~(31 << 21)) | (R_S5 << 21)
    if rule in ("grp", "grp_addr", "keys_addr", "grp_lw"):
        new = L.keys if rule == "keys_addr" else L.grp
        if rule == "grp":                        # sw s4, 0x4f0(v0) (v0 = s5 + 4i after sp_to_s5)
            assert op == OP_SW and imm == 0x4F0
            return _imm(w, new)
        assert (w >> 21) & 31 == R_SP and imm == (0x10 if rule == "keys_addr" else 0x4F0)
        assert op == (OP_LW if rule == "grp_lw" else OP_ADDIU)
        return _imm((w & ~(31 << 21)) | (R_S5 << 21), new)
    if rule in ("idt_hi", "idt_lo", "mdb_hi", "mdb_lo", "st_abs_hi", "st_abs_lo", "suns_hi", "suns_lo"):
        old, new = {"idt": (0x801BF788, IDTAB), "mdb": (OLD_AREA[0], MDB),
                    "st_abs": (GAME + 0x28528 - 0x528, STATUS - 0x528),
                    "suns": (OLD_AREA[0] + SUNS_REC * 0x80 + SUNS_FIELD,
                             MDB + SUNS_REC * 0x80 + SUNS_FIELD)}[rule.rsplit("_", 1)[0]]
        ohi, olo = _hi_lo(old)
        nhi, nlo = _hi_lo(new)
        if rule.endswith("_hi"):
            assert op == OP_LUI and imm & 0xFFFF == ohi, rule
            return _imm(w, nhi)
        assert imm == olo and op != OP_LUI, rule
        return _imm(w, nlo)
    if rule in ("st_last_hi", "st_last_lo", "st_hi", "st_lo", "st528_hi", "st528_lo"):
        old, new = {"st_last": (0x28528 + OLD_NID - 1, status_off + L.nid - 1),
                    "st": (0x28528, status_off), "st528": (0x28000, status_off - 0x528)}[rule.rsplit("_", 1)[0]]
        assert 0 < new < 0x7FFFFFFF
        if rule.endswith("_hi"):
            assert op == OP_LUI and imm & 0xFFFF == old >> 16, rule
            return _imm(w, new >> 16)
        assert op == OP_ORI and w & 0xFFFF == old & 0xFFFF, rule
        return _imm(w, new & 0xFFFF)
    if rule == "idt_end":                        # addiu v0, v0, 4*0xf8
        assert op == OP_ADDIU and imm == 4 * (OLD_NID - 1)
        return _imm(w, 4 * (L.nid - 1))
    if rule == "mdb_cap":
        assert op == OP_SLTI and imm == 400
        return _imm(w, L.mdb_cap)
    if rule == "bc_base":
        assert op == OP_ADDIU and imm in _BC_OLD
        hi, lo = _hi_lo(BCACHE + _BC_OLD[imm])
        assert hi == 0x801B
        return _imm(w, lo)
    if rule == "bc_half":                        # u8 field b of a 2-byte entry -> u16 field 2b of 4
        assert op in _BC_OP and imm in (0, 1)
        return _imm((w & 0x03FFFFFF) | (_BC_OP[op] << 26), 2 * imm)
    if rule == "bc_step":                        # strides and in-entry offsets double
        assert op == OP_ADDIU and imm in (1, 2, -2, 7, 0xF, 0x17)
        return _imm(w, 2 * imm)
    if rule == "bc_sll":                         # slot * 2 -> slot * 4
        assert op == OP_SPECIAL and w & 0x3F == 0 and (w >> 6) & 31 == 1
        return (w & ~(31 << 6)) | (2 << 6)
    raise KeyError(rule)


def _stack_words(read, sites, remap):
    out = []
    for a, old in sites:
        w = read(a)
        assert w == old, f"{a:08x}: expected {old:08x}, got {w:08x}"
        imm = _s16(w)
        if imm < 0:                              # prologue addiu sp, sp, -frame
            new = -remap(-imm)
        else:
            new = remap(imm)
        out.append((a, w, _imm(w, new)))
    return out


def words(read, nid):
    """[(address, stock word, new word)] for NID id slots; asserts every stock word."""
    L = Layout(nid)
    out = []
    for a, old, rule in SITES:
        w = read(a)
        if rule in ("suns_hi", "suns_lo") and read(0x8003A7E8) == 0:
            continue                             # library.patch_program already removed the store
        assert w == old, f"{a:08x} ({rule}): expected {old:08x}, got {w:08x}"
        new = _rule(rule, w, L)
        if new != w:
            out.append((a, w, new))
    d = L.list_bytes - 0x1F8
    out += _stack_words(read, STACK_A8008, lambda v: v + d if v >= 0x208 else v)
    out += _stack_words(read, STACK_A8334,
                        lambda v: v if v < 0x208 else v + d if v < 0x400 else v + 2 * d if v < 0x5F8 else v + 3 * d)
    addrs = [a for a, _, _ in out]
    assert len(addrs) == len(set(addrs)), "a site is listed twice"
    return out


def apply(img: bytearray, nid):
    """Patch an 8GP image in place: the id capacity plus songcap's mp3 table move."""
    prog = songcap.Program(img)
    ws = words(prog.read, nid)
    for a, old, new in ws:
        prog.write(a, new)
    mp = songcap.mp3tab_patch(base=MP3, cap=MP3_CAP, region=OLD_AREA)(prog.read)
    for a, old, new in mp:
        prog.write(a, new)
    return len(ws), len(mp)


def check(img):
    """'stock', ('patched', nid) or 'unknown'."""
    prog = songcap.Program(img)
    try:
        words(prog.read, NID_MIN)
        return "stock"
    except AssertionError:
        pass
    end = prog.read(0x800A79E0)                  # idt_end: addiu v0, v0, 4*(NID-1)
    nid = _s16(end) // 4 + 1
    try:
        L = Layout(nid)
    except ValueError:
        return "unknown"
    for a, old, rule in SITES:
        if rule.startswith("suns"):
            continue
        if prog.read(a) != _rule(rule, old, L):
            return "unknown"
    return ("patched", nid)


# ---------------------------------------------------------------- sites
# (address, stock word, rule). Rules are explained in _rule().
SITES = [
    # id -> record table (FUN_800a78cc loader, FUN_800a7d6c, FUN_800a8008, FUN_800a8334, FUN_800a886c)
    (0x800A79D4, 0x241100F8, 'S'           ),  # addiu $s1, $zero, 0xf8
    (0x800A79E0, 0x244203E0, 'idt_end'     ),  # addiu $v0, $v0, 0x3e0
    (0x800A79D8, 0x3C02801C, 'idt_hi'      ),  # lui $v0, 0x801c
    (0x800A79DC, 0x2442F788, 'idt_lo'      ),  # addiu $v0, $v0, -0x878
    (0x800A7A24, 0x2CA200F9, 'S'           ),  # sltiu $v0, $a1, 0xf9
    (0x800A7A44, 0x3C03801C, 'idt_hi'      ),  # lui $v1, 0x801c
    (0x800A7A48, 0x2463F788, 'idt_lo'      ),  # addiu $v1, $v1, -0x878
    (0x800A7DA4, 0x3C02801C, 'idt_hi'      ),  # lui $v0, 0x801c
    (0x800A7DAC, 0x2456F788, 'idt_lo'      ),  # addiu $s6, $v0, -0x878
    (0x800A7DBC, 0x2E6200F9, 'S'           ),  # sltiu $v0, $s3, 0xf9
    (0x800A7FCC, 0x2A6200F9, 'S'           ),  # slti $v0, $s3, 0xf9
    (0x800A80DC, 0x3C04801C, 'idt_hi'      ),  # lui $a0, 0x801c
    (0x800A80E0, 0x2494F788, 'idt_lo'      ),  # addiu $s4, $a0, -0x878
    (0x800A80EC, 0x2E4200F9, 'S'           ),  # sltiu $v0, $s2, 0xf9
    (0x800A8264, 0x2A4200F9, 'S'           ),  # slti $v0, $s2, 0xf9
    (0x800A8360, 0x3C02801C, 'idt_hi'      ),  # lui $v0, 0x801c
    (0x800A8368, 0x2452F788, 'idt_lo'      ),  # addiu $s2, $v0, -0x878
    (0x800A8374, 0x2E2200F9, 'S'           ),  # sltiu $v0, $s1, 0xf9
    (0x800A8440, 0x2A2200F9, 'S'           ),  # slti $v0, $s1, 0xf9
    (0x800A886C, 0x2C8200F9, 'S'           ),  # sltiu $v0, $a0, 0xf9
    (0x800A8874, 0x3C02801C, 'idt_hi'      ),  # lui $v0, 0x801c
    (0x800A8878, 0x2442F788, 'idt_lo'      ),  # addiu $v0, $v0, -0x878
    (0x800A94D0, 0x2A0200F9, 'S'           ),  # slti $v0, $s0, 0xf9
    (0x800A953C, 0x2A0200F9, 'S'           ),  # slti $v0, $s0, 0xf9
    (0x800BA5A8, 0x2A2200F9, 'S'           ),  # slti $v0, $s1, 0xf9
    # mdb buffer
    (0x800A78D4, 0x3C10801B, 'mdb_hi'      ),  # lui $s0, 0x801b
    (0x800A78DC, 0x26122F58, 'mdb_lo'      ),  # addiu $s2, $s0, 0x2f58
    (0x800A790C, 0x92022F58, 'mdb_lo'      ),  # lbu $v0, 0x2f58($s0)
    (0x800A7924, 0x2A220190, 'mdb_cap'     ),  # slti $v0, $s1, 0x190
    (0x800A7990, 0x3C02801B, 'mdb_hi'      ),  # lui $v0, 0x801b
    (0x800A7994, 0x24422F58, 'mdb_lo'      ),  # addiu $v0, $v0, 0x2f58
    (0x800A7A08, 0x3C04801B, 'mdb_hi'      ),  # lui $a0, 0x801b
    (0x800A7A0C, 0x24862F58, 'mdb_lo'      ),  # addiu $a2, $a0, 0x2f58
    (0x800A7B20, 0x3C04801B, 'mdb_hi'      ),  # lui $a0, 0x801b
    (0x800A7B50, 0x3C04801B, 'mdb_hi'      ),  # lui $a0, 0x801b
    (0x800A7B54, 0x24822F58, 'mdb_lo'      ),  # addiu $v0, $a0, 0x2f58
    (0x800A8968, 0x3C02801B, 'mdb_hi'      ),  # lui $v0, 0x801b
    (0x800A8970, 0x24422F58, 'mdb_lo'      ),  # addiu $v0, $v0, 0x2f58
    (0x8003A7E4, 0x3C02801B, 'suns_hi'     ),  # lui $v0, 0x801b
    (0x8003A7E8, 0xAC4475F4, 'suns_lo'     ),  # sw $a0, 0x75f4($v0)
    # per-id status bytes
    (0x8001FC40, 0x240400F8, 'S'           ),  # addiu $a0, $zero, 0xf8
    (0x8001FC44, 0x3C030002, 'st_last_hi'  ),  # lui $v1, 2
    (0x8001FC48, 0x34638620, 'st_last_lo'  ),  # ori $v1, $v1, 0x8620
    (0x80025E40, 0x240400F8, 'S'           ),  # addiu $a0, $zero, 0xf8
    (0x80025E44, 0x3C020002, 'st_last_hi'  ),  # lui $v0, 2
    (0x80025E48, 0x34428620, 'st_last_lo'  ),  # ori $v0, $v0, 0x8620
    (0x800265F4, 0x3C050002, 'st_hi'       ),  # lui $a1, 2
    (0x800265F8, 0x34A58528, 'st_lo'       ),  # ori $a1, $a1, 0x8528
    (0x80026764, 0x3C030002, 'st_hi'       ),  # lui $v1, 2
    (0x80026768, 0x34638528, 'st_lo'       ),  # ori $v1, $v1, 0x8528
    (0x8007F0C8, 0x3C020002, 'st528_hi'    ),  # lui $v0, 2
    (0x8007F0CC, 0x34428000, 'st528_lo'    ),  # ori $v0, $v0, 0x8000
    (0x8007F678, 0x3C020002, 'st528_hi'    ),  # lui $v0, 2
    (0x8007F67C, 0x34428000, 'st528_lo'    ),  # ori $v0, $v0, 0x8000
    (0x800A7D8C, 0x3C028012, 'st_abs_hi'   ),  # lui $v0, 0x8012
    (0x800A7D90, 0x24428028, 'st_abs_lo'   ),  # addiu $v0, $v0, -0x7fd8
    # the song-select object moves to W
    (0x80027BE4, 0x26040008, 'w_ptr'       ),  # addiu $a0, $s0, 8
    (0x80027BF0, 0x26040008, 'w_ptr'       ),  # addiu $a0, $s0, 8
    (0x800270E0, 0x26040008, 'w_ptr'       ),  # addiu $a0, $s0, 8
    (0x80027C78, 0x24840008, 'w_ptr'       ),  # addiu $a0, $a0, 8
    (0x8008BF04, 0x240648EC, 'w_memset'    ),  # addiu $a2, $zero, 0x48ec
    # FUN_8007ebc4 stack arrays -> W
    (0x8007F06C, 0x03A21021, 'sp_to_s5'    ),  # addu $v0, $sp, $v0
    (0x8007F070, 0xAC5404F0, 'grp'         ),  # sw $s4, 0x4f0($v0)
    (0x8007F0B8, 0x27B204F0, 'grp_addr'    ),  # addiu $s2, $sp, 0x4f0
    (0x8007F0C4, 0x27B60010, 'keys_addr'   ),  # addiu $s6, $sp, 0x10
    (0x8007F49C, 0x27B20010, 'keys_addr'   ),  # addiu $s2, $sp, 0x10
    (0x8007F544, 0x27B204F0, 'grp_addr'    ),  # addiu $s2, $sp, 0x4f0
    (0x8007F800, 0x03A21021, 'sp_to_s5'    ),  # addu $v0, $sp, $v0
    (0x8007F804, 0xAC5404F0, 'grp'         ),  # sw $s4, 0x4f0($v0)
    (0x8007F8A0, 0x8FA204F0, 'grp_lw'      ),  # lw $v0, 0x4f0($sp)
    (0x8007F8F8, 0x27A704F0, 'grp_addr'    ),  # addiu $a3, $sp, 0x4f0
    # song list +0x20a
    (0x8007EC38, 0x26A301F0, 'sl_init'     ),  # addiu $v1, $s5, 0x1f0
    (0x8007EC3C, 0xA465020A, 'SL'          ),  # sh $a1, 0x20a($v1)
    (0x8007EE04, 0xA443020A, 'SL'          ),  # sh $v1, 0x20a($v0)
    (0x8007EE40, 0xA443020A, 'SL'          ),  # sh $v1, 0x20a($v0)
    (0x8007EFA4, 0xA440020A, 'SL'          ),  # sh $zero, 0x20a($v0)
    (0x8007EFD4, 0xA443020A, 'SL'          ),  # sh $v1, 0x20a($v0)
    (0x8007EFF4, 0xA443020A, 'SL'          ),  # sh $v1, 0x20a($v0)
    (0x8007F054, 0xA462020A, 'SL'          ),  # sh $v0, 0x20a($v1)
    (0x8007F148, 0xA451020A, 'SL'          ),  # sh $s1, 0x20a($v0)
    (0x8007F4C8, 0x84E6020A, 'SL'          ),  # lh $a2, 0x20a($a3)
    (0x8007F4CC, 0x84A2020A, 'SL'          ),  # lh $v0, 0x20a($a1)
    (0x8007F4F0, 0x94A2020A, 'SL'          ),  # lhu $v0, 0x20a($a1)
    (0x8007F500, 0xA4E2020A, 'SL'          ),  # sh $v0, 0x20a($a3)
    (0x8007F504, 0xA4B0020A, 'SL'          ),  # sh $s0, 0x20a($a1)
    (0x8007F570, 0x84E6020A, 'SL'          ),  # lh $a2, 0x20a($a3)
    (0x8007F574, 0x84A2020A, 'SL'          ),  # lh $v0, 0x20a($a1)
    (0x8007F598, 0x94A3020A, 'SL'          ),  # lhu $v1, 0x20a($a1)
    (0x8007F5A8, 0xA4E3020A, 'SL'          ),  # sh $v1, 0x20a($a3)
    (0x8007F5AC, 0xA4B0020A, 'SL'          ),  # sh $s0, 0x20a($a1)
    (0x8007F638, 0xA451020A, 'SL'          ),  # sh $s1, 0x20a($v0)
    (0x8007F7E4, 0x9442020A, 'SL'          ),  # lhu $v0, 0x20a($v0)
    (0x8007F7EC, 0xA462020A, 'SL'          ),  # sh $v0, 0x20a($v1)
    (0x8007F81C, 0xA451020A, 'SL'          ),  # sh $s1, 0x20a($v0)
    (0x8007F908, 0x8482020A, 'SL'          ),  # lh $v0, 0x20a($a0)
    (0x8007F9B8, 0x9482020A, 'SL'          ),  # lhu $v0, 0x20a($a0)
    (0x8007FB68, 0x9442020A, 'SL'          ),  # lhu $v0, 0x20a($v0)
    (0x800826E0, 0x8464020A, 'SL'          ),  # lh $a0, 0x20a($v1)
    (0x80083FB8, 0x8464020A, 'SL'          ),  # lh $a0, 0x20a($v1)
    (0x80084B90, 0x8443020A, 'SL'          ),  # lh $v1, 0x20a($v0)
    (0x80086140, 0x8443020A, 'SL'          ),  # lh $v1, 0x20a($v0)
    (0x8008BA08, 0x8443020A, 'SL'          ),  # lh $v1, 0x20a($v0)
    (0x8008BAB8, 0x8462020A, 'SL'          ),  # lh $v0, 0x20a($v1)
    (0x8008C5BC, 0x8442020A, 'SL'          ),  # lh $v0, 0x20a($v0)
    (0x8008DEB0, 0x8622020A, 'SL'          ),  # lh $v0, 0x20a($s1)
    (0x8008DEB4, 0x9623020A, 'SL'          ),  # lhu $v1, 0x20a($s1)
    (0x8008DF18, 0x9642020A, 'SL'          ),  # lhu $v0, 0x20a($s2)
    (0x8008E898, 0x9642020A, 'SL'          ),  # lhu $v0, 0x20a($s2)
    # other per-id arrays in the object
    (0x8008D364, 0x84620478, 'SEEN'        ),  # lh $v0, 0x478($v1)
    (0x8008D378, 0xA4640478, 'SEEN'        ),  # sh $a0, 0x478($v1)
    (0x8007F154, 0xA44006E6, 'FL'          ),  # sh $zero, 0x6e6($v0)
    (0x8007F810, 0xA45406E6, 'FL'          ),  # sh $s4, 0x6e6($v0)
    (0x8008EE94, 0x844206E6, 'FL'          ),  # lh $v0, 0x6e6($v0)
    (0x800809E0, 0x805E478C, 'EC'          ),  # lb $fp, 0x478c($v0)
    (0x80084B08, 0x8050478C, 'EC'          ),  # lb $s0, 0x478c($v0)
    (0x8008C4B0, 0xA222478C, 'EC'          ),  # sb $v0, 0x478c($s1)
    (0x80086924, 0x80420BA8, 'BA8'         ),  # lb $v0, 0xba8($v0)
    (0x8008BE94, 0xA2200BA8, 'BA8'         ),  # sb $zero, 0xba8($s1)
    (0x8008BEB0, 0xA2220BA8, 'BA8'         ),  # sb $v0, 0xba8($s1)
    (0x800803B4, 0x80630CA1, 'CA1'         ),  # lb $v1, 0xca1($v1)
    (0x80087190, 0x80640CA1, 'CA1'         ),  # lb $a0, 0xca1($v1)
    (0x8008BCE4, 0xA0620CA1, 'CA1'         ),  # sb $v0, 0xca1($v1)
    (0x80080450, 0x8C431850, 'SC'          ),  # lw $v1, 0x1850($v0)
    (0x8008BD1C, 0xAC621850, 'SC'          ),  # sw $v0, 0x1850($v1)
    # id bounds and wheel sentinels
    (0x8007EC34, 0x241100F8, 'S'           ),  # addiu $s1, $zero, 0xf8
    (0x8007F084, 0x284200F9, 'S'           ),  # slti $v0, $v0, 0xf9
    (0x8007F090, 0x240200F8, 'S'           ),  # addiu $v0, $zero, 0xf8
    (0x8007F224, 0x240200F9, 'S'           ),  # addiu $v0, $zero, 0xf9
    (0x8007F280, 0x240200F9, 'S'           ),  # addiu $v0, $zero, 0xf9
    (0x8007F298, 0x240200F9, 'S'           ),  # addiu $v0, $zero, 0xf9
    (0x8007F2AC, 0x240200F9, 'S'           ),  # addiu $v0, $zero, 0xf9
    (0x8007F478, 0x2A2200F9, 'S'           ),  # slti $v0, $s1, 0xf9
    (0x8007F62C, 0x241100FA, 'S'           ),  # addiu $s1, $zero, 0xfa
    (0x8007F838, 0x2A2200F9, 'S'           ),  # slti $v0, $s1, 0xf9
    (0x8007F974, 0x244200FB, 'S'           ),  # addiu $v0, $v0, 0xfb
    (0x8007FA5C, 0x24A2FF05, 'N'           ),  # addiu $v0, $a1, -0xfb
    (0x8007FAE0, 0x28A200FB, 'S'           ),  # slti $v0, $a1, 0xfb
    (0x800809D4, 0x2C8200F9, 'S'           ),  # sltiu $v0, $a0, 0xf9
    (0x80081868, 0x2A0200F9, 'S'           ),  # slti $v0, $s0, 0xf9
    (0x80081EA0, 0x284200F9, 'S'           ),  # slti $v0, $v0, 0xf9
    (0x80082538, 0x288200F9, 'S'           ),  # slti $v0, $a0, 0xf9
    (0x80083E70, 0x284200F9, 'S'           ),  # slti $v0, $v0, 0xf9
    (0x80085254, 0x288200FA, 'S'           ),  # slti $v0, $a0, 0xfa
    (0x80085370, 0x284200F9, 'S'           ),  # slti $v0, $v0, 0xf9
    (0x800858A4, 0x2AC200F9, 'S'           ),  # slti $v0, $s6, 0xf9
    (0x800858D4, 0x2A4200F9, 'S'           ),  # slti $v0, $s2, 0xf9
    (0x80085920, 0x2A4200FB, 'S'           ),  # slti $v0, $s2, 0xfb
    (0x80085928, 0x240200FA, 'S'           ),  # addiu $v0, $zero, 0xfa
    (0x80085A60, 0x2AC200FB, 'S'           ),  # slti $v0, $s6, 0xfb
    (0x80085AA0, 0x240200FA, 'S'           ),  # addiu $v0, $zero, 0xfa
    (0x80086818, 0x284200F9, 'S'           ),  # slti $v0, $v0, 0xf9
    (0x80086AF8, 0x288200FB, 'S'           ),  # slti $v0, $a0, 0xfb
    (0x80086B00, 0x240200FA, 'S'           ),  # addiu $v0, $zero, 0xfa
    (0x80086B64, 0x2442FF05, 'N'           ),  # addiu $v0, $v0, -0xfb
    (0x80086B98, 0x2482FF05, 'N'           ),  # addiu $v0, $a0, -0xfb
    (0x80087094, 0x288200F9, 'S'           ),  # slti $v0, $a0, 0xf9
    (0x800873A8, 0x288200FA, 'S'           ),  # slti $v0, $a0, 0xfa
    (0x80087830, 0x240200FF, 'S'           ),  # addiu $v0, $zero, 0xff
    (0x80087874, 0x284200F9, 'S'           ),  # slti $v0, $v0, 0xf9
    (0x80089208, 0x2C8200F9, 'S'           ),  # sltiu $v0, $a0, 0xf9
    (0x80089ADC, 0x28A200F9, 'S'           ),  # slti $v0, $a1, 0xf9
    (0x80089B98, 0x2A6200F9, 'S'           ),  # slti $v0, $s3, 0xf9
    (0x8008BA3C, 0x284200F9, 'S'           ),  # slti $v0, $v0, 0xf9
    (0x8008BB44, 0x24B000FB, 'S'           ),  # addiu $s0, $a1, 0xfb
    (0x8008BD74, 0x2A8200F9, 'S'           ),  # slti $v0, $s4, 0xf9
    (0x8008BECC, 0x2A0200F9, 'S'           ),  # slti $v0, $s0, 0xf9
    (0x8008C128, 0x2A0200F9, 'S'           ),  # slti $v0, $s0, 0xf9
    (0x8008C4CC, 0x2A0200F9, 'S'           ),  # slti $v0, $s0, 0xf9
    (0x8008C624, 0x284200F9, 'S'           ),  # slti $v0, $v0, 0xf9
    (0x8008D930, 0x2A0200FB, 'S'           ),  # slti $v0, $s0, 0xfb
    (0x8008DA50, 0x24A2FF05, 'N'           ),  # addiu $v0, $a1, -0xfb
    (0x8008DAD8, 0x2462FF05, 'N'           ),  # addiu $v0, $v1, -0xfb
    (0x8008DEF0, 0x288200F9, 'S'           ),  # slti $v0, $a0, 0xf9
    (0x8008E75C, 0x288200F9, 'S'           ),  # slti $v0, $a0, 0xf9
    (0x8008E88C, 0x284200F9, 'S'           ),  # slti $v0, $v0, 0xf9
    (0x8008EB40, 0x284200F9, 'S'           ),  # slti $v0, $v0, 0xf9
    (0x8008EE74, 0x2E0200F9, 'S'           ),  # sltiu $v0, $s0, 0xf9
    (0x8008F320, 0x2A0200FB, 'S'           ),  # slti $v0, $s0, 0xfb
    (0x8008F788, 0x284200FB, 'S'           ),  # slti $v0, $v0, 0xfb
    (0x8008F8A4, 0x28A200FA, 'S'           ),  # slti $v0, $a1, 0xfa
    (0x8008FAAC, 0x284200FB, 'S'           ),  # slti $v0, $v0, 0xfb
    (0x8008FAC4, 0x284200FB, 'S'           ),  # slti $v0, $v0, 0xfb
    (0x8008FAFC, 0x284200FB, 'S'           ),  # slti $v0, $v0, 0xfb
    (0x8008FB24, 0x284200FB, 'S'           ),  # slti $v0, $v0, 0xfb
    (0x8008FC84, 0x284200FB, 'S'           ),  # slti $v0, $v0, 0xfb
    (0x8008FCAC, 0x286200F9, 'S'           ),  # slti $v0, $v1, 0xf9
    (0x8008FCB4, 0x240200FA, 'S'           ),  # addiu $v0, $zero, 0xfa
    (0x8008FE30, 0x2A0200FB, 'S'           ),  # slti $v0, $s0, 0xfb
    (0x8008FE90, 0x288200FB, 'S'           ),  # slti $v0, $a0, 0xfb
    (0x8008FECC, 0x288200FB, 'S'           ),  # slti $v0, $a0, 0xfb
    (0x8008FF34, 0x24A2FF05, 'N'           ),  # addiu $v0, $a1, -0xfb
    (0x8008FFBC, 0x2462FF05, 'N'           ),  # addiu $v0, $v1, -0xfb
    (0x8009005C, 0x2602FF05, 'N'           ),  # addiu $v0, $s0, -0xfb
    (0x800900E4, 0x240200FA, 'S'           ),  # addiu $v0, $zero, 0xfa
    (0x800903AC, 0x240200F9, 'S'           ),  # addiu $v0, $zero, 0xf9
    (0x800903D0, 0x240200F9, 'S'           ),  # addiu $v0, $zero, 0xf9
    (0x800903E0, 0x284200F9, 'S'           ),  # slti $v0, $v0, 0xf9
    # banner cache (u8 id pairs -> u16 id pairs)
    (0x80094D64, 0x24452AF0, 'bc_base'     ),  # addiu $a1, $v0, 0x2af0
    (0x80094D7C, 0xA0A60000, 'bc_half'     ),  # sb $a2, ($a1)
    (0x80094D80, 0xA0A60001, 'bc_half'     ),  # sb $a2, 1($a1)
    (0x80094D8C, 0x24A50002, 'bc_step'     ),  # addiu $a1, $a1, 2
    (0x80094D98, 0x24422B00, 'bc_base'     ),  # addiu $v0, $v0, 0x2b00
    (0x80094DA0, 0xA0430000, 'bc_half'     ),  # sb $v1, ($v0)
    (0x80094DA4, 0xA0430001, 'bc_half'     ),  # sb $v1, 1($v0)
    (0x80094DB0, 0x24420002, 'bc_step'     ),  # addiu $v0, $v0, 2
    (0x80094DBC, 0x24422B20, 'bc_base'     ),  # addiu $v0, $v0, 0x2b20
    (0x80094DC4, 0xA0430000, 'bc_half'     ),  # sb $v1, ($v0)
    (0x80094DC8, 0xA0430001, 'bc_half'     ),  # sb $v1, 1($v0)
    (0x80094DD4, 0x24420002, 'bc_step'     ),  # addiu $v0, $v0, 2
    (0x80094DE0, 0x24422B38, 'bc_base'     ),  # addiu $v0, $v0, 0x2b38
    (0x80094DE8, 0xA0430000, 'bc_half'     ),  # sb $v1, ($v0)
    (0x80094DEC, 0xA0430001, 'bc_half'     ),  # sb $v1, 1($v0)
    (0x80094DF8, 0x24420002, 'bc_step'     ),  # addiu $v0, $v0, 2
    (0x80094E2C, 0x24422AF0, 'bc_base'     ),  # addiu $v0, $v0, 0x2af0
    (0x80094E30, 0x2442000F, 'bc_step'     ),  # addiu $v0, $v0, 0xf
    (0x80094E34, 0xA0430000, 'bc_half'     ),  # sb $v1, ($v0)
    (0x80094E40, 0x2442FFFE, 'bc_step'     ),  # addiu $v0, $v0, -2
    (0x80094E70, 0x24422B00, 'bc_base'     ),  # addiu $v0, $v0, 0x2b00
    (0x80094E74, 0x24420001, 'bc_step'     ),  # addiu $v0, $v0, 1
    (0x80094E84, 0xA0470000, 'bc_half'     ),  # sb $a3, ($v0)
    (0x80094E90, 0x24420002, 'bc_step'     ),  # addiu $v0, $v0, 2
    (0x80094EBC, 0x24422B20, 'bc_base'     ),  # addiu $v0, $v0, 0x2b20
    (0x80094EC0, 0x24420017, 'bc_step'     ),  # addiu $v0, $v0, 0x17
    (0x80094EC4, 0xA0430000, 'bc_half'     ),  # sb $v1, ($v0)
    (0x80094ED0, 0x2442FFFE, 'bc_step'     ),  # addiu $v0, $v0, -2
    (0x80094EFC, 0x24422B38, 'bc_base'     ),  # addiu $v0, $v0, 0x2b38
    (0x80094F00, 0x24420007, 'bc_step'     ),  # addiu $v0, $v0, 7
    (0x80094F04, 0xA0430000, 'bc_half'     ),  # sb $v1, ($v0)
    (0x80094F10, 0x2442FFFE, 'bc_step'     ),  # addiu $v0, $v0, -2
    (0x80094F64, 0x24442AF0, 'bc_base'     ),  # addiu $a0, $v0, 0x2af0
    (0x80094F68, 0x90820000, 'bc_half'     ),  # lbu $v0, ($a0)
    (0x80094F84, 0x24840002, 'bc_step'     ),  # addiu $a0, $a0, 2
    (0x80094FA0, 0x24632B00, 'bc_base'     ),  # addiu $v1, $v1, 0x2b00
    (0x80094FA4, 0x90620000, 'bc_half'     ),  # lbu $v0, ($v1)
    (0x80094FE4, 0x24630002, 'bc_step'     ),  # addiu $v1, $v1, 2
    (0x80094FF8, 0x24442B20, 'bc_base'     ),  # addiu $a0, $v0, 0x2b20
    (0x80094FFC, 0x90820000, 'bc_half'     ),  # lbu $v0, ($a0)
    (0x80095018, 0x24840002, 'bc_step'     ),  # addiu $a0, $a0, 2
    (0x8009502C, 0x24442B38, 'bc_base'     ),  # addiu $a0, $v0, 0x2b38
    (0x80095030, 0x90820000, 'bc_half'     ),  # lbu $v0, ($a0)
    (0x8009504C, 0x24840002, 'bc_step'     ),  # addiu $a0, $a0, 2
    (0x80096034, 0x24842AF0, 'bc_base'     ),  # addiu $a0, $a0, 0x2af0
    (0x80096040, 0x00021040, 'bc_sll'      ),  # sll $v0, $v0, 1
    (0x8009604C, 0xA0870001, 'bc_half'     ),  # sb $a3, 1($a0)
    (0x80096064, 0x24632B00, 'bc_base'     ),  # addiu $v1, $v1, 0x2b00
    (0x80096068, 0x00021040, 'bc_sll'      ),  # sll $v0, $v0, 1
    (0x80096074, 0xA0670001, 'bc_half'     ),  # sb $a3, 1($v1)
    (0x800960AC, 0x24842B20, 'bc_base'     ),  # addiu $a0, $a0, 0x2b20
    (0x800960B8, 0x00021040, 'bc_sll'      ),  # sll $v0, $v0, 1
    (0x800960C4, 0xA0870001, 'bc_half'     ),  # sb $a3, 1($a0)
    (0x800960D8, 0x24842B38, 'bc_base'     ),  # addiu $a0, $a0, 0x2b38
    (0x800960E4, 0x00021040, 'bc_sll'      ),  # sll $v0, $v0, 1
    (0x800960F0, 0xA0870001, 'bc_half'     ),  # sb $a3, 1($a0)
    (0x80096138, 0x24842AF0, 'bc_base'     ),  # addiu $a0, $a0, 0x2af0
    (0x8009614C, 0x24842B00, 'bc_base'     ),  # addiu $a0, $a0, 0x2b00
    (0x80096178, 0x24842B20, 'bc_base'     ),  # addiu $a0, $a0, 0x2b20
    (0x800961A4, 0x24842AF0, 'bc_base'     ),  # addiu $a0, $a0, 0x2af0
    (0x800961D4, 0x24842B38, 'bc_base'     ),  # addiu $a0, $a0, 0x2b38
    (0x80095DC4, 0x24500001, 'bc_step'     ),  # addiu $s0, $v0, 1
    (0x80095DC8, 0x92040000, 'bc_half'     ),  # lbu $a0, ($s0)
    (0x80095E2C, 0x26100002, 'bc_step'     ),  # addiu $s0, $s0, 2
    (0x80095EE0, 0x00111040, 'bc_sll'      ),  # sll $v0, $s1, 1
    (0x80095EEC, 0x90450001, 'bc_half'     ),  # lbu $a1, 1($v0)
    (0x80095348, 0x00141040, 'bc_sll'      ),  # sll $v0, $s4, 1
    (0x800954B4, 0x24632AF0, 'bc_base'     ),  # addiu $v1, $v1, 0x2af0
    (0x800954C4, 0xA0750000, 'bc_half'     ),  # sb $s5, ($v1)
    (0x800955D4, 0x00131040, 'bc_sll'      ),  # sll $v0, $s3, 1
    (0x80095798, 0x24632B00, 'bc_base'     ),  # addiu $v1, $v1, 0x2b00
    (0x800957A8, 0xA0740000, 'bc_half'     ),  # sb $s4, ($v1)
    (0x800958A8, 0x00131040, 'bc_sll'      ),  # sll $v0, $s3, 1
    (0x80095A40, 0x24632B20, 'bc_base'     ),  # addiu $v1, $v1, 0x2b20
    (0x80095A50, 0xA0750000, 'bc_half'     ),  # sb $s5, ($v1)
    (0x80095B4C, 0x0014F040, 'bc_sll'      ),  # sll $fp, $s4, 1
    (0x80095CB8, 0x24632B38, 'bc_base'     ),  # addiu $v1, $v1, 0x2b38
    (0x80095CC4, 0xA0750000, 'bc_half'     ),  # sb $s5, ($v1)
]

# Stack frames grown to hold NID-entry s16 lists (sp-relative immediates past the first list).
STACK_A8008 = [
    (0x800A8008, 0x27BDFDD0),  # addiu $sp, $sp, -0x230
    (0x800A800C, 0xAFB30214),  # sw $s3, 0x214($sp)
    (0x800A8014, 0xAFB60220),  # sw $s6, 0x220($sp)
    (0x800A801C, 0xAFB5021C),  # sw $s5, 0x21c($sp)
    (0x800A8024, 0xAFB70224),  # sw $s7, 0x224($sp)
    (0x800A802C, 0xAFBE0228),  # sw $fp, 0x228($sp)
    (0x800A8038, 0xAFBF022C),  # sw $ra, 0x22c($sp)
    (0x800A803C, 0xAFB40218),  # sw $s4, 0x218($sp)
    (0x800A8040, 0xAFB20210),  # sw $s2, 0x210($sp)
    (0x800A8044, 0xAFB1020C),  # sw $s1, 0x20c($sp)
    (0x800A8048, 0xAFB00208),  # sw $s0, 0x208($sp)
    (0x800A8304, 0x8FBF022C),  # lw $ra, 0x22c($sp)
    (0x800A8308, 0x8FBE0228),  # lw $fp, 0x228($sp)
    (0x800A830C, 0x8FB70224),  # lw $s7, 0x224($sp)
    (0x800A8310, 0x8FB60220),  # lw $s6, 0x220($sp)
    (0x800A8314, 0x8FB5021C),  # lw $s5, 0x21c($sp)
    (0x800A8318, 0x8FB40218),  # lw $s4, 0x218($sp)
    (0x800A831C, 0x8FB30214),  # lw $s3, 0x214($sp)
    (0x800A8320, 0x8FB20210),  # lw $s2, 0x210($sp)
    (0x800A8324, 0x8FB1020C),  # lw $s1, 0x20c($sp)
    (0x800A8328, 0x8FB00208),  # lw $s0, 0x208($sp)
    (0x800A8330, 0x27BD0230),  # addiu $sp, $sp, 0x230
]
STACK_A8334 = [
    (0x800A8334, 0x27BDF9E8),  # addiu $sp, $sp, -0x618
    (0x800A8338, 0xAFB5060C),  # sw $s5, 0x60c($sp)
    (0x800A8340, 0xAFB40608),  # sw $s4, 0x608($sp)
    (0x800A8348, 0xAFB60610),  # sw $s6, 0x610($sp)
    (0x800A8350, 0xAFB30604),  # sw $s3, 0x604($sp)
    (0x800A8358, 0xAFB105FC),  # sw $s1, 0x5fc($sp)
    (0x800A8364, 0xAFB20600),  # sw $s2, 0x600($sp)
    (0x800A836C, 0xAFBF0614),  # sw $ra, 0x614($sp)
    (0x800A8370, 0xAFB005F8),  # sw $s0, 0x5f8($sp)
    (0x800A8468, 0x27AB0208),  # addiu $t3, $sp, 0x208
    (0x800A846C, 0x27AA0400),  # addiu $t2, $sp, 0x400
    (0x800A84F4, 0x27AB0208),  # addiu $t3, $sp, 0x208
    (0x800A84F8, 0x27AA0400),  # addiu $t2, $sp, 0x400
    (0x800A8588, 0x27A40208),  # addiu $a0, $sp, 0x208
    (0x800A85C4, 0x8FBF0614),  # lw $ra, 0x614($sp)
    (0x800A85C8, 0x8FB60610),  # lw $s6, 0x610($sp)
    (0x800A85CC, 0x8FB5060C),  # lw $s5, 0x60c($sp)
    (0x800A85D0, 0x8FB40608),  # lw $s4, 0x608($sp)
    (0x800A85D4, 0x8FB30604),  # lw $s3, 0x604($sp)
    (0x800A85D8, 0x8FB20600),  # lw $s2, 0x600($sp)
    (0x800A85DC, 0x8FB105FC),  # lw $s1, 0x5fc($sp)
    (0x800A85E0, 0x8FB005F8),  # lw $s0, 0x5f8($sp)
    (0x800A85E8, 0x27BD0618),  # addiu $sp, $sp, 0x618
    (0x800A842C, 0xA4730208),  # sh $s3, 0x208($v1) (sp + 2i)
    (0x800A8438, 0xA4620400),  # sh $v0, 0x400($v1) (sp + 2i)
]


# ---------------------------------------------------------------- CLI
def cmd_layout(a):
    print(Layout(songs_to_nid(a.songs)).describe())


def cmd_check(a):
    print(check(bytearray(open(a.image, "rb").read())))


def cmd_apply(a):
    img = bytearray(open(a.input, "rb").read())
    n, m = apply(img, songs_to_nid(a.songs))
    print(f"idcap: {n} words, mp3tab: {m} words")
    songcap.regenerate_checksum(img, open(a.card, "rb").read())
    open(a.output, "wb").write(img)
    print(f"wrote {a.output}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    lp = sub.add_parser("layout")
    lp.add_argument("--songs", type=int, required=True)
    c = sub.add_parser("check")
    c.add_argument("image")
    ap = sub.add_parser("apply")
    ap.add_argument("input")
    ap.add_argument("output")
    ap.add_argument("--songs", type=int, required=True)
    ap.add_argument("--card", default=os.path.join(songcap.SOURCE, "workspace", "base", "8C"))
    a = p.parse_args()
    {"layout": cmd_layout, "check": cmd_check, "apply": cmd_apply}[a.cmd](a)


if __name__ == "__main__":
    main()
