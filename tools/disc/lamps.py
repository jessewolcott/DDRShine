"""Cabinet lamp timelines: all.csq chunk type 4 (docs/lights.md).

Layout after the chunk's `u32 length, u16 type`:
    u16 1, u16 n, u16 0, i32 position[n], u8 value[n]   (positions in measures * 4096)
`value` is 0x80 | mask; bit k of the mask lights lamp FUN_800a6e48's table entry k (the same
five-entry table, ids 16, 8, 9, 11, 12, in all five engines). The game looks the chunk up
once per song (FUN_800a6db0) and each frame applies the last entry at or before the song
position + 0x80 (1/32 measure early). A chart without the chunk leaves the lamps alone for
the whole song: no lights.

What the mixes ship:
- EXTREME, MAX2, MAX, EuroMIX 2: 0xFF / 0x80 pulses, one per note row of the single
  Difficult chart, 1/16 measure long (207 of 241 EXTREME songs match `from_chart` exactly).
- 5thMIX, 4thMIX PLUS: hand-made, individual lamps (0x81..0x9F), from before the song start.
- 3rd-era mixes (3rdMIX PLUS, Korea, EuroMIX, Solo 2000): no chunk; a `<code>.lmp` file instead,
  2048 bytes = one bit per 1/75 s tick from the audio start, LSB first (`from_lmp`).
- Disney's Rave, DREAMS COME TRUE: no lamp data (`from_chart`).

    python tools/disc/lamps.py show FILE.csq ...
    python tools/disc/lamps.py backfill [--mix 3rdplus ...] [--dry-run]
        give exports that lack a chunk 4 one (.lmp for 3rd-era mixes, from the chart otherwise)
"""
import argparse
import glob
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import csq  # noqa: E402

TYPE = 4
OFF = 0x80
ALL = 0xFF
FIRST = -99999           # EXTREME's first entry (5thMIX uses -2**31)
PULSE = csq.MEASURE // 16
LMP_RATE = 75            # .lmp bits per second


def body(entries):
    n = len(entries)
    return struct.pack(f"<HHH{n}i{n}B", 1, n, 0, *[p for p, _ in entries], *[v for _, v in entries])


def parse_body(b):
    _, n, _ = struct.unpack_from("<HHH", b)
    pos = struct.unpack_from(f"<{n}i", b, 6)
    return list(zip(pos, b[6 + 4 * n:6 + 5 * n]))


def get(c):
    """The chart's lamp entries [(position, value)], or None if it has no chunk 4."""
    for t, b in c.raw:
        if t == TYPE:
            return parse_body(b)
    return None


def put(c, entries):
    """Set (replace or add) chunk 4; a new one goes before chunk 5, as the mixes order them."""
    b = body(entries)
    for i, (t, _) in enumerate(c.raw):
        if t == TYPE:
            c.raw[i] = (TYPE, b)
            return
    if 5 in c.order:
        c.order.insert(c.order.index(5), TYPE)
        k = [t for t, _ in c.raw].index(5)
        c.raw.insert(k, (TYPE, b))
    else:
        c.order.append(TYPE)
        c.raw.append((TYPE, b))


def source_chart(c):
    """The chart Konami's lamp tracks follow: single Difficult, else the nearest single one."""
    for d in ("difficult", "basic", "expert", "challenge", "beginner"):
        for ch in c.charts:
            if ch.style == "single" and ch.difficulty == d and any(a for _, a in ch.notes):
                return ch
    return next((ch for ch in c.charts if any(a for _, a in ch.notes)), None)


def from_chart(c, ch=None):
    """EXTREME's rule: all lamps on at each note row of `ch` (default `source_chart`) for 1/16
    measure, merged where rows are closer than that."""
    ch = ch or source_chart(c)
    rows = sorted({p for p, a in ch.notes if a}) if ch else []
    out = [(FIRST, OFF)]
    for i, p in enumerate(rows):
        out.append((p, ALL))
        if i + 1 == len(rows) or rows[i + 1] > p + PULSE:
            out.append((p + PULSE, OFF))
    return out


