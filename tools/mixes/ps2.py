"""Songs from the PlayStation 2 DDR games (DDRMAX, MAX2, EXTREME, ... home versions).

    python tools/mixes/ps2.py list   --disc ISO
    python tools/mixes/ps2.py export --disc ISO [--out DIR] [--only CODE ...] [--jobs N]
    python tools/mixes/ps2.py audiomap --disc ISO     which SVAG is each song's full track
    python tools/mixes/ps2.py probe|check --disc ISO  for writing a new profile

Writes the mix export format (docs/mix-export.md) to <out>/<profile mix id>/, default
Source/exports. The disc may be an ISO (2048-byte sectors) or a MODE2/2352 BIN (PS2 games
pressed on CD). The game is recognised by the boot file named in SYSTEM.CNF; PROFILES below
holds what each game needs. See docs/console-ps2.md for the formats.

Layout (DDRMAX US, SLUS-20437; the other PS2 mixes follow the same plan):
- DATA/FILEDATA.BIN is a concatenation of files with no directory. The file table is in the
  ELF: N x 8 bytes, u16 id, u24 offset and u24 length, both in 2048-byte sectors (found by
  root670/ddr-tools' filedata-tool.py).
- DSONG.BIN is all zeros (filler that pushes the data to the outer edge of the disc).
- Song table in the ELF: 20-byte records, char code[8], u32 index, u8, u8, u16, u32 title ptr.
- Song data come in packs (one FILEDATA file each): u32 offsets (the first one is 4 x the entry
  count), entries Konami-LZ compressed (the arcade format, lib/k573tools/k573/konami_lz.py).
  The chart pack holds one all.csq per song, as on the arcade but with tick rate 75; the art
  pack holds per song a sub-pack of three TCB images: background 320x240 8bpp, title 192x32
  4bpp, banner 256x80 8bpp; the movie pack holds each song's type-5 movie script (PS2 clip
  numbers, not arcade names: not exported, the importer makes a script). Pack entries run in
  the order of the song table's index field.
- Full tracks are SVAG files in FILEDATA (Konami PS2 audio: "Svag", u32 data size, u32 rate,
  u32 channels, u32 interleave; header repeated at 0x400, data from 0x800; PS-ADPCM, stereo
  interleaved in 0x2000-byte blocks). The songs' tracks are the SVAGs over 64 s (six shorter
  system clips sit before or after them); MAX NA, EXTREME, Fusion and MegaMiX keep them in chart
  slot order, MAX2 in (nearly) title order with spare tracks after. `audiomap` settles it per
  disc and writes tools/mixes/ps2-audio/<boot>.json, which `export` follows.
- Previews are SVAGs in DATA/SOUND/SD.BIN (15.2 s each) in no order we know: each is matched
  to its song by cross-correlation, which also gives preview_start.

TCB: "TCB" + 13 zero bytes; u32 size, u32 palette bytes + 0x10, u32 pixel bytes + 0x10,
u16 ?, u16 colours, u16 3, u16 ?, u16 width, u16 height (at 0x24); pixels from 0x50 (after a
16-byte GIF tag), a GIF tag, then the palette (RGBA, alpha 0-0x80). 256-colour palettes are in
the PS2's CSM1 order: entries 8-15 and 16-23 of each 32 are swapped. 4bpp pixels: low nibble
first.
"""
import argparse
import io
import json
import os
import struct
import subprocess
import sys
import tempfile
import wave
from concurrent.futures import ProcessPoolExecutor

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "lib", "k573tools", "k573"))
sys.path.insert(0, os.path.join(ROOT, "tools", "disc"))
from konami_lz import decompress  # noqa: E402
import csq  # noqa: E402

SECTOR = 2048

# What each game needs. Keyed by the boot file in SYSTEM.CNF.
#   table:        (ELF file offset, entries) of the FILEDATA file table
#   songs:        (virtual address, count) of the 20-byte song table (MAX, MAX2, MegaMiX, Fever)
#   rows:         virtual address of the 160-byte song records (EXTREME and later), in slot order
#   charts, art:  FILEDATA file ids of the chart and art packs
#   index_fix:    {code: index} where a song's stored index is not its pack slot's
#   audio_order:  "title" (MAX2) or "onset" (STR!KE) where full tracks are not in slot order;
#                 see audiomap()
#   sort_as:      {code: text} for a title that sorts as some other text (audio_order "title")
PROFILES = {
    "SLUS_204.37": {
        "mix": "cs-max-na", "mix_name": "DDRMAX (PS2, North America)", "mix_order": 6,
        "table": (0x168320, 577), "songs": (0x240FA0, 71), "charts": 641, "art": 639,
        # gentle stress (AMD SEXUAL MIX) stores Healing Vision's index 46; its pack slot is 43's
        # (found by matching every chart against the arcade exports)
        "index_fix": {"dgen": 43},
    },
    "SLUS_207.11": {
        "mix": "cs-max2-na", "mix_name": "DDRMAX2 (PS2, North America)", "mix_order": 7,
        "table": (0x1A0810, 795), "songs": (0x2822B0, 69), "charts": 757, "art": 756,
        "audio_order": "title", "sort_as": {"getb": "GET BUSY"},   # Busy Child sorts as G
    },
    "SLES_515.10": {
        "mix": "cs-megamix-eu", "mix_name": "Dancing Stage MegaMiX (PS2, Europe)", "mix_order": 6,
        "table": (0x189E10, 631), "songs": (0x26DA10, 28), "charts": 612, "art": 611,
    },
    "SLES_517.57": {
        "mix": "cs-fever-eu", "mix_name": "Dancing Stage Fever (PS2, Europe)", "mix_order": 7,
        "table": (0x1A0288, 860), "songs": (0x27C950, 29), "charts": 889, "art": 887,
    },
    "SLPM_662.42": {
        "mix": "cs-strike-jp", "mix_name": "DDR STRIKE (PS2, Japan)", "mix_order": 8,
        "table": (0x1CB7E8, 2951), "rows": 0x28A870, "charts": 3316, "art": 3315,
        "audio_order": "onset",
    },
    "SLUS_209.16": {
        "mix": "cs-extreme-na", "mix_name": "DDR EXTREME (PS2, North America)", "mix_order": 8,
        "table": (0x1966A8, 825), "rows": 0x26EE90, "charts": 867, "art": 866,
    },
    "SLES_525.98": {
        "mix": "cs-fusion-eu", "mix_name": "Dancing Stage Fusion (PS2, Europe)", "mix_order": 8,
        "table": (0x1A4E40, 1035), "rows": 0x278990, "charts": 1015, "art": 1014,
    },
    "SLPM_657.75": {
        "mix": "cs-festival-jp", "mix_name": "DDR FESTIVAL (PS2, Japan)", "mix_order": 8,
        "table": (0x1A2298, 1105), "rows": 0x27D7C0, "charts": 1209, "art": 1207,
    },
}


