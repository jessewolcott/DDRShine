"""Groove radar values for a chart, in the raw units of mdb.bin (+0x28).

Fitted against the 1,416 stock Basic/Difficult/Expert/Challenge charts (2026-12-19):

  L      = seconds from the measure-1 event (0x202) to the end event (0x402); beats likewise
  stream = notes (rows, a jump counts once) per minute over L.      Within 0.5% on 90% of
           charts; a few songs (ecst, memo, lead) are 5-14% higher in Konami's data, as if
           measured on an older, shorter cut.
  volt   = most notes in any 4-beat window x average BPM / 4.     Within 0.2% (median).
  air    = rows with 2 or more arrows per minute over L.          91% exact, 99.6% within 1.
  freeze = beats covered by freezes (overlaps counted once) / beats x 10000.  Within 1% median.
  chaos  = least-squares fit on off-beat notes per minute by subdivision.  R^2 0.94, mean
           error 58 against a mean of 333: the least certain axis.

python radar.py <all.csq>... checks the fit against each chart's stored values when the
mdb.bin is given with --mdb, or prints the values.
"""
import sys

import csq

M = csq.MEASURE
ORDER = ("voltage", "stream", "air", "chaos", "freeze")     # mdb.RADAR order
CHAOS_W = {8: 6.56, 16: 18.59, 32: 10.23, 64: 52.77}        # per note per minute, by subdivision


def _subdivision(pos):
    b = pos % M
    for d in (4, 8, 16, 32):
        if b * d % M == 0:
            return d
    return 64


def compute(c, chart):
    """[voltage, stream, air, chaos, freeze] for one csq.Chart of csq.Csq c."""
    ev = {e: p for p, e in c.events}
    p0 = ev.get(0x202, 0)
    p1 = ev.get(0x402, max(p for p, _ in chart.notes))
    secs = csq.position_to_seconds(c, p1) - csq.position_to_seconds(c, p0)
    if secs <= 0:
        return [0] * 5
    per_min = 60 / secs
    rows = sorted((p, s) for p, s in chart.notes if s)
    ps = [p for p, _ in rows]
    best, j = 0, 0
    for i in range(len(ps)):
        while ps[i] - ps[j] >= M:
            j += 1
        best = max(best, i - j + 1)
    avg_bpm = (p1 - p0) / M * 4 / secs * 60
    volt = best * avg_bpm / 4
    stream = len(rows) * per_min
    air = sum(1 for _, s in rows if bin(s).count("1") >= 2) * per_min
    chaos = sum(CHAOS_W.get(_subdivision(p), 0) for p in ps) * per_min
    # freezes: pair each freeze-end row with the latest head on that arrow
    heads, spans, ends = {}, [], iter(chart.freeze_ends)
    for p, s in chart.notes:
        if s == 0:
            arrows = next(ends, 0)
            for b in range(8):
                if arrows >> b & 1 and b in heads:
                    spans.append((heads.pop(b), p))
        else:
            for b in range(8):
                if s >> b & 1:
                    heads[b] = p
    covered, cur = 0, None
    for a, b in sorted(spans):
        if cur and a <= cur[1]:
            cur[1] = max(cur[1], b)
        else:
            covered += cur[1] - cur[0] if cur else 0
            cur = [a, b]
    covered += cur[1] - cur[0] if cur else 0
    freeze = covered / (p1 - p0) * 10000
    caps = (640, 374, 67, 3832, 8000)   # FUN_800a8f10 clamps to these anyway
    vals = (volt, stream, int(air), chaos, freeze)
    return [max(0, min(int(round(v)), cap)) for v, cap in zip(vals, caps)]


def main():
    import argparse
    import os
    import mdb as mdbmod
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("csq", nargs="+")
    ap.add_argument("--mdb", help="compare with this mdb.bin (song code = csq's folder name)")
    a = ap.parse_args()
    m = mdbmod.parse(open(a.mdb, "rb").read()) if a.mdb else None
    slots = ("basic", "difficult", "expert", "challenge")
    err = {k: [] for k in ORDER}
    for path in a.csq:
        c = csq.parse(open(path, "rb").read())
        code = os.path.basename(os.path.dirname(path))
        rec = m.find(code) if m else None
        for ch in c.charts:
            if ch.difficulty not in slots:
                continue
            v = compute(c, ch)
            if rec is None:
                print(code, ch.style, ch.difficulty, dict(zip(ORDER, v)))
                continue
            si, di = ("single", "double").index(ch.style), slots.index(ch.difficulty)
            for k, name in enumerate(ORDER):
                stored = rec.radar[k][si][di]
                if stored:
                    err[name].append(abs(v[k] - stored) / stored)
    if m:
        for name, e in err.items():
            e.sort()
            print(f"{name:8s} charts {len(e):5d}  median error {e[len(e) // 2]:.1%}  90th pct {e[len(e) * 9 // 10]:.1%}")


if __name__ == "__main__":
    sys.exit(main())
