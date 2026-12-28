"""Extract the songs of the SuperDisc's 3rd-era mixes into the mix export format.

Mixes: 3rdplus, 3rdkorea, euromix1, solo2000 (tools/mixes/superdisc.py). Formats are in
docs/mixes-older.md; the export format in docs/mix-export.md.

    python tools/mixes/older.py list [--mix 3rdplus]
    python tools/mixes/older.py export [--mix 3rdplus ...] [--out DIR] [--only CODE ...]

Writes Konami data: the default output is Source/exports (git-ignored).
"""
import argparse
import json
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "disc"))
sys.path.insert(0, os.path.join(HERE, "..", "..", "lib", "k573tools", "k573"))   # the shared k573 library (git submodule)

import csq  # noqa: E402
import ddrfs  # noqa: E402
import k573mp3  # noqa: E402
import konami_lz  # noqa: E402
import superdisc  # noqa: E402
import tim  # noqa: E402
from iso9660 import Iso  # noqa: E402

SOURCE = superdisc.SOURCE
OUT = os.path.join(SOURCE, "exports")
EXE_BASE = 0x80010000           # every 3rd-era program loads at 0x80010000, file offset 0x800
RECORD = 56                     # ja_mdb / aa_mdb / ea_mdb record size, all four mixes
TICK_RATE_OLD = 75              # .cms tempo ticks per second
MEASURE = csq.MEASURE
# Konami's Extreme versions of 3rd-era songs put the steps ~40 ms earlier against the same
# beats than the 3rd-era charts do (onsets.lag_ms on 10 shared songs: Extreme +28..+40 ms,
# 3rd-era -15..+11 ms; median difference 40 ms). Stock Extreme timing is what judges right
# in the Extreme engine, so exports move the steps 40 ms earlier. docs/mixes-older.md, "Sync".
SYNC_MS = -10   # ms the steps move earlier (negative: later); measured in MAME, see docs/mixes-older.md "Sync"
SYNC_MS_MIX = {"solo2000": -23}   # Solo's charts sit ~13 ms earlier against the music (older_sync.py)

# mix id -> (database file, release order for the importer)
OLDER = {
    "3rdplus":  dict(mdb="data/mdb/ja_mdb.bin", order=3, region="JA"),
    "3rdkorea": dict(mdb="data/mdb/aa_mdb.bin", order=3, region="KA"),
    "euromix1": dict(mdb="data/mdb/ea_mdb.bin", order=3, region="EA"),
    "solo2000": dict(mdb="data/mdb/ja_mdb.bin", order=3, region="JA"),
}
DIFF = {0: "basic", 1: "difficult", 2: "expert"}        # Basic / Another (Trick) / Maniac
STYLE = {0: "single", 1: "couple", 2: "double"}
# Solo 2000: 0 = 6-panel (2nd mask: 0x1 Up-Left, 0x100 Up-Right), 1 = 4-panel (2nd mask
# always 0), 2 = a 3-arrow set (Down + Up-Left + Up-Right). Only the 4-panel charts map to DDR.
SOLO_STYLE = {0: "solo6", 1: "single", 2: "solo3"}


class ReadOnlyIso(Iso):
    def __init__(self, path):                       # never open the disc for writing
        self.path = path
        self.f = open(path, "rb")
        pvd = self._read(16, 1)
        assert pvd[1:6] == b"CD001"
        self.root = pvd[156:156 + 34]