# ------------------------------------------------------------------ disc
class Disc:
    """An ISO 9660 image, 2048-byte sectors (.iso) or raw MODE2/2352 (.bin)."""

    def __init__(self, path):
        self.path = path
        self.f = open(path, "rb")
        self.raw = path.lower().endswith(".bin")
        pvd = self.sectors(16, 1)
        assert pvd[1:6] == b"CD001", f"{path}: not an ISO 9660 image"
        self.root = struct.unpack_from("<I", pvd, 158)[0], struct.unpack_from("<I", pvd, 166)[0]

    def sectors(self, lba, count):
        if not self.raw:
            self.f.seek(lba * SECTOR)
            return self.f.read(count * SECTOR)
        out = bytearray()
        for k in range(count):
            self.f.seek((lba + k) * 2352)
            out += self.f.read(2352)[24:24 + SECTOR]
        return bytes(out)

    def find(self, path):
        """(lba, size) of a file like 'DATA/FILEDATA.BIN'."""
        lba, size = self.root
        for part in path.upper().split("/"):
            data = self.sectors(lba, (size + SECTOR - 1) // SECTOR)
            pos, hit = 0, None
            while pos < len(data):
                ln = data[pos]
                if ln == 0:
                    pos = (pos // SECTOR + 1) * SECTOR
                    continue
                rec = data[pos:pos + ln]
                if rec[33:33 + rec[32]].decode("latin1").split(";")[0].upper() == part:
                    hit = struct.unpack_from("<I", rec, 2)[0], struct.unpack_from("<I", rec, 10)[0]
                    break
                pos += ln
            if hit is None:
                raise FileNotFoundError(path)
            lba, size = hit
        return lba, size

    def read(self, path, offset=0, length=None):
        lba, size = self.find(path)
        length = size - offset if length is None else length
        first = offset // SECTOR
        data = self.sectors(lba + first, (offset + length + SECTOR - 1) // SECTOR - first)
        return data[offset - first * SECTOR:offset - first * SECTOR + length]

    def filedata_parts(self):
        """[(name, size)] of DATA/FILEDATA.BIN and any FILEDT02.BIN, FILEDT03.BIN... after it.
        STR!KE splits its data so; the file table's sectors run on across the parts."""
        parts, k = [("DATA/FILEDATA.BIN", self.find("DATA/FILEDATA.BIN")[1])], 2
        while True:
            name = f"DATA/FILEDT{k:02d}.BIN"
            try:
                parts.append((name, self.find(name)[1]))
            except FileNotFoundError:
                return parts
            k += 1

    def read_filedata(self, offset, length):
        """Bytes at an offset into the FILEDATA parts taken as one file."""
        if not hasattr(self, "_parts"):
            self._parts = self.filedata_parts()
        out = b""
        for name, size in self._parts:
            if offset < size and length > 0:
                n = min(length, size - offset)
                out += self.read(name, offset, n)
                offset, length = 0, length - n
            else:
                offset -= size
        return out

    def boot(self):
        cnf = self.read("SYSTEM.CNF").decode("latin1")
        line = next(l for l in cnf.splitlines() if l.startswith("BOOT"))
        return line.split("\\")[-1].split(";")[0]


class Game:
    def __init__(self, disc_path):
        self.disc = Disc(disc_path)
        self.boot = self.disc.boot()
        if self.boot not in PROFILES:
            raise SystemExit(f"{disc_path}: no profile for {self.boot}")
        self.p = PROFILES[self.boot]
        self.elf = self.disc.read(self.boot)
        phoff = struct.unpack_from("<I", self.elf, 0x1C)[0]
        _t, off, va = struct.unpack_from("<3I", self.elf, phoff)
        self.va_delta = va - off
        toff, n = self.p["table"]
        self.files = {}
        for k in range(n):
            e = self.elf[toff + 8 * k:toff + 8 * k + 8]
            self.files[struct.unpack_from("<H", e)[0]] = (int.from_bytes(e[2:5], "little") * SECTOR,
                                                          int.from_bytes(e[5:8], "little") * SECTOR)

    def cstr(self, va):
        o = va - self.va_delta
        return self.elf[o:self.elf.index(b"\0", o)].decode("latin1")

    def file(self, fid, length=None):
        off, ln = self.files[fid]
        return self.disc.read_filedata(off, ln if length is None else length)

    def songs(self):
        if "rows" in self.p:
            return self._row_songs()
        va, n = self.p["songs"]
        o = va - self.va_delta
        out = []
        for k in range(n):
            r = self.elf[o + 20 * k:o + 20 * k + 20]
            code = r[:8].split(b"\0")[0].decode("ascii")
            idx, a, b, c, tptr = struct.unpack_from("<IBBHI", r, 8)
            idx = self.p.get("index_fix", {}).get(code, idx)
            out.append({"code": code, "index": idx, "title": self.cstr(tptr)})
        # pack slots run in index order (one shared index takes the next free slot)
        slot = 0
        for s in sorted(out, key=lambda s: s["index"]):
            s["slot"] = slot
            slot += 1
        return out

    def _row_songs(self):
        """EXTREME and later: 160-byte song records with the code inline, one per chart slot in
        slot order (the last row is the random-song entry). Titles come from the name table's
        (code pointer, title pointer) pairs, where the title follows its 8-byte code."""
        va = self.p["rows"]
        n = len(pack(self.file(self.p["charts"])))
        o = va - self.va_delta
        codes = [self.elf[o + 160 * k:o + 160 * k + 8].split(b"\0")[0].decode("ascii") for k in range(n)]
        titles = self.titles()
        return [{"code": c, "index": k, "title": titles.get(c, c), "slot": k} for k, c in enumerate(codes)]

    def titles(self):
        """{code: title} from the name table's records (id, code pointer, title pointer, ...): a small
        id, then a pointer to a lowercase code, then a pointer to printable text. A title stored right
        after its code (padded to 8 or 16 bytes) wins over one stored elsewhere."""
        e, d = self.elf, self.va_delta
        words = np.frombuffer(e[:len(e) // 4 * 4], "<u4")
        lo, hi = d, d + len(e)
        cand = np.nonzero((words[:-2] < 0x10000) & (words[1:-1] >= lo) & (words[1:-1] < hi - 8)
                          & (words[2:] >= lo) & (words[2:] < hi))[0] + 1
        near, far = {}, {}
        for i in cand:
            o, to = int(words[i]) - d, int(words[i + 1]) - d
            if i + 3 < len(words) and words[i + 2] == words[i + 1] + 8 and words[i + 3] == words[i + 1] + 16:
                continue                    # a list of code pointers, not a name record
            code = e[o:o + 8].split(b"\0")[0]
            if not (3 <= len(code) <= 6 and code.isalnum() and code == code.lower() and e[o + len(code)] == 0):
                continue
            end = e.find(b"\0", to)
            t = e[to:end]
            if not t or end - to > 80 or any(c < 0x20 for c in t):
                continue
            pool = near if to - o in (8, 16) and not e[o + len(code):to].strip(b"\0") else far
            pool.setdefault(code.decode(), t.decode("latin1"))
        return {**far, **near}

    def svag_ids(self):
        return [fid for fid in sorted(self.files) if self.file(fid, 4) == b"Svag"]


def pack(data):
    n = struct.unpack_from("<I", data)[0] // 4
    offs = list(struct.unpack_from(f"<{n}I", data)) + [len(data)]
    return [data[offs[k]:offs[k + 1]] for k in range(n)]


# ------------------------------------------------------------------ TCB images
def tcb_image(d):
    from PIL import Image
    _tot, palsz, imgsz = struct.unpack_from("<III", d, 0x10)
    w, h = struct.unpack_from("<HH", d, 0x24)
    ncol = (palsz - 0x10) // 4
    po = 0x50 + imgsz
    pal = np.frombuffer(d[po:po + 4 * ncol], np.uint8).reshape(-1, 4).astype(np.int32)
    if ncol == 256:
        q = pal.copy()
        for b in range(0, 256, 32):
            q[b + 8:b + 16], q[b + 16:b + 24] = pal[b + 16:b + 24], pal[b + 8:b + 16]
        pal = q
    px = np.frombuffer(d[0x50:0x50 + imgsz - 0x10], np.uint8)
    if ncol == 16:
        px = np.stack([px & 15, px >> 4], axis=1).reshape(-1)
    rgba = pal[px[:w * h]].reshape(h, w, 4)
    rgba[:, :, 3] = np.minimum(255, rgba[:, :, 3] * 2)
    return Image.fromarray(rgba.astype(np.uint8), "RGBA")


ART = {(320, 240): "bg.png", (192, 32): "title.png", (256, 80): "banner.png",
       (162, 48): "title.png", (224, 32): "title.png"}              # MAX NA: bg, title, banner; MAX2 on: title, banner;
                                            # EXTREME on: a 162x48 title; STR!KE 224x32


def save_art(sub, out_dir):
    """Write a song's art sub-pack as the export's PNGs, naming each image by its size."""
    from PIL import Image
    for entry in pack(sub):
        im = tcb_image(decompress(entry))
        name = ART.get(im.size)
        if name is None:
            continue
        if name == "title.png":                     # Extreme's title strip is text on black
            bg = Image.new("RGBA", im.size, (0, 0, 0, 255))
            im = Image.alpha_composite(bg, im)
            if im.size != (192, 32):                # shrink to fit 192x32, centred on black
                im.thumbnail((192, 32), Image.LANCZOS)
                canvas = Image.new("RGBA", (192, 32), (0, 0, 0, 255))
                canvas.paste(im, ((192 - im.width) // 2, (32 - im.height) // 2))
                im = canvas
        im.convert("RGB").save(os.path.join(out_dir, name))
        if name == "banner.png":
            im.convert("RGB").resize((128, 40), Image.LANCZOS).save(os.path.join(out_dir, "banner_small.png"))


# ------------------------------------------------------------------ audio
_F = ((0, 0), (60, 0), (115, -52), (98, -55), (122, -60))


def adpcm(data):
    """PS-ADPCM (16-byte blocks, 28 samples each) to int16 samples. Ignores loop/end flags."""
    out = np.empty(len(data) // 16 * 28, np.int16)
    s1 = s2 = 0
    n = 0
    for k in range(0, len(data) - 15, 16):
        hdr = data[k]
        sh, fl = hdr & 15, min(hdr >> 4, 4)
        f0, f1 = _F[fl]
        for byte in data[k + 2:k + 16]:
            for nib in (byte & 15, byte >> 4):
                v = ((nib - 16 if nib >= 8 else nib) << 12) >> sh
                v += (s1 * f0 + s2 * f1 + 32) >> 6
                v = -32768 if v < -32768 else 32767 if v > 32767 else v
                out[n] = v
                n += 1
                s2, s1 = s1, v
    return out[:n]


def svag_pcm(data):
    """SVAG bytes to (rate, int16 array [n, channels])."""
    assert data[:4] == b"Svag"
    size, rate, ch, inter = struct.unpack_from("<4I", data, 4)
    body = data[0x800:0x800 + size]
    chans = [bytearray() for _ in range(ch)]
    step = inter * ch
    for o in range(0, len(body), step):
        for c in range(ch):
            chans[c] += body[o + c * inter:o + (c + 1) * inter]
    pcm = [adpcm(bytes(c)) for c in chans]
    n = min(len(p) for p in pcm)
    return rate, np.stack([p[:n] for p in pcm], axis=1)


def write_mp3(rate, pcm, path, kbps=160):
    with tempfile.TemporaryDirectory() as td:
        w = os.path.join(td, "a.wav")
        with wave.open(w, "wb") as f:
            f.setnchannels(pcm.shape[1]); f.setsampwidth(2); f.setframerate(rate)
            f.writeframes(pcm.astype("<i2").tobytes())
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", w, "-ac", "2", "-ar", "44100",
                        "-c:a", "libmp3lame", "-b:a", f"{kbps}k", "-write_xing", "0", path], check=True)


def envelope(pcm, rate, hz=441):
    """Mono absolute-value envelope at `hz` samples a second (for preview matching)."""
    mono = pcm.astype(np.float32).mean(axis=1)
    step = rate // hz
    n = len(mono) // step
    e = np.abs(mono[:n * step]).reshape(n, step).mean(axis=1)
    return e - e.mean()


def best_offset(full_env, prev_env):
    """(score, offset in envelope samples) of a preview inside a full track."""
    n = len(full_env) + len(prev_env)
    size = 1 << (n - 1).bit_length()
    corr = np.fft.irfft(np.fft.rfft(full_env, size) * np.conj(np.fft.rfft(prev_env, size)), size)
    corr = corr[:len(full_env) - len(prev_env) + 1]
    if len(corr) <= 0:
        return 0.0, 0
    k = int(np.argmax(corr))
    seg = full_env[k:k + len(prev_env)]
    denom = (np.linalg.norm(seg) * np.linalg.norm(prev_env)) or 1.0
    return float(corr[k] / denom), k


def locate(full, frate, prev, prate, at=5.0, secs=2.0):
    """(normalised correlation, start in seconds) of a preview in a full track, from a `secs`
    window `at` seconds into the preview (past its fade-in), on the raw samples."""
    f = full.astype(np.float32).mean(axis=1)
    seg = prev.astype(np.float32).mean(axis=1)[int(at * prate):int((at + secs) * prate)]
    if len(seg) == 0 or len(f) <= len(seg):
        return 0.0, 0.0
    n = len(f) + len(seg)
    size = 1 << (n - 1).bit_length()
    corr = np.fft.irfft(np.fft.rfft(f, size) * np.conj(np.fft.rfft(seg, size)), size)[:len(f) - len(seg)]
    k = int(np.argmax(corr))
    denom = (np.linalg.norm(seg) * np.linalg.norm(f[k:k + len(seg)])) or 1.0
    return float(corr[k] / denom), k / frate - at


def sd_previews(disc):
    """[(offset in SD.BIN, SVAG bytes)] of the 15 s preview clips in DATA/SOUND/SD.BIN; none on
    STR!KE, which has no SD.BIN."""
    try:
        data = disc.read("DATA/SOUND/SD.BIN")
    except FileNotFoundError:
        return []
    out, p = [], 0
    while True:
        p = data.find(b"Svag", p)
        if p < 0:
            break
        if data[p - 0x400:p - 0x3FC] != b"Svag":
            size, rate, ch, _ = struct.unpack_from("<4I", data, p + 4)
            secs = size / ch / 16 * 28 / rate
            if 12 <= secs <= 20:
                out.append((p, data[p:p + 0x800 + size]))
        p += 4
    return out


# ------------------------------------------------------------------ charts
def convert_chart(raw):
    """PS2 all.csq (tick rate 75) to Extreme's (150). Returns (Csq, bytes)."""
    c = csq.parse(raw)
    if c.tick_rate != csq.TICK_RATE:
        k = csq.TICK_RATE / c.tick_rate
        c.tempo = [(p, round(t * k)) for p, t in c.tempo]
        c.tick_rate = csq.TICK_RATE
    return c, csq.build(c)


def feet(c, ch):
    """The DDRMAX-era estimate (tools/mixes/newer.py estimate_feet)."""
    import radar
    v, s, a, x, f = radar.compute(c, ch)
    return max(1, min(10, round(0.91624 + 0.02122 * s + 0.0038 * v + 0.00107 * x + 0.01812 * a + 0.00016 * f)))


def chart_bpms(c):
    """Display BPM range from the tempo map; the lead-in before measure 1 is not counted."""
    segs = [(p0, p1, (p1 - p0) / csq.MEASURE * 4 / ((t1 - t0) / c.tick_rate) * 60)
            for (p0, t0), (p1, t1) in zip(c.tempo, c.tempo[1:]) if p1 > p0 and t1 > t0]
    vals = [b for p0, p1, b in segs if p1 > csq.MEASURE] or [b for _, _, b in segs]
    return (round(min(vals)), round(max(vals))) if vals else (0, 0)


# ------------------------------------------------------------------ export
def _decode_job(args):
    disc_path, fid = args
    g = Game(disc_path)
    rate, pcm = svag_pcm(g.file(fid))
    return fid, rate, pcm


def export(disc_path, out_root, only=None, jobs=8):
    g = Game(disc_path)
    p = g.p
    songs = g.songs()
    if only:
        songs = [s for s in songs if s["code"] in only]
    charts = pack(g.file(p["charts"]))
    arts = pack(g.file(p["art"]))
    track = track_of(g, songs)
    missing = [s["code"] for s in songs if s["code"] not in track]
    if missing:
        print("no full track known for:", " ".join(missing))
        songs = [s for s in songs if s["code"] in track]
    mix_dir = os.path.join(out_root, p["mix"])
    os.makedirs(mix_dir, exist_ok=True)

    print(f"{g.boot}: {len(songs)} songs, decoding {len(songs)} full tracks with {jobs} processes")
    with ProcessPoolExecutor(jobs) as ex:
        audio = {fid: (rate, pcm) for fid, rate, pcm in
                 ex.map(_decode_job, [(disc_path, track[s["code"]]) for s in songs])}

    print("matching previews")
    full = {s["code"]: audio[track[s["code"]]] for s in songs}
    envs = {c: envelope(pcm, rate) for c, (rate, pcm) in full.items()}
    preview_of = {}
    leftover = []
    clips = [(off, *svag_pcm(data)) for off, data in sd_previews(g.disc)]
    for off, rate, pcm in clips:               # pass 1: three songs shortlisted by envelope
        pe = envelope(pcm, rate)
        shortlist = sorted(((best_offset(envs[c], pe)[0], c) for c in envs), reverse=True)[:3]
        for _, code in shortlist:
            score, start = locate(full[code][1], full[code][0], pcm, rate)
            if score > 0.95:
                if code not in preview_of or preview_of[code][0] < score:
                    preview_of[code] = (score, start, off)
                break
        else:
            leftover.append((off, rate, pcm))
    for off, rate, pcm in leftover:            # pass 2: every song still without a preview
        hits = [(locate(full[c][1], full[c][0], pcm, rate), c) for c in envs if c not in preview_of]
        if hits:
            (score, start), code = max(hits)
            if score > 0.95:
                preview_of[code] = (score, start, off)

    cat = {"format": 1, "mix": p["mix"], "mix_name": p["mix_name"], "mix_order": p["mix_order"],
           "songs": [], "skipped": []}
    for s in songs:
        code = s["code"]
        d = os.path.join(mix_dir, code)
        os.makedirs(d, exist_ok=True)
        c, data = convert_chart(decompress(charts[s["slot"]]))
        notes = []
        kept, dropped, ratings = [], [], {}
        for ch in c.charts:
            key = f"{ch.style}/{ch.difficulty}"
            if not any(a for _, a in ch.notes):
                dropped.append(key)                 # an empty placeholder chart
            elif ch.style in ("single", "double") and ch.difficulty in csq.DIFF_CODE:
                kept.append(key)
                ratings.setdefault(ch.style, {})[ch.difficulty] = feet(c, ch)
            else:
                dropped.append(key)
        if dropped:
            c.charts = [ch for ch in c.charts if f"{ch.style}/{ch.difficulty}" in kept]
            c.order = [t for t in c.order if t != 3] + [3] * len(c.charts)
            data = csq.build(c)
        open(os.path.join(d, "all.csq"), "wb").write(data)
        save_art(arts[s["slot"]], d)
        fid = track[s["code"]]
        rate, pcm = audio[fid]
        write_mp3(rate, pcm, os.path.join(d, "full.mp3"))
        bmin, bmax = chart_bpms(c)
        meta = {
            "format": 1, "code": code, "mix": p["mix"], "mix_name": p["mix_name"], "mix_order": p["mix_order"],
            "title": s["title"], "title_alt": s["title"], "artist": "",
            "bpm_min": bmin, "bpm_max": bmax, "ratings": ratings, "ratings_estimated": True,
            "charts": kept, "dropped_charts": dropped,
            "notes": ["PS2 home version: audio decoded from PS-ADPCM and re-encoded to MP3",
                      "the PS2 movie script (clip numbers) is not exported; the importer makes one"],
            "source": {"disc": os.path.basename(disc_path), "elf": g.boot,
                       "files": {"all.csq": f"FILEDATA id {p['charts']} entry {s['slot']}",
                                 "art": f"FILEDATA id {p['art']} entry {s['slot']}",
                                 "full": f"FILEDATA id {fid} (SVAG)"}},
        }
        how = track_how(g, code)
        if how:
            meta["source"]["full_match"] = how
            if how.startswith("onsets") and "in order" not in how and how_weak(g, code):
                meta["notes"].append("full track chosen by onset alignment only, a weak match: check it by ear")
        if code in preview_of:
            score, start, off = preview_of[code]
            meta["preview_start"] = round(start, 2)
            meta["preview_length"] = 15.0
            meta["source"]["files"]["preview"] = f"DATA/SOUND/SD.BIN +0x{off:x} (matched, r={score:.2f})"
        else:
            meta["preview_start"] = round(len(pcm) / rate * 0.35, 2)
            meta["preview_length"] = 15.0
            notes.append("no preview clip matched; preview_start is a guess")
        meta["notes"] += notes
        json.dump(meta, open(os.path.join(d, "meta.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        cat["songs"].append({"code": code, "title": s["title"], "dir": code})
        print(f"  {code:6s} {s['title'][:40]:40s} {bmin}-{bmax} BPM"
              f"{'' if code in preview_of else '  (preview guessed)'}")
    json.dump(cat, open(os.path.join(mix_dir, "catalogue.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"wrote {len(songs)} songs to {mix_dir}")


# ------------------------------------------------------------------ probe (making a profile)
def find_table(elf, fdsize):
    """(offset, entries) of the FILEDATA table: the longest run of 8-byte entries with ascending
    ids whose sector ranges fit in FILEDATA.BIN and together cover most of it."""
    best = None
    for o in range(0, len(elf) - 64, 2):
        k, prev, tot = 0, -1, 0
        while o + 8 * k + 8 <= len(elf):
            e = elf[o + 8 * k:o + 8 * k + 8]
            i = struct.unpack_from("<H", e)[0]
            off, ln = int.from_bytes(e[2:5], "little"), int.from_bytes(e[5:8], "little")
            if i <= prev or ln == 0 or (off + ln) * SECTOR > fdsize:
                break
            prev, tot, k = i, tot + ln, k + 1
        if k >= 50 and tot * SECTOR > fdsize // 2 and (best is None or k > best[1]):
            best = (o, k)
    return best


def classify(entry):
    try:
        d = decompress(entry, lenient=True)
    except Exception:
        return "?"
    if d[4:8] == b"\x01\x00\x4b\x00" or d[4:8] == b"\x01\x00\x96\x00":
        return "chart"
    if d[:3] == b"TCB":
        return "tcb"
    if d[4:6] == b"\x05\x00":
        return "movie"
    n = struct.unpack_from("<I", entry)[0] if len(entry) >= 4 else 0
    if 4 <= n <= 64 and n % 4 == 0 and entry[n + 0:n + 0] == b"" and len(entry) > n:
        try:
            if decompress(pack(entry)[0], lenient=True)[:3] == b"TCB":
                return "art"
        except Exception:
            pass
    return "?"


def find_songs(elf, va_delta):
    """[(va, count, stride)] of runs of records starting with a short lowercase code and holding a
    pointer to a printable string."""
    import re
    out = []
    for stride in (20, 24, 28, 32, 36, 40, 44, 48):
        o = 0
        while o < len(elf) - stride * 8:
            k = 0
            while True:
                r = elf[o + k * stride:o + (k + 1) * stride]
                code = r[:8].split(b"\0")[0]
                if not (3 <= len(code) <= 6 and re.fullmatch(rb"[a-z0-9]+", code) and r[len(code):8].strip(b"\0") == b""):
                    break
                k += 1
            if k >= 20:
                out.append((o + va_delta, k, stride))
                o += k * stride
            else:
                o += 4
    return out


def probe(disc_path):
    d = Disc(disc_path)
    boot = d.boot()
    elf = d.read(boot)
    fd = sum(size for _n, size in d.filedata_parts())
    phoff = struct.unpack_from("<I", elf, 0x1C)[0]
    _t, off, va = struct.unpack_from("<3I", elf, phoff)
    print(f"{boot}: ELF 0x{len(elf):x} bytes, FILEDATA {fd} bytes")
    toff, n = find_table(elf, fd)
    print(f"file table: offset 0x{toff:x}, {n} entries")
    files = {}
    for k in range(n):
        e = elf[toff + 8 * k:toff + 8 * k + 8]
        files[struct.unpack_from("<H", e)[0]] = (int.from_bytes(e[2:5], "little") * SECTOR, int.from_bytes(e[5:8], "little") * SECTOR)
    kinds = {}
    for fid, (o, ln) in sorted(files.items()):
        h = d.read_filedata(o, min(ln, 16))
        if h[:4] == b"Svag":
            kinds.setdefault("svag", []).append(fid)
        elif h[:4] == b"ipum" or h[4:13] == b"FrameInfo":
            kinds.setdefault("movie", []).append(fid)
        else:
            data = d.read_filedata(o, ln)
            cnt = struct.unpack_from("<I", data)[0] // 4
            if 2 <= cnt <= 2000 and cnt * 4 < ln:
                try:
                    p = pack(data)
                    print(f"  pack {fid}: {len(p)} entries, first: {classify(p[0])}")
                except Exception:
                    print(f"  file {fid}: {ln} bytes, {h[:8].hex()}")
            else:
                print(f"  file {fid}: {ln} bytes, {h[:8].hex()}")
    print({k: len(v) for k, v in kinds.items()}, "svag ids", kinds.get("svag", [])[:3], "...")
    for va_, cnt, stride in find_songs(elf, va - off):
        print(f"song table? va 0x{va_:x}, {cnt} records of {stride} bytes")


# ------------------------------------------------------------------ which SVAG is which song
AUDIO_DIR = os.path.join(HERE, "ps2-audio")


def _norm_env(m, rate, hz=100):
    k = rate // hz
    e = np.abs(m[:len(m) // k * k]).reshape(-1, k).mean(1)
    return (e - e.mean()) / (e.std() + 1e-9)


def _svag_env_job(args):
    disc_path, fid = args
    rate, pcm = svag_pcm(Game(disc_path).file(fid))
    return fid, _norm_env(pcm.astype(np.float32).mean(1), rate)


def _mp3_env(path):
    raw = subprocess.run(["ffmpeg", "-v", "quiet", "-i", path, "-ac", "1", "-ar", "8000", "-f", "s16le", "-"],
                         capture_output=True).stdout
    return _norm_env(np.frombuffer(raw, np.int16).astype(np.float32), 8000)


def _xcorr(a, b):
    """Peak normalised cross-correlation of two normalised envelopes."""
    if len(a) < len(b):
        a, b = b, a
    n = 1 << (len(a) + len(b)).bit_length()
    return float(np.fft.irfft(np.fft.rfft(a, n) * np.conj(np.fft.rfft(b, n)), n).max() / len(b))


def song_tracks(g):
    """The SVAG ids that can be songs' full tracks: those over 64 s."""
    out = []
    for fid in g.svag_ids():
        size, rate, ch = struct.unpack_from("<III", g.file(fid, 16), 4)
        if size / ch / 16 * 28 / rate > 64:
            out.append(fid)
    return out


def _hungarian(cost):
    """Row -> column minimising total cost (rows <= columns); the O(n^3) potentials method."""
    n, m = cost.shape
    INF = float("inf")
    u, v = np.zeros(n + 1), np.zeros(m + 1)
    p, way = np.zeros(m + 1, int), np.zeros(m + 1, int)
    for i in range(1, n + 1):
        p[0], j0 = i, 0
        minv, used = np.full(m + 1, INF), np.zeros(m + 1, bool)
        while True:
            used[j0] = True
            i0, delta, j1 = p[j0], INF, 0
            for j in range(1, m + 1):
                if not used[j]:
                    cur = cost[i0 - 1, j - 1] - u[i0] - v[j]
                    if cur < minv[j]:
                        minv[j], way[j] = cur, j0
                    if minv[j] < delta:
                        delta, j1 = minv[j], j
            for j in range(m + 1):
                if used[j]:
                    u[p[j]] += delta
                    v[j] -= delta
                else:
                    minv[j] -= delta
            j0 = j1
            if p[j0] == 0:
                break
        while j0:
            j1 = way[j0]
            p[j0] = p[j1]
            j0 = j1
    return {p[j] - 1: j - 1 for j in range(1, m + 1) if p[j]}


def _flux_job(args):
    sys.path.insert(0, os.path.join(ROOT, "tools", "disc"))
    import onsets
    disc_path, fid = args
    rate, pcm = svag_pcm(Game(disc_path).file(fid))
    m = pcm.astype(np.float32).mean(1) / 32768
    k = rate // onsets.SR
    return fid, onsets._flux(m[:len(m) // k * k].reshape(-1, k).mean(1))


def onset_assign(disc_path, g, songs, tracks, jobs):
    """{code: (fid, strength, runner-up)} by onset alignment: each chart's note times against each
    track's spectral flux (tools/disc/onsets.py), over tracks 0-15 s longer than the chart's last
    note, solved as one assignment."""
    sys.path.insert(0, os.path.join(ROOT, "tools", "disc"))
    import onsets
    with ProcessPoolExecutor(jobs) as ex:
        flux = dict(ex.map(_flux_job, [(disc_path, f) for f in tracks]))
    charts = pack(g.file(g.p["charts"]))
    fr = onsets.SR / onsets.HOP
    lags = np.arange(-0.25, 0.25, 1 / fr)
    S = np.zeros((len(songs), len(tracks)))
    for i, s in enumerate(songs):
        c = csq.parse(decompress(charts[s["slot"]]))
        t = np.array(sorted({csq.position_to_seconds(c, p_) for ch in c.charts for p_, a in ch.notes if a}))
        for j, f in enumerate(tracks):
            fl = flux[f]
            if not 0 < len(fl) / fr - t[-1] < 15:
                continue
            sc = []
            for L in lags:
                idx = np.round((t + L) * fr).astype(int)
                idx = idx[(idx >= 0) & (idx < len(fl))]
                sc.append(fl[idx].mean() if len(idx) else 0)
            sc = np.array(sc)
            S[i, j] = sc.max() / (np.median(sc) + 1e-9)
    pick = _hungarian(-np.log(np.maximum(S, 1e-3)))
    out = {}
    for i, j in pick.items():
        others = np.delete(S[i], j)
        out[songs[i]["code"]] = (tracks[j], round(float(S[i, j]), 1), round(float(others.max()) if len(others) else 0, 1))
    return out


def audiomap(disc_path, jobs=8):
    """Find each song's full track and write tools/mixes/ps2-audio/<boot>.json.

    Anchors: songs with another export (Source/exports/<mix>/<code>/full.mp3: an arcade mix or
    another console disc, not this one) are matched to a SVAG by their loudness envelopes (score
    0.75 or more, 0.15 clear of the next track). The rest go, in the profile's order (chart slot,
    or title for "audio_order": "title"), into the unclaimed tracks between the anchors around
    them; a gap whose song and track counts differ goes to onset matching (onset_assign) over all
    unclaimed tracks. "audio_order": "onset" matches every song that has no anchor that way."""
    import glob
    g = Game(disc_path)
    songs = g.songs()
    tracks = song_tracks(g)
    with ProcessPoolExecutor(jobs) as ex:
        env = dict(ex.map(_svag_env_job, [(disc_path, f) for f in tracks]))
    anchors = {}                                    # code -> (fid, score)
    for s in songs:
        paths = [q for q in glob.glob(os.path.join(ROOT, "Source", "exports", "*", s["code"], "full.mp3"))
                 if os.path.basename(os.path.dirname(os.path.dirname(q))) != g.p["mix"]]
        paths.sort(key=lambda q: os.path.basename(os.path.dirname(os.path.dirname(q))).startswith("cs-"))
        if not paths:
            continue
        e = _mp3_env(paths[0])                      # arcade exports first
        scores = sorted(((_xcorr(env[f], e), f) for f in tracks), reverse=True)
        (best, fid), second = scores[0], scores[1][0] if len(scores) > 1 else 0
        if best >= 0.75 and best - second >= 0.15:
            if all(fid != a[0] or best > a[1] for a in anchors.values()):
                anchors = {c: a for c, a in anchors.items() if a[0] != fid}
                anchors[s["code"]] = (fid, round(best, 3))
    if g.p.get("audio_order") == "onset":           # STR!KE: no order we know
        free_songs = [s for s in songs if s["code"] not in anchors]
        claimed = {a[0] for a in anchors.values()}
        got = onset_assign(disc_path, g, free_songs, [f for f in tracks if f not in claimed], jobs)
        out = {c: {"svag": f, "how": f"arcade audio {sc}"} for c, (f, sc) in anchors.items()}
        weak = []
        for c, (f, st, alt) in got.items():
            out[c] = {"svag": f, "how": f"onsets {st} (next best {alt})"}
            if st < 2 * alt:
                weak.append(c)
        used = {o["svag"] for o in out.values()}
        res = {"boot": g.boot, "order": "onset",
               "songs": {s["code"]: out.get(s["code"]) for s in sorted(songs, key=lambda s: s["slot"])},
               "spare": [f for f in tracks if f not in used],
               "problems": [f"weak onset match: {', '.join(weak)}"] if weak else []}
        return _write_audiomap(g, res, len(anchors))
    sort_as = g.p.get("sort_as", {})
    key = ((lambda s: sort_as.get(s["code"], s["title"]).upper()) if g.p.get("audio_order") == "title"
           else (lambda s: s["slot"]))
    seq = sorted(songs, key=key)
    pos = {f: k for k, f in enumerate(tracks)}
    claimed = {a[0] for a in anchors.values()}
    out, problems, deferred = {}, [], []
    for c, (fid, sc) in anchors.items():
        out[c] = {"svag": fid, "how": f"arcade audio {sc}"}
    # Gaps are bounded by the anchors that keep the order (the longest increasing run of track
    # positions); an anchor out of order (FESTIVAL keeps licensed songs' tracks at the end) keeps
    # its track but bounds nothing.
    seq_anch = [s["code"] for s in seq if s["code"] in anchors]
    best, prev = [1] * len(seq_anch), [-1] * len(seq_anch)
    for i in range(len(seq_anch)):
        for h in range(i):
            if pos[anchors[seq_anch[h]][0]] < pos[anchors[seq_anch[i]][0]] and best[h] + 1 > best[i]:
                best[i], prev[i] = best[h] + 1, h
    bounds, i = set(), max(range(len(seq_anch)), key=best.__getitem__) if seq_anch else -1
    while i >= 0:
        bounds.add(seq_anch[i])
        i = prev[i]
    seq = [s for s in seq if s["code"] not in anchors or s["code"] in bounds]
    k = 0
    while k < len(seq):
        if seq[k]["code"] in anchors:
            k += 1
            continue
        j = k
        while j < len(seq) and seq[j]["code"] not in anchors:
            j += 1
        lo = pos[anchors[seq[k - 1]["code"]][0]] + 1 if k > 0 else 0
        hi = pos[anchors[seq[j]["code"]][0]] if j < len(seq) else len(tracks)
        free = [f for f in tracks[lo:hi] if f not in claimed]
        run = seq[k:j]
        if j == len(seq):
            free = free[:len(run)]                  # spare tracks come after the last song
        elif k == 0:
            free = free[-len(run):]
        if len(free) != len(run):                   # some of these songs' tracks are elsewhere
            deferred.extend(run)
        else:
            for s, f in zip(run, free):
                out[s["code"]] = {"svag": f, "how": "order"}
                claimed.add(f)
        k = j
    if deferred:                                    # onset matching over every unclaimed track
        got = onset_assign(disc_path, g, deferred, [f for f in tracks if f not in claimed], jobs)
        for c, (f, st, alt) in got.items():
            out[c] = {"svag": f, "how": f"onsets {st} (next best {alt})"}
            claimed.add(f)
        full_seq = sorted(songs, key=key)       # a weak match is fine if it sits in order
        weak = []
        for n, s_ in enumerate(full_seq):
            c = s_["code"]
            if c not in got or got[c][1] >= 2 * got[c][2]:
                continue
            before = [pos[out[x["code"]]["svag"]] for x in full_seq[:n] if x["code"] in out]
            after = [pos[out[x["code"]]["svag"]] for x in full_seq[n + 1:] if x["code"] in out]
            p0 = pos[got[c][0]]
            if before and after and before[-1] < p0 < after[0]:
                out[c]["how"] += ", in order"
            else:
                weak.append(c)
        problems.append(f"placed by onsets (their gap had the wrong track count): {', '.join(s['code'] for s in deferred)}")
        if weak:
            problems.append(f"weak onset match: {', '.join(weak)}")
    res = {"boot": g.boot, "order": "title" if g.p.get("audio_order") == "title" else "slot",
           "songs": {s["code"]: out.get(s["code"]) for s in sorted(songs, key=lambda s: s["slot"])},
           "spare": [f for f in tracks if f not in claimed], "problems": problems}
    return _write_audiomap(g, res, len(anchors))


def _write_audiomap(g, res, n_anchored):
    os.makedirs(AUDIO_DIR, exist_ok=True)
    path = os.path.join(AUDIO_DIR, g.boot + ".json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(res, fh, indent=1, ensure_ascii=False)
    songs = res["songs"]
    tracks = song_tracks(g)
    slot_order = [v["svag"] if v else None for v in songs.values()]
    print(f"{g.boot}: {n_anchored} anchored by arcade audio, {sum(1 for v in songs.values() if v) - n_anchored} "
          f"placed by {res['order']}, {len(res['spare'])} spare tracks; slot order "
          f"{'holds' if slot_order == tracks[:len(songs)] else 'does not hold'}")
    for p_ in res["problems"]:
        print("  problem:", p_)
    print("wrote", path)
    return res


def _audiomap_json(g):
    path = os.path.join(AUDIO_DIR, g.boot + ".json")
    return json.load(open(path, encoding="utf-8")) if os.path.isfile(path) else None


def track_how(g, code):
    """How audiomap chose a song's track ("arcade audio 0.97", "order", "onsets ..."), or None."""
    m = _audiomap_json(g)
    v = m and m["songs"].get(code)
    return v["how"] if v else None


def how_weak(g, code):
    """True if audiomap listed the song as a weak onset match."""
    m = _audiomap_json(g) or {"problems": []}
    return any(p_.startswith("weak onset match:") and code in p_.split(":", 1)[1].replace(" ", "").split(",")
               for p_ in m["problems"])


def track_of(g, songs):
    """{code: SVAG id}: from tools/mixes/ps2-audio/<boot>.json if there is one, else slot order."""
    path = os.path.join(AUDIO_DIR, g.boot + ".json")
    if os.path.isfile(path):
        m = json.load(open(path, encoding="utf-8"))["songs"]
        return {s["code"]: m[s["code"]]["svag"] for s in songs if m.get(s["code"])}
    tracks = song_tracks(g)
    return {s["code"]: tracks[s["slot"]] for s in songs}


def check(disc_path):
    """Compare each slot's chart with the arcade chart of the same code (Extreme's stock files and
    every export), to confirm a profile's slot order. Prints the songs whose slot chart matches a
    different song of the table better than its own."""
    import glob
    g = Game(disc_path)
    songs = g.songs()
    charts = pack(g.file(g.p["charts"]))
    def sig(c):
        return {(ch.style, ch.difficulty): sum(1 for _, a in ch.notes if a) for ch in c.charts}
    ref = {}
    paths = glob.glob(os.path.join(ROOT, "Source", "extract", "flash", "data", "mdb", "*", "all.csq"))
    paths += [q for q in glob.glob(os.path.join(ROOT, "Source", "exports", "*", "*", "all.csq"))
              if not os.path.basename(os.path.dirname(os.path.dirname(q))).startswith("cs-")]
    codes = {s["code"] for s in songs}
    for q in paths:
        code = os.path.basename(os.path.dirname(q))
        if code in codes:
            ref.setdefault(code, []).append(sig(csq.parse(open(q, "rb").read())))
    def score(a, b):
        keys = set(a) & set(b)
        return sum(a[k] == b[k] for k in keys) / max(len(a), len(b)) if keys else 0
    ok = bad = none = 0
    for s in songs:
        mine = sig(csq.parse(decompress(charts[s["slot"]])))
        own = max((score(mine, r) for r in ref.get(s["code"], [])), default=None)
        best = max(((score(mine, r), c) for c, lst in ref.items() for r in lst), default=(0, None))
        if own is None:
            none += 1
        elif own >= best[0] or own >= 0.99:
            ok += 1
        else:
            bad += 1
            print(f"  slot {s['slot']:3d} {s['code']:6s} own {own:.2f}, matches {best[1]} {best[0]:.2f}")
    print(f"{ok} slots match their own arcade chart, {bad} match another song better, {none} have no arcade chart")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("cmd", choices=("list", "export", "probe", "check", "audiomap"))
    ap.add_argument("--disc", required=True)
    ap.add_argument("--out", default=os.path.join(ROOT, "Source", "exports"))
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    a = ap.parse_args(argv)
    if a.cmd == "audiomap":
        audiomap(a.disc, a.jobs)
        return
    if a.cmd == "check":
        check(a.disc)
        return
    if a.cmd == "probe":
        probe(a.disc)
        return
    if a.cmd == "list":
        g = Game(a.disc)
        for s in g.songs():
            print(f"{s['slot']:3d} {s['code']:6s} {s['title']}")
        return
    export(a.disc, a.out, a.only, a.jobs)


if __name__ == "__main__":
    main()
