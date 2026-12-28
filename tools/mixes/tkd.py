"""Songs from Dancing Stage featuring TRUE KiSS DESTiNATiON (GN884 JAA, 2000), a CD-DA era spin-off.

    python tools/mixes/tkd.py list [--disc CUE]
    python tools/mixes/tkd.py export [--disc CUE] [--out DIR]     # default Source/exports
    python tools/mixes/tkd.py match [--disc CUE]                  # every chart against every CD track

The disc (DSfeatTKD.CUE/.BIN) is one MODE2/2352 data track and 32 Red Book audio tracks.
- Data track (ISO 9660, 2048-byte user data at +24 in each raw sector): PSX.EXE (the flash
  installer) and GN884JA.BIN, the 16 MB onboard flash image the installer writes.
- GN884JA.BIN: "GN884JAA" header, PS-X EXE header at +0x24, program text at +0x824 (loaded at
  0x80010000); the flash filesystem is the plain-name one of the other early spin-offs
  (tools/mixes/early_iffs.py; one directory copy).
- Song music is CD audio: the song record's preview/full numbers are CD track numbers
  (tracks 10-33 alternate 24 s preview, ~100 s full; tracks 2-9 are system music;
  tracks 12/13 belong to no song record or chart).
- Art: mussel_label_<song number>.lz, the song's disc label on the select wheel (112x40 TIM),
  exported as label.png (not one of Extreme's banner sizes: the importer makes text banners).

Song record (0x50 bytes, found by scanning for its shape): +0 title ptr, +4 artist ptr,
+8 4 x u16 song number, +0x10 u8 preview track, u8 full track, u16 ?, +0x1c i16 ratings
(single Basic/Trick/Maniac at +0x1c, doubled feet; not used: feet are estimated).

Charts seq<NNN>00.bin: 12 x (u32 present, u32 count, u32 start event) then 4-byte events from
0x90: u8 pad-1 arrows, u8 pad-2 arrows (1 L, 2 D, 4 U, 8 R), u8 measure, u8 fraction (/256).
Slots (by content and note counts): 4 single easy, 0/1/2 single Basic/Trick/Maniac,
3 single hardest; 5/6/7 couple (pad 1 = single 0/1/2, pad 2 its partner; dropped);
11 double easy, 8/9/10 double Basic/Trick/Maniac.
Timing ttb<NNN>01.bin: u16 pairs (beats in the measure, start time in 1/75 s) per measure from
measure 0, then (0, end). Times count from the start of the CD track.
seq/ttb numbers are not the song numbers: SEQ_OF maps them (found by `match`, onset check).
"""
import argparse
import json
import os
import re
import struct
import sys
import tempfile
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "disc"))
sys.path.insert(0, os.path.join(HERE, "..", "..", "lib", "k573tools", "k573"))   # the shared k573 library (git submodule)

import csq  # noqa: E402
import early_iffs  # noqa: E402
from superdisc import SOURCE  # noqa: E402

DISC = os.path.join(SOURCE, "DancingStage feat True Kiss Destination", "DSfeatTKD.CUE")
MIX, MIX_NAME, MIX_ORDER = "tkd", "Dancing Stage featuring TRUE KiSS DESTiNATiON", 3.5
LOAD = 0x80010000
EXE = 0x24
LIVE_END = None   # one directory copy (entries 4-11 MB): scan the whole image
RAW, USER = 2352, 2048

SLOTS = {4: ("single", "beginner"), 0: ("single", "basic"), 1: ("single", "difficult"),
         2: ("single", "expert"), 3: ("single", "challenge"),
         8: ("double", "basic"), 9: ("double", "difficult"), 10: ("double", "expert")}
DROPPED = {5: "couple/basic", 6: "couple/difficult", 7: "couple/expert",
           11: "double/beginner"}   # the double easy chart: Extreme has no double Beginner

# Official titles (the program stores lower-case names); keyed by the program's string.
TITLES = {"victim": "VICTIM", "pure mind 120": "PURE MIND", "over & over": "OVER & OVER",
          "celebrate nite": "CELEBRATE NITE", "can you dig it?": "CAN YOU DIG IT?",
          "sexy planet": "SEXY PLANET", "hello again": "HELLO AGAIN", "africa": "AFRICA",
          "responsibility": "RESPONSIBILITY", "how do you think?": "How do you think?",
          "precious moments": "Precious Moments"}
ARTISTS = {"true kiss destination": "TRUE KiSS DESTiNATiON", "naoki maeda": "NAOKI MAEDA"}
# codes: the game's own stage names (STAGE_HELO, STAGE_DIGI, ...); the shared songs keep Extreme's codes
CODES = {"victim": "vict", "pure mind 120": "pure", "over & over": "over", "celebrate nite": "nite",
         "can you dig it?": "digi", "sexy planet": "sexy", "hello again": "helo", "africa": "afri",
         "responsibility": "resp", "how do you think?": "howd", "precious moments": "prec"}

