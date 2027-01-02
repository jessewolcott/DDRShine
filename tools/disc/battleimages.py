"""DDR SHINE BATTLE MODE! as a SuperDisc entry.

  python tools/disc/battleimages.py BATTLE.ISO OUTDIR
  python tools/ddrshine.py disc ... --order ... disc:OUTDIR/battle-images.iso

Battle Mode (the DDRShine-BattleMode repo) can install itself from its own disc, with a record ("BMFL")
at byte 0 of the board's flash (its game/src/flash.c). The SuperDisc installer can't keep that record:
after writing a game it stamps bytes 0x00-0x17 of the onboard flash with its own 24 bytes (seen in
MAME on every install: "G*C36 ... JAA ..."), which overwrites the record and fails its read-back
("ERROR 153, installation failed", chips 31M/27M BAD).

So the SuperDisc installs only Battle Mode's program, where the BIOS looks for it:

  board  0x00-0x1f  0xff (the installer's stamp goes here)
         0x20       the BIOS's checksum of the program (BATTLE.ID's boot_crc)
         0x24       PSX.EXE, header and all; the rest 0xff
  card   0xff (Battle Mode doesn't use it from the SuperDisc; an image keeps the installer on its usual path)

With no record in flash, Battle Mode reads its data (PACKS.BIN, MUSIC.BIN) from the disc in the drive,
found by name in the root folder (engine.c disc_find), so the SuperDisc carries those two at its root,
like the omnimix needs its disc in the drive for its CD folders. BATTLE.ID stays off the SuperDisc:
without it Battle Mode's own installer (TEST on its title) stops at "CAN'T READ THE DISC" before it
erases anything, instead of trying to install the SuperDisc's PSX.EXE (the menu) as its program.

The checks Battle Mode's build makes (the program's CRC-32 and the volume's) are verified here first.
"""
import json
import os
import struct
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "lib", "k573tools", "k573"))
import isowrite  # noqa: E402
from iso9660 import Iso  # noqa: E402

ONBOARD, CARD, SECTOR = 0x1000000, 0x2000000, 2048
BMID = 0x44494D42
TITLE = "DDR SHINE BATTLE MODE!"
STAMP = 0x20          # the installer's stamp (0x18 bytes) and a margin: left 0xff


def parts(iso_path):
    iso = Iso(iso_path)
    try:
        exe, packs, music, ident = (iso.read_file(n) for n in ("PSX.EXE", "PACKS.BIN", "MUSIC.BIN", "BATTLE.ID"))
    finally:
        iso.close()
    magic, vol_id, vol_sectors, exe_len, exe_crc, boot_crc = struct.unpack_from("<6I", ident)
    assert magic == BMID, "BATTLE.ID has no BMID"
    assert exe[:8] == b"PS-X EXE" and len(exe) == exe_len and zlib.crc32(exe) == exe_crc, "PSX.EXE doesn't match BATTLE.ID"
    assert len(packs) % SECTOR == 0 and len(packs) + len(music) == vol_sectors * SECTOR, "PACKS.BIN + MUSIC.BIN isn't the volume"
    assert zlib.crc32(packs + music) == vol_id, "the volume's CRC-32 isn't its id"
    board = bytearray(b"\xff" * ONBOARD)
    struct.pack_into("<I", board, STAMP, boot_crc)
    board[0x24:0x24 + exe_len] = exe
    return bytes(board), b"\xff" * CARD, packs, music, dict(vol_id=vol_id, sectors=vol_sectors, exe=exe_len)


def main():
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    src, out = sys.argv[1], sys.argv[2]
    os.makedirs(out, exist_ok=True)
    board, card, packs, music, info = parts(src)
    iso = os.path.join(out, "battle-images.iso")
    isowrite.write(iso, {"IN/BMG": ("bytes", board), "IN/BMC": ("bytes", card),
                         "PACKS.BIN": ("bytes", packs), "MUSIC.BIN": ("bytes", music)}, volume_id="SHINEBATTLE")
    meta = {"menu": [{"title": TITLE, "onboard": "/cdrom/IN/BMG", "card": "/cdrom/IN/BMC"}],
            "games": [{"game": "battle", "folders": [], "files": ["PACKS.BIN", "MUSIC.BIN"]}],
            "source": os.path.abspath(src), "layout": info}
    json.dump(meta, open(os.path.splitext(iso)[0] + ".json", "w"), indent=1)
    print(f"{iso}: program {info['exe']} bytes at 0x24; PACKS.BIN {len(packs) // 1024} KB and "
          f"MUSIC.BIN {len(music) // 1024} KB for the disc's root")


if __name__ == "__main__":
    main()
