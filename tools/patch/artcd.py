"""Song art from the CD: EXTREME loads a texture from /MOV/<NAME> when it isn't in flash.

Every song texture goes through FUN_8001dda0 (texture -> VRAM), which reads the file with the
flash reader FUN_8002cf74(name, 0x80238000) at 0x8001ddf0. This patch sends that one call to a
small routine (placed over FUN_8001e79c, a 592-byte VRAM recolour routine that nothing reaches:
no jal, j, data pointer or lui/addiu pair names it, and the word before it is `jr ra`'s slot):

    if the name is in the flash table (FUN_8002abe4 == found): FUN_8002cf74(name, dest)  [stock]
    else: CD name = "/MOV/" + upper(basename(name)), e.g. data/mdb/cott/cott_bk.cmt ->
          /MOV/COTT_BK.CMT; FUN_800d1dcc(&file, cdname) (the CD directory search CARD.DAT uses),
          FUN_800b1f00(lba, sectors, dest) and poll FUN_800b1f90 until done (FUN_800b1ed0
          services the drive), the same synchronous read the boot code uses.
          If the search or the queue fails, it falls back to the stock flash read.

The CD file holds what the flash reader would have produced (the decompressed TIM), so the
caller can't tell the difference. Song backgrounds (_bk) load once per stage, in stage set-up
(FUN_80042fc0), never while Select Music scrolls.

Usage:
  python tools/patch/artcd.py check IMAGE
  python tools/patch/artcd.py apply IN OUT
"""
import argparse
import struct
import sys

BASE = 0x80010000
FILE0 = 0x80800
HOOK = 0x8001DDF0                    # jal FUN_8002cf74 inside FUN_8001dda0
HOOK_STOCK = 0x0C00B3DD              # jal 0x8002cf74
CAVE = 0x8001E79C                    # FUN_8001e79c, unreachable, 592 bytes
CAVE_SIZE = 592
NAME = CAVE + 0x1C0                  # 40-byte CD name buffer
FINFO = CAVE + 0x1E8                 # 24-byte CdlFILE-like {lba, size, name}
CD_DIR = "/MOV/"

FLASH_FIND, FLASH_READ = 0x8002ABE4, 0x8002CF74
CD_SEARCH, CD_READ, CD_STATUS, CD_SERVICE = 0x800D1DCC, 0x800B1F00, 0x800B1F90, 0x800B1ED0

R = dict(zero=0, at=1, v0=2, v1=3, a0=4, a1=5, a2=6, a3=7, t0=8, t1=9, t2=10, t3=11, t4=12,
         t5=13, s0=16, s1=17, s2=18, sp=29, ra=31)


def off(a):
    return FILE0 + (a - BASE)


def _i(op, rs, rt, imm):
    return (op << 26) | (R[rs] << 21) | (R[rt] << 16) | (imm & 0xFFFF)


def _r(rs, rt, rd, sa, fn):
    return (R[rs] << 21) | (R[rt] << 16) | (R[rd] << 11) | (sa << 6) | fn


def _hi(a):
    return ((a + 0x8000) >> 16) & 0xFFFF


