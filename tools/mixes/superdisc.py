"""The DDR SuperDisc DVD (Source/clarity-with-stage2-dvd.iso): one disc, many mixes.

The boot program shows a menu, then copies the chosen mix's flash images from IN/ into
the 573's onboard flash (G = 16 MB onboard image) and PC card (C = 32 MB card image).
Each mix keeps its CD data in its own top-level folder.

Facts here were checked on 2026-12-19; anything marked None is not known yet.

    python tools/mixes/superdisc.py            # list the mixes and their song databases
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "disc"))
sys.path.insert(0, os.path.join(HERE, "..", "..", "lib", "k573tools", "k573"))   # the shared k573 library (git submodule)

import ddrfs  # noqa: E402
import konami_lz  # noqa: E402
from iso9660 import Iso  # noqa: E402

REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
SOURCE = os.environ.get("DDRSHINE_SOURCE") or os.path.join(REPO, "Source")
DVD = os.path.join(SOURCE, "clarity-with-stage2-dvd.iso")
M32 = 0xFFFFFFFF

# key: number for the flash-file XOR cipher (ddrfs.crypt; Extreme = key_from_string("EXTREME") = 153),
#      found by decrypting data/mdb/mdb.bin until it decompresses into song records.
# record: bytes per data/mdb/mdb.bin record (Extreme 0x80).
# folder: CD data folder (guessed from names and sizes; confirm before relying on it).
MIXES = {
    "extreme":   dict(name="DDR EXTREME (Clarity)", g="8GP", c="8C", key=153, record=128, folder="DAT"),
    "extreme0":  dict(name="DDR EXTREME (original program)", g="8G", c="8C", key=153, record=128, folder="DAT"),
    "max2":      dict(name="DDRMAX2 7thMIX", g="7G", c="7C", key=67, record=108, folder="7TH"),
    "max":       dict(name="DDRMAX 6thMIX", g="6G", c="6C", key=58, record=100, folder="6TH"),
    "5th":       dict(name="DDR 5thMIX", g="5G", c="5C", key=58, record=48, folder="5TH"),
    "4thplus":   dict(name="DDR 4thMIX PLUS", g="4PG", c="4PC", key=None, record=44, folder="4PL"),  # mdb not encrypted
    "euromix2":  dict(name="Dancing Stage EuroMIX 2", g="E2G", c="E2C", key=97, record=108, folder="E2"),
    "3rdplus":   dict(name="DDR 3rdMIX PLUS", g="3PG", c="3PC", key=None, record=None, folder="3PL"),  # GCA22 JA; songs: tools/mixes/older.py
    "3rdkorea":  dict(name="DDR 3rdMIX Ver.Korea", g="3KG", c="3KC", key=None, record=None, folder="3KV"),  # GN887 KA/KB, aa_mdb
    "euromix1":  dict(name="Dancing Stage Euro Mix", g="E1", c=None, key=None, record=None, folder="E1"),  # GE936 EA, ea_mdb
    "solo2000":  dict(name="DDR Solo 2000", g="S2K", c=None, key=None, record=None, folder="S2K"),  # GC905
    # No ddrfs file table: early spin-off engine with a plain-name flash filesystem
    # (tools/mixes/early_iffs.py, songs: tools/mixes/early.py, docs/mixes-early.md).
    "dr":        dict(name="Dancing Stage featuring Disney's Rave", g="DR", c=None, key=None, record=None, folder="DR"),
    "dct":       dict(name="Dancing Stage featuring DREAMS COME TRUE (GC910 JCA)", g="DCT", c=None, key=None, record=None,
                      folder="/ (D0000-D0031.DAT, DATA00JC-DATA32JC.BIN)"),
    # Bootlegs of EXTREME, not on the SuperDisc: their own CD pair under Source/ (iso: the disc holding
    # the flash images, g/c: root paths on it). Same file table, songs and card image as EXTREME; only
    # UI art on the onboard flash is redrawn, so `layout` says to map them with EXTREME's sprite layout
    # (tools/mixes/themes.py). Their recompressed art sometimes lacks the LZ end marker (lenient_lz).
    "megamix":   dict(name="DDR MegaMIX (EXTREME bootleg)", iso="DDR MegaMIx/DDR_MEGAMIX_IN.ISO", g="GAME.DAT",
                      c="CARD.DAT", key=153, record=128, folder="DAT", layout="extreme", lenient_lz=True),
    # The install disc flashes /cdrom/0x01.rar (0X00.RAR is the same image). The game disc's own GAME.DAT
    # is an earlier, smaller pass at the art with two corrupt textures (dangg_25, endgs_25): not used.
    "extremeplus":  dict(name="DDR EXTREME Plus (EXTREME bootleg)", iso="DDR Extreme Plus/DDR Extreme Plus - Install Disk.iso",
                         g="0X01.RAR", c="CARD.DAT", key=153, record=128, folder="DAT", layout="extreme", lenient_lz=True),
}
BOOTLEGS = tuple(k for k, v in MIXES.items() if v.get("iso"))


def layout(mix: str) -> str:
    """The mix whose sprite layout a mix's textures follow (a bootleg's original, else itself)."""
    return MIXES.get(mix, {}).get("layout") or mix
# Other root files (docs/mixes-early.md):
# - D0000-D0031.DAT: DCT's audio (encrypted MP3; keys in the DCT program); DATA00JC-DATA32JC.BIN:
#   DCT's Konami-LZ background images (TIM);
# - PSX.EXE = QSY.DXD = SSW.BXF = TSV.AXG: the SuperDisc installer menu, one copy under each boot
#   file name a boot ROM or mod board looks for; it copies IN/<mix>G/C into flash and nothing else;
# - GAME.DAT, INST.STR (installer/instruction movie), CARD.DAT (empty), MOV/: from the DDR EXTREME
#   CD (identical on the CD and DVD ISOs); GAME.DAT matches IN/8G in 8164 of 8192 sectors.
# - 3KV, 3PL, 4PL, 5TH, 6TH, 7TH, DAT, E1, E2, S2K: CD data folders of the mixes in MIXES.


def crypt(data: bytes, key: int) -> bytes:
    return bytes(((((key * 0x4E6D + i * 0x3039) & M32) >> 5) & 0xFF) ^ b for i, b in enumerate(data))


class Mix:
    def __init__(self, mix: str, iso: Iso = None):
        self.id = mix
        self.info = MIXES[mix]
        own = self.info.get("iso")
        self.iso = Iso(os.path.join(SOURCE, own), readonly=True) if own else (iso or Iso(DVD))
        pre = "" if own else "IN/"
        g = self.iso.read_file(pre + self.info["g"])
        c = self.iso.read_file(pre + self.info["c"]) if self.info["c"] else b"\0" * 16
        self.onboard, self.card = g, c
        self.fs = ddrfs.FlashFS(g, c)

    def read(self, name) -> bytes:
        """Read a flash file, decrypting with this mix's key and decompressing."""
        sec, dev, flags, size = self.fs.entry(name)
        data = self.fs.raw(name)
        if flags >> 8:
            if self.info["key"] is None:
                raise ValueError(f"{self.id}: file key unknown")
            data = crypt(data, self.info["key"])
        if flags & 0xFF == 1:
            data = konami_lz.decompress(data, lenient=self.info.get("lenient_lz", False))
        elif flags & 0xFF:
            raise NotImplementedError(f"compression {flags & 0xFF}")
        return data

    def has(self, name) -> bool:
        return self.fs.entry(name) is not None

    def song_codes(self):
        """Codes of data/mdb/mdb.bin records (needs the record size)."""
        out, R = self.read("data/mdb/mdb.bin"), self.info["record"]
        codes, i = [], 0
        while R and i + 4 <= len(out) and re.fullmatch(rb"[a-z0-9]{4}", out[i:i + 4]):
            codes.append(out[i:i + 4].decode())
            i += R
        return codes


def main():
    iso = Iso(DVD)
    for k, v in MIXES.items():
        try:
            m = Mix(k, iso)
            n = len(m.fs.table)
            songs = len(m.song_codes()) if m.has("data/mdb/mdb.bin") and v["record"] else "?"
            print(f"{k:10} {v['name'][:40]:40} {n:5} flash files  songs {songs}")
        except Exception as e:  # noqa: BLE001
            print(f"{k:10} {v['name'][:40]:40} {type(e).__name__}: {str(e)[:50]}")


if __name__ == "__main__":
    main()