def seconds_to_position(c, s):
    """Inverse of csq.position_to_seconds on the chart's tempo map (extrapolated at the ends)."""
    tick = s * c.tick_rate
    pts = c.tempo
    for (p0, t0), (p1, t1) in zip(pts, pts[1:]):
        if t1 > t0 and tick <= t1:
            return p0 + (tick - t0) * (p1 - p0) / (t1 - t0)
    for (p0, t0), (p1, t1) in reversed(list(zip(pts, pts[1:]))):
        if t1 > t0:
            return p0 + (tick - t0) * (p1 - p0) / (t1 - t0)
    raise ValueError("tempo map has no segments")


def from_lmp(c, lmp):
    """3rd-era `<code>.lmp` (one bit per 1/75 s from the audio start, LSB first) -> entries on
    this chart's tempo map. One channel: on lights every lamp."""
    bits = [(lmp[i >> 3] >> (i & 7)) & 1 for i in range(len(lmp) * 8)]
    out, last = [(FIRST, OFF)], 0
    for i, b in enumerate(bits):
        if b != last:
            p = round(seconds_to_position(c, i / LMP_RATE))
            v = ALL if b else OFF
            if p <= out[-1][0]:
                p = out[-1][0] + 1
            out.append((p, v))
            last = b
    if last:
        out.append((round(seconds_to_position(c, len(bits) / LMP_RATE)), OFF))
    return out


def summary(entries):
    if entries is None:
        return "no chunk 4 (no lights)"
    on = [p for p, v in entries if v & 0x7F]
    masks = sorted({v for _, v in entries})
    return (f"{len(entries)} entries, {len(on)} on, values {', '.join(f'{v:#04x}' for v in masks)}, "
            f"on from measure {on[0] / csq.MEASURE:g} to {on[-1] / csq.MEASURE:g}" if on else f"{len(entries)} entries, never on")


# ---------------------------------------------------------------- MAME lamp logs (tools/mame/lua/lamplog.lua)
BODY = ("body left high", "body right high", "body left low", "body right low")
LEAD = 0x80              # the game applies the entry at song position + 0x80


def read_log(path, names=BODY, t0=0.0, t1=1e9):
    """{name: [(seconds, value)]} for the changes inside [t0, t1]."""
    out = {n: [] for n in names}
    for line in open(path):
        t, *nm, v = line.split()
        n = " ".join(nm)
        if n in out and t0 <= float(t) <= t1:
            out[n].append((float(t), int(v)))
    return out


def rising(changes):
    return [t for (t, v), prev in zip(changes, [(0, 0)] + changes) if v and not prev[1]]


def position_seconds(c, p):
    """csq.position_to_seconds, extended before position 0 at the first segment's tempo."""
    if p >= 0:
        return csq.position_to_seconds(c, p)
    (p0, t0), (p1, t1) = next(((a, b) for a, b in zip(c.tempo, c.tempo[1:]) if b[0] > a[0]))
    return (t0 + (p - p0) * (t1 - t0) / (p1 - p0)) / c.tick_rate


def expected_edges(c, entries, bit):
    """Song seconds at which `bit` of the timeline turns on (before the song start too)."""
    out, last = [], 0
    for p, v in entries:
        on = (v >> bit) & 1
        if on and not last and p > -(1 << 30):
            out.append(position_seconds(c, p - LEAD))
        last = on
    return out


def align(expect, seen, tol=0.05):
    """Best offset (song start in log seconds) and the number of expected edges seen there."""
    best = (0, 0.0)
    if not expect or not seen:
        return best
    seen_s = sorted(seen)
    import bisect

    def hits(off):
        n = 0
        for e in expect:
            k = bisect.bisect_left(seen_s, e + off - tol)
            if k < len(seen_s) and seen_s[k] <= e + off + tol:
                n += 1
        return n
    for s in seen_s:
        for e in expect[:8]:
            h = hits(s - e)
            if h > best[0]:
                best = (h, s - e)
    return best


