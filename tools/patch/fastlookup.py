"""Fast boot for big EXTREME libraries: the mp3-table name lookup made linear.

At boot (after BOOT CHECK, on the white screen) EXTREME links every song to its audio: for each
mdb record (FUN_800a7xxx, records at 0x80210400) it builds "M??<key>", "S??<key>" and maybe
"E??<key>" and calls the name matcher FUN_800a9238. The matcher walks the mp3 table with
FUN_800b0a0c(i), which returns &table[i].name if i < count, else 0. But it works out `count` by
scanning the whole table for the first empty name every time it is called. So one lookup costs
position x table size, and the boot costs about songs x entries^2 / 2. With ~444 songs (~900
entries) that is the ~3 minutes of white screen in MAME; the stock library takes seconds.

The matcher only asks for i = 0, 1, 2, ... and stops at the first 0, so "is table[i]'s name
non-empty" gives the same answers. This patch rewrites FUN_800b0a0c to test only entry i:

  0x800b0a0c  andi  a0, a0, 0xffff      (unchanged)
  0x800b0a10  sll   v1, a0, 1
  0x800b0a14  addu  v1, v1, a0
  0x800b0a18  lui   v0, HI              (unchanged: table base, moved by songcap/idcap)
  0x800b0a1c  addiu v0, v0, LO          (unchanged)
  0x800b0a20  sll   v1, v1, 3           v1 = i * 24
  0x800b0a24  addu  a1, v1, v0          a1 = &table[i]
  0x800b0a28  lbu   v0, 5(a1)           first name byte
  0x800b0a2c  nop
  0x800b0a30  bnez  v0, 0x800b0a5c
  0x800b0a34  nop
  0x800b0a38  jr    ra
  0x800b0a3c  move  v0, zero            empty: 0
  0x800b0a40..0x800b0a58  nop
  0x800b0a5c..0x800b0a70  (unchanged)   lui/addiu base+5; jr ra; addu v0, v1, v0

The four table-address words stay where songcap.py's MP3_LUI/MP3_LO lists expect them, so the
table can still be moved (or checked) before or after this patch. FUN_800b0a0c has no other
caller (only 0x800a930c).

    python tools/patch/fastlookup.py check <8GP image>
    python tools/patch/fastlookup.py apply <in 8GP> <out 8GP>   (checksums not regenerated)
"""
import struct
import sys

BASE = 0x80010000
FILE0 = 0x80800                       # program address A is at 8GP offset FILE0 + (A - BASE)
FUNC = 0x800B0A0C
KEEP = (0x800B0A18, 0x800B0A1C, 0x800B0A5C, 0x800B0A60)   # table address (lui, addiu) x2
NOP = 0x00000000

# EXTREME stock FUN_800b0a0c .. 0x800b0a70 (26 words); None = a table-address word (any value)
STOCK = [0x3084FFFF, 0x00001821, 0x3406FFFE, None, None, 0x24450005, 0x90A20000, 0x00000000,
         0x10400006, 0x00601021, 0x24630001, 0x00C3102A, 0x1040FFF9, 0x24A50018, 0x00001021,
         0x0082102A, 0x10400007, 0x00041840, 0x00641821, 0x000318C0, None, None, 0x03E00008,
         0x00621021, 0x03E00008, 0x00001021]
NEW = [0x3084FFFF, 0x00041840, 0x00641821, None, None, 0x000318C0, 0x00622821, 0x90A20005,
       0x00000000, 0x1440000A, 0x00000000, 0x03E00008, 0x00001021, NOP, NOP, NOP, NOP, NOP, NOP,
       NOP, None, None, 0x03E00008, 0x00621021, 0x03E00008, 0x00001021]


def off(a):
    return FILE0 + (a - BASE)


def _words(img):
    return list(struct.unpack_from(f"<{len(STOCK)}I", img, off(FUNC)))


def _match(words, pattern):
    return all(p is None or w == p for w, p in zip(words, pattern))


def check(img):
    """'stock', 'patched' or 'unknown'."""
    if bytes(img[0x80000:0x80008]) != b"PS-X EXE":
        return "unknown"
    w = _words(img)
    if w[3] >> 26 != 0x0F or w[20] >> 26 != 0x0F or w[3] != w[20]:
        return "unknown"                                   # the two lui must agree
    if _match(w, STOCK):
        return "stock"
    if _match(w, NEW):
        return "patched"
    return "unknown"


def apply(img: bytearray):
    """Patch in place; returns the number of words changed (0 if already patched)."""
    state = check(img)
    if state == "patched":
        return 0
    if state != "stock":
        raise ValueError("fastlookup: FUN_800b0a0c isn't EXTREME's stock code")
    old = _words(img)
    new = [o if n is None else n for o, n in zip(old, NEW)]
    struct.pack_into(f"<{len(new)}I", img, off(FUNC), *new)
    assert check(img) == "patched"
    return sum(o != n for o, n in zip(old, new))


def main():
    if len(sys.argv) == 3 and sys.argv[1] == "check":
        print(check(bytearray(open(sys.argv[2], "rb").read())))
    elif len(sys.argv) == 4 and sys.argv[1] == "apply":
        img = bytearray(open(sys.argv[2], "rb").read())
        n = apply(img)
        open(sys.argv[3], "wb").write(img)
        print(f"patched {n} words: {check(img)} (checksums not regenerated; use build)")
    else:
        print(__doc__)
        return 2


if __name__ == "__main__":
    sys.exit(main())