class OldMix:
    """One 3rd-era mix: flash files, program, audio key table, song records."""

    def __init__(self, mix, iso=None):
        self.id = mix
        self.cfg = OLDER[mix]
        self.info = superdisc.MIXES[mix]
        self.iso = iso or ReadOnlyIso(superdisc.DVD)
        g = self.iso.read_file("IN/" + self.info["g"])
        c = self.iso.read_file("IN/" + self.info["c"]) if self.info["c"] else b"\0" * 16
        self.fs = ddrfs.FlashFS(g, c)
        self.exe = next(r for r in (self.fs.raw(h) for h in self.fs.table) if r[:8] == b"PS-X EXE")
        self.code = self.exe[0x800:]
        self.audio = self._audio_table()

    # ---- files
    def has(self, name):
        return self.fs.entry(name) is not None

    def read(self, name):
        sec, dev, flags, size = self.fs.entry(name)
        data = self.fs.raw(name)
        assert flags >> 8 == 0, "3rd-era flash files are not encrypted"
        return konami_lz.decompress(data) if flags & 0xFF == 1 else data

    # ---- audio: {path, u32 key (k2 << 16 | k1), u32 k3} x n, in the program's data
    def _str(self, a):
        o = a - EXE_BASE
        if not 0 <= o < len(self.code):
            return None
        e = self.code.find(b"\0", o)
        s = self.code[o:e]
        return s.decode("latin1") if re.fullmatch(rb"/\w+/\w+\.DAT", s) else None

    def _audio_table(self):
        best = (0, 0)
        for k in range(0, len(self.code) - 12, 4):
            if self._str(struct.unpack_from("<I", self.code, k)[0]):
                n = 0
                while self._str(struct.unpack_from("<I", self.code, k + 12 * n)[0]):
                    n += 1
                if n > best[1]:
                    best = (k, n)
        k, n = best
        out = []
        for i in range(n):
            p, key, k3 = struct.unpack_from("<III", self.code, k + 12 * i)
            out.append((self._str(p), key & 0xFFFF, key >> 16, k3 & 0xFF))
        self.audio_table_addr = EXE_BASE + k
        return out

    def audio_file(self, index):
        path, k1, k2, k3 = self.audio[index]
        data = self.iso.read_file(path.strip("/"))
        return path, k573mp3.decrypt_fast(data, k1, k2, k3)

    # ---- song records
    def records(self):
        d = self.read(self.cfg["mdb"])
        out = []
        for i in range(0, len(d) - RECORD + 1, RECORD):
            r = d[i:i + RECORD]
            if r[0] == 0:
                break
            out.append(Record(r))
        return out

    def solo_scores(self, rec, csq_bytes, end_s):
        """Solo 2000 helper: [(strength, table index, seconds)] for every M or E track whose
        length fits the chart (at least its end, at most 30 s more), by onsets.lag_ms.
        Cached in Source/agents/oldmix/solo_scores.json."""
        import onsets
        base = os.path.join(SOURCE, "agents", "oldmix")
        cache_p = os.path.join(base, "solo_scores.json")
        cache = json.load(open(cache_p)) if os.path.exists(cache_p) else {}
        if rec.code not in cache:
            tmp = os.path.join(base, "solo_m")
            os.makedirs(tmp, exist_ok=True)
            scored = []
            for i, (path, *_k) in enumerate(self.audio):
                if os.path.basename(path)[0] not in "ME":
                    continue
                f = os.path.join(tmp, f"{i}.mp3")
                if not os.path.exists(f):
                    with open(f, "wb") as fh:
                        fh.write(self.audio_file(i)[1])
                dur = mp3_seconds(open(f, "rb").read())
                if not end_s - 0.5 <= dur <= end_s + 30:
                    continue
                try:
                    lag, st = onsets.lag_ms(f, csq_bytes)
                except Exception:  # noqa: BLE001
                    continue
                scored.append((round(st, 2), i, round(dur, 1)))
            scored.sort(reverse=True)
            cache[rec.code] = scored
            with open(cache_p, "w") as fh:
                json.dump(cache, fh, indent=1)
        return cache[rec.code]

    def solo_assign(self, scores):
        """{code: [(strength, index, seconds)]} -> {code: (index, strength) or reason}: one track
        per song, strongest match first; a song keeps its track only if the match is at least
        1.5x its best score on any track nobody else took."""
        pairs = sorted(((st, code, i) for code, lst in scores.items() for st, i, _ in lst), reverse=True)
        taken, out = {}, {}
        for st, code, i in pairs:
            if code in out or i in taken:
                continue
            out[code], taken[i] = (i, st), code
        result = {}
        for code, lst in scores.items():
            if code not in out:
                result[code] = "no track of the right length left"
                continue
            i, st = out[code]
            rival = max((s for s, j, _ in lst if j != i and taken.get(j, code) == code), default=0)
            result[code] = (i, st) if st >= 1.5 * rival and st >= 3 else \
                f"no clear audio match (best {st:.1f} on track {i}, next free {rival:.1f})"
        return result

    def solo_preview(self, full_i):
        name = os.path.basename(self.audio[full_i][0])
        if not name.startswith("M"):
            return None
        return next((i for i, (p, *_k) in enumerate(self.audio)
                     if os.path.basename(p).startswith("S") and os.path.basename(p)[3:] == name[3:]), None)

    def cms_name(self, rec):
        for p in (f"data/mdb/{rec.code}/{rec.code}.cms", f"data/mdb/{rec.base}/{rec.code}.cms",
                  f"data/mdb/{rec.base}/{rec.base}.cms"):
            if self.has(p):
                return p
        return None


