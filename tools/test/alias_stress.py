"""Test helper (not shipped): add N alias entries with low hashes to a built 8GP so the file
table has more than 0x7ff entries and real entries move past index 0x7ff.
Usage: python tools/test/alias_stress.py BUILD_DIR N [CODE ...]  (then rebuild the CHD). Aliases point at
an existing stock file's sectors (no flash space). Rewrites 8GP + checksum + ISO IN/8GP."""
import struct, sys, os
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path[:0] = [os.path.join(REPO, "lib", "k573tools", "k573"),   # the shared k573 library (git submodule)
                os.path.join(REPO, "tools", "disc"), os.path.join(REPO, "tools", "patch")]
from ddrfs import FlashFS, khash, TABLE_START
import checksum, filetable
from iso9660 import Iso

out, n = sys.argv[1], int(sys.argv[2])
img = bytearray(open(os.path.join(out, "8GP"), "rb").read())
card = open(os.path.join(out, "8C"), "rb").read()
fs = FlashFS(bytes(img), card)
assert filetable.state(img) == "patched"
src = fs.entry("data/mdb/ichi/all.csq")
aliases, i = {}, 0
while len(aliases) < n:
    name = f"data/test/alias{i:05d}.bin"; i += 1
    h = khash(name)
    if h < 0x18000000 and h not in fs.table and h not in aliases:
        aliases[h] = src
table = dict(fs.table); table.update(aliases)
assert len(table) <= filetable.MAX_FILES
raw = b"".join(struct.pack("<IHHII", h, *table[h]) for h in sorted(table))
img[TABLE_START:TABLE_START + len(raw) + 16] = raw + b"\0" * 16
ck = fs.entry("boot/checksum.dat")
off = ck[0] * 0x800
checksum.regenerate(img, card, bytes(img[off:off + ck[3]]), off, filetable.COMP_MOVED)
open(os.path.join(out, "8GP"), "wb").write(img)
iso = Iso(os.path.join(out, "ddrshine.iso")); iso.replace("IN/8GP", bytes(img)); iso.close()
fs2 = FlashFS(bytes(img), card)
hs = sorted(fs2.table)
print("entries", len(fs2.table), "aliases", len(aliases), "table end", hex(TABLE_START + len(raw) + 16))
for c in sys.argv[3:]:
    idx = {n: hs.index(khash(f"data/mdb/{c}/{n}")) for n in ("all.csq", f"{c}_th.tim", f"{c}_ta.tim")
           if khash(f"data/mdb/{c}/{n}") in fs2.table}
    print(c, idx)
assert fs2.read("data/mdb/ichi/all.csq") == fs.read("data/mdb/ichi/all.csq")
