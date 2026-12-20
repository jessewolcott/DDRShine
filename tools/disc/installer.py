"""The SuperDisc installer's mix menu (PSX.EXE on the DVD; docs/superdisc.md).

The installer is a PS-X EXE loaded at 0x80300000. Its menu (the routine at 0x80317c08, called
from 0x8030baec) walks a table of 12-byte entries {title, onboard image, PC card image or 0}:
13 entries at 0x803011ec on the DVD. The title and the two paths are C strings in the
0x80300ce8-0x80300ef0 block. On START the entry goes to 0x80302010, which copies the title to
0x80300f78, the onboard path to 0x80300454 and the card path to 0x80341440, 16 bytes each:
so a path is at most 15 characters ("/cdrom/IN/" + 5). A 0 card path installs no card.

This module rewrites the menu: a new table and strings in the same two blocks (the old table's
156 bytes and the old 520-byte string block), the table pointer (lui/ori at 0x80317c80), and
the three count immediates (slti 13 at 0x80317efc; the wrap value 12 at 0x80317fcc and
0x80318024). Rows are drawn at y = 0x39 + 9*i above the footer at y = 0xcf, so at most 16.

    python tools/disc/installer.py list [EXE]
"""
import struct
import sys

LOAD = 0x80300000
HDR = 0x800
STR_BLOCK = (0x80300CE8, 0x80300EF0)
TABLE_BLOCK = (0x803011EC, 0x80301288)
# Left over from the program the SuperDisc menu was written over: the tail of the old printf
# (its callers were stubbed out; only a dead jump table at 0x80300a18 points here) holding an
# older copy of the menu table. Nothing reachable reads it.
SPARE_BLOCK = (0x80318128, 0x803182A0)
LUI, ORI = 0x80317C80, 0x80317C84
SLTI_COUNT = 0x80317EFC
WRAP = (0x80317FCC, 0x80318024)
STOCK_WORDS = {LUI: 0x3C028030, ORI: 0x344211EC, SLTI_COUNT: 0x2842000D, WRAP[0]: 0x2402000C,
               WRAP[1]: 0x2402000C}
DCT_WORD = 0x80300D88
MAX_ENTRIES = 16
TITLE_MAX = 28
PATH_MAX = 15


def _o(a):
    return a - LOAD + HDR


def _w(exe, a):
    return struct.unpack_from("<I", exe, _o(a))[0]


def _put(exe, a, w):
    struct.pack_into("<I", exe, _o(a), w)


def _str(exe, a):
    if a == 0:
        return None
    o = _o(a)
    return bytes(exe[o:exe.index(b"\0", o)]).decode("latin1")


def table(exe) -> list:
    """[(title, onboard path, card path or None)] as the installer will show them."""
    lui, ori, slti = _w(exe, LUI), _w(exe, ORI), _w(exe, SLTI_COUNT)
    if lui >> 16 != 0x3C02 or ori >> 16 != 0x3442 or slti >> 16 != 0x2842:
        raise ValueError("installer: menu code not recognised")
    base = ((lui & 0xFFFF) << 16) | (ori & 0xFFFF)
    n = slti & 0xFFFF
    out = []
    for i in range(n):
        t, g, c = struct.unpack_from("<3I", exe, _o(base + 12 * i))
        out.append((_str(exe, t), _str(exe, g), _str(exe, c)))
    return out


def check_stock(exe):
    bad = {hex(a): hex(_w(exe, a)) for a, w in STOCK_WORDS.items() if _w(exe, a) != w}
    if bad:
        raise ValueError(f"installer: not the SuperDisc DVD installer ({bad})")


def write_menu(exe: bytearray, entries: list) -> bytearray:
    """entries: [(title, onboard path, card path or None)]. Returns a patched copy."""
    check_stock(exe)
    exe = bytearray(exe)
    if not 1 <= len(entries) <= MAX_ENTRIES:
        raise ValueError(f"installer: 1 to {MAX_ENTRIES} menu entries, not {len(entries)}")
    for t, g, c in entries:
        if not t or len(t) > TITLE_MAX or not all(0x20 <= ord(ch) < 0x7F for ch in t):
            raise ValueError(f"installer: titles are 1-{TITLE_MAX} printable ASCII characters: {t!r}")
        for p in (g, c):
            if p is not None and (len(p) > PATH_MAX or not p.startswith("/cdrom/")):
                raise ValueError(f"installer: image paths are /cdrom/... and at most {PATH_MAX} characters: {p!r}")
    # 0x80302274 compares a title's bytes 8-11 with the word at 0x80300d88 ("DREA" of DREAMS COME
    # TRUE) to tell the DCT entry apart, so those 4 bytes stay. The table goes right after them,
    # strings around it and in the old table block.
    tab_addr = DCT_WORD + 4
    regions = [[STR_BLOCK[0], DCT_WORD], [tab_addr + 12 * len(entries), STR_BLOCK[1]], list(TABLE_BLOCK),
               list(SPARE_BLOCK)]
    for lo, hi in (STR_BLOCK, TABLE_BLOCK, SPARE_BLOCK):
        exe[_o(lo):_o(hi)] = b"\0" * (hi - lo)
    exe[_o(DCT_WORD):_o(DCT_WORD) + 4] = b"DREA"
    placed = {}

    def place(s):
        if s is None:
            return 0
        if s in placed:
            return placed[s]
        b = s.encode("latin1") + b"\0"
        size = (len(b) + 3) & ~3                      # the install routine copies whole words
        for r in regions:
            if r[1] - r[0] >= size:
                a = r[0]
                exe[_o(a):_o(a) + len(b)] = b
                r[0] += size
                placed[s] = a
                return a
        raise ValueError("installer: the menu strings don't fit; use fewer entries or shorter titles")

    for i, (t, g, c) in enumerate(entries):
        struct.pack_into("<3I", exe, _o(tab_addr + 12 * i), place(t), place(g), place(c))
    _put(exe, LUI, 0x3C020000 | (tab_addr >> 16))
    _put(exe, ORI, 0x34420000 | (tab_addr & 0xFFFF))
    _put(exe, SLTI_COUNT, 0x28420000 | len(entries))
    for a in WRAP:
        _put(exe, a, 0x24020000 | (len(entries) - 1))
    assert table(exe) == [(t, g, c) for t, g, c in entries]
    return exe


def presses_for(index: int, count: int) -> int:
    """Presses of the 1P menu button (P1 Button 2, which steps the cursor back) to reach index."""
    return (count - index) % count


def main(argv):
    if not argv or argv[0] != "list":
        raise SystemExit(__doc__)
    if len(argv) > 1:
        exe = open(argv[1], "rb").read()
    else:
        sys.path.insert(0, __import__("os").path.dirname(__file__))
        from iso9660 import Iso
        import os
        src = os.path.join(os.environ.get("DDRSHINE_SOURCE") or
                           os.path.join(os.path.dirname(__file__), "..", "..", "Source"), "clarity-with-stage2-dvd.iso")
        exe = Iso(src).read_file("PSX.EXE")
    for i, (t, g, c) in enumerate(table(exe)):
        print(f"{i:2} {t:28} {g:16} {c or '-'}")


if __name__ == "__main__":
    main(sys.argv[1:])
