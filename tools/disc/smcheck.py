"""Independent check of a StepMania -> DDR Extreme conversion ("the dumb path verifies").

    python tools/disc/smcheck.py SONG.sm SONG_DIR      # SONG_DIR: all.csq, TIMs, import.json
    python tools/disc/smcheck.py SONG.sm all.csq --pad 0.0 --shift 0 [--duration 98.0]

Shares no code with smimport.py: it re-reads the .sm with its own minimal parser, computes each
note's time from #OFFSET/#BPMS/#STOPS/#DELAYS itself, decodes the built bytes with csq.parse only,
and compares note by note in seconds, plus the format rules every shipped chart obeys.

Tolerance: tempo points are whole 1/150 s ticks, so a note can be off by half a tick (3.33 ms) from
StepMania's time; anything more is an error, except for notes StepMania places off the 1/64-measure
grid, which may additionally move by the snap distance (reported as quantized).
"""
import json
import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import csq  # noqa: E402  (decoder only)

HALF_TICK = 1 / 300
TOL = HALF_TICK + 1e-4
GRID = 64
DIFFS = {"beginner": "beginner", "easy": "basic", "light": "basic", "basic": "basic", "medium": "difficult",
         "standard": "difficult", "another": "difficult", "trick": "difficult", "difficult": "difficult",
         "hard": "expert", "heavy": "expert", "maniac": "expert", "expert": "expert",
         "challenge": "challenge", "smaniac": "challenge", "oni": "challenge"}
COLS = {"dance-single": ("single", 4), "dance-double": ("double", 8)}
ART = {"_th.tim": (1, 256, 80), "_ta.tim": (1, 128, 40), "_nm.tim": (0, 192, 32), "_bk.cmt": (1, 320, 240)}
STANDARD_EVENTS = {0x0401, 0x0102, 0x0202, 0x0502, 0x0302, 0x0402}
MAX_BYTES, SHIPPED_MAX_BYTES = 32768, 22212