def check(log, chart, t0=0.0):
    """Match a MAME lamp log against a chart's lamp timeline: per body lamp, which bit drives it
    and how many of that bit's on-edges were seen (within 50 ms, one common song start)."""
    c = csq.parse(open(chart, "rb").read())
    entries = get(c)
    seen = {n: rising(ch) for n, ch in read_log(log, t0=t0).items()}
    if entries is None:
        return dict(entries=None, seen={n: len(v) for n, v in seen.items()})
    bits = {b: expected_edges(c, entries, b) for b in range(5)}
    # the song start from the lamp with the most edges, then each lamp's best bit at that start
    ref = max(seen, key=lambda n: len(seen[n]))
    h, off = max((align(bits[b], seen[ref]) for b in bits if bits[b]), default=(0, 0.0))
    res = dict(start=off, lamps={})
    for n, edges in seen.items():
        win = [t for t in edges if t >= off - 30]
        best = None
        for b, ex in bits.items():
            if not ex:
                continue
            hit = sum(1 for e in ex if any(abs(e + off - x) <= 0.05 for x in win))
            if best is None or hit / len(ex) > best[1] / max(1, best[2]):
                best = (b, hit, len(ex))
        res["lamps"][n] = dict(bit=best[0], seen=best[1], expected=best[2]) if best else None
    return res


# ---------------------------------------------------------------- backfill of existing exports
OLDER_MIXES = ("3rdplus", "3rdkorea", "euromix1", "solo2000")
EARLY_MIXES = ("dr", "dct", "tkd")


def backfill(exports, mixes, dry_run=False, log=print):
    """Add chunk 4 to every export all.csq without one. 3rd-era: from the disc's .lmp; others:
    from the chart. Returns {mix: count}."""
    done = {}
    older = None
    for mix in mixes:
        files = sorted(glob.glob(os.path.join(exports, mix, "*", "all.csq")))
        if mix in OLDER_MIXES:
            sys.path.insert(0, os.path.join(HERE, "..", "mixes"))
            import older as older_mod
            older = older_mod.OldMix(mix)
            recs = {r.code: r for r in older.records()}
        n = 0
        for p in files:
            code = os.path.basename(os.path.dirname(p))
            data = open(p, "rb").read()
            c = csq.parse(data)
            if get(c) is not None:
                continue
            how = "chart"
            ent = None
            if mix in OLDER_MIXES and code in recs:
                name = f"data/mdb/{recs[code].base}/{recs[code].base}.lmp"
                if older.has(name):
                    ent, how = from_lmp(c, older.read(name)), ".lmp"
            if ent is None:
                ent = from_chart(c)
            put(c, ent)
            new = csq.build(c)
            assert csq.parse(new).charts == c.charts
            log(f"{mix}/{code}: {how}: {summary(ent)}")
            if not dry_run:
                open(p, "wb").write(new)
            n += 1
        done[mix] = n
    return done


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("show")
    s.add_argument("files", nargs="+")
    k = sub.add_parser("check", help="match a lamplog.lua log against a chart's lamp timeline")
    k.add_argument("log")
    k.add_argument("chart")
    k.add_argument("--from", dest="t0", type=float, default=0.0, help="ignore the log before this (s)")
    b = sub.add_parser("backfill")
    b.add_argument("--mix", nargs="*", default=list(OLDER_MIXES + EARLY_MIXES))
    b.add_argument("--exports", default=os.path.join(os.environ.get("DDRSHINE_SOURCE")
                                                     or os.path.join(HERE, "..", "..", "Source"), "exports"))
    b.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    if a.cmd == "show":
        for f in a.files:
            print(f"{f}: {summary(get(csq.parse(open(f, 'rb').read())))}")
    elif a.cmd == "check":
        r = check(a.log, a.chart, a.t0)
        if r.get("entries", 1) is None:
            print(f"the chart has no chunk 4; lamp on-edges in the log: {r['seen']}")
        else:
            print(f"song start at {r['start']:.3f} s in the log")
            for n, v in r["lamps"].items():
                print(f"  {n:16} bit {v['bit']}: {v['seen']}/{v['expected']} on-edges seen" if v else f"  {n:16} -")
    else:
        print(backfill(a.exports, a.mix, a.dry_run))


if __name__ == "__main__":
    main()