class Record:
    """56-byte song record (docs/mixes-older.md)."""

    def __init__(self, r):
        self.raw = r
        self.base = r[:4].decode("latin1")
        self.variant = chr(r[4]) if r[4] else ""
        self.code = self.base + self.variant
        self.index = r[6]
        self.group = r[7]
        self.full = r[10]
        self.preview = r[11]
        self.flags = r[12]
        b16, b17, b18 = r[16], r[17], r[18]
        self.ratings = {
            "single": {"basic": b16 & 15, "difficult": b16 >> 4, "expert": b18 & 15},
            "double": {"basic": b17 & 15, "difficult": b17 >> 4, "expert": b18 >> 4},
        }
        self.title = r[24:56].split(b"\0")[0].decode("latin1")


# ---------------------------------------------------------------- charts (.cms)
def parse_cms(x):
    """-> (tempo [(pos, tick75)], [(style, difficulty, [(pos, a, b)], end)])"""
    hdr = struct.unpack_from("<I", x, 0)[0]
    n = (hdr - 4) // 8
    tempo = [struct.unpack_from("<II", x, 4 + 8 * i) for i in range(n)]
    charts = []
    o = hdr
    while o + 4 <= len(x):
        size = struct.unpack_from("<I", x, o)[0]
        if size == 0:
            break
        style, diff = x[o + 4], x[o + 5]
        assert x[o + 12:o + 16] == b"\xff" * 4, f"chart block at {o:#x}"
        steps = [struct.unpack_from("<IHH", x, k) for k in range(o + 16, o + size - 8, 8)]
        end = struct.unpack_from("<I", x, o + size - 8)[0]
        charts.append((style, diff, steps, end))
        o += size
    return tempo, charts


def _bits(mask):
    """nibble per panel (Left, Down, Up, Right) -> Extreme bits 1, 2, 4, 8; None if odd"""
    v = 0
    for i in range(4):
        nib = (mask >> (4 * i)) & 15
        if nib not in (0, 1):
            return None
        v |= nib << i
    return v


