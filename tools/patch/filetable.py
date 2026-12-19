"""Big-library patch for the EXTREME PRO game program (onboard flash image 8GP): raises the
flash file-table limit and the CD directory limit. See docs/file-table.md.

Two stock limits stop a large library from booting:

1. Flash file table (16-byte entries {u32 hash, u16 sector, u16 device, u32 flags, u32 size},
   sorted by hash, ended by an all-zero entry, at onboard sector 0x1fc8 = 0xFE4000).
   FUN_8002b0c0 reads 16 sectors of it (0x8000 bytes) into RAM 0x80142be0 and counts at most
   0x800 entries: 2,047 flash files.
2. CD directories. FUN_800b1dxx sets up the ISO 9660 reader with FUN_800d1960(path_table_buf =
   0x801d322c, dir_buf = 0x801d922c, 0x6000). FUN_800d1dcc always reads 0x6000 bytes (12 sectors)
   of a directory, so a directory over 12 sectors loses its tail: with about 30 imported songs
   /DAT reaches 13 sectors, the game can't find the audio files in the last one and hangs at
   BOOT CHECK.

Patch `filetable` (12 words, each asserted against the stock value):
  file table -> RAM 0x801d322c..0x801df22c (the two old CD buffers, 0xC000 bytes = 3,072 entries)
    0x8002b0d4  lui   $s0, 0x8014          -> lui   $s0, 0x801d
    0x8002b0dc  addiu $s2, $s0, 0x2be0     -> addiu $s2, $s0, 0x322c
    0x8002b0e0  addiu $a1, $zero, 0x10     -> addiu $a1, $zero, 0x18      (sectors to read)
    0x8002b0fc  lw    $v1, 0x2be0($s0)     -> lw    $v1, 0x322c($s0)
    0x8002b128  sltiu $v0, $a1, 0x800      -> sltiu $v0, $a1, 0xc00       (entry limit)
    0x8002ac58  lui   $t6, 0x8014          -> lui   $t6, 0x801d           (FUN_8002abe4 lookup)
    0x8002ac70  addiu $t2, $t6, 0x2be0     -> addiu $t2, $t6, 0x322c
  CD path table -> RAM 0x80142be0 (the old file-table buffer, 32 KB; path tables are a sector)
    0x800b1e10  lui   $a0, 0x801d          -> lui   $a0, 0x8014
    0x800b1e14  addiu $a0, $a0, 0x322c     -> addiu $a0, $a0, 0x2be0
  CD directory buffer -> RAM 0x80200000, 64 KB = 32 sectors (about 1,360 8.3 file names)
    0x800b1e18  addiu $a1, $a0, 0x6000     -> lui   $a1, 0x8020
    0x800b1e20  addiu $a2, $zero, 0x6000   -> lui   $a2, 0x0001           (delay slot)
  CD init FUN_800b1c70 clears its state struct and both old buffers at boot, after the file
  table has loaded: memset(0x801d3218, 0, 0xc014). Clear only the 0x14-byte struct (the moved
  buffers are filled by every read):
    0x800b1d34  ori   $a2, $zero, 0xc014   -> ori   $a2, $zero, 0x14

These are the only code references to the three buffers (whole-program scan of lui/addiu pairs
and data words, docs/file-table.md). 0x80200000-0x80210000 lies in 0x801fd000-0x80210000, boot
leftovers the program never references (docs/song-cap.md "Free RAM"); it doesn't overlap the
idcap/songcap tables (0x801b3000.., 0x80210400.., 0x80220000.., 0x80230000..).

Flash: the table stays at sector 0x1fc8 and may grow to 0xFF0000 (24 sectors). 0xFF0000 holds a
second, unrelated 557-entry table (identical in EXTREME and MAX2), and the boot loader reads 32
sectors from 0x1fc8, covering both, so 0xFF0000 is the hard end. checksum.dat's balancing bytes
move from 0xFEF000 to 0xFFF000 when the table reaches them.

Disc: the game now reads 32 sectors of every directory, so each directory needs 32 sectors of
image after its start (tools/disc/iso9660.py pad_for_directory_reads).

Usage:
  python tools/patch/filetable.py check IMAGE
  python tools/patch/filetable.py apply IN OUT
"""
import argparse
import struct

TEXT_OFFSET = 0x80800
TEXT_ADDR = 0x80010000

STOCK_DIR_BYTES = 0x6000          # CD directory bytes the stock program reads
DIR_BYTES = 0x10000               # with the patch
DIR_SECTORS = DIR_BYTES // 0x800
STOCK_MAX_FILES = 0x7FF
SECTORS = 0x18                    # flash table sectors read: 0xFE4000..0xFF0000
ENTRIES = SECTORS * 0x800 // 16   # 3072
MAX_FILES = ENTRIES - 1           # one all-zero terminator
TABLE_START = 0xFE4000
TABLE_LIMIT = TABLE_START + SECTORS * 0x800
COMP_MOVED = range(0xFFF000, 0x1000000)

OP_LUI, OP_ADDIU, OP_SLTIU, OP_LW = 0x0F, 0x09, 0x0B, 0x23
LUI_A1_8020 = (OP_LUI << 26) | (5 << 16) | 0x8020
LUI_A2_1 = (OP_LUI << 26) | (6 << 16) | 0x0001

# (address, stock word, new word): full words, so register fields are checked too
SITES = [
    (0x8002B0D4, 0x3C108014, 0x3C10801D),
    (0x8002B0DC, 0x26122BE0, 0x2612322C),
    (0x8002B0E0, 0x24050010, 0x24050000 | SECTORS),
    (0x8002B0FC, 0x8E032BE0, 0x8E03322C),
    (0x8002B128, 0x2CA20800, 0x2CA20000 | ENTRIES),
    (0x8002AC58, 0x3C0E8014, 0x3C0E801D),
    (0x8002AC70, 0x25CA2BE0, 0x25CA322C),
    (0x800B1E10, 0x3C04801D, 0x3C048014),
    (0x800B1E14, 0x2484322C, 0x24842BE0),
    (0x800B1E18, 0x24856000, LUI_A1_8020),
    (0x800B1E20, 0x24066000, LUI_A2_1),
    (0x800B1D34, 0x3406C014, 0x34060014),
]


def _addr(a):
    return TEXT_OFFSET + (a - TEXT_ADDR)


def state(img) -> str:
    """'stock', 'patched' or 'unknown'."""
    got = [struct.unpack_from("<I", img, _addr(a))[0] for a, _, _ in SITES]
    if got == [old for _, old, _ in SITES]:
        return "stock"
    if got == [new for _, _, new in SITES]:
        return "patched"
    return "unknown"


def apply(img: bytearray) -> int:
    """Patch an 8GP image in place (idempotent). Returns the number of words changed."""
    st = state(img)
    if st == "patched":
        return 0
    if st != "stock":
        raise SystemExit("filetable: the program doesn't match the stock EXTREME PRO words")
    for a, old, new in SITES:
        struct.pack_into("<I", img, _addr(a), new)
    return len(SITES)


def needed(n_files: int, dir_sizes) -> bool:
    """Does a build with n_files flash files and these CD directory sizes need the patch?"""
    return n_files > STOCK_MAX_FILES or any(s > STOCK_DIR_BYTES for s in dir_sizes)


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
