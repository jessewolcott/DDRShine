"""Default ranking/score name: replace the game's "DDR " with another 4-character name.

EXTREME, MAX and MAX2 keep the name given to a player who enters none in one 4-byte word
(EXTREME 0x800165b4, right after the name filter list, followed by "arrow_16"). FUN_8009997c
copies it into a new score entry, and the score code compares names against the same word to
tell a default entry from a real one, so changing the word changes both consistently.
5thMIX and 4thMIX PLUS store it differently and aren't supported.

    python tools/patch/defname.py check  <onboard image>
    python tools/patch/defname.py apply  <onboard image> OMNI
"""
import re
import sys

STOCK = b"DDR "
ANCHOR = b"\0\0\0\0arrow_16"


def find(img) -> int:
    """Offset of the default-name word, or -1."""
    hits = [m.start() for m in re.finditer(rb"[A-Z0-9 ]{4}" + re.escape(ANCHOR), bytes(img[:0x200000]))]
    return hits[0] if len(hits) == 1 else -1


def normalise(name: str) -> bytes:
    name = name.upper()
    if not re.fullmatch(r"[A-Z0-9 ]{1,4}", name):
        raise ValueError("the default name is 1-4 characters: A-Z, 0-9 or space")
    return name.ljust(4).encode("ascii")


def state(img) -> str:
    off = find(img)
    if off < 0:
        return "unknown"
    return "stock" if img[off:off + 4] == STOCK else "patched:" + img[off:off + 4].decode("ascii").rstrip()


def apply(img, name: str) -> int:
    off = find(img)
    if off < 0:
        raise ValueError("default-name word not found (not an EXTREME, MAX or MAX2 program?)")
    img[off:off + 4] = normalise(name)
    return off


def main(argv):
    if len(argv) < 2 or argv[0] not in ("check", "apply"):
        raise SystemExit(__doc__)
    data = bytearray(open(argv[1], "rb").read())
    if argv[0] == "check":
        print(state(data))
        return
    off = apply(data, argv[2])
    open(argv[1], "wb").write(data)
    print(f"default name at {off:#x} is now {data[off:off + 4].decode('ascii')!r}")


if __name__ == "__main__":
    main(sys.argv[1:])
