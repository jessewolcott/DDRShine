"""Song-capacity patches for the EXTREME PRO game program (onboard flash image 8GP).

The game program is the flash file `_unnamed/60057d71.bin`: a PS-X EXE stored uncompressed at
offset 0x80000 of 8GP (header 0x800 bytes, then 0xde800 bytes of text loaded at 0x80010000).
A program address A lives at 8GP offset 0x80800 + (A - 0x80010000). See docs/song-cap.md.

Patches (each asserts the original instruction word before changing it):

  mp3tab  Move the MP3 table (24-byte entries, RAM 0x801cc948, room for 500) to 0x80220000 and
          raise the loader's copy limit from 500 to MP3_CAP. 19 lui + 22 addiu + 1 slti words.
          0x80210400-0x80238000 has no static references and stayed untouched in a MAME
          attract -> song select -> gameplay run (docs/song-cap.md, "Free RAM").

Usage:
  python tools/patch/songcap.py check  IMAGE              # which patches an 8GP image has
  python tools/patch/songcap.py apply  IN OUT [--card 8C] # patch an 8GP, regenerate checksum.dat
  python tools/patch/songcap.py build  [--out DIR]        # stock base + patch -> ISO + CHD
  python tools/patch/songcap.py test   [--out DIR]        # install + song select run in MAME
"""
import argparse
import os
import shutil
import struct
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
SOURCE = os.environ.get("DDRSHINE_SOURCE") or os.path.join(REPO, "Source")
sys.path.insert(0, os.path.join(REPO, "tools", "disc"))
sys.path.insert(0, os.path.join(REPO, "lib", "k573tools", "k573"))   # the shared k573 library (git submodule)

EXE_OFFSET = 0x80000          # PS-X EXE header in 8GP
TEXT_OFFSET = EXE_OFFSET + 0x800
TEXT_ADDR = 0x80010000
TEXT_SIZE = 0xDE800

OLD_MP3 = 0x801CC948
OLD_MP3_END = OLD_MP3 + 500 * 24          # 0x801cf828: next global
NEW_MP3 = 0x80220000
MP3_CAP = 1500                            # entries, including the empty terminator entry
FREE_LO, FREE_HI = 0x80210400, 0x80238000

# lui $r, 0x801d whose register only feeds MP3-table addresses (checked with every later read
# of $r in the function, see docs/song-cap.md)
MP3_LUI = [0x800AF5A4, 0x800AF674, 0x800AF6FC, 0x800AF728, 0x800AF738, 0x800AF770, 0x800AF818,
           0x800AF84C, 0x800AFBE0, 0x800AFC54, 0x800AFDE4, 0x800AFEA4, 0x800B0034, 0x800B02A4,
           0x800B03FC, 0x800B082C, 0x800B0900, 0x800B0A18, 0x800B0A5C]
# addiu $x, $r, lo with 0x801d0000 + lo inside the table (every such immediate in the program)
MP3_LO = [0x800AF5A8, 0x800AF614, 0x800AF678, 0x800AF700, 0x800AF72C, 0x800AF73C, 0x800AF774,
          0x800AF81C, 0x800AF850, 0x800AFBE4, 0x800AFC58, 0x800AFDE8, 0x800AFEA8, 0x800AFF4C,
          0x800B0038, 0x800B017C, 0x800B02A8, 0x800B0404, 0x800B0830, 0x800B0904, 0x800B0A1C,
          0x800B0A60]
MP3_CAP_SLTI = 0x800AF604     # slti $s2, $s2, 0x1f4 in the copy loop of FUN_800af490

OP_LUI, OP_ADDIU, OP_SLTI = 0x0F, 0x09, 0x0A


def _s16(v):
    return v - 0x10000 if v & 0x8000 else v


def _with_imm(word, imm):
    return (word & 0xFFFF0000) | (imm & 0xFFFF)


def mp3tab_patch(base=NEW_MP3, cap=MP3_CAP, region=(FREE_LO, FREE_HI)):
    """Returns build(read) -> [(address, old_word, new_word)]; build asserts the stock words.
    base/cap/region: where the table goes (idcap.py puts it in the old mdb buffer instead)."""
    def build(read):
        out = []
        assert region[0] <= base and base + cap * 24 <= region[1]
        new_hi = (base + 0x8000) >> 16
        for a in MP3_LUI:
            w = read(a)
            assert w >> 26 == OP_LUI and w & 0xFFFF == 0x801D, f"{a:08x}: expected lui 0x801d, got {w:08x}"
            out.append((a, w, _with_imm(w, new_hi)))
        for a in MP3_LO:
            w = read(a)
            assert w >> 26 == OP_ADDIU, f"{a:08x}: expected addiu, got {w:08x}"
            eff = (0x801D0000 + _s16(w & 0xFFFF)) & 0xFFFFFFFF
            assert OLD_MP3 <= eff < OLD_MP3 + 24, f"{a:08x}: {eff:08x} is not an entry-0 field"
            new = base + (eff - OLD_MP3)
            assert (new + 0x8000) >> 16 == new_hi
            out.append((a, w, _with_imm(w, new - (new_hi << 16))))
        w = read(MP3_CAP_SLTI)
        assert w >> 26 == OP_SLTI and w & 0xFFFF == 500, f"{MP3_CAP_SLTI:08x}: expected slti 500, got {w:08x}"
        out.append((MP3_CAP_SLTI, w, _with_imm(w, cap)))
        return out
    return build


