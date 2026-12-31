"""Custom Select Music folders on EXTREME: any folder layout in the version sort (build --folders).

Stock version sort (docs/mods.md "Select Music sorts"): the wheel builder FUN_8007ebc4 gives each
song a group key from its record flags, 0x41 + the index of its lowest series bit from 0x200 up
(0x41 1stMIX .. 0x54 MAMBO A GO GO, 0x55 for no bit) in the chain at 0x8007f2b8..0x8007f458, and
regroups the wheel by that key, ascending. The folder label drawer FUN_8007fbac copies the 20-entry
table at 0x800159b0 to the stack and draws entry (key - 0x41): {texture slot, u, v} of a 192x32
cell, all in gpct/select/msla2_16 (slot 71, 576x224 = 3x7 cells; one cell, u 384 v 192, unused).

This patch moves the folder choice to the build. Each song's folder number n (1..MAX_FOLDERS) goes
into the top bits of record +0x1a, above the title rank that tools/patch/wheelsort.py keeps there
(pad_1a = rank | n << 10; ranks stay below 1024). The program then:

  0x8007f268  nop                 -> andi a1, a1, 0x3ff     ABC sort: the rank alone (load delay slot)
  0x8007f2b8  lw v1, 0x24(a0)     -> srl  v0, a1, 10        version sort: key = 0x40 + n
  0x8007f2bc  nop                 -> j    0x8007f458        (the stock store of the key)
  0x8007f2c0  andi v0, v1, 0x200  -> addiu v0, v0, 0x40
  0x8007f2c4..0x8007f458          the rest of the series-bit chain, now unreachable, holds the
                                  label table: MAX_FOLDERS entries of {slot, u, v} at TABLE
  0x8007fc64  addiu a1, sp, 0x20  -> lui a1, 0x8008         the drawer reads TABLE, not the stack copy
  0x8007fc6c  lw v0, 0(a1)        -> lw v0, -0xd38(a1)
  0x8007fc7c  lw a0, 4(a1)        -> lw a0, -0xd34(a1)
  0x8007fca0  lw v0, 8(a1)        -> lw v0, -0xd30(a1)

The version sort's primary key (0x8007f2b0, wheelsort) subtracts the whole halfword, so songs in
one folder keep title order: they share n. Nothing reads +0x1a elsewhere. No loops are added.

    python tools/patch/folderwheel.py check <8GP image>
"""
import hashlib
import struct
import sys

BASE = 0x80010000
FILE0 = 0x80800
RANK_BITS = 10                       # rank (1..505 with --songcap) below, folder number above
TABLE = 0x8007F2C8
TABLE_END = 0x8007F458
MAX_FOLDERS = (TABLE_END - TABLE) // 12          # 33
STOCK_TABLE = 0x800159B0                         # the 20 stock entries (key 0x41..0x54)
LABEL_SLOT = 71                                  # gpct/select/msla2_16
CHAIN = (0x8007F2B8, 0x8007F458)
CHAIN_SHA1 = "bb2ce2807e16b54be15065f2f36a2534a8624137"   # the stock series-bit chain in 8GP
WHEELSORT_LHU = (0x8007F15C, 0x9485001A)                 # tools/patch/wheelsort.py must be applied

CODE = [                                     # (address, stock, patched); chain words checked by hash
    (0x8007F268, 0x00000000, 0x30A503FF),    # andi a1, a1, 0x3ff
    (0x8007F2B8, None, 0x00051282),          # srl v0, a1, 10
    (0x8007F2BC, None, 0x0801FD16),          # j 0x8007f458
    (0x8007F2C0, None, 0x24420040),          # addiu v0, v0, 0x40
    (0x8007F2C4, None, 0x00000000),          # (never reached)
    (0x8007FC64, 0x27A50020, 0x3C058008),    # lui a1, 0x8008
    (0x8007FC6C, 0x8CA20000, 0x8CA2F2C8),    # lw v0, -0xd38(a1)    TABLE + 0
    (0x8007FC7C, 0x8CA40004, 0x8CA4F2CC),    # lw a0, -0xd34(a1)    TABLE + 4
    (0x8007FCA0, 0x8CA20008, 0x8CA2F2D0),    # lw v0, -0xd30(a1)    TABLE + 8
]
assert (0x80080000 - 0xD38) == TABLE


def off(a):
    return FILE0 + (a - BASE)


def _w(img, a):
    return struct.unpack_from("<I", img, off(a))[0]


def check(img):
    """stock / patched / unknown."""
    if bytes(img[0x80000:0x80008]) != b"PS-X EXE":
        return "unknown"
    if all(_w(img, a) == p for a, _, p in CODE):
        return "patched"
    chain = bytes(img[off(CHAIN[0]):off(CHAIN[1])])
    if hashlib.sha1(chain).hexdigest() == CHAIN_SHA1 and all(_w(img, a) == s for a, s, _ in CODE if s is not None):
        return "stock"
    return "unknown"


def stock_entries(img):
    """The 20 stock label entries [(slot, u, v)], by series bit 0x200 .. 0x10000000."""
    return [struct.unpack_from("<3i", img, off(STOCK_TABLE) + 12 * i) for i in range(20)]


def apply(img: bytearray, entries):
    """Patch in place. entries: [(slot, u, v)] for folder numbers 1..len(entries), in wheel order."""
    if not 1 <= len(entries) <= MAX_FOLDERS:
        raise ValueError(f"folders: {len(entries)} folders; the table holds 1..{MAX_FOLDERS}")
    if _w(img, WHEELSORT_LHU[0]) != WHEELSORT_LHU[1]:
        raise ValueError("folders: needs tools/patch/wheelsort.py (record +0x1a in the sort keys)")
    state = check(img)
    if state == "unknown":
        raise ValueError("folders: the wheel builder or label drawer isn't EXTREME PRO's stock code")
    if state == "stock":
        for a, _, new in CODE:
            struct.pack_into("<I", img, off(a), new)
    table = bytearray(TABLE_END - TABLE)
    for i, (slot, u, v) in enumerate(entries):
        struct.pack_into("<3i", table, 12 * i, slot, u, v)
    img[off(TABLE):off(TABLE_END)] = table
    return len(entries)


def pack(rank, n):
    """Record +0x1a for a song with title rank `rank` in folder number n (1-based)."""
    if not 0 <= rank < (1 << RANK_BITS):
        raise ValueError(f"folders: title rank {rank} doesn't fit {RANK_BITS} bits")
    if not 1 <= n <= MAX_FOLDERS:
        raise ValueError(f"folders: folder number {n} out of 1..{MAX_FOLDERS}")
    return rank | (n << RANK_BITS)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "check":
        print(check(bytearray(open(sys.argv[2], "rb").read())))
    else:
        print(__doc__)
        sys.exit(2)
