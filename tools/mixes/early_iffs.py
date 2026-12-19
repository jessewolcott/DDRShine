"""Read the plain-name flash filesystem of the early Dancing Stage spin-offs (IN/DR, IN/DCT).

These onboard images have no ddrfs hash table. Instead they carry 0x100-byte directory
entries: byte 0 = 0x01, the file name from byte 1 (NUL-terminated), and the location in the
entry's last bytes:

    entry + 0xF6   bank (0..3): which 4 MB bank of the 16 MB onboard flash
    entry + 0xF8   u32 address in the 573's flash window (0x1F000000..0x1F3FFFFF)
    entry + 0xFC   u32 size in bytes

    image offset = bank * 0x400000 + (address - 0x1F000000)

The images also hold older, partly overwritten copies of the directory (a journal or a
previous install). The live copy is the first one; copies whose entries point at data
that no longer matches are ignored by taking each name's first entry below LIVE_END.
Each 4 KB flash block holds 0xF00 bytes of file data followed by a 256-byte block header
(it starts with the block's flash address); read_at() skips them.
"""
import re
import struct

LIVE_END = 0xE00000   # IN/DR: live directory entries sit below 14 MB; stale copies above


def directory(image: bytes, live_end: int = LIVE_END):
    """Return {name: (offset, size, bank, address, entry_offset)} for the live entries."""
    out = {}
    for m in re.finditer(rb"([A-Za-z0-9_\-\.]{1,60})\x00", image[:live_end]):
        p = m.start()
        if (p & 0xFF) != 1 or image[p - 1] != 1:
            continue
        e = p - 1
        bank = image[e + 0xF6]
        addr, size = struct.unpack_from("<II", image, e + 0xF8)
        if addr >> 22 != 0x1F000000 >> 22 or bank > 3:
            continue
        name = m.group(1).decode()
        if name not in out:
            off = bank * 0x400000 + (addr - 0x1F000000)
            out[name] = (off, size, bank, addr, p - 1)
    return out


BLOCK, PAYLOAD = 0x1000, 0xF00   # each 4 KB flash block ends in a 256-byte block header


def read_at(image: bytes, off: int, size: int) -> bytes:
    """File data starting at image offset `off`: payload bytes skip each block's header."""
    out = bytearray()
    while len(out) < size:
        blk, inner = off & ~(BLOCK - 1), off & (BLOCK - 1)
        take = min(PAYLOAD - inner, size - len(out))
        out += image[off:off + take]
        off = blk + BLOCK
    return bytes(out)


def read(image: bytes, name: str, table=None) -> bytes:
    table = table or directory(image)
    off, size = table[name][:2]
    return read_at(image, off, size)


if __name__ == "__main__":
    import sys
    img = open(sys.argv[1], "rb").read()
    t = directory(img)
    for n, (o, s, b, a, e) in sorted(t.items()):
        print(f"{n:40} {s:9} @ {o:#09x}")
    print(len(t), "files")