def assemble(base=CAVE, cd_dir=CD_DIR):
    """Two-pass assembler for the routine; returns the words."""
    prog = []          # (kind, args) or ("label", name)

    def I(*a):
        prog.append(a)

    def L(n):
        prog.append(("label", n))
    I("addiu", "sp", "sp", -40)
    I("sw", "ra", 36, "sp"); I("sw", "s0", 32, "sp"); I("sw", "s1", 28, "sp"); I("sw", "s2", 24, "sp")
    I("move", "s0", "a0"); I("move", "s1", "a1")
    I("addiu", "a1", "sp", 16); I("addiu", "a2", "sp", 20)
    I("jal", FLASH_FIND); I("nop")
    I("andi", "v0", "v0", 0xFF)
    I("beq", "v0", "zero", "FLASH"); I("nop")
    # CD name: "/MOV/" + upper(basename)
    I("lui", "t0", _hi(NAME)); I("addiu", "t0", "t0", NAME & 0xFFFF)
    for k, ch in enumerate(cd_dir):
        I("addiu", "t1", "zero", ord(ch)); I("sb", "t1", k, "t0")
    I("addiu", "t0", "t0", len(cd_dir))
    I("move", "t2", "s0"); I("move", "t3", "s0")
    L("SCAN")
    I("lbu", "t4", 0, "t3"); I("nop")
    I("beq", "t4", "zero", "COPY"); I("addiu", "t3", "t3", 1)
    I("addiu", "t5", "zero", ord("/"))
    I("bne", "t4", "t5", "SCAN"); I("nop")
    I("b", "SCAN"); I("move", "t2", "t3")
    L("COPY")
    I("lbu", "t4", 0, "t2"); I("nop")
    I("sltiu", "t5", "t4", 0x61)
    I("bne", "t5", "zero", "STORE"); I("nop")
    I("sltiu", "t5", "t4", 0x7B)
    I("beq", "t5", "zero", "STORE"); I("nop")
    I("addiu", "t4", "t4", -0x20)
    L("STORE")
    I("sb", "t4", 0, "t0")
    I("addiu", "t0", "t0", 1)
    I("bne", "t4", "zero", "COPY"); I("addiu", "t2", "t2", 1)
    # search the CD directory
    I("lui", "a0", _hi(FINFO)); I("addiu", "a0", "a0", FINFO & 0xFFFF)
    I("lui", "a1", _hi(NAME)); I("addiu", "a1", "a1", NAME & 0xFFFF)
    I("jal", CD_SEARCH); I("nop")
    I("bne", "v0", "zero", "FLASH"); I("nop")
    # read lba, ceil(size / 2048) sectors into dest
    I("lui", "t0", _hi(FINFO)); I("addiu", "t0", "t0", FINFO & 0xFFFF)
    I("lw", "a0", 0, "t0"); I("lw", "t1", 4, "t0"); I("nop")
    I("addiu", "t1", "t1", 0x7FF)
    I("srl", "a1", "t1", 11)
    I("jal", CD_READ); I("move", "a2", "s1")
    I("move", "s2", "v0")
    I("addiu", "t0", "zero", -1)
    I("beq", "s2", "t0", "FLASH"); I("nop")
    L("POLL")
    I("jal", CD_STATUS); I("move", "a0", "s2")
    I("beq", "v0", "zero", "RET"); I("nop")
    I("addiu", "t0", "zero", -1)
    I("beq", "v0", "t0", "RET"); I("nop")
    I("jal", CD_SERVICE); I("nop")
    I("b", "POLL"); I("nop")
    L("FLASH")
    I("move", "a0", "s0")
    I("jal", FLASH_READ); I("move", "a1", "s1")
    L("RET")
    I("lw", "ra", 36, "sp"); I("lw", "s0", 32, "sp"); I("lw", "s1", 28, "sp"); I("lw", "s2", 24, "sp")
    I("jr", "ra"); I("addiu", "sp", "sp", 40)

    labels, pc = {}, base
    for p in prog:
        if p[0] == "label":
            labels[p[1]] = pc
        else:
            pc += 4
    out, pc = [], base
    for p in prog:
        if p[0] == "label":
            continue
        k, a = p[0], p[1:]
        if k == "nop":
            w = 0
        elif k == "addiu":
            w = _i(9, a[1], a[0], a[2])
        elif k == "andi":
            w = _i(0xC, a[1], a[0], a[2])
        elif k == "sltiu":
            w = _i(0xB, a[1], a[0], a[2])
        elif k == "lui":
            w = _i(0xF, "zero", a[0], a[1])
        elif k in ("sw", "lw", "sb", "lbu"):
            w = _i({"sw": 0x2B, "lw": 0x23, "sb": 0x28, "lbu": 0x24}[k], a[2], a[0], a[1])
        elif k == "move":
            w = _r(a[1], "zero", a[0], 0, 0x21)
        elif k == "srl":
            w = _r("zero", a[1], a[0], a[2], 2)
        elif k == "jr":
            w = _r(a[0], "zero", "zero", 0, 8)
        elif k == "jal":
            w = (3 << 26) | ((a[0] >> 2) & 0x3FFFFFF)
        elif k in ("beq", "bne", "b"):
            rs, rt, lab = ("zero", "zero", a[0]) if k == "b" else a
            w = _i(4 if k in ("beq", "b") else 5, rs, rt, (labels[lab] - (pc + 4)) >> 2)
        else:
            raise ValueError(k)
        out.append(w & 0xFFFFFFFF)
        pc += 4
    if base + 4 * len(out) > NAME:
        raise ValueError("routine overlaps its buffers")
    return out


