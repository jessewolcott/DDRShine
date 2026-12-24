"""Boot loading screen: the mix name under "NOW LOADING...(%d)".

EXTREME PRO's boot loader (the function at 0x8001cb58) draws two lines with the text routine at
0x800428a4: "NOW LOADING...(%d)" (the song counter) at x -80, y -32, then the string
"EXTREME PRO" (0x80010798, a 12-byte slot) at x -52, y -16. Only that function references the
string. The x is an immediate (addiu a1, zero, -52 at 0x8001cbac), so a new name gets its x
recomputed to stay centred: 52 / 11 characters, about 4.7 px per half character.

`build --loading-name NAME` writes NAME there (capitals, 1..11 characters); by default a build
whose library differs from stock writes "OMNI", and a stock one keeps EXTREME PRO.

    python tools/patch/loadname.py check <8GP image>
"""
import struct
import sys

BASE = 0x80010000
FILE0 = 0x80800
STR = 0x80010798
SLOT = 12
STOCK = b"EXTREME PRO\x00"
X_ADDR = 0x8001CBAC
X_STOCK = 0x2405FFCC                    # addiu a1, zero, -52
REF = (0x8001CBB8, 0x3C028001, 0x8001CBBC, 0x24420798)   # lui/addiu v0 of the string


def off(a):
    return FILE0 + (a - BASE)


def _w(img, a):
    return struct.unpack_from("<I", img, off(a))[0]


def check(img):
    """'stock', 'patched NAME' or 'unknown'."""
    if bytes(img[0x80000:0x80008]) != b"PS-X EXE" or _w(img, REF[0]) != REF[1] or _w(img, REF[2]) != REF[3]:
        return "unknown"
    s = bytes(img[off(STR):off(STR) + SLOT])
    if s == STOCK and _w(img, X_ADDR) == X_STOCK:
        return "stock"
    if _w(img, X_ADDR) >> 16 == 0x2405 and b"\x00" in s:
        return "patched " + s.split(b"\x00")[0].decode("ascii", "replace")
    return "unknown"


def normalise(name):
    """Capitals, the characters the boot font draws (printable ASCII up to '_'), 1..11 long."""
    n = str(name).strip().upper()
    if not 0 < len(n) < SLOT or any(not 0x20 <= ord(c) <= 0x5F for c in n):
        raise SystemExit(f"loadname: {name!r} must be 1..{SLOT - 1} letters, digits, spaces or punctuation")
    return n


def apply(img, name="OMNI"):
    """Write the name and re-centre it; returns the name as shown."""
    name = normalise(name)
    b = name.encode("ascii")
    if check(img) == "unknown":
        raise SystemExit("loadname: loading-screen name not found at 0x80010798")
    img[off(STR):off(STR) + SLOT] = b.ljust(SLOT, b"\x00")
    x = -round(52 * len(b) / 11)
    struct.pack_into("<I", img, off(X_ADDR), 0x24050000 | (x & 0xFFFF))
    return name


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "check":
        print(check(open(sys.argv[2], "rb").read()))
    else:
        print(__doc__)