# ---------------------------------------------------------------- minimal .sm reading
def read_sm(path):
    raw = open(path, "rb").read()
    for enc in ("utf-8-sig", "cp932", "cp1252", "latin-1"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    text = re.sub(r"//[^\n]*", "", text)
    tags, charts, cur = {}, [], None
    for key, val in re.findall(r"#([A-Za-z0-9_]+)\s*:([^;]*);", text):
        key = key.upper()
        if key == "NOTEDATA":
            cur = {}
        elif cur is not None:
            cur[key] = val
            if key == "NOTES":
                charts.append((cur.get("STEPSTYPE", "").strip().lower(), cur.get("DIFFICULTY", "").strip(), val))
                cur = None
        elif key == "NOTES":
            f = val.split(":")
            charts.append((f[0].strip().lower(), f[2].strip(), f[5]))
        else:
            tags.setdefault(key, val)
    return tags, charts


def pairs(s):
    out = []
    for it in s.split(","):
        it = it.strip()
        if it:
            a, b = it.split("=")[:2]
            out.append((float(a), float(b)))
    return sorted(out)


def sm_seconds(beat, offset, bpms, stops, delays):
    """StepMania note time: stops at the note's own beat come after it, delays before it."""
    t = -offset
    if beat <= bpms[0][0]:
        return t + (beat - bpms[0][0]) * 60 / bpms[0][1]
    for i, (b, bpm) in enumerate(bpms):
        nb = bpms[i + 1][0] if i + 1 < len(bpms) else float("inf")
        t += (min(beat, nb) - b) * 60 / bpm
        if beat <= nb:
            break
    t += sum(s for b, s in stops if b < beat)
    t += sum(s for b, s in delays if b <= beat)
    return t


def sm_bpm_at(beat, bpms):
    v = bpms[0][1]
    for b, bpm in bpms:
        if b <= beat:
            v = bpm
    return v


def sm_notes(data, cols):
    """taps [(beat, col)], freezes [(head beat, tail beat, col)]; beats as exact (num, den) floats."""
    data = re.sub(r"\{[^}]*\}|\[[^\]]*\]", "", data)
    taps, holds, open_ = [], [], {}
    for m, block in enumerate(data.split(",")):
        rows = [r.strip() for r in block.split("\n") if r.strip()]
        for r, row in enumerate(rows):
            beat = 4 * m + 4 * r / len(rows)
            exact = (4 * m * len(rows) + 4 * r, len(rows))
            for c, ch in enumerate(row[:cols]):
                if ch == "1":
                    taps.append((beat, exact, c))
                elif ch in "24":
                    open_[c] = (beat, exact)
                elif ch == "3" and c in open_:
                    hb, he = open_.pop(c)
                    holds.append((hb, he, beat, exact, c))
    for c, (b, e) in open_.items():
        taps.append((b, e, c))
    return taps, holds


# ---------------------------------------------------------------- CSQ timing (own copy)
def csq_seconds(tempo, rate, pos):
    for (p0, t0), (p1, t1) in zip(tempo, tempo[1:]):
        if p1 > p0 and pos <= p1:
            return (t0 + (pos - p0) * (t1 - t0) / (p1 - p0)) / rate
    segs = [(a, b) for a, b in zip(tempo, tempo[1:]) if b[0] > a[0]]
    (p0, t0), (p1, t1) = segs[-1]
    return (t1 + (pos - p1) * (t1 - t0) / (p1 - p0)) / rate


# ---------------------------------------------------------------- report
class Report:
    def __init__(self):
        self.lines, self.errors, self.warnings = [], 0, 0

    def info(self, s):
        self.lines.append("  " + s)

    def warn(self, s):
        self.warnings += 1
        self.lines.append("  WARN  " + s)

    def error(self, s):
        self.errors += 1
        self.lines.append("  FAIL  " + s)

    @property
    def ok(self):
        return self.errors == 0

    def text(self):
        return "\n".join(self.lines + [f"RESULT: {'PASS' if self.ok else 'FAIL'} "
                                       f"({self.errors} errors, {self.warnings} warnings)"])


def check(sm_path, csq_bytes, pad=0.0, measure_shift=0, audio_duration=None, art_dir=None, grid=GRID):
    rep = Report()
    rep.lines.append(f"smcheck {os.path.basename(sm_path)}  pad {pad:+.4f} s  shift {measure_shift} measures")
    tags, charts = read_sm(sm_path)
    offset = float(tags.get("OFFSET", "0").strip() or 0)
    bpms = pairs(tags.get("BPMS", ""))
    if bpms and bpms[0][0] > 0:
        bpms.insert(0, (0.0, bpms[0][1]))
    stops, delays = pairs(tags.get("STOPS", "")), pairs(tags.get("DELAYS", ""))
    shift_beats = 4 * measure_shift

    def want_time(beat):
        return sm_seconds(beat, offset, bpms, stops, delays) + pad

    q = csq.parse(csq_bytes)
    rate = q.tick_rate
    T = lambda p: csq_seconds(q.tempo, rate, p)  # noqa: E731

    # --- file-level structure
    if len(csq_bytes) > MAX_BYTES:
        rep.error(f"all.csq is {len(csq_bytes)} bytes (> {MAX_BYTES})")
    elif len(csq_bytes) > SHIPPED_MAX_BYTES:
        rep.warn(f"all.csq is {len(csq_bytes)} bytes, more than any shipped ({SHIPPED_MAX_BYTES})")
    else:
        rep.info(f"all.csq {len(csq_bytes)} bytes")
    if rate != 150:
        rep.error(f"tick rate {rate}")
    if q.order[:2] != [1, 2] or set(q.order[2:-2]) != {3} or q.order[-2:] != [4, 5]:
        rep.error(f"chunk order {q.order}")
    if q.tempo[0] != (0, 0):
        rep.error(f"first tempo point {q.tempo[0]}, expected (0, 0)")
    for (p0, t0), (p1, t1) in zip(q.tempo, q.tempo[1:]):
        if p1 < p0 or t1 <= t0:
            rep.error(f"tempo points ({p0},{t0}) -> ({p1},{t1}) not increasing")
    posc = {}
    for p, _ in q.tempo:
        posc[p] = posc.get(p, 0) + 1
    if max(posc.values()) > 2:
        rep.error("more than two tempo points at one position")
    t_err = abs(want_time(-shift_beats))
    if t_err > 1e-6:
        rep.error(f"position 0 is {t_err * 1000:.3f} ms away from audio start (pad/shift inconsistent)")
    ev = {}
    for p, e in q.events:
        ev.setdefault(e, []).append(p)
    if not STANDARD_EVENTS <= set(ev):
        rep.error(f"events {sorted(hex(e) for e in ev)} lack some of the standard six")
        return rep
    end, start = max(ev[0x0402]), min(ev[0x0202])
    if q.tempo[-1][0] < end:
        rep.warn("last tempo point is before the end event (3 shipped songs do this)")
    rep.info(f"end event at measure {end / 4096:g} = {T(end):.3f} s" +
             (f", audio {audio_duration:.3f} s" if audio_duration else ", audio length not given"))
    if audio_duration is not None and T(end) > audio_duration:
        rep.error(f"end event {T(end):.3f} s is after the audio ends ({audio_duration:.3f} s)")
    if any(p % grid for p, _ in q.tempo + q.events):
        rep.warn(f"tempo/event positions off the 1/{4096 // grid}-measure grid")

    # --- charts
    sm_by_slot = {}
    for stype, diff, data in charts:
        if stype in COLS and diff.lower() in DIFFS:
            style, cols = COLS[stype]
            slot = (style, DIFFS[diff.lower()])
            if slot == ("double", "beginner"):
                continue
            sm_by_slot.setdefault(slot, (cols, data))
    csq_slots = [(c.style, c.difficulty) for c in q.charts]
    if len(set(csq_slots)) != len(csq_slots):
        rep.error("duplicate chart slots in all.csq")
    for slot in sm_by_slot:
        if slot not in csq_slots:
            t, h = sm_notes(sm_by_slot[slot][1], sm_by_slot[slot][0])
            if t or h:
                rep.error(f"{slot[0]}/{slot[1]} is in the .sm but not in all.csq")
    worst, quantized, total = 0.0, 0, 0
    for ch in q.charts:
        name = f"{ch.style}/{ch.difficulty}"
        width = 4 if ch.style == "single" else 8
        # structure
        heads, tails, zi, head = [], [], 0, None
        group = []
        for p, s in ch.notes:
            if p % grid:
                rep.warn(f"{name}: position {p} off the grid")
            if s:
                if s >> width:
                    rep.error(f"{name}: arrows 0x{s:x} beyond {width} panels")
                if head is not None and p <= head[0]:
                    rep.error(f"{name}: step at {p} not after the previous step at {head[0]}")
                head = (p, s)
                heads.append(head)
                group = []
            else:
                if zi >= len(ch.freeze_ends):
                    rep.error(f"{name}: more zero steps than freeze arrows")
                    break
                a = ch.freeze_ends[zi]
                zi += 1
                if head is None or bin(a).count("1") != 1 or a & ~head[1] or p <= head[0]:
                    rep.error(f"{name}: freeze end {a} at {p} does not belong to the step before it {head}")
                if group and a <= group[-1]:
                    rep.error(f"{name}: freeze ends after step {head[0]} not in arrow order")
                group.append(a)
                tails.append((head[0], p, a))
        if ch.style == "double" and ch.difficulty == "beginner":
            rep.error(f"{name}: the game has no double beginner")
        last = max(p for p, _ in ch.notes)
        if last >= end:
            rep.error(f"{name}: last note at {last} is not before the end event {end}")
        if audio_duration is not None and T(last) > audio_duration:
            rep.error(f"{name}: last note {T(last):.3f} s after the audio ends")
        if heads and heads[0][0] <= start:
            rep.error(f"{name}: first step at {heads[0][0]} not after the start event {start}")
        if len(ch.notes) > 0xFFFF:
            rep.error(f"{name}: {len(ch.notes)} records")

        if (ch.style, ch.difficulty) not in sm_by_slot:
            rep.warn(f"{name}: not in the .sm (filled from another chart?), timing not compared")
            continue
        cols, data = sm_by_slot[(ch.style, ch.difficulty)]
        taps, holds = sm_notes(data, cols)
        # expected rows: snapped position -> arrows
        def snap(exact):
            num, den = exact                                   # beat = num/den
            pos_num = (num + shift_beats * den) * 1024         # position * den
            q_, r = divmod(pos_num, den * grid)
            p = (q_ + (1 if 2 * r >= den * grid else 0)) * grid
            return p, pos_num / den
        exp_rows, exp_tails = {}, []
        sm_points = []          # (bit, kind, beat, exact position, snapped position)
        for b, e, c in taps:
            p, x = snap(e)
            exp_rows[p] = exp_rows.get(p, 0) | (1 << c)
            sm_points.append((1 << c, "step", b, x, p))
        for hb, he, tb, te, c in holds:
            hp, hx = snap(he)
            tp, tx = snap(te)
            exp_rows[hp] = exp_rows.get(hp, 0) | (1 << c)
            sm_points.append((1 << c, "step", hb, hx, hp))
            sm_points.append((1 << c, "tail", tb, tx, tp))
        got_rows = dict(heads)
        if exp_rows != got_rows:
            miss = sorted(set(exp_rows.items()) - set(got_rows.items()))
            extra = sorted(set(got_rows.items()) - set(exp_rows.items()))
            rep.error(f"{name}: rows differ: {len(miss)} expected not found (e.g. {miss[:3]}), "
                      f"{len(extra)} unexpected (e.g. {extra[:3]})")
        # note-by-note times, per arrow and kind, in order
        got = {}
        for p, s in heads:
            for c in range(width):
                if s >> c & 1:
                    got.setdefault((1 << c, "step"), []).append(p)
        for hp, tp, a in tails:
            got.setdefault((a, "tail"), []).append(tp)
        want = {}
        for bit, kind, b, x, p in sm_points:
            want.setdefault((bit, kind), []).append((b, x, p))
        for key in sorted(set(want) | set(got)):
            w = sorted(want.get(key, []))
            g = sorted(got.get(key, []))
            if len(w) != len(g):
                rep.error(f"{name}: arrow {key[0]} {key[1]}s: .sm has {len(w)}, all.csq has {len(g)}")
                continue
            for (b, x, p), gp in zip(w, g):
                total += 1
                d = abs(T(gp) - want_time(b))
                allowed = TOL
                if x != p:
                    allowed += abs(x - p) / 1024 * 60 / sm_bpm_at(b, bpms)
                    quantized += 1
                if d > allowed:
                    rep.error(f"{name}: arrow {key[0]} {key[1]} at beat {b:g}: .sm {want_time(b):.4f} s, "
                              f"all.csq {T(gp):.4f} s (off {d * 1000:.2f} ms)")
                elif x == p:
                    worst = max(worst, d)
        # freeze pairing: each SM hold head/tail pair is a csq (head, tail) pair on the same arrow
        want_pairs = sorted((1 << c, snap(he)[0], snap(te)[0]) for hb, he, tb, te, c in holds)
        got_pairs = sorted((a, hp, tp) for hp, tp, a in tails)
        if want_pairs != got_pairs:
            rep.error(f"{name}: freeze head/tail pairs differ ({len(want_pairs)} in .sm, {len(got_pairs)} in all.csq)")
        rep.info(f"{name}: {len(heads)} steps, {len(tails)} freezes")
    rep.info(f"{total} note times compared; worst on-grid error {worst * 1000:.2f} ms (limit {TOL * 1000:.2f})"
             + (f"; {quantized} quantized to the grid" if quantized else ""))
    if quantized:
        rep.warn(f"{quantized} notes moved to the 1/{4096 // grid}-measure grid (12ths/24ths/48ths/192nds)")

    # --- art
    if art_dir:
        for suffix, (bpp, w, h) in ART.items():
            f = [x for x in os.listdir(art_dir) if x.endswith(suffix)]
            if not f:
                rep.error(f"no *{suffix} in {art_dir}")
                continue
            d = open(os.path.join(art_dir, f[0]), "rb").read()
            magic, flags = struct.unpack_from("<II", d, 0)
            o = 8 + (struct.unpack_from("<I", d, 8)[0] if flags & 8 else 0)
            _, _, _, ww, hh = struct.unpack_from("<IHHHH", d, o)
            pw = ww * (4 if flags & 3 == 0 else 2 if flags & 3 == 1 else 1)
            if magic != 0x10 or flags & 3 != bpp or (pw, hh) != (w, h):
                rep.error(f"{f[0]}: {pw}x{hh} {[4, 8, 16, 24][flags & 3]}bpp, expected {w}x{h} {[4, 8][bpp]}bpp")
            else:
                rep.info(f"{f[0]}: {w}x{h} {[4, 8][bpp]}bpp ok")
    return rep


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("sm")
    ap.add_argument("target", help="song folder (all.csq, TIMs, import.json) or an all.csq file")
    ap.add_argument("--pad", type=float)
    ap.add_argument("--shift", type=int)
    ap.add_argument("--duration", type=float, help="audio length in seconds after padding")
    ap.add_argument("--art", help="images to expect instead of EXTREME's, e.g. _ta.cmt=128x40x8,_bk.cmt=320x240x8 "
                                  "(older mixes; tools/mixes/mixprofile.py)")
    a = ap.parse_args(argv)
    if a.art:
        ART.clear()
        for item in a.art.split(","):
            suffix, dims = item.split("=")
            w, h, bpp = (int(v) for v in dims.split("x"))
            ART[suffix] = ({4: 0, 8: 1}[bpp], w, h)
    meta, art_dir = {}, None
    if os.path.isdir(a.target):
        art_dir = a.target
        mp = os.path.join(a.target, "import.json")
        if os.path.isfile(mp):
            meta = json.load(open(mp, encoding="utf-8"))
        data = open(os.path.join(a.target, "all.csq"), "rb").read()
    else:
        data = open(a.target, "rb").read()
    pad = a.pad if a.pad is not None else meta.get("audio", {}).get("pad", 0.0)
    shift = a.shift if a.shift is not None else meta.get("measure_shift", 0)
    dur = a.duration if a.duration is not None else meta.get("audio", {}).get("duration")
    rep = check(a.sm, data, pad, shift, dur, art_dir, meta.get("grid", GRID))
    print(rep.text())
    return 0 if rep.ok else 1


if __name__ == "__main__":
    sys.exit(main())
