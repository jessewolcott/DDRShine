"""DDR Extreme chart file (data/mdb/<code>/all.csq): read, write, and convert from StepMania.

A sequence of chunks, each `u32 length (incl. header), u16 type, ...`, padded to 4 bytes,
ended by a zero length. Positions are in measures * 4096; times are in 1/150 s ticks.

type 1  tempo:  u16 tick_rate (150), u16 n, u16 0, i32 position[n], i32 tick[n]. Consecutive points
                define the time map; the BPM between two points is implied by their spacing.
type 2  events: u16 1, u16 n, u16 0, i32 position[n], u16 event[n]. 240 of 241 songs use the
                same six: 0x0401 and 0x0102 at measure 0, 0x0202 and 0x0502 at measure 1,
                0x0302 one beat before the last measure, 0x0402 at the last measure (song end).
type 3  steps:  u16 mode, u16 n, u16 0, i32 position[n], u8 step[n], then (pad to even) one
                (arrows, 0x01) byte pair per zero step: a zero step ends the freezes on
                `arrows`, which started at an earlier step on the same arrows.
                mode low byte 0x14 single / 0x18 double; high byte 1 Basic, 2 Difficult,
                3 Expert, 4 Beginner, 6 Challenge.
                step bits: single 1 Left, 2 Down, 4 Up, 8 Right; double adds 0x10-0x80 for 2P.
type 4, 5       background animation timelines (u16 head, u16 n, u16 0, i32 position[n], payload),
                keyed by position, so they follow any tempo: kept as raw bytes.

Conventions in every shipped chart (found by the StepMania importer; see docs/sm-import.md):
- every position is a multiple of 64 (1/64 measure); triplets are snapped to that grid;
- a stop is two tempo points at the same position with different ticks;
- a freeze tail's zero-step record comes right after its head record (one per arrow, in arrow-bit
  order), not in position order, so a tail can share a position with a later step.
"""
import struct
from dataclasses import dataclass, field

MEASURE = 4096
TICK_RATE = 150
DIFFICULTY = {1: "basic", 2: "difficult", 3: "expert", 4: "beginner", 6: "challenge"}
DIFF_CODE = {v: k for k, v in DIFFICULTY.items()}
STYLE = {0x14: "single", 0x18: "double", 0x16: "couple", 0x24: "battle"}   # couple/battle: older mixes
STYLE_CODE = {v: k for k, v in STYLE.items()}


@dataclass
class Chart:
    style: str                     # single / double
    difficulty: str                # basic / difficult / expert / beginner / challenge
    notes: list                    # [(position, arrows_bitmask)]; arrows 0 = freeze-end row
    freeze_ends: list = field(default_factory=list)  # arrows for each zero row, in order


@dataclass
class Csq:
    tempo: list                    # [(position, tick)]
    events: list                   # [(position, event)]
    charts: list
    raw: list                      # [(type, body bytes)] for chunks we don't interpret, in order
    order: list                    # chunk types in file order (3 = next chart, others raw)
    tick_rate: int = TICK_RATE
    events_head: int = 1


def _pad4(n):
    return (n + 3) & ~3


def parse(data: bytes) -> Csq:
    o = 0
    tempo, events, charts, raw, order = [], [], [], [], []
    tick_rate, events_head = TICK_RATE, 1
    while o + 6 <= len(data):
        ln, typ = struct.unpack_from("<IH", data, o)
        if ln == 0:
            break
        body = data[o + 6:o + ln]
        if typ == 1:
            tick_rate, n = struct.unpack_from("<HH", body, 0)
            pos = struct.unpack_from(f"<{n}i", body, 6)
            ticks = struct.unpack_from(f"<{n}i", body, 6 + 4 * n)
            tempo = list(zip(pos, ticks))
        elif typ == 2:
            events_head, n = struct.unpack_from("<HH", body, 0)
            pos = struct.unpack_from(f"<{n}i", body, 6)
            ev = struct.unpack_from(f"<{n}H", body, 6 + 4 * n)
            events = list(zip(pos, ev))
        elif typ == 3:
            mode, n, _ = struct.unpack_from("<HHH", body, 0)
            pos = struct.unpack_from(f"<{n}i", body, 6)
            steps = body[6 + 4 * n:6 + 5 * n]
            x = 6 + 5 * n
            x += x & 1
            ends = []
            for s in steps:
                if s == 0:
                    ends.append(body[x])
                    assert body[x + 1] == 1, "unexpected freeze pair"
                    x += 2
            st, df = mode & 0xFF, mode >> 8          # unknown codes are kept as "0x.." and written back
            charts.append(Chart(STYLE.get(st, f"0x{st:02x}"), DIFFICULTY.get(df, f"0x{df:02x}"),
                                list(zip(pos, steps)), ends))
        else:
            raw.append((typ, body))
        order.append(typ)
        o += ln
    return Csq(tempo, events, charts, raw, order, tick_rate, events_head)


def _chunk(typ, body):
    ln = _pad4(6 + len(body))
    return struct.pack("<IH", ln, typ) + body + b"\0" * (ln - 6 - len(body))


def build(c: Csq) -> bytes:
    out = bytearray()
    charts = iter(c.charts)
    raws = iter(c.raw)
    for typ in c.order:
        if typ == 1:
            n = len(c.tempo)
            body = struct.pack(f"<HHH{n}i{n}i", c.tick_rate, n, 0, *[p for p, _ in c.tempo], *[t for _, t in c.tempo])
        elif typ == 2:
            n = len(c.events)
            body = struct.pack(f"<HHH{n}i{n}H", c.events_head, n, 0, *[p for p, _ in c.events], *[e for _, e in c.events])
        elif typ == 3:
            ch = next(charts)
            n = len(ch.notes)
            code = lambda table, v: table[v] if v in table else int(v, 16)
            mode = code(DIFF_CODE, ch.difficulty) << 8 | code(STYLE_CODE, ch.style)
            body = bytearray(struct.pack(f"<HHH{n}i", mode, n, 0, *[p for p, _ in ch.notes]))
            body += bytes(s for _, s in ch.notes)
            if len(body) & 1:
                body.append(0)
            for a in ch.freeze_ends:
                body += bytes((a, 1))
            body = bytes(body)
        else:
            t, body = next(raws)
            assert t == typ
        out += _chunk(typ, body)
    out += b"\0" * 4
    return bytes(out)


# ---------------------------------------------------------------- timing helpers
def bpm_segments(c: Csq):
    """[(start_position, bpm)] implied by the tempo points."""
    segs = []
    for (p0, t0), (p1, t1) in zip(c.tempo, c.tempo[1:]):
        if t1 > t0 and p1 > p0:
            beats = (p1 - p0) / MEASURE * 4
            segs.append((p0, beats / ((t1 - t0) / c.tick_rate) * 60))
    return segs


def position_to_seconds(c: Csq, pos: int) -> float:
    pts = c.tempo
    for (p0, t0), (p1, t1) in zip(pts, pts[1:]):
        if pos <= p1 or (p1, t1) == pts[-1]:
            if p1 == p0:
                return t0 / c.tick_rate
            return (t0 + (pos - p0) * (t1 - t0) / (p1 - p0)) / c.tick_rate
    return pts[-1][1] / c.tick_rate