# song number -> seq/ttb file number. Found by `match` (each chart's onset fit against every full
# track: 9 clear winners) and, for the two 176-BPM songs it can't separate (seq004/005 vs tracks
# 19/21), by length: every other chart ends 10-18 s before its track's end. With this table all
# 11 charts sit +8..+17 ms before the music's onsets (DCT: +16 ms median), so no offset is applied.
SEQ_OF = {0: 0, 1: 1, 2: 2, 3: 8, 4: 4, 5: 5, 6: 7, 7: 6, 8: 10, 9: 11, 10: 12}


class Disc:
    def __init__(self, cue=DISC):
        self.cue = cue
        self.bin = os.path.join(os.path.dirname(cue), re.search(r'FILE "([^"]+)"', open(cue).read()).group(1))
        txt = open(cue).read()
        idx = [tuple(map(int, m)) for m in re.findall(r"INDEX 01 (\d+):(\d+):(\d+)", txt)]
        self.starts = [(m * 60 + s) * 75 + f for m, s, f in idx]
        self.starts.append(os.path.getsize(self.bin) // RAW)

    def data_track(self) -> bytes:
        with open(self.bin, "rb") as f:
            raw = f.read(self.starts[1] * RAW)
        return b"".join(raw[i * RAW + 24:i * RAW + 24 + USER] for i in range(self.starts[1]))

    def track_pcm(self, n) -> bytes:
        """Raw 16-bit stereo 44.1 kHz PCM of CD track n (1-based), INDEX 01 to the next track."""
        with open(self.bin, "rb") as f:
            f.seek(self.starts[n - 1] * RAW)
            return f.read((self.starts[n] - self.starts[n - 1]) * RAW)

    def write_wav(self, n, path):
        with wave.open(path, "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(44100)
            w.writeframes(self.track_pcm(n))


def _iso_file(iso: bytes, name: str) -> bytes:
    root = iso[16 * USER + 156:16 * USER + 190]
    lba, size = struct.unpack_from("<I", root, 2)[0], struct.unpack_from("<I", root, 10)[0]
    d, p = iso[lba * USER:lba * USER + size], 0
    while p < len(d):
        ln = d[p]
        if ln == 0:
            p = (p // USER + 1) * USER
            continue
        rec = d[p:p + ln]
        if rec[33:33 + rec[32]].decode("latin1").split(";")[0] == name:
            a, s = struct.unpack_from("<I", rec, 2)[0], struct.unpack_from("<I", rec, 10)[0]
            return iso[a * USER:a * USER + s]
        p += ln
    raise FileNotFoundError(name)


class Tkd:
    def __init__(self, cue=DISC):
        self.disc = Disc(cue)
        self.image = _iso_file(self.disc.data_track(), "GN884JA.BIN")
        assert self.image[:5] == b"GN884", "not the TKD flash image"
        tsize = struct.unpack_from("<I", self.image, EXE + 0x1C)[0]
        self.prog = self.image[EXE + 0x800:EXE + 0x800 + tsize]
        self.table = early_iffs.directory(self.image, LIVE_END or len(self.image))

    def _str(self, a):
        if not LOAD <= a < LOAD + len(self.prog):
            return None
        o = a - LOAD
        e = self.prog.find(b"\0", o)
        s = self.prog[o:e]
        return s.decode("latin1") if 0 < len(s) < 64 and all(32 <= c < 127 for c in s) else None

    def songs(self):
        out = []
        for o in range(0, len(self.prog) - 0x50, 4):
            t, a = struct.unpack_from("<II", self.prog, o)
            n = struct.unpack_from("<4H", self.prog, o + 8)
            pv, full = self.prog[o + 0x10], self.prog[o + 0x11]
            if len(set(n)) != 1 or n[0] > 40 or full != pv + 1 or not 2 <= pv < len(self.disc.starts) - 1:
                continue
            title, artist = self._str(t), self._str(a)
            if title and artist:
                out.append(dict(num=n[0], title=title, artist=artist, preview=pv, full=full,
                                ratings_raw=struct.unpack_from("<16h", self.prog, o + 0x1C)))
        return sorted(out, key=lambda s: s["num"])

    def seq_numbers(self):
        return sorted(int(m[3:6]) for m in self.table if re.fullmatch(r"seq\d{3}00\.bin", m))

    def time_table(self, n):
        t = early_iffs.read(self.image, f"ttb{n:03d}01.bin", self.table)
        w = struct.unpack_from(f"<{len(t) // 2}H", t)
        out = []
        for beats, tick in zip(w[0::2], w[1::2]):
            out.append((beats, tick))
            if beats == 0:
                break
        return out

    def chart(self, n):
        """(Csq, dropped chart names) for seq/ttb file number n."""
        data = early_iffs.read(self.image, f"seq{n:03d}00.bin", self.table)
        trip = [struct.unpack_from("<3I", data, 12 * i) for i in range(12)]
        tt = self.time_table(n)
        beats_at = [0]
        for b, _ in tt[:-1]:
            beats_at.append(beats_at[-1] + b)
        nmeas = len(tt) - 1

        def to_pos(meas, frac):
            if meas >= nmeas:
                b = tt[nmeas - 1][0]
                beats = beats_at[nmeas] + (meas - nmeas) * b + frac / 256 * b
            else:
                beats = beats_at[meas] + frac / 256 * tt[meas][0]
            return round(beats * csq.MEASURE / 4 / 64) * 64

        charts, dropped, last = [], [], 0
        for slot in (4, 0, 1, 2, 3, 8, 9, 10, 5, 6, 7, 11):
            present, count, start = trip[slot]
            if present != 1 or not count:
                continue
            if slot in DROPPED:
                dropped.append(DROPPED[slot])
                continue
            style, diff = SLOTS[slot]
            rows = {}
            for i in range(start, start + count):
                p1, p2, meas, frac = data[0x90 + 4 * i:0x94 + 4 * i]
                st = (p1 & 0xF) | ((p2 & 0xF) << 4 if style == "double" else 0)
                if st:
                    pos = to_pos(meas, frac)
                    rows[pos] = rows.get(pos, 0) | st
                    last = max(last, pos)
            charts.append(csq.Chart(style, diff, sorted(rows.items())))
        tempo = [(round(beats_at[i] * csq.MEASURE / 4), tick * 2) for i, (b, tick) in enumerate(tt)]
        end = (last // csq.MEASURE + 2) * csq.MEASURE
        per_beat = (tt[-1][1] - tt[-2][1]) / tt[-2][0]
        if end + csq.MEASURE > tempo[-1][0]:
            extra = (end + csq.MEASURE - tempo[-1][0]) / (csq.MEASURE / 4)
            tempo.append((end + csq.MEASURE, round(tempo[-1][1] + extra * per_beat * 2)))
        events = [(0, 0x0401), (0, 0x0102), (csq.MEASURE, 0x0202), (csq.MEASURE, 0x0502),
                  (end - csq.MEASURE // 4, 0x0302), (end, 0x0402)]
        c = csq.Csq(tempo, events, charts, [], [1, 2] + [3] * len(charts))
        import lamps
        lamps.put(c, lamps.from_chart(c))
        return c, dropped


def encode(disc, track, dst, kb=160):
    """CD track -> untagged 44.1 kHz MP3 whose raw decode starts at the track's first sample."""
    import mix_import
    with tempfile.TemporaryDirectory() as td:
        wav = os.path.join(td, "t.wav")
        disc.write_wav(track, wav)
        mix_import.encode_aligned(wav, dst, kb)


def match(t, log=print):
    """Onset strength of every seq/ttb chart against every full track: returns {seq: (track, lag, strength)}."""
    import onsets
    fulls = sorted({s["full"] for s in t.songs()} | set(range(11, len(t.disc.starts) - 1, 2)))
    best = {}
    with tempfile.TemporaryDirectory() as td:
        wavs = {}
        for tr in fulls:
            wavs[tr] = os.path.join(td, f"{tr}.wav")
            t.disc.write_wav(tr, wavs[tr])
        for n in t.seq_numbers():
            data = csq.build(t.chart(n)[0])
            row = []
            for tr in fulls:
                lag, st = onsets.lag_ms(wavs[tr], data, search_ms=400)
                row.append((st, tr, lag))
            row.sort(reverse=True)
            best[n] = (row[0][1], row[0][2], row[0][0], row[1][0])
            log(f"seq{n:03d}: track {row[0][1]} lag {row[0][2]:+.0f} ms strength {row[0][0]:.1f} "
                f"(next {row[1][1]}: {row[1][0]:.1f})")
    return best


def export(out_root, cue=DISC, log=print):
    import early
    import onsets
    t = Tkd(cue)
    songs = t.songs()
    mix_dir = os.path.join(out_root, MIX)
    os.makedirs(mix_dir, exist_ok=True)
    cat = {"format": 1, "mix": MIX, "mix_name": MIX_NAME, "mix_order": MIX_ORDER, "songs": [], "skipped": []}
    used = set()
    for s in songs:
        title = TITLES.get(s["title"], s["title"])
        code = CODES.get(s["title"]) or early._code(title, used)
        used.add(code)
        n = SEQ_OF.get(s["num"])
        if n is None:
            cat["skipped"].append({"code": code, "title": title, "reason": "no chart matches its CD track"})
            continue
        c, dropped = t.chart(n)
        d = os.path.join(mix_dir, code)
        os.makedirs(d, exist_ok=True)
        data = csq.build(c)
        open(os.path.join(d, "all.csq"), "wb").write(data)
        full = os.path.join(d, "full.mp3")
        encode(t.disc, s["full"], full)
        encode(t.disc, s["preview"], os.path.join(d, "preview.mp3"))
        # narrow window: the music is periodic, so a wider one lands on whole-beat aliases
        lag, strength = onsets.lag_ms(full, data, search_ms=100)
        # every song has one tempo: the per-measure times (1/75 s) only jitter around it
        tt = t.time_table(n)
        bpm = round(60 * sum(b for b, _ in tt[:-1]) / ((tt[-1][1] - tt[0][1]) / 75))
        ratings = {}
        for ch in c.charts:
            if ch.difficulty != "beginner":
                ratings.setdefault(ch.style, {})[ch.difficulty] = early.estimate_feet(c, ch)
        r = s["ratings_raw"]
        notes = [f"{MIX_NAME}: single easy/Basic/Trick/Maniac/hardest map to Beginner/Basic/Difficult/Expert/Challenge, "
                 "double Basic/Trick/Maniac to Basic/Difficult/Expert (slot meaning inferred from note counts). "
                 f"Feet are estimated; the game's own single Basic/Trick/Maniac values are {r[0]}/{r[1]}/{r[2]} (another scale). "
                 "The double easy chart is dropped (Extreme has no double Beginner).",
                 f"audio is CD-DA track {s['full']} (preview track {s['preview']}), encoded at 160 kbit/s with the "
                 "LAME_DELAY alignment (raw decode starts at the track's first sample)",
                 f"timing from ttb{n:03d}01.bin (per-measure times, 1/75 s, from the start of the CD track)",
                 f"onset check: notes {lag:+.0f} ms against the music (strength {strength:.1f}; stock Extreme +38 ms)"]
        if abs(lag) > 60 or strength < 3:
            notes.append("sync not confirmed by the onset check: test in MAME before relying on it")
        if s["title"] != title.lower():
            notes.append(f"the game's database calls it '{s['title']}'")
        meta = {
            "format": 1, "code": code, "mix": MIX, "mix_name": MIX_NAME, "mix_order": MIX_ORDER,
            "title": title, "title_alt": title, "artist": ARTISTS.get(s["artist"], s["artist"]),
            "bpm_min": bpm, "bpm_max": bpm,
            "ratings": ratings, "ratings_estimated": True,
            "charts": [f"{ch.style}/{ch.difficulty}" for ch in c.charts], "dropped_charts": dropped,
            "notes": notes,
            "source": {"disc": os.path.basename(cue), "onboard": "GN884JA.BIN",
                       "files": {"all.csq": f"GN884JA.BIN flash seq{n:03d}00.bin + ttb{n:03d}01.bin",
                                 "full.mp3": f"CD track {s['full']}", "preview.mp3": f"CD track {s['preview']}"}},
        }
        label = f"mussel_label_{s['num']:02d}.lz"
        if label in t.table:     # the song's disc label on the select wheel (112x40, Konami LZ TIM)
            import konami_lz
            import tim
            img, _ = tim.tim_to_image(konami_lz.decompress(early_iffs.read(t.image, label, t.table)))
            img.save(os.path.join(d, "label.png"))
            meta["source"]["files"]["label.png"] = f"GN884JA.BIN flash {label}"
        json.dump(meta, open(os.path.join(d, "meta.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
        cat["songs"].append({"code": code, "title": title, "dir": code})
        log(f"{code}  {title}  seq{n:03d} track {s['full']}  ({lag:+.0f} ms, {strength:.1f})")
    json.dump(cat, open(os.path.join(mix_dir, "catalogue.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    log(f"{len(cat['songs'])} exported, {len(cat['skipped'])} skipped -> {mix_dir}")
    return cat


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("action", choices=["list", "match", "export"])
    ap.add_argument("--disc", default=DISC)
    ap.add_argument("--out", default=os.path.join(SOURCE, "exports"))
    a = ap.parse_args(argv)
    if a.action == "list":
        t = Tkd(a.disc)
        for s in t.songs():
            print(f"{s['num']:3} {s['title']:20} {s['artist']:22} preview track {s['preview']:2} full {s['full']:2}")
        print("charts:", " ".join(f"seq{n:03d}" for n in t.seq_numbers()))
    elif a.action == "match":
        match(Tkd(a.disc))
    else:
        export(a.out, a.disc)


if __name__ == "__main__":
    main()