def convert(x, notes_out, styles=None, sync_ms=None):
    """.cms bytes -> (Csq, info). notes_out collects remarks."""
    styles = styles or STYLE
    sync_ms = SYNC_MS if sync_ms is None else sync_ms
    tempo75, charts = parse_cms(x)
    delay = round(sync_ms * TICK_RATE_OLD / 1000)
    tempo75 = [(p, t - delay) for p, t in tempo75]
    end = max(e for *_, e in charts)
    if tempo75[-1][0] < end:            # keep the time map defined through the song end
        (p0, t0), (p1, t1) = tempo75[-2], tempo75[-1]
        tempo75.append((end, round(t1 + (end - p1) * (t1 - t0) / (p1 - p0))))
    (p0, t0), (p1, t1) = tempo75[0], tempo75[1]
    measure_ticks = (t1 - t0) * MEASURE / (p1 - p0)
    shift = 0
    if t0 > 0:
        # Extreme's maps start at (0, 0) = audio start. Put the mix's first tempo point
        # a whole number of measures in, after a lead-in segment from (0, 0) whose BPM is
        # close to the song's, so beats keep their colours and the audio stays untouched.
        lead = max(1, round(t0 / measure_ticks))          # measures of lead-in wanted
        shift = max(0, lead - p0 // MEASURE)
        if p0 + shift * MEASURE == 0:
            shift = 1
    elif p0 > 0:
        notes_out.append("tempo map starts at audio time 0 after position 0")
    S = shift * MEASURE
    tempo = ([(0, 0)] if t0 > 0 or p0 > 0 else []) + [(p + S, t * 2) for p, t in tempo75]
    end += S
    out, dropped, odd = [], [], 0
    for style, diff, steps, _ in charts:
        sname, dname = styles.get(style), DIFF.get(diff)
        if sname not in ("single", "double") or dname is None:
            dropped.append(f"{sname or style}/{dname or diff}")
            continue
        notes = []
        for p, a, b in steps:
            if sname == "single" and styles is SOLO_STYLE and b:
                v = None
            elif sname == "single":
                v = _bits(a)
            else:
                va, vb = _bits(a), _bits(b)
                v = None if va is None or vb is None else va | vb << 4
            if v is None:
                odd += 1
                continue
            if v == 0:
                continue
            notes.append((p + S, v))
        if any(p % 64 for p, _ in notes):
            notes_out.append(f"{sname}/{dname}: positions off the 1/64 grid")
        out.append(csq.Chart(sname, dname, notes))
    if odd:
        notes_out.append(f"{odd} steps with unknown panel values were skipped")
    BEAT = MEASURE // 4
    events = [(0, 0x0401), (0, 0x0102), (MEASURE, 0x0202), (MEASURE, 0x0502),
              (end - BEAT, 0x0302), (end, 0x0402)]
    c = csq.Csq(tempo=tempo, events=events, charts=out, raw=[], order=[1, 2] + [3] * len(out))
    return c, dict(shift_measures=shift, dropped=dropped, end=end)


def estimate_feet(c, ch):
    """Feet from steps per minute; linear fit on the 267 rated 3rd PLUS single charts
    (exact 40%, within one foot 88%)."""
    t0 = csq.position_to_seconds(c, ch.notes[0][0])
    t1 = csq.position_to_seconds(c, ch.notes[-1][0])
    npm = len(ch.notes) / max(1e-6, (t1 - t0) / 60)
    return int(min(10, max(1, round(0.037 * npm - 0.84))))


def display_bpm(tempo):
    bpms = []
    for (p0, t0), (p1, t1) in zip(tempo, tempo[1:]):
        if p1 - p0 >= MEASURE // 4 and t1 > t0:
            bpms.append((p1 - p0) / MEASURE * 4 * 60 / ((t1 - t0) / csq.TICK_RATE))
    return bpms


def mp3_seconds(data):
    """Duration of an MPEG-1 layer III stream by walking its frame headers."""
    BR = [0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320]
    SR = [44100, 48000, 32000]
    i, frames, rate = 0, 0, 44100
    while i + 4 <= len(data):
        if data[i] == 0xFF and data[i + 1] & 0xFE == 0xFA:
            bi, si, pad = data[i + 2] >> 4, (data[i + 2] >> 2) & 3, (data[i + 2] >> 1) & 1
            if 0 < bi < 15 and si < 3:
                rate = SR[si]
                n = 144000 * BR[bi] // rate + pad
                frames += 1
                i += n
                continue
        i += 1
    return frames * 1152 / rate


# ---------------------------------------------------------------- art
def _banner(bg, logo):
    """256x80 banner: the background's middle band, dimmed, with the title logo on top"""
    from PIL import Image, ImageEnhance
    W, H = 256, 80
    b = bg.convert("RGB")
    s = W / b.width
    b = b.resize((W, round(b.height * s)))
    top = (b.height - H) // 2
    b = ImageEnhance.Brightness(b.crop((0, top, W, top + H))).enhance(0.55).convert("RGBA")
    if logo is not None:
        lg = logo
        if lg.width > W - 8 or lg.height > H - 8:
            r = min((W - 8) / lg.width, (H - 8) / lg.height)
            lg = lg.resize((round(lg.width * r), round(lg.height * r)))
        b.alpha_composite(lg, ((W - lg.width) // 2, (H - lg.height) // 2))
    return b.convert("RGB")


def _title(logo):
    """192x32 title image (text on black): the logo scaled to fit"""
    from PIL import Image
    t = Image.new("RGB", (192, 32))
    r = min(192 / logo.width, 32 / logo.height)
    lg = logo.resize((round(logo.width * r), round(logo.height * r)))
    t.paste(lg, ((192 - lg.width) // 2, (32 - lg.height) // 2), lg)
    return t


# ---------------------------------------------------------------- export
SYSTEM = {"titl", "tosh", "sele", "selc", "inst", "name", "netp", "staf", "rand"}


def export_mix(mix, out_root, only=None, log=print):
    m = OldMix(mix)
    recs = m.records()
    mixdir = os.path.join(out_root, mix)
    os.makedirs(mixdir, exist_ok=True)
    songs, skipped, seen = [], [], set()
    if mix == "solo2000":                 # choose every song's track up front, one track each
        scores = {}
        for r in recs:
            cms = m.cms_name(r)
            if r.base in SYSTEM or cms is None or r.base.startswith("mix") or (only and r.code not in only):
                continue
            c, info = convert(m.read(cms), [], SOLO_STYLE)
            scores[r.code] = m.solo_scores(r, csq.build(c), csq.position_to_seconds(c, info["end"]))
        m.solo_assignment = m.solo_assign(scores)
    for r in recs:
        if only and r.code not in only:
            continue
        cms = m.cms_name(r)
        if r.base in SYSTEM or cms is None:
            skipped.append({"code": r.code, "reason": "system record" if r.base in SYSTEM else "no chart file"})
            continue
        if mix == "solo2000" and r.base.startswith("mix"):
            skipped.append({"code": r.code, "reason": "nonstop medley: the game plays several tracks in turn"})
            continue
        if r.title.strip("* ").lower() == "sorry":
            skipped.append({"code": r.code, "reason": "placeholder record ('* sorry *')"})
            continue
        if r.code in seen:
            skipped.append({"code": r.code, "reason": "duplicate record"})
            continue
        seen.add(r.code)
        notes = []
        try:
            res = export_song(m, r, cms, mixdir, notes)
        except Exception as e:  # noqa: BLE001
            import shutil
            shutil.rmtree(os.path.join(mixdir, r.code), ignore_errors=True)
            skipped.append({"code": r.code, "reason": f"{type(e).__name__}: {e}"})
            log(f"  {r.code}: FAILED {type(e).__name__}: {e}")
            continue
        if res is None:
            skipped.append({"code": r.code, "reason": "; ".join(notes)})
            continue
        songs.append({"code": r.code, "title": r.title, "dir": r.code})
        log(f"  {r.code:6} {r.title[:40]:40} {', '.join(res['charts'])}")
    cat = {"format": 1, "mix": mix, "mix_name": superdisc.MIXES[mix]["name"], "mix_order": OLDER[mix]["order"],
           "songs": songs, "skipped": skipped}
    with open(os.path.join(mixdir, "catalogue.json"), "w", encoding="utf-8") as f:
        json.dump(cat, f, indent=1, ensure_ascii=False)
    return cat


def export_song(m, r, cms, mixdir, notes):
    c, info = convert(m.read(cms), notes, SOLO_STYLE if m.id == "solo2000" else None, SYNC_MS_MIX.get(m.id))
    # a slot without a rating that repeats another chart of the same style is a filler copy
    # (3rd-era files always hold 3 x 3 charts; e.g. butterfly's double Maniac = double Another)
    keep = []
    for ch in c.charts:
        twin = next((k for k in keep if k.style == ch.style and k.notes == ch.notes), None)
        if not r.ratings[ch.style][ch.difficulty] and twin is not None:
            info["dropped"].append(f"{ch.style}/{ch.difficulty} (copy of {twin.difficulty})")
            continue
        keep.append(ch)
    c.charts = keep
    c.order = [1, 2] + [3] * len(keep)
    if not c.charts:
        notes.append("no single or double charts")
        return None
    import lamps
    lmp = f"data/mdb/{r.base}/{r.base}.lmp"
    if m.has(lmp):                   # the song's own cabinet lamp track (docs/lights.md)
        lamps.put(c, lamps.from_lmp(c, m.read(lmp)))
    else:
        notes.append("no .lmp: lamps made from the chart")
        lamps.put(c, lamps.from_chart(c))
    d = os.path.join(mixdir, r.code)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "all.csq"), "wb") as f:
        f.write(csq.build(c))
    full_i, prev_i = r.full, r.preview
    if m.id == "solo2000":
        pick = m.solo_assignment.get(r.code)
        if not isinstance(pick, tuple):
            raise ValueError(pick or "no audio match")
        full_i, strength = pick
        prev_i = m.solo_preview(full_i)
        notes.append(f"audio chosen by length and beat match (strength {strength:.1f}); "
                     "Solo's records don't index the key table")
    fpath, full = m.audio_file(full_i)
    end_s = csq.position_to_seconds(c, info["end"])
    dur = mp3_seconds(full)
    if end_s > dur + 1.0:
        import shutil
        shutil.rmtree(d, ignore_errors=True)
        notes.append(f"chart ends at {end_s:.0f} s but its track is {dur:.0f} s long (a course, medley or pulled song)")
        return None
    with open(os.path.join(d, "full.mp3"), "wb") as f:
        f.write(full)
    files = {"all.csq": cms, "full.mp3": fpath}
    if prev_i is not None and prev_i < len(m.audio) and prev_i != full_i:
        ppath, prev = m.audio_file(prev_i)
        with open(os.path.join(d, "preview.mp3"), "wb") as f:
            f.write(prev)
        files["preview.mp3"] = ppath
    art = {}
    for suf, name in (("_bk", "bg"), ("_ta", "logo"), ("_cd", "cd")):
        p = f"data/mdb/{r.base}/{r.code}{suf}.cmt"
        if not m.has(p):
            p = f"data/mdb/{r.base}/{r.base}{suf}.cmt"
        if m.has(p):
            im, _ = tim.tim_to_image(m.read(p))
            art[name] = im
            im.save(os.path.join(d, name + ".png"))
            files[name + ".png"] = p
    if "bg" in art:
        _banner(art["bg"], art.get("logo")).save(os.path.join(d, "banner.png"))
    if "logo" in art:
        _title(art["logo"]).save(os.path.join(d, "title.png"))
    bpms = display_bpm(c.tempo[1:] if info["shift_measures"] else c.tempo)
    charts = [f"{ch.style}/{ch.difficulty}" for ch in c.charts]
    ratings = {}
    estimated = m.id == "solo2000"     # Solo's 6 rating nibbles don't fit the 4-panel charts
    if r.title[:2] in ("A:", "B:", "C:", "D:", "E:", "F:", "G:", "H:", "I:") and r.base.startswith("mix"):
        notes.append("Solo 2000 nonstop medley (several songs in one track)")
    for ch in c.charts:
        v = estimate_feet(c, ch) if estimated else r.ratings[ch.style][ch.difficulty]
        if v:
            ratings.setdefault(ch.style, {})[ch.difficulty] = v
        else:
            notes.append(f"{ch.style}/{ch.difficulty}: no rating in the database")
    if info["shift_measures"]:
        notes.append(f"positions shifted by {info['shift_measures']} measures; the first tempo "
                     "segment is a lead-in that ends where the mix's own chart starts")
    meta = {
        "format": 1, "code": r.code, "mix": m.id, "mix_name": superdisc.MIXES[m.id]["name"],
        "mix_order": OLDER[m.id]["order"], "title": r.title, "title_alt": r.title, "artist": "",
        "bpm_min": round(min(bpms)) if bpms else 0, "bpm_max": round(max(bpms)) if bpms else 0,
        "ratings": ratings, "ratings_estimated": estimated, "charts": charts,
        "dropped_charts": info["dropped"], "long": False,
        "medley": r.base.startswith("mix") and m.id == "solo2000", "notes": notes,
        "record": {"index": r.index, "group": r.group, "flags": r.flags, "audio_full": r.full,
                   "audio_preview": r.preview, "raw": r.raw.hex()},
        "source": {"disc": os.path.basename(superdisc.DVD), "onboard": "IN/" + m.info["g"],
                   "card": "IN/" + m.info["c"] if m.info["c"] else None, "files": files},
    }
    with open(os.path.join(d, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=1, ensure_ascii=False)
    return meta


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("action", choices=["list", "export"])
    ap.add_argument("--mix", nargs="*", default=["3rdplus", "3rdkorea", "euromix1", "solo2000"])
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--only", nargs="*")
    a = ap.parse_args(argv)
    for mix in a.mix:
        if a.action == "list":
            m = OldMix(mix)
            recs = m.records()
            print(f"{mix}: {len(recs)} records, audio table {len(m.audio)} files at {m.audio_table_addr:#x}")
            for r in recs:
                print(f"  {r.code:6} #{r.index:3} full D{r.full:04d} prev D{r.preview:04d} {r.title}")
        else:
            print(mix)
            cat = export_mix(mix, a.out, a.only)
            print(f"{mix}: {len(cat['songs'])} songs, {len(cat['skipped'])} skipped")


if __name__ == "__main__":
    main()
