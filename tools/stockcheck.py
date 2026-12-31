"""Stock check: a stock build of every engine must match the original flash images.

For each engine this keeps a pristine workspace in Source/refs/ws-<mix> (extracted on first
use, never edited), builds it with no library changes, and compares the result with the
images on the source disc. A stock build may differ from the original only by the build's
checksum block, so the onboard image must differ by exactly the known byte count and the
PC card image must be identical.

    python tools/stockcheck.py               # all engines
    python tools/stockcheck.py max2 5th      # some
"""
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCE = os.environ.get("DDRSHINE_SOURCE", os.path.join(ROOT, "Source"))
sys.path.insert(0, os.path.join(ROOT, "tools", "mixes"))
sys.path.insert(0, os.path.join(ROOT, "tools", "disc"))
sys.path.insert(0, os.path.join(ROOT, "lib", "k573tools", "k573"))   # the shared k573 library (git submodule)

# engine: (onboard, card, onboard bytes a stock build changes: the checksum block)
ENGINES = {
    "extreme": ("8GP", "8C", 6491),   # checksum block plus the always-on testmenu, fastlookup and wheelsort patches
    "max2": ("7G", "7C", 3625),
    "max": ("6G", "6C", 3888),
    "5th": ("5G", "5C", 3890),
    "4thplus": ("4PG", "4PC", 3625),
}


def run(args):
    r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "ddrshine.py")] + args,
                       capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(f"ddrshine.py {' '.join(args)} failed:\n{r.stdout[-2000:]}{r.stderr[-2000:]}")


def originals(mix):
    if mix == "extreme":
        base = os.path.join(SOURCE, "refs", "ws-extreme", "base")
        return open(os.path.join(base, "8GP"), "rb").read(), open(os.path.join(base, "8C"), "rb").read()
    from iso9660 import Iso
    from superdisc import Mix
    m = Mix(mix, Iso(os.path.join(SOURCE, "clarity-with-stage2-dvd.iso")))
    return bytes(m.onboard), bytes(m.card)


def check(mix):
    g, c, expect = ENGINES[mix]
    ws = os.path.join(SOURCE, "refs", f"ws-{mix}")
    if not os.path.isdir(ws):
        run(["extract", "--mix", mix, "--workspace", ws])
    out = os.path.join(SOURCE, "build", f"stockcheck-{mix}")
    shutil.rmtree(out, ignore_errors=True)
    try:
        run(["build", "--mix", mix, "--workspace", ws, "--out", out, "--no-chd"])
        og, oc = originals(mix)
        bg = open(os.path.join(out, g), "rb").read()
        bc = open(os.path.join(out, c), "rb").read()
    finally:
        shutil.rmtree(out, ignore_errors=True)
    dg = sum(1 for x, y in zip(og, bg) if x != y) + abs(len(og) - len(bg))
    ok = dg == expect and bc == oc
    print(f"{mix:8} {g} differs by {dg} (expect {expect}), {c} {'identical' if bc == oc else 'DIFFERS'}"
          f"  {'PASS' if ok else 'FAIL'}")
    return ok


def main(argv):
    mixes = argv or list(ENGINES)
    results = [check(m) for m in mixes]
    raise SystemExit(0 if all(results) else 1)


if __name__ == "__main__":
    main(sys.argv[1:])