PATCHES = {"mp3tab": mp3tab_patch()}


class Program:
    """View of the game text inside an 8GP image."""
    def __init__(self, img: bytearray):
        assert img[EXE_OFFSET:EXE_OFFSET + 8] == b"PS-X EXE", "no PS-X EXE at 0x80000"
        t_addr, t_size = struct.unpack_from("<II", img, EXE_OFFSET + 0x18)
        assert (t_addr, t_size) == (TEXT_ADDR, TEXT_SIZE), f"unexpected EXE layout {t_addr:08x}/{t_size:x}"
        self.img = img

    def off(self, a):
        assert TEXT_ADDR <= a < TEXT_ADDR + TEXT_SIZE
        return TEXT_OFFSET + a - TEXT_ADDR

    def read(self, a):
        return struct.unpack_from("<I", self.img, self.off(a))[0]

    def write(self, a, w):
        struct.pack_into("<I", self.img, self.off(a), w)


def apply(img: bytearray, names=("mp3tab",)):
    prog = Program(img)
    done = []
    for n in names:
        words = PATCHES[n](prog.read)
        for a, old, new in words:
            assert prog.read(a) == old
            prog.write(a, new)
        done.append((n, len(words)))
    return done


def check(img):
    prog = Program(img)
    res = {}
    for n, build in PATCHES.items():
        try:
            build(prog.read)
            res[n] = "stock"
        except AssertionError:
            # recognise our own patch: lui sites carry the new hi
            # (idcap.py moves the table to 0x801b4800 instead)
            ok = any(all(prog.read(a) & 0xFFFF == new_hi for a in MP3_LUI)
                     for new_hi in ((NEW_MP3 + 0x8000) >> 16, 0x801B)) and \
                prog.read(MP3_CAP_SLTI) & 0xFFFF == MP3_CAP
            res[n] = "patched" if ok else "unknown"
    return res


def regenerate_checksum(img: bytearray, card: bytes):
    import checksum
    from ddrfs import khash, TABLE_START
    h = khash("boot/checksum.dat")
    for o in range(TABLE_START, TABLE_START + 0x8000, 16):
        eh, sec, dev, flags, size = struct.unpack_from("<IHHII", img, o)
        if eh == h:
            assert dev == 0 and flags == 0
            off = sec * 0x800
            checksum.regenerate(img, card, bytes(img[off:off + size]), off)
            return
    raise SystemExit("boot/checksum.dat not found in the file table")


def cmd_check(a):
    img = bytearray(open(a.image, "rb").read())
    for n, s in check(img).items():
        print(f"{n}: {s}")


def cmd_apply(a):
    img = bytearray(open(a.input, "rb").read())
    card = open(a.card, "rb").read()
    for n, k in apply(img, a.patch):
        print(f"{n}: {k} words")
    regenerate_checksum(img, card)
    open(a.output, "wb").write(img)
    print(f"wrote {a.output}")


def cmd_build(a):
    out = os.path.abspath(a.out)
    os.makedirs(out, exist_ok=True)
    from iso9660 import Iso
    img = bytearray(open(os.path.join(a.base, "8GP"), "rb").read())
    card = open(os.path.join(a.base, "8C"), "rb").read()
    if a.patch:
        for n, k in apply(img, a.patch):
            print(f"{n}: {k} words")
    regenerate_checksum(img, card)
    open(os.path.join(out, "8GP"), "wb").write(img)
    iso_out = os.path.join(out, "ddrshine.iso")
    shutil.copyfile(a.iso, iso_out)
    iso = Iso(iso_out)
    iso.replace("IN/8GP", bytes(img))
    iso.close()
    chd = os.path.join(out, "ddrshine.chd")
    if os.path.exists(chd):
        os.remove(chd)
    mame = os.environ.get("DDRSHINE_MAME", r"H:\Github\mame")
    subprocess.run([os.path.join(mame, "chdman.exe"), "createcd", "-i", iso_out, "-o", chd],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print(f"built {chd}")


def cmd_test(a):
    sys.path.insert(0, os.path.join(REPO, "tools"))
    import ddrshine
    args = argparse.Namespace(out=a.out, seconds=a.seconds, wav=a.wav, song=None, song_id=None,
                              script=os.path.join(REPO, "tools", "mame", "lua", "songselect.lua"))
    ddrshine.cmd_test(args)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("image")
    ap = sub.add_parser("apply")
    ap.add_argument("input")
    ap.add_argument("output")
    ap.add_argument("--card", default=os.path.join(SOURCE, "workspace", "base", "8C"))
    ap.add_argument("--patch", nargs="+", default=["mp3tab"], choices=list(PATCHES))
    b = sub.add_parser("build")
    b.add_argument("--base", default=os.path.join(SOURCE, "workspace", "base"))
    b.add_argument("--iso", default=os.path.join(SOURCE, "clarity-with-stage2-cd.iso"))
    b.add_argument("--out", default=os.path.join(SOURCE, "agents", "songcap", "build"))
    b.add_argument("--patch", nargs="*", default=["mp3tab"], choices=list(PATCHES))
    t = sub.add_parser("test")
    t.add_argument("--out", default=os.path.join(SOURCE, "agents", "songcap", "build"))
    t.add_argument("--seconds", type=int, default=300)
    t.add_argument("--wav", action="store_true")
    a = p.parse_args()
    {"check": cmd_check, "apply": cmd_apply, "build": cmd_build, "test": cmd_test}[a.cmd](a)


if __name__ == "__main__":
    main()