def _word(img, a):
    return struct.unpack_from("<I", img, off(a))[0]


def _dir_slots():
    """Word indices of the routine that hold the CD folder's three letters (in order)."""
    a, b = assemble(cd_dir="/AAA/"), assemble(cd_dir="/BBB/")
    return [i for i, (x, y) in enumerate(zip(a, b)) if x != y]


def cd_dir_of(img) -> str:
    """The CD folder a patched program reads art from ("/MOV/" unless renamed for a multi-build disc)."""
    return "/" + "".join(chr(_word(img, CAVE + 4 * i) & 0xFF) for i in _dir_slots()) + "/"


def state(img):
    h = _word(img, HOOK)
    if h == HOOK_STOCK:
        return "stock"
    if h == (3 << 26) | (CAVE >> 2 & 0x3FFFFFF):
        d = cd_dir_of(img)
        if all(_word(img, CAVE + 4 * i) == w for i, w in enumerate(assemble(cd_dir=d))):
            return "patched" if d == CD_DIR else "patched" + d
    return "unknown"


def set_dir(img, cd_dir: str) -> int:
    """Point a patched program's CD art at another 3-letter folder (tools/patch/cdfolders.py)."""
    if not state(img).startswith("patched"):
        raise ValueError("artcd: the program isn't patched")
    if len(cd_dir) != 5 or cd_dir[0] != "/" or cd_dir[4] != "/":
        raise ValueError("artcd: the folder must look like /ABC/")
    code = assemble(cd_dir=cd_dir)
    for i in _dir_slots():
        struct.pack_into("<I", img, off(CAVE + 4 * i), code[i])
    return len(_dir_slots())


def apply(img):
    s = state(img)
    if s == "patched":
        return 0
    if s != "stock":
        raise SystemExit("artcd: the program is neither stock nor patched; refusing")
    code = assemble()
    struct.pack_into("<I", img, off(HOOK), (3 << 26) | (CAVE >> 2 & 0x3FFFFFF))
    for i, w in enumerate(code):
        struct.pack_into("<I", img, off(CAVE + 4 * i), w)
    img[off(NAME):off(CAVE + CAVE_SIZE)] = b"\0" * (CAVE + CAVE_SIZE - NAME)
    return 1 + len(code)


def cd_name(flash_name: str) -> str:
    """The CD file name the patched game asks for (an 8.3 name under /MOV)."""
    return flash_name.rsplit("/", 1)[-1].upper()


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check"); c.add_argument("image")
    a = sub.add_parser("apply"); a.add_argument("src"); a.add_argument("dst")
    args = ap.parse_args(argv)
    if args.cmd == "check":
        print(state(bytearray(open(args.image, "rb").read())))
    else:
        img = bytearray(open(args.src, "rb").read())
        n = apply(img)
        open(args.dst, "wb").write(img)
        print(f"artcd: {n} words")


if __name__ == "__main__":
    main(sys.argv[1:])
