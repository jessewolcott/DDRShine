"""Songs from the early Dancing Stage spin-offs on the SuperDisc DVD (docs/mixes-early.md).

    python tools/mixes/early.py list dr|dct              # song table with chart/audio status
    python tools/mixes/early.py export dr|dct [--out DIR]  # write the shared export format

dr  = Dancing Stage featuring Disney's Rave (IN/DR, audio /DR/Dnn.DAT)
dct = Dancing Stage featuring DREAMS COME TRUE (IN/DCT, audio /D00nn.DAT)

Disney's Rave layout (all offsets checked on the DVD image):
- program: PS-X EXE at IN/DR + 0x60000, loaded at 0x80010000;
- song table at 0x80014080, 0x40 bytes a song, 30 songs numbered 40..69:
    +0x00 u16 display BPM, u16 song number (chart file seq<NNN>01.bin)
    +0x04 title ptr, +0x08 artist ptr (always "Dreams Come True": unused), +0x0c title image
    +0x10 u8 preview, u8 full track: index into the audio table; file = /DR/D<index-2>.DAT
- audio table at 0x800a2d58, 0x20 bytes per /DR/Dnn.DAT: ptr, u16 n, u16 key1, u16 key2, u8 key3
  (the k573 MP3 cipher, tools/disc/k573mp3.py);
- charts in flash (tools/mixes/early_iffs.py), seq<NNN>01.bin:
    10 x (u32 present, u32 count, u32 start) then 8-byte events from 0x78:
    u16 arrows, u8 measure, u8 fraction (/256 of a measure), u32 type (4 note, 256 chart end).
    slots 0/1/2 single Basic/Trick/Maniac, 7/8 double Basic/Trick; arrows 1 L 2 D 4 U 8 R,
    the second pad in bits 8..11.
"""
import argparse
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "disc"))
sys.path.insert(0, os.path.join(HERE, "..", "..", "lib", "k573tools", "k573"))   # the shared k573 library (git submodule)

import csq  # noqa: E402
import early_iffs  # noqa: E402
import k573mp3  # noqa: E402
from superdisc import DVD, SOURCE  # noqa: E402
from iso9660 import Iso  # noqa: E402

LOAD = 0x80010000
DR_EXE = 0x60800                # PS-X EXE text in IN/DR (header at 0x60000)
DR_SONGS, DR_AUDIO = 0x80014080, 0x800a2d58
SLOTS = {0: ("single", "basic"), 1: ("single", "difficult"), 2: ("single", "expert"),
         3: ("single", "challenge"),
         7: ("double", "basic"), 8: ("double", "difficult"), 9: ("double", "expert")}
# slots 4..6 repeat the single note counts: couple (two players, one chart each); dropped
DROPPED_SLOTS = {4: "couple/basic", 5: "couple/difficult", 6: "couple/expert"}
SLOT_NAMES = {0: "Basic", 1: "Trick", 2: "Maniac", 3: "S.Maniac", 7: "Basic", 8: "Trick", 9: "Maniac"}

DR_CHART_AT = {}
# Time-table ticks count from the start of the MP3: tools/disc/onsets.py puts the notes
# +16 ms (median of 40 songs, both mixes) before the music's onsets with no offset at all.
DR_OFFSET = 0.0


_BITRATE = [0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 0]
_RATE = [44100, 48000, 32000, 0]


def _frame_len(h):
    """Byte length of an MPEG-1 Layer III frame from its 4 header bytes, or 0."""
    if h[0] != 0xFF or h[1] & 0xFE != 0xFA:
        return 0
    br, sr, pad = _BITRATE[h[2] >> 4], _RATE[(h[2] >> 2) & 3], (h[2] >> 1) & 1
    return 144000 * br // sr + pad if br and sr else 0


def strip_to_frames(mp3: bytes) -> bytes:
    """Drop bytes before the first run of three chained MPEG frames (DCT's files carry an
    18-byte prefix that the 573's decoder skips while hunting for sync)."""
    for i in range(min(len(mp3) - 4, 65536)):
        k, ok = i, 0
        while ok < 3 and k + 4 <= len(mp3) and (n := _frame_len(mp3[k:k + 4])):
            k += n
            ok += 1
        if ok == 3:
            return mp3[i:]
    return mp3


def _cstr(prog, addr):
    o = addr - LOAD
    return prog[o:prog.index(b"\0", o)].decode("latin1")


