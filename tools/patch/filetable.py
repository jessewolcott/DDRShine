"""Flash file-table patch for the EXTREME PRO game program (onboard flash image 8GP).

The flash file table (16-byte entries {u32 hash, u16 sector, u16 device, u32 flags, u32 size},
sorted by hash, ended by an all-zero entry) lives at onboard sector 0x1fc8 (0xFE4000).
Stock, the game reads 16 sectors of it (0x8000 bytes) into RAM 0x80142be0 and counts at most
0x800 entries, so a library is limited to 2,047 flash files. See docs/file-table.md.

Patch `filetable` (7 words, each asserted against the stock value):
  FUN_8002b0c0 (loader, called once at boot from FUN_8002d0cc with sector 0x1fc8)
    0x8002b0d4  lui   $s0, 0x8014          -> lui   $s0, hi(RAM)
    0x8002b0dc  addiu $s2, $s0, 0x2be0     -> addiu $s2, $s0, lo(RAM)
    0x8002b0e0  addiu $a1, $zero, 0x10     -> addiu $a1, $zero, SECTORS   (sectors to read)
    0x8002b0fc  lw    $v1, 0x2be0($s0)     -> lw    $v1, lo(RAM)($s0)
    0x8002b128  sltiu $v0, $a1, 0x800      -> sltiu $v0, $a1, ENTRIES     (entry count limit)
  FUN_8002abe4 (lookup by name hash, binary search over the RAM copy)
    0x8002ac58  lui   $t6, 0x8014          -> lui   $t6, hi(RAM)
    0x8002ac70  addiu $t2, $t6, 0x2be0     -> addiu $t2, $t6, lo(RAM)
These are the only code references to the table buffer (whole-program scan, docs/file-table.md).

New layout:
  flash  the table stays at sector 0x1fc8 and may grow to 0xFF0000 (24 sectors, 3,072 entries).
         0xFF0000 holds a second, unrelated 557-entry table (identical in EXTREME and MAX2), and
         the boot loader reads 32 sectors from 0x1fc8, covering both: so 0xFF0000 is the hard end.
         The checksum balancing bytes move from 0xFEF000 to 0xFFF000 when the table reaches them.
  RAM    0x80200000-0x8020C000, in 0x801fd000-0x80210000: boot-loader leftovers that the program
         never references (docs/song-cap.md "Free RAM"). It doesn't overlap idcap/songcap.

Usage:
  python tools/patch/filetable.py check IMAGE
  python tools/patch/filetable.py apply IN OUT
"""
import argparse
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "tools", "disc"))

TEXT_OFFSET = 0x80800
TEXT_ADDR = 0x80010000

STOCK_RAM = 0x80142BE0
STOCK_SECTORS = 0x10
STOCK_ENTRIES = 0x800          # counted entries; the builder keeps one zero terminator inside
RAM = 0x80200000
SECTORS = 0x18                 # 0xC000 bytes: 0xFE4000..0xFF0000
ENTRIES = SECTORS * 0x800 // 16   # 3072
MAX_FILES = ENTRIES - 1        # one all-zero terminator
TABLE_START = 0xFE4000
TABLE_LIMIT = TABLE_START + SECTORS * 0x800   # 0xFF0000
COMP_MOVED = range(0xFFF000, 0x1000000)       # checksum balancing bytes when the table is big
RAM_REGION = (0x801FD000, 0x80210000)

OP_LUI, OP_ADDIU, OP_SLTIU, OP_LW = 0x0F, 0x09, 0x0B, 0x23


def _addr(a):
    return TEXT_OFFSET + (a - TEXT_ADDR)


def _imm(w, v):
    return (w & 0xFFFF0000) | (v & 0xFFFF)


def _hi(a):
    return ((a + 0x8000) >> 16) & 0xFFFF


def _lo(a):
    return a & 0xFFFF


# (address, opcode, stock immediate, new immediate)
def sites(ram=RAM, sectors=SECTORS, entries=ENTRIES):
    assert RAM_REGION[0] <= ram and ram + sectors * 0x800 <= RAM_REGION[1]
    assert entries * 16 <= sectors * 0x800
    return [
        (0x8002B0D4, OP_LUI, _hi(STOCK_RAM), _hi(ram)),
        (0x8002B0DC, OP_ADDIU, _lo(STOCK_RAM), _lo(ram)),
        (0x8002B0E0, OP_ADDIU, STOCK_SECTORS, sectors),
        (0x8002B0FC, OP_LW, _lo(STOCK_RAM), _lo(ram)),
        (0x8002B128, OP_SLTIU, STOCK_ENTRIES, entries),
        (0x8002AC58, OP_LUI, _hi(STOCK_RAM), _hi(ram)),
        (0x8002AC70, OP_ADDIU, _lo(STOCK_RAM), _lo(ram)),
    ]


def state(img) -> str:
    """'stock', 'patched' or 'unknown'."""
    got = [struct.unpack_from("<I", img, _addr(a))[0] for a, *_ in sites()]
    if all(w >> 26 == op and w & 0xFFFF == old for w, (a, op, old, new) in zip(got, sites())):
        return "stock"
    if all(w >> 26 == op and w & 0xFFFF == new for w, (a, op, old, new) in zip(got, sites())):
        return "patched"
    return "unknown"


def apply(img: bytearray) -> int:
    """Patch an 8GP image in place (idempotent). Returns the number of words changed."""
    st = state(img)
    if st == "patched":
        return 0
    if st != "stock":
        raise SystemExit("filetable: the program doesn't match the stock EXTREME PRO words")
    n = 0
    for a, op, old, new in sites():
        o = _addr(a)
        w = struct.unpack_from("<I", img, o)[0]
        assert w >> 26 == op and w & 0xFFFF == old, f"{a:08x}: unexpected {w:08x}"
        struct.pack_into("<I", img, o, _imm(w, new))
        n += 1
    return n


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("image")
    a = sub.add_parser("apply")
    a.add_argument("src")
    a.add_argument("dst")
    args = ap.parse_args(argv)
    if args.cmd == "check":
        print(state(open(args.image, "rb").read()))
    else:
        img = bytearray(open(args.src, "rb").read())
        print(f"{apply(img)} words changed (checksum.dat not regenerated; use build for that)")
        open(args.dst, "wb").write(img)


if __name__ == "__main__":
    main()
