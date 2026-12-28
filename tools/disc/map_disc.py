"""Map and extract the DDR Extreme SuperDisc contents.

Usage:
  python map_disc.py ISO_DIR OUT_DIR [--extract] [--audio]

ISO_DIR is the extracted disc (contains IN/8GP, IN/8C, DAT/, MOV/).
Writes OUT_DIR/files.csv (every flash file, name if known) and OUT_DIR/songs.csv.
--extract also writes every flash file (decrypted, decompressed; TIMs as PNG too).
--audio also decrypts DAT/*.DAT to MP3 (slow: pure Python).
"""
import csv
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "lib", "k573tools", "k573"))   # the shared k573 library (git submodule)

from ddrfs import FlashFS, khash  # noqa: E402
from k573mp3 import decrypt as mp3_decrypt, keys_from_entry  # noqa: E402

SHARED_NAMES = [
    "data/fpga/fpga_mp3.bin", "data/mdb/mdb.bin", "data/mp3/mp3_tab.bin",
    "data/tex/subbind.bin", "data/tex/rembind.bin", "data/tim/wfont/wfont_w.bin",
    "data/movie/common/cddana.sbs",
    "data/movie/common/ccclca.sbs", "data/movie/common/ccclma.sbs", "data/movie/common/cccuba.sbs", "data/movie/common/ccddra.sbs", "data/movie/common/ccdrga.sbs", "data/movie/common/ccheaa.sbs", "data/movie/common/ccitaa.sbs", "data/movie/common/ccltaa.sbs", "data/movie/common/ccrgca.sbs", "data/movie/common/ccsaca.sbs", "data/course/onimode.bin", "data/course/x_nm.tim",
    "boot/checksum.dat",
] + [f"data/course/cos{i:02d}_{s}.tim" for i in range(1, 100) for s in ("th", "ta", "nm", "in")]
SONG_FILES = ["all.csq", "{c}_nm.tim", "{c}_ta.tim", "{c}_th.tim", "{c}_bk.cmt"]
RECORD = 128


def song_codes(mdb: bytes):
    codes = []
    for i in range(len(mdb) // RECORD):
        rec = mdb[i * RECORD:(i + 1) * RECORD]
        raw = rec[:8].split(b"\0")[0]
        if not raw or not all(0x30 <= b <= 0x7A for b in raw):
            break
        codes.append((i, raw.decode(), struct.unpack_from("<H", rec, 8)[0]))
    return codes


def song_audio(mp3, code):
    """(preview index, full-track index or None) in mp3_tab for a song code. The game derives a
    5-character key from the code (mdb.audio_key, ported from FUN_800a7714) and looks for
    entries named M??<key> and S??<key>; the two characters after the letter are ignored."""
    from mdb import audio_key
    key = audio_key(code)
    find = lambda letter: next((i for i, (n, _, _) in enumerate(mp3) if n[0] == letter and n[3:] == key), None)
    return find("S"), find("M")


def mp3_table(tab: bytes):
    out = []
    for o in range(0, len(tab) - 23, 24):
        name = tab[o + 5:o + 15].split(b"\0")[0].decode()
        if not name:
            break
        out.append((name, tab[o:o + 5], tab[o + 15]))
    return out


def main():
    iso, out = sys.argv[1], sys.argv[2]
    extract, audio = "--extract" in sys.argv, "--audio" in sys.argv
    os.makedirs(out, exist_ok=True)
    fs = FlashFS(os.path.join(iso, "IN", "8GP"), os.path.join(iso, "IN", "8C"))
    mdb = fs.read("data/mdb/mdb.bin")
    mp3 = mp3_table(fs.read("data/mp3/mp3_tab.bin"))
    records = song_codes(mdb)
    # Records with a chart are playable songs; the rest (inst, name, rank, ...) are other entries.
    songs = [r for r in records if fs.entry(f"data/mdb/{r[1]}/all.csq")]
    others = [r[1] for r in records if r not in songs]

    names = {khash(n): n for n in SHARED_NAMES}
    for _, code, _ in songs:
        for f in SONG_FILES:
            n = f"data/mdb/{code}/" + f.format(c=code)
            names[khash(n)] = n

    with open(os.path.join(out, "files.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["hash", "name", "device", "sector", "flags", "size"])
        for h, (sec, dev, flags, size) in sorted(fs.table.items()):
            w.writerow([f"{h:08x}", names.get(h, ""), "onboard" if dev == 0 else "card", sec, f"0x{flags:x}", size])

    with open(os.path.join(out, "songs.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["index", "code", "id", "preview_dat", "song_dat"])
        for i, code, sid in songs:
            p, f = song_audio(mp3, code)
            w.writerow([i, code, sid, mp3[p][0] if p is not None else "", mp3[f][0] if f is not None else ""])

    named = sum(1 for h in fs.table if h in names)
    print(f"{len(fs.table)} files ({named} named), {len(songs)} songs, {len(mp3)} audio entries")
    print("non-song database records:", ", ".join(others))

    if extract:
        from tim import tim_to_image
        for h, (sec, dev, flags, size) in fs.table.items():
            rel = names.get(h, f"_unnamed/{h:08x}.bin")
            path = os.path.join(out, "flash", rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            try:
                data = fs.read(h)
            except NotImplementedError:
                data = fs.raw(h)
                path += ".raw"
            open(path, "wb").write(data)
            if data[:4] == b"\x10\x00\x00\x00":
                try:
                    tim_to_image(data)[0].save(path + ".png")
                except Exception:
                    pass
        print("extracted flash files to", os.path.join(out, "flash"))

    if audio:
        os.makedirs(os.path.join(out, "audio"), exist_ok=True)
        for name, key, src in mp3:
            p = os.path.join(iso, "DAT", name + ".DAT")
            if src != 0 or not os.path.exists(p):
                continue
            dec = mp3_decrypt(open(p, "rb").read(), *keys_from_entry(key))
            start = dec.find(b"\xff\xfb")
            open(os.path.join(out, "audio", name + ".mp3"), "wb").write(dec[max(start, 0):])
        print("decrypted audio to", os.path.join(out, "audio"))


if __name__ == "__main__":
    main()