class Spinoff:
    """One early spin-off: its program, song table, audio table and flash charts."""
    mix = mix_name = None
    mix_order = 3.5
    image_name = exe = exe_size = live_end = None
    audio_table = None
    chart_at = {}
    ttb_at = {}

    def __init__(self, iso=None):
        self.iso = iso or Iso(DVD)
        self.image = self.iso.read_file(self.image_name)
        self.prog = self.image[self.exe:self.exe + self.exe_size]
        self.table = early_iffs.directory(self.image, self.live_end or len(self.image))

    def song_table(self):
        raise NotImplementedError

    def songs(self):
        out = []
        for a in self.song_table():
            w = struct.unpack_from("<16I", self.prog, a - LOAD)
            out.append(dict(num=w[0] >> 16, bpm=w[0] & 0xFFFF, title=_cstr(self.prog, w[1]),
                            artist=_cstr(self.prog, w[2]), title_image=_cstr(self.prog, w[3]),
                            preview=(w[4] & 0xFF) - 2, full=((w[4] >> 8) & 0xFF) - 2))
        return out

    def audio_path(self, n):
        raise NotImplementedError

    def audio(self, n):
        _, w1, w2 = struct.unpack_from("<III", self.prog, self.audio_table - LOAD + n * 0x20)
        raw = self.iso.read_file(self.audio_path(n))
        return strip_to_frames(k573mp3.decrypt_fast(raw, w1 >> 16, w2 & 0xFFFF, (w2 >> 16) & 0xFF))

    def chart_bytes(self, num):
        if num in self.chart_at:
            off = self.chart_at[num]
        else:
            e = self.table.get(f"seq{num:03d}01.bin")
            if not e:
                return None
            off = e[0]
        head = early_iffs.read_at(self.image, off, 0x78)
        trip = [struct.unpack_from("<3I", head, 12 * i) for i in range(10)]
        n = sum(c for f, c, s in trip if f == 1)
        return early_iffs.read_at(self.image, off, 0x78 + 8 * n)

    def time_table(self, num):
        """[(beats, tick_75)] per measure from ttb<NNN>02.bin, or None. The file holds u16 pairs:
        two header pairs, then (beats in the measure, start time in 1/75 s) for measure 0, 1, ...,
        then (0, end time)."""
        e = self.table.get(f"ttb{num:03d}02.bin")
        if num in self.ttb_at:
            off, size = self.ttb_at[num]
        elif e:
            off, size = e[0], e[1]
        else:
            return None
        t = early_iffs.read_at(self.image, off, size)
        w = struct.unpack_from(f"<{len(t) // 2}H", t)
        pairs = list(zip(w[0::2], w[1::2]))[2:]
        out = []
        for beats, tick in pairs:
            if beats == 0:
                out.append((0, tick))
                break
            if beats > 8 or (out and tick <= out[-1][1]):
                return None                     # not a time table (misfiled entry)
            out.append((beats, tick))
        return out if len(out) > 4 and out[-1][0] == 0 else None

    def chart(self, num, bpm, offset=0.0):
        """Csq for song `num`, or None when the flash only holds a placeholder chart."""
        data = self.chart_bytes(num)
        if data is None:
            return None, []
        trip = [struct.unpack_from("<3I", data, 12 * i) for i in range(10)]
        ev = [struct.unpack_from("<HBBI", data, 0x78 + 8 * i) for i in range((len(data) - 0x78) // 8)]
        charts, ends, notes_total, dropped = [], [], 0, []
        for slot, (present, count, start) in enumerate(trip):
            if present != 1:
                continue
            if slot in DROPPED_SLOTS:
                dropped.append(DROPPED_SLOTS[slot])
                continue
            if slot not in SLOTS:
                raise ValueError(f"seq{num:03d}: unexpected chart slot {slot}")
            rows = {}
            for arrows, meas, frac, typ in ev[start:start + count]:
                if typ == 256:
                    ends.append((meas, frac))
                elif typ == 4 and arrows:
                    step = (arrows & 0xF) | ((arrows >> 8) & 0xF) << 4
                    rows[(meas, frac)] = rows.get((meas, frac), 0) | step
            style, diff = SLOTS[slot]
            charts.append(csq.Chart(style, diff, sorted(rows.items())))
            notes_total += len(rows)
        if notes_total < 300:          # 82-note and 2-note placeholders (How Gee, Fire, Surfin' U.S.A)
            return None, []
        tt = self.time_table(num)
        if tt is None:
            raise ValueError(f"song {num}: no time table")
        # beat grid: the old charts count fractions of each measure, whose length (beats) varies
        beats_at = [0]
        for b, _ in tt[:-1]:
            beats_at.append(beats_at[-1] + b)
        nmeas = len(tt) - 1

        def to_pos(meas, frac):
            if meas >= nmeas:                   # past the table: continue the last measure's length
                b = tt[nmeas - 1][0]
                beats = beats_at[nmeas] + (meas - nmeas) * b + frac / 256 * b
            else:
                beats = beats_at[meas] + frac / 256 * tt[meas][0]
            return round(beats * csq.MEASURE / 4 / 64) * 64

        for ch in charts:
            merged = {}
            for (m, f), st in ch.notes:
                p = to_pos(m, f)
                merged[p] = merged.get(p, 0) | st
            ch.notes = sorted(merged.items())
        ends = [to_pos(m, f) for m, f in ends]
        t0 = offset * csq.TICK_RATE
        tempo = [(round(beats_at[i] * csq.MEASURE / 4), round(t0 + tick * 2)) for i, (b, tick) in enumerate(tt)]
        last_b = tt[-2][0]
        per_beat = (tt[-1][1] - tt[-2][1]) / last_b
        end = max(ends)
        if end + csq.MEASURE > tempo[-1][0]:      # extend the last tempo past the song end
            extra = (end + csq.MEASURE - tempo[-1][0]) / (csq.MEASURE / 4)
            tempo.append((end + csq.MEASURE, round(tempo[-1][1] + extra * per_beat * 2)))
        events = [(0, 0x0401), (0, 0x0102), (csq.MEASURE, 0x0202), (csq.MEASURE, 0x0502),
                  (end - csq.MEASURE // 4, 0x0302), (end, 0x0402)]
        c = csq.Csq(tempo, events, charts, [], [1, 2] + [3] * len(charts))
        import lamps
        lamps.put(c, lamps.from_chart(c))      # no lamp data in these mixes (docs/lights.md)
        return c, dropped


class DisneysRave(Spinoff):
    mix, mix_name = "dr", "Dancing Stage featuring Disney's Rave"
    image_name, exe, exe_size, live_end = "IN/DR", DR_EXE, 0xBC800, early_iffs.LIVE_END
    audio_table, chart_at = DR_AUDIO, DR_CHART_AT

    def song_table(self):
        a, out = DR_SONGS, []
        while LOAD <= struct.unpack_from("<I", self.prog, a - LOAD + 4)[0] < LOAD + 0x10000:
            out.append(a)
            a += 0x40
        return out

    def audio_path(self, n):
        return f"DR/D{n:02d}.DAT"


class DreamsComeTrue(Spinoff):
    """Dancing Stage featuring DREAMS COME TRUE (GC910 JCA): IN/DCT, audio /D0000-D0031.DAT."""
    mix, mix_name = "dct", "Dancing Stage featuring DREAMS COME TRUE"
    image_name, exe, exe_size = "IN/DCT", 0x824, 0xE3800
    audio_table = 0x800DDE34

    def song_table(self):
        # records are not in one array: find them by their artist pointer ("Dreams Come True")
        art = LOAD + self.prog.index(b"Dreams Come True\0")
        out = []
        for o in range(0, 0x20000, 4):
            t, a = struct.unpack_from("<II", self.prog, o + 4)
            if a == art and LOAD <= t < LOAD + 0x20000:
                out.append(LOAD + o)
        return out

    def audio_path(self, n):
        return f"D{n:04d}.DAT"


MIXES = {"dr": DisneysRave, "dct": DreamsComeTrue}
OFFSETS = {"dr": DR_OFFSET, "dct": 0.0}


def estimate_feet(c, ch):
    """Same fit newmix uses for DDRMAX: Extreme's stock ratings regressed on the groove radar."""
    import radar
    v, s, a, x, f = radar.compute(c, ch)
    feet = 0.91624 + 0.02122 * s + 0.0038 * v + 0.00107 * x + 0.01812 * a + 0.00016 * f
    return max(1, min(10, round(feet)))


def _code(title, used):
    letters = "".join(ch for ch in title.lower() if ch.isalnum())
    base = (letters + "xxxx")[:4]
    code, k = base, 1
    while code in used:
        code = base[:3] + str(k)
        k += 1
    used.add(code)
    return code


def owners(dr, songs):
    """Songs that share one audio track: keep the one whose chart fits the audio best."""
    import onsets
    import tempfile
    groups = {}
    for s in songs:
        groups.setdefault(s["full"], []).append(s)
    keep = {}
    for full, group in groups.items():
        cand = [(s, dr.chart(s["num"], s["bpm"])[0]) for s in group]
        cand = [(s, c) for s, c in cand if c]
        if len(cand) <= 1:
            for s, c in cand:
                keep[s["num"]] = None
            continue
        with tempfile.TemporaryDirectory() as td:
            mp3 = os.path.join(td, "a.mp3")
            open(mp3, "wb").write(dr.audio(full))
            scores = [(onsets.lag_ms(mp3, csq.build(c), search_ms=1500)[1], s["num"]) for s, c in cand]
        best = max(scores)[1]
        for st, num in scores:
            keep[num] = None if num == best else f"shares audio D{full:02d} with a song that fits it better"
    return keep


def export(mix_key, out_root, log=print):
    import onsets
    import tempfile
    m = MIXES[mix_key]()
    songs = m.songs()
    keep = owners(m, songs)
    mix_dir = os.path.join(out_root, m.mix)
    os.makedirs(mix_dir, exist_ok=True)
    used, cat = set(), {"format": 1, "mix": m.mix, "mix_name": m.mix_name, "mix_order": m.mix_order,
                        "songs": [], "skipped": []}
    for s in songs:
        c, dropped = m.chart(s["num"], s["bpm"])
        code = _code(s["title"], used)
        if c is None:
            cat["skipped"].append({"code": code, "title": s["title"], "reason": "placeholder chart only (song disabled in this release)"})
            continue
        if keep.get(s["num"]):
            cat["skipped"].append({"code": code, "title": s["title"], "reason": keep[s["num"]]})
            continue
        d = os.path.join(mix_dir, code)
        os.makedirs(d, exist_ok=True)
        data = csq.build(c)
        open(os.path.join(d, "all.csq"), "wb").write(data)
        full = os.path.join(d, "full.mp3")
        open(full, "wb").write(m.audio(s["full"]))
        open(os.path.join(d, "preview.mp3"), "wb").write(m.audio(s["preview"]))
        lag, strength = onsets.lag_ms(full, data, search_ms=300)
        bpms = [round(b) for _, b in csq.bpm_segments(c) if b > 0]
        ratings = {}
        for ch in c.charts:
            ratings.setdefault(ch.style, {})[ch.difficulty] = estimate_feet(c, ch)
        notes = [f"{m.mix_name}: single Basic/Trick/Maniac" + ("/S.Maniac" if any(ch.difficulty == "challenge" for ch in c.charts) else "")
                 + " and double Basic/Trick" + ("/Maniac" if any(ch.style == "double" and ch.difficulty == "expert" for ch in c.charts) else "")
                 + " map to Basic/Difficult/Expert(/Challenge). Feet are estimated (the game's ratings are not decoded).",
                 f"timing from ttb{s['num']:03d}02.bin (per-measure times, 1/75 s); song table shows {s['bpm']} BPM",
                 f"onset check: notes {lag:+.0f} ms against the music (strength {strength:.1f}; stock Extreme +38 ms)"]
        if abs(lag) > 60 or strength < 3:
            notes.append("sync not confirmed by the onset check: test in MAME before relying on it")
        meta = {
            "format": 1, "code": code, "mix": m.mix, "mix_name": m.mix_name, "mix_order": m.mix_order,
            "title": s["title"], "title_alt": s["title"], "artist": s["artist"] if m.mix == "dct" else "",
            "bpm_min": min(bpms), "bpm_max": max(bpms),
            "ratings": ratings, "ratings_estimated": True,
            "charts": [f"{ch.style}/{ch.difficulty}" for ch in c.charts], "dropped_charts": dropped,
            "notes": notes,
            "source": {"disc": os.path.basename(DVD), "onboard": m.image_name,
                       "files": {"all.csq": f"{m.image_name} flash seq{s['num']:03d}01.bin + ttb{s['num']:03d}02.bin",
                                 "full.mp3": m.audio_path(s["full"]), "preview.mp3": m.audio_path(s["preview"])}},
        }
        json.dump(meta, open(os.path.join(d, "meta.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
        cat["songs"].append({"code": code, "title": s["title"], "dir": code})
        log(f"{code}  {s['title']}  ({lag:+.0f} ms, {strength:.1f})")
    json.dump(cat, open(os.path.join(mix_dir, "catalogue.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    log(f"{len(cat['songs'])} exported, {len(cat['skipped'])} skipped -> {mix_dir}")
    return cat


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("action", choices=["list", "export"])
    ap.add_argument("mix", choices=sorted(MIXES))
    ap.add_argument("--out", default=os.path.join(SOURCE, "agents", "earlymix", "export"))
    a = ap.parse_args(argv)
    if a.action == "list":
        dr = MIXES[a.mix]()
        for s in dr.songs():
            c, _ = dr.chart(s["num"], s["bpm"])
            print(f"{s['num']:3} {s['bpm']:4} {s['title'][:42]:42} preview D{s['preview']:02d} full D{s['full']:02d} "
                  f"{'chart ' + str(len(c.charts)) if c else 'placeholder'}")
    else:
        export(a.mix, a.out)


if __name__ == "__main__":
    main()
