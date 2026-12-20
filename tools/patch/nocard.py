"""Memory cards off (build --memcard): no PlayStation memory card or edit-data flash card, ever.

Every 573 DDR engine here (EXTREME, MAX2, MAX, 5thMIX, 4thMIX PLUS) has the same TEST MODE page,
MEMORY CARD OPTIONS, with two switches kept in the RTC RAM settings block:

* USE MEMORY CARD  OFF/ON  - the front-panel PlayStation memory card readers (scores, edit data,
  options). The page only lets the operator change it when a card reader unit answered at boot.
* USE FLASH CARD   OFF/ON  - edit data on a PCMCIA flash card (STORE/DELETE/CLEAR EDIT DATA).

The game reads them through two small getters (EXTREME addresses):

* 0x800c6640 "card reader present": 0 if the input bit 0x1f400006 & 8 says no reader, else the
  flag the reader handshake left at boot (0x801f7434). Everything memory-card goes through it:
  the boot-time reader init, the TEST MODE page (greys the switch and shows OFF when it is 0), the
  card/network checks, and 0x800abbe0 "use memory card" = present && (setting 0x8014ba8c != 0).
* 0x800abc30 "use flash card" = edit flash card present && setting 0x8014ba8e != 0.

Card saves are indexed by song id (EXTREME ids 1..248, MAX/MAX2 1..119; see idcap.py), so a
mix whose library differs from stock would read and write other songs' scores and edit data.
This patch makes both getters return 0 at their first instruction (`jr ra; move v0, zero`),
which is exactly what a cabinet without a reader and with the flash card switched off does:
no card insert prompt, no card reads or writes, and TEST MODE shows USE MEMORY CARD as OFF
(greyed). The MEMORY CARD OPTIONS page asks "edit flash card present?" itself (EXTREME
0x800abe3c) before letting USE FLASH CARD and STORE/DELETE/CLEAR EDIT DATA be chosen and when
drawing the switch; those four calls (two in the input handler 0x80033fb4, two in the draw
routine 0x800349c8) become `move v0, zero`, so the page shows USE FLASH CARD greyed OFF too.
The page's edit-data scan of the card (read only) and FLASH CARD CHECK are left alone.

    python tools/patch/nocard.py check <onboard image>
    python tools/patch/nocard.py apply <onboard image>
"""
import struct
import sys

BASE = 0x80010000
RET0 = struct.pack("<II", 0x03E00008, 0x00001021)          # jr ra ; move v0, zero

# TEST MODE page calls of "edit flash card present?" (jal <that function>), made `move v0, zero`
MENU = {
    "extreme": (0x800ABE3C, (0x80034060, 0x80034074, 0x80034B34, 0x80034BFC)),
    "max2":    (0x800A2E90, (0x8003397C, 0x80033990, 0x80034448, 0x80034510)),
    "max":     (0x80097D14, (0x80036344, 0x80036358, 0x80036E18, 0x80036EE0)),
    "5th":     (0x8009DBE8, (0x80032A00, 0x80032A14, 0x800334D4, 0x8003359C)),
    "4thplus": (0x8009323C, (0x80031DE8, 0x80031DFC, 0x800328E4, 0x800329AC)),
}
MOVE_V0_0 = struct.pack("<I", 0x00001021)

# engine: (program offset in the onboard image, [(address, stock first 16 bytes, what)])
ENGINES = {
    "extreme": (0x80800, [(0x800C6640, "e8ffbd271000bfafb206030c00000000", "card reader present"),
                          (0x800ABC30, "e8ffbd271000bfaf8faf020c00000000", "use flash card")]),
    "max2":    (0x80800, [(0x800BD128, "e8ffbd271000bfaf6ce1020c00000000", "card reader present"),
                          (0x800A2C90, "e8ffbd271000bfafa48b020c00000000", "use flash card")]),
    "max":     (0x80800, [(0x800B1A70, "e8ffbd271000bfafbeb3020c00000000", "card reader present"),
                          (0x80097B10, "e8ffbd271000bfaf455f020c00000000", "use flash card")]),
    "5th":     (0x60800, [(0x800BDA6C, "e8ffbd271000bfafbde3020c00000000", "card reader present"),
                          (0x8009D9E4, "e8ffbd271000bfaffa76020c00000000", "use flash card")]),
    "4thplus": (0x60800, [(0x800B2088, "e8ffbd271000bfaf44b5020c00000000", "card reader present"),
                          (0x80093038, "e8ffbd271000bfaf8f4c020c00000000", "use flash card")]),
}


def _sites(img, engine):
    base, funcs = ENGINES[engine]
    return [(base + a - BASE, bytes.fromhex(h), a, what) for a, h, what in funcs]


def _menu(engine):
    base = ENGINES[engine][0]
    fn, calls = MENU[engine]
    return struct.pack("<I", 0x0C000000 | ((fn >> 2) & 0x3FFFFFF)), [base + a - BASE for a in calls]


def state(img):
    """(engine, 'stock' | 'patched') for the first engine whose getters match, or (None, None)."""
    for engine in ENGINES:
        s = _sites(img, engine)
        jal, calls = _menu(engine)
        if all(bytes(img[o:o + 16]) == stock for o, stock, *_ in s) and \
                all(bytes(img[o:o + 4]) == jal for o in calls):
            return engine, "stock"
        if all(bytes(img[o:o + 8]) == RET0 and bytes(img[o + 8:o + 16]) == stock[8:] for o, stock, *_ in s) and \
                all(bytes(img[o:o + 4]) == MOVE_V0_0 for o in calls):
            return engine, "patched"
    return None, None


def apply(img, engine=None):
    """Patch in place; returns the engine name. Idempotent."""
    found, st = state(img)
    if found is None or (engine is not None and found != engine):
        raise ValueError(f"nocard: memory-card getters not found for {engine or 'any engine'}")
    for o, *_ in _sites(img, found):
        img[o:o + 8] = RET0
    for o in _menu(found)[1]:
        img[o:o + 4] = MOVE_V0_0
    return found


def main(argv):
    if len(argv) != 3 or argv[1] not in ("check", "apply"):
        raise SystemExit(__doc__)
    img = bytearray(open(argv[2], "rb").read())
    if argv[1] == "check":
        engine, st = state(img)
        print(f"{engine or 'unknown'}: {st or 'getters not found'}")
        if engine:
            for o, _, a, what in _sites(img, engine):
                print(f"  0x{a:08x} (image 0x{o:x}) {what}")
        return
    engine = apply(img)
    open(argv[2], "wb").write(img)
    print(f"{engine}: memory card and edit flash card forced off")


if __name__ == "__main__":
    main(sys.argv)
