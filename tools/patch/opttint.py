"""Select Option: the colour EXTREME tints the labels of rows that aren't selected, per theme.

EXTREME's Select Option screen (the function at 0x8009a1b0) draws each row label ("Speed",
"Boost", ...) as a textured quad whose colour comes from a two-entry table at 0x800167a8, copied
to the stack at 0x8009b81c: entry 0 (0x80, 0x80, 0x80, white: the selected row) and entry 1
(0x44, 0x53, 0x0a, an olive tint: every other row). The GPU multiplies the label texels by
colour / 128, so on EXTREME's lime panel the labels read olive. With a MAX2 or MAX theme mapped
the panel is grey or teal and the labels are those mixes' white sprites, which still came out
olive. Stock MAX2 and MAX draw these labels dark grey, (90, 90, 90) on screen from white texels:
colour 0x2e.

This patch changes entry 1's three words (0x800167b4, 0x800167b8, 0x800167bc). Measured with a
GPU write tap and a debugger breakpoint in MAME (docs/theme.md "Select Option").

    python tools/patch/opttint.py check <8GP image>
"""
import struct
import sys

BASE = 0x80010000
FILE0 = 0x80800
ADDR = 0x800167B4
STOCK = (0x44, 0x53, 0x0A)
SELECTED = (0x80, 0x80, 0x80)          # entry 0, just before: checked so a wrong image is refused
TINT = {"max2": (0x2E, 0x2E, 0x2E), "max": (0x2E, 0x2E, 0x2E)}


def off(a):
    return FILE0 + (a - BASE)


def _read(img, a):
    return struct.unpack_from("<3I", img, off(a))


def check(img):
    """'stock', 'patched <rgb>' or 'unknown'."""
    if bytes(img[0x80000:0x80008]) != b"PS-X EXE" or _read(img, ADDR - 12) != SELECTED:
        return "unknown"
    v = _read(img, ADDR)
    if v == STOCK:
        return "stock"
    if all(x < 0x100 for x in v):
        return "patched " + ",".join(f"{x:#04x}" for x in v)
    return "unknown"


def apply(img, mix):
    """Set entry 1 to the theme's colour; True if a theme colour exists and was written."""
    rgb = TINT.get(mix)
    if rgb is None:
        return False
    if check(img) == "unknown":
        raise SystemExit("opttint: Select Option colour table not found at 0x800167a8")
    struct.pack_into("<3I", img, off(ADDR), *rgb)
    return True


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "check":
        print(check(open(sys.argv[2], "rb").read()))
    else:
        print(__doc__)
