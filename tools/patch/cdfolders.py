"""Rename the CD folders a program reads, so several builds of one engine can share a disc.

Every engine names its CD data folders in a handful of plain strings in the program
("/DAT/", "/MOV/" in EXTREME; "/7TH/" in MAX2 ...). A build bundled on a multi-build disc
(tools/builds.py disc) gets its own folders, e.g. EXTREME's DAT -> P01 and MOV -> Q01, and
this patch rewrites those strings (same length, so nothing moves). The patched art-from-CD
routine (tools/patch/artcd.py) spells "/MOV/" with immediates; it is rewritten too.

Checked: each engine must hold exactly the expected number of each string, or nothing is
changed. Subfolders keep their names (MAX2 audio stays in <folder>/D).

    python tools/patch/cdfolders.py check  <onboard image>
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import artcd  # noqa: E402

PROGRAM_SPAN = 0x200000
# engine id -> {top folder: occurrences of "/<folder>/" in the program}
EXPECTED = {
    "extreme": {"DAT": 1, "MOV": 2},
    "max2": {"7TH": 3},
    "max": {"6TH": 2},
    "5th": {"5TH": 1},
    "4thplus": {"4PL": 6},
}


def _hits(img, folder):
    return [m.start() for m in re.finditer(re.escape(b"/" + folder.encode() + b"/"), bytes(img[:PROGRAM_SPAN]))]


def folders(engine: str):
    """The top-level CD folders an engine reads, in a fixed order."""
    return list(EXPECTED[engine])


def state(img, engine: str) -> dict:
    """{stock folder: count found}; a renamed program finds 0 of its stock folders."""
    return {f: len(_hits(img, f)) for f in EXPECTED[engine]}


def apply(img, engine: str, mapping: dict) -> int:
    """mapping: {stock folder: new 3-character folder}. Returns the number of strings changed."""
    want = EXPECTED[engine]
    for old, new in mapping.items():
        if old not in want:
            raise ValueError(f"cdfolders: {engine} has no folder {old}")
        if not re.fullmatch(r"[A-Z0-9]{3}", new):
            raise ValueError(f"cdfolders: folder names are 3 characters A-Z/0-9, not {new!r}")
    found = state(img, engine)
    bad = {f: n for f, n in found.items() if f in mapping and n != want[f]}
    if bad:
        raise ValueError(f"cdfolders: expected {want}, found {found}; refusing")
    n = 0
    for old, new in mapping.items():
        for off in _hits(img, old):
            img[off + 1:off + 4] = new.encode()
            n += 1
    if engine == "extreme" and "MOV" in mapping and artcd.state(img).startswith("patched"):
        n += artcd.set_dir(img, "/" + mapping["MOV"] + "/")
    return n


def main(argv):
    if len(argv) < 2 or argv[0] != "check":
        raise SystemExit(__doc__)
    img = bytearray(open(argv[1], "rb").read())
    for eng in EXPECTED:
        print(eng, state(img, eng))


if __name__ == "__main__":
    main(sys.argv[1:])
