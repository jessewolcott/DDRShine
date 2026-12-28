"""Read-only access to the SuperDisc DVD for the newer-mix tools."""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "disc"))
sys.path.insert(0, os.path.join(HERE, "..", "..", "lib", "k573tools", "k573"))   # the shared k573 library (git submodule)
sys.path.insert(0, HERE)

import superdisc as sd  # noqa: E402
from iso9660 import Iso, SECTOR  # noqa: E402


def dvd_path():
    for p in (os.environ.get("DDRSHINE_DVD"), sd.DVD,
              os.path.join(sd.REPO, "..", "..", "DDRShine", "Source", "clarity-with-stage2-dvd.iso")):
        if p and os.path.exists(p):
            return os.path.abspath(p)
    raise SystemExit("SuperDisc DVD not found: set DDRSHINE_DVD")


class RoIso(Iso):
    """Iso opened read-only (the base class opens r+b for in-place edits)."""
    def __init__(self, path=None):
        self.path = path or dvd_path()
        self.f = open(self.path, "rb")
        pvd = self._read(16, 1)
        assert pvd[1:6] == b"CD001"
        self.root = pvd[156:156 + 34]

    def listdir(self, path):
        _, lba, size = self.find(path)
        out = {}
        for off, rec in self._records(lba, size):
            n = rec[33:33 + rec[32]]
            if n in (b"\0", b"\1"):
                continue
            out[n.decode("ascii", "replace").split(";")[0]] = (struct.unpack_from("<I", rec, 2)[0],
                                                                struct.unpack_from("<I", rec, 10)[0])
        return out


_ISO = None


def iso():
    global _ISO
    if _ISO is None:
        _ISO = RoIso()
    return _ISO


def mix(mid):
    return sd.Mix(mid, iso())
