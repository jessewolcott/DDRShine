"""StepMania (.sm / simple .ssc) -> DDR Extreme song: chart (all.csq), art (TIMs), audio plan.

    python tools/disc/smimport.py SONG.sm --out DIR [--code xxxx] [--template radu] [--no-audio]

`convert()` is the clever path; `tools/disc/smcheck.py` is the dumb path that re-checks its output
without sharing any of this code. See docs/sm-import.md for the format mapping and conventions.

Conventions (all observed in the 241 shipped charts, see docs/sm-import.md):
- Position 0 is tick 0 is the first sample of the song's MP3. A StepMania file puts beat 0 at
  -#OFFSET seconds in its audio, so the audio must be shifted by `pad = OFFSET + K * (240 / bpm0)`
  seconds (positive: prepend silence, negative: trim that much from the start), where K is the whole
  number of measures the chart is moved later (`measure_shift`) to give the game its lead-in.
- Every shipped position (notes, tempo, events, background chunks) is a multiple of 64 (a 64th of a
  measure). Notes are snapped to that grid by default (`grid=64`); 12ths/24ths/48ths/192nds move by up
  to 1/128 measure, exactly like Konami's own triplets (positions 320/384/640/704 within a beat).
- Ticks are 1/150 s, so every tempo point is rounded to 6.7 ms; note times are within half a tick
  (3.3 ms) of StepMania's.
- A stop is two tempo points at the same position (stop start tick, stop end tick); 23 shipped songs
  do this. A delay is approximated as a stop one grid step earlier. Warps and negative BPMs are refused.
- Freeze tails are zero step records placed right after their head's record, one per arrow, ordered
  by arrow bit; head records are strictly increasing in position (all 1,638 shipped charts).
"""
import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys
from dataclasses import dataclass, field
from fractions import Fraction

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import csq  # noqa: E402
import tim  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SOURCE = os.environ.get("DDRSHINE_SOURCE") or os.path.join(REPO, "Source")   # data folder (git-ignored)
DEFAULT_MDB = os.path.join(SOURCE, "workspace", "files", "data", "mdb")

MEASURE = csq.MEASURE            # positions per measure
BEAT = MEASURE // 4              # positions per beat
TICKS = csq.TICK_RATE            # ticks per second
GRID = 64                        # every shipped position is a multiple of this

# Size ceilings. The game's chart buffer size is not known yet: these refuse anything bigger than
# the largest shipped chart file by a wide margin instead of guessing silently.
MAX_SHIPPED_CSQ = 22212          # surv3, the largest shipped all.csq (uncompressed)
MAX_CSQ_BYTES = 32768            # provisional hard ceiling (refuse above unless allow_oversize)
MAX_SHIPPED_RECORDS = 618        # most step records in one shipped chart
PREVIEW_SECONDS = 8.65           # every shipped preview MP3 is 8.65 s

SM_TO_DDR = {"beginner": "beginner", "easy": "basic", "light": "basic", "basic": "basic",
             "medium": "difficult", "standard": "difficult", "another": "difficult", "trick": "difficult",
             "difficult": "difficult", "hard": "expert", "heavy": "expert", "maniac": "expert",
             "expert": "expert", "challenge": "challenge", "smaniac": "challenge", "oni": "challenge"}
STYLES = {"dance-single": ("single", 4), "dance-double": ("double", 8)}
# Shipped chunk order; 200 songs have exactly the first seven, 20 add both challenge charts.
SLOTS = [("single", "basic"), ("double", "basic"), ("single", "difficult"), ("double", "difficult"),
         ("single", "expert"), ("double", "expert"), ("single", "beginner"),
         ("single", "challenge"), ("double", "challenge")]
REQUIRED = SLOTS[:7]
DIFF_ORDER = ["beginner", "basic", "difficult", "expert", "challenge"]
STANDARD_EVENTS = (0x0401, 0x0102, 0x0202, 0x0502, 0x0302, 0x0402)
VIDEO_EXT = (".avi", ".mpg", ".mpeg", ".mp4", ".m4v", ".wmv", ".mkv", ".ogv", ".webm", ".mov", ".flv")
IMAGE_EXT = (".png", ".jpg", ".jpeg", ".bmp", ".gif")
AUDIO_EXT = (".ogg", ".mp3", ".wav", ".flac", ".m4a", ".opus", ".aiff")


class ImportError_(Exception):
    """The song can't be converted without losing something the caller must decide about."""


# ---------------------------------------------------------------- parsing
def read_text(path):
    data = open(path, "rb").read()
    for enc in ("utf-8-sig", "cp932", "cp1252"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            pass
    return data.decode("latin-1")


def iter_tags(text):
    """Yield (KEY, value) in file order. A value ends at ';' or, for sloppy files, at a line
    starting with '#'. Comments (// to end of line) are removed first."""
    text = re.sub(r"//[^\n]*", "", text)
    i, n = 0, len(text)
    while True:
        i = text.find("#", i)
        if i < 0:
            return
        colon = text.find(":", i)
        if colon < 0:
            return
        key = text[i + 1:colon].strip().upper()
        semi = text.find(";", colon)
        nl = re.compile(r"\n\s*#").search(text, colon)
        end = min(x for x in (semi if semi >= 0 else n, nl.start() if nl else n))
        if not re.fullmatch(r"[A-Z0-9_]+", key):
            i += 1
            continue
        yield key, text[colon + 1:end]
        i = end + 1


def _pairs(value):
    out = []
    for item in value.replace("\n", "").split(","):
        item = item.strip()
        if not item:
            continue
        parts = item.split("=")
        out.append((float(parts[0]), float(parts[1])))
    return out


@dataclass
class SmChart:
    stepstype: str
    difficulty: str          # as written
    meter: int
    description: str
    measures: list           # [[row string]]


@dataclass
class SmSong:
    path: str
    tags: dict
    offset: float
    bpms: list               # [(beat, bpm)]
    stops: list              # [(beat, seconds)]
    delays: list
    warps: list
    charts: list
    warnings: list

    @property
    def folder(self):
        return os.path.dirname(os.path.abspath(self.path))

    def tag(self, key, default=""):
        return self.tags.get(key, default).strip()


def _measures(notes):
    notes = re.sub(r"\{[^}]*\}|\[[^\]]*\]", "", notes)     # .ssc attacks / keysounds
    out = []
    for block in notes.split(","):
        rows = [ln.strip() for ln in block.split("\n") if ln.strip()]
        out.append(rows)
    while out and not out[-1]:
        out.pop()
    return out


def parse_sm(path) -> SmSong:
    text = read_text(path)
    tags, charts, warnings = {}, [], []
    chart = None                              # .ssc: the open #NOTEDATA section
    chart_timing = False
    for key, value in iter_tags(text):
        if key == "NOTES" and chart is None:  # .sm: six colon-separated fields
            f = value.split(":")
            if len(f) < 6:
                warnings.append(f"#NOTES block with {len(f)} fields skipped")
                continue
            charts.append(SmChart(f[0].strip().lower(), f[2].strip(), _int(f[3]), f[1].strip(), _measures(f[5])))
        elif key == "NOTEDATA":
            chart = {}
        elif chart is not None:
            if key == "NOTES":
                charts.append(SmChart(chart.get("STEPSTYPE", "").strip().lower(), chart.get("DIFFICULTY", "").strip(),
                                      _int(chart.get("METER", "0")), chart.get("DESCRIPTION", "").strip(), _measures(value)))
                chart = None
            else:
                if key in ("BPMS", "STOPS", "DELAYS", "WARPS", "OFFSET") and value.strip() and value.strip() != tags.get(key, "").strip():
                    chart_timing = True
                chart[key] = value
        else:
            tags.setdefault(key, value)
    if chart_timing:
        warnings.append("chart-specific timing (.ssc split timing) ignored: song timing used for every chart")
    try:
        offset = float(tags.get("OFFSET", "0").strip() or 0)
    except ValueError:
        offset = 0.0
    bpms = sorted(_pairs(tags.get("BPMS", "")))
    stops = sorted(_pairs(tags.get("STOPS", "") or tags.get("FREEZES", "")))
    return SmSong(path, tags, offset, bpms, stops, sorted(_pairs(tags.get("DELAYS", ""))),
                  sorted(_pairs(tags.get("WARPS", ""))), charts, warnings)


def _int(s):
    try:
        return int(float(s.strip()))
    except ValueError:
        return 0


# ---------------------------------------------------------------- StepMania timing
class SmTiming:
    """StepMania's beat -> seconds. A stop at beat b pauses after the notes at b; a delay at b
    pauses before them."""

    def __init__(self, song: SmSong):
        if not song.bpms:
            raise ImportError_("no #BPMS")
        if any(bpm <= 0 for _, bpm in song.bpms):
            raise ImportError_("negative or zero BPM (an old-style warp): not representable, refused")
        if song.warps:
            raise ImportError_("#WARPS skip beats in zero time: not representable, refused")
        if song.bpms[0][0] > 0:
            song.bpms.insert(0, (0.0, song.bpms[0][1]))
        self.offset = song.offset
        self.bpms = song.bpms
        self.stops = [(b, s) for b, s in song.stops if s != 0]
        self.delays = [(b, s) for b, s in song.delays if s != 0]
        if any(s < 0 for _, s in self.stops + self.delays):
            raise ImportError_("negative stop/delay: not representable, refused")

    def time(self, beat, stops_at_beat=False, delays_at_beat=True):
        b = float(beat)
        bpms = self.bpms
        t = -self.offset
        if b <= bpms[0][0]:
            return t + (b - bpms[0][0]) * 60 / bpms[0][1]
        for i, (b0, bpm) in enumerate(bpms):
            b1 = bpms[i + 1][0] if i + 1 < len(bpms) else math.inf
            t += (min(b, b1) - b0) * 60 / bpm
            if b <= b1:
                break
        t += sum(s for sb, s in self.stops if sb < b or (stops_at_beat and sb == b))
        t += sum(s for db, s in self.delays if db < b or (delays_at_beat and db == b))
        return t


# ---------------------------------------------------------------- conversion
@dataclass
class AudioPlan:
    source: str                  # source audio file (None if missing)
    pad: float                   # seconds: >0 prepend silence, <0 trim from the start
    preview_start: float         # seconds into the padded audio
    preview_length: float
    source_duration: float = None
    duration: float = None       # after pad/trim

    def as_dict(self):
        return dict(self.__dict__)


@dataclass
class ImportResult:
    csq: csq.Csq
    csq_bytes: bytes
    title: str
    artist: str
    meters: dict                 # "single/basic" -> meter
    audio: AudioPlan
    measure_shift: int
    grid: int
    template: str
    art: dict = field(default_factory=dict)    # th/ta/nm/bk -> PIL image
    tims: dict = field(default_factory=dict)   # th/ta/nm/bk -> TIM bytes
    video: str = None
    video_start: float = None                  # game-audio seconds at which the video's first frame plays
    warnings: list = field(default_factory=list)
    filled: dict = field(default_factory=dict)  # slot filled -> slot copied from
    ratings: dict = field(default_factory=dict)  # mdb feet: {"single": {"basic": 1..10, ...}, "double": ...}; 0 = no chart
    bpm_display: tuple = (0, 0)                  # mdb bpm_min, bpm_max (from #DISPLAYBPM, else the tempo map)


def _snap(pos: Fraction, grid):
    return int(math.floor(pos / grid + Fraction(1, 2))) * grid


def _parse_events(value):
    ev = []
    for item in value.split(","):
        if item.strip():
            p, e = item.split("=")
            ev.append((int(p), int(e, 0)))
    return ev


def _chart_notes(ch: SmChart, cols, warnings, label):
    """[(beat Fraction, col, kind)] with kind tap/head/tail, freezes paired: [(head, tail, col)]."""
    taps, freezes, open_ = [], [], {}
    dropped = {}
    for m, rows in enumerate(ch.measures):
        n = len(rows)
        for r, row in enumerate(rows):
            if len(row) != cols:
                raise ImportError_(f"{label}: measure {m} row {r} has {len(row)} columns, expected {cols}")
            beat = Fraction(4 * m) + Fraction(4 * r, n)
            for c, ch_ in enumerate(row):
                if ch_ == "0":
                    continue
                if ch_ == "1":
                    taps.append((beat, c))
                elif ch_ in "24":
                    if ch_ == "4":
                        dropped["roll made a freeze"] = dropped.get("roll made a freeze", 0) + 1
                    if c in open_:
                        warnings.append(f"{label}: freeze on column {c} at beat {float(open_[c]):g} never ended; made a tap")
                        taps.append((open_[c], c))
                    open_[c] = beat
                elif ch_ == "3":
                    if c in open_:
                        freezes.append((open_.pop(c), beat, c))
                    else:
                        dropped["stray freeze tail dropped"] = dropped.get("stray freeze tail dropped", 0) + 1
                else:
                    name = {"M": "mine", "L": "lift", "F": "fake", "K": "keysound"}.get(ch_.upper(), f"'{ch_}'")
                    dropped[name + " dropped"] = dropped.get(name + " dropped", 0) + 1
    for c, b in open_.items():
        warnings.append(f"{label}: freeze on column {c} at beat {float(b):g} never ended; made a tap")
        taps.append((b, c))
    for k, v in dropped.items():
        warnings.append(f"{label}: {v} x {k}")
    return taps, freezes


def _build_chart(style, diff, taps, freezes, shift_beats, grid, warnings, label):
    rows = {}
    offgrid = 0
    worst = Fraction(0)

    def pos_of(beat):
        nonlocal offgrid, worst
        exact = (beat + shift_beats) * BEAT
        p = _snap(exact, grid)
        if p != exact:
            offgrid += 1
            worst = max(worst, abs(p - exact))
        return p

    for b, c in taps:
        p = pos_of(b)
        if rows.get(p, 0) & (1 << c):
            warnings.append(f"{label}: two notes on column {c} snapped to position {p}; merged")
        rows[p] = rows.get(p, 0) | (1 << c)
    fz = []
    for hb, tb, c in freezes:
        hp, tp = pos_of(hb), pos_of(tb)
        if tp <= hp:
            warnings.append(f"{label}: freeze at beat {float(hb):g} is shorter than the grid; made a tap")
            rows[hp] = rows.get(hp, 0) | (1 << c)
            continue
        if tp - hp < 512:
            warnings.append(f"{label}: freeze at beat {float(hb):g} is {tp - hp}/4096 measure, shorter than any shipped (512)")
        if rows.get(hp, 0) & (1 << c):
            warnings.append(f"{label}: freeze head on column {c} at position {hp} collides with a tap; merged")
        rows[hp] = rows.get(hp, 0) | (1 << c)
        fz.append((hp, 1 << c, tp))
    # a tap landing on a held arrow (only possible after snapping)
    for hp, bit, tp in fz:
        for p, a in rows.items():
            if hp < p <= tp and a & bit:
                warnings.append(f"{label}: tap at position {p} lands inside a freeze on the same arrow")
    if offgrid:
        warnings.append(f"{label}: {offgrid} positions off the 1/{MEASURE // grid}-measure grid snapped "
                        f"(max {float(worst):.1f}/4096 measure)")
    notes, ends = [], []
    tails = {}
    for hp, bit, tp in fz:
        tails.setdefault(hp, []).append((bit, tp))
    for p in sorted(rows):
        if p < 0:
            raise ImportError_(f"{label}: note before position 0")
        notes.append((p, rows[p]))
        for bit, tp in sorted(tails.get(p, [])):
            notes.append((tp, 0))
            ends.append(bit)
    return csq.Chart(style, diff, notes, ends)


def _fill(charts, warnings, filled):
    have = {(c.style, c.difficulty): c for c in charts}
    for slot in REQUIRED:
        if slot in have:
            continue
        style, diff = slot
        i = DIFF_ORDER.index(diff)
        src = None
        for d in sorted(DIFF_ORDER, key=lambda d: (abs(DIFF_ORDER.index(d) - i), -DIFF_ORDER.index(d))):
            if (style, d) in have:
                src = have[(style, d)]
                break
        if src is None and style == "double":
            single = next((have[("single", d)] for d in sorted(DIFF_ORDER, key=lambda d: abs(DIFF_ORDER.index(d) - i))
                           if ("single", d) in have), None)
            if single is not None:
                src = single           # single arrows are bits 1..8 = the 1P side of a double pad
                warnings.append(f"double/{diff}: no double chart at all; single/{single.difficulty} copied onto the 1P side")
        if src is None:
            continue
        new = csq.Chart(style, diff, list(src.notes), list(src.freeze_ends))
        have[slot] = new
        filled[f"{style}/{diff}"] = f"{src.style}/{src.difficulty}"
        warnings.append(f"{style}/{diff}: missing, filled with a copy of {src.style}/{src.difficulty}")
    return [have[s] for s in SLOTS if s in have]


def _probe_duration(path):
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                             capture_output=True, text=True, timeout=60).stdout.strip()
        return float(out)
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def _template_dir(template, mdb_dir, end_pos):
    if template:
        d = template if os.path.isdir(template) else os.path.join(mdb_dir, template)
        if not os.path.isfile(os.path.join(d, "all.csq")):
            raise ImportError_(f"template {template}: no all.csq in {d}")
        return d
    # Pick the shortest shipped song (in measures) that is at least as long, so its background
    # timeline (chunks 4/5, keyed by position) covers the whole new chart.
    best = None
    for code in sorted(os.listdir(mdb_dir)):
        f = os.path.join(mdb_dir, code, "all.csq")
        if not os.path.isfile(f):
            continue
        q = csq.parse(open(f, "rb").read())
        if code.endswith("3") or not any(c.difficulty == "basic" for c in q.charts):
            continue                   # skip challenge-only songs
        end = max(p for p, e in q.events if e == 0x0402)
        key = (end < end_pos, abs(end - end_pos))
        if best is None or key < best[0]:
            best = (key, os.path.join(mdb_dir, code))
    if best is None:
        raise ImportError_(f"no template songs found in {mdb_dir}")
    return best[1]


def convert(sm_path, template=None, *, mdb_dir=DEFAULT_MDB, audio_duration=None, measure_shift=None,
            lead_in_beats=4, end_beats=2, grid=GRID, fill_missing=True, allow_oversize=False,
            events=None, art=True, preview_length=PREVIEW_SECONDS) -> ImportResult:
    """Convert a StepMania song to a DDR Extreme song.

    template: song code (in mdb_dir) or folder whose all.csq gives the background chunks (4, 5) and
        whose TIMs give the image formats. Default: the shipped song closest in length (>=).
    audio_duration: seconds of the *source* audio; probed with ffprobe when omitted.
    measure_shift: whole measures to move the chart later; default: the fewest that leave
        `lead_in_beats` beats between the start event (measure 1) and the first note.
    end_beats: beats between the last note (or freeze tail) and the end event, rounded up to a beat.
    events: [(position, event)] to use instead of the standard six; a #DDRCSQEVENTS tag in the file
        (written by csq2sm.py) is used when this is None, and then measure_shift defaults to 0.
    """
    song = parse_sm(sm_path)
    warnings = list(song.warnings)
    timing = SmTiming(song)
    if song.delays:
        warnings.append(f"{len(song.delays)} #DELAYS approximated as stops one grid step "
                        f"(1/{MEASURE // grid} measure) earlier")
    title = song.tag("TITLE") or os.path.splitext(os.path.basename(sm_path))[0]
    artist = song.tag("ARTIST")
    if events is None and song.tag("DDRCSQEVENTS"):
        events = _parse_events(song.tag("DDRCSQEVENTS"))
        if measure_shift is None:
            measure_shift = 0

    # --- charts (SM beats, unshifted)
    parsed, meters, seen = [], {}, set()
    for ch in song.charts:
        if ch.stepstype not in STYLES:
            warnings.append(f"{ch.stepstype or '?'} chart ignored (only dance-single and dance-double)")
            continue
        style, cols = STYLES[ch.stepstype]
        diff = SM_TO_DDR.get(ch.difficulty.lower())
        label = f"{style}/{ch.difficulty}"
        if diff is None:
            warnings.append(f"{label}: difficulty '{ch.difficulty}' has no DDR slot (Edit charts are ignored)")
            continue
        if style == "double" and diff == "beginner":
            warnings.append(f"{label}: the game has no double beginner; ignored")
            continue
        if (style, diff) in seen:
            warnings.append(f"{label}: second chart for {style}/{diff} ignored")
            continue
        seen.add((style, diff))
        taps, freezes = _chart_notes(ch, cols, warnings, f"{style}/{diff}")
        if not taps and not freezes:
            warnings.append(f"{style}/{diff}: empty chart ignored")
            continue
        parsed.append((style, diff, taps, freezes))
        meters[f"{style}/{diff}"] = ch.meter
    if not parsed:
        raise ImportError_("no usable dance-single/dance-double charts")

    first_beat = min(b for _, _, t, f in parsed for b in [x[0] for x in t] + [x[0] for x in f])
    last_beat = max(b for _, _, t, f in parsed for b in [x[0] for x in t] + [x[1] for x in f])
    if first_beat < 0:
        raise ImportError_("notes before beat 0")
    if measure_shift is None:
        need = Fraction(4 + lead_in_beats) - first_beat          # beats short of measure 1 + lead-in
        measure_shift = max(0, math.ceil(need / 4))
    K = measure_shift
    shift_beats = Fraction(4 * K)
    bpm0 = timing.bpms[0][1]
    t0 = timing.time(-shift_beats)                    # SM audio time of position 0
    pad = -t0 + 0.0                                    # = OFFSET + K * 240 / bpm0

    charts = [_build_chart(s, d, t, f, shift_beats, grid, warnings, f"{s}/{d}") for s, d, t, f in parsed]
    filled = {}
    if fill_missing:
        charts = _fill(charts, warnings, filled)
    else:
        charts = [c for s in SLOTS for c in charts if (c.style, c.difficulty) == s]
        missing = [f"{s}/{d}" for s, d in REQUIRED if not any((c.style, c.difficulty) == (s, d) for c in charts)]
        if missing:
            warnings.append(f"missing charts (every normal shipped song has all seven): {', '.join(missing)}")

    # --- audio
    src_audio = os.path.join(song.folder, song.tag("MUSIC")) if song.tag("MUSIC") else None
    if src_audio and not os.path.isfile(src_audio):
        warnings.append(f"#MUSIC file not found: {song.tag('MUSIC')}")
        src_audio = None
    if src_audio is None:
        cand = [f for f in sorted(os.listdir(song.folder)) if f.lower().endswith(AUDIO_EXT)]
        if cand:
            src_audio = os.path.join(song.folder, cand[0])
            warnings.append(f"audio taken from {cand[0]}")
    if audio_duration is None and src_audio:
        audio_duration = _probe_duration(src_audio)
    new_duration = audio_duration + pad if audio_duration is not None else None

    # --- end of song
    last_pos = max(p for c in charts for p, _ in c.notes)
    if events is not None:
        end = max(p for p, e in events if e == 0x0402)
    else:
        end = -(-(last_pos + end_beats * BEAT) // BEAT) * BEAT
    # --- tempo map (positions are shifted SM beats * 1024, snapped to the grid)
    tempo = _tempo_map(timing, shift_beats, pad, end, grid, warnings)
    if events is None and new_duration is not None:
        end_t = _pos_time(tempo, end)
        if end_t > new_duration - 0.25:
            # pull the end in to the last beat that still fits, but keep it after the last note
            while end - BEAT > last_pos and _pos_time(tempo, end) > new_duration - 0.25:
                end -= BEAT
            if _pos_time(tempo, end) > new_duration:
                warnings.append(f"song end ({_pos_time(tempo, end):.2f} s) is after the audio ends ({new_duration:.2f} s)")
            tempo = _tempo_map(timing, shift_beats, pad, end, grid, warnings=[])
    if events is None:
        events = [(0, 0x0401), (0, 0x0102), (MEASURE, 0x0202), (MEASURE, 0x0502),
                  (end - BEAT, 0x0302), (end, 0x0402)]
    first_pos = min(p for c in charts for p, s in c.notes if s)
    start = min(p for p, e in events if e == 0x0202)
    if first_pos < start + 2 * BEAT:
        warnings.append(f"first note is {(first_pos - start) / BEAT:g} beats after the start event "
                        f"(shipped charts leave at least 2)")

    # --- template, chunks
    tdir = _template_dir(template, mdb_dir, end)
    tq = csq.parse(open(os.path.join(tdir, "all.csq"), "rb").read())
    tend = max(p for p, e in tq.events if e == 0x0402)
    if tend < end:
        warnings.append(f"template {os.path.basename(tdir)} is shorter ({tend / MEASURE:g} measures) than this "
                        f"song ({end / MEASURE:g}); its background animation ends early")
    c = csq.Csq(tempo=tempo, events=events, charts=charts, raw=list(tq.raw),
                order=[1, 2] + [3] * len(charts) + [t for t, _ in tq.raw])
    # cabinet lamps (chunk 4): the template's would flash to another song's steps; make this
    # song's own the way EXTREME's are made (docs/lights.md). A chart exported from a shipped
    # song (#DDRCODE, csq2sm) and imported over that same song keeps its hand-made lamps.
    import lamps
    if song.tag("DDRCODE") != os.path.basename(os.path.normpath(tdir)):
        lamps.put(c, lamps.from_chart(c))
    data = csq.build(c)
    if len(data) > MAX_SHIPPED_CSQ:
        msg = f"all.csq is {len(data)} bytes, larger than any shipped chart file ({MAX_SHIPPED_CSQ})"
        if len(data) > MAX_CSQ_BYTES and not allow_oversize:
            raise ImportError_(msg + f" and over the provisional ceiling {MAX_CSQ_BYTES}; refused (allow_oversize=True to force)")
        warnings.append(msg)
    for ch in charts:
        if len(ch.notes) > MAX_SHIPPED_RECORDS:
            warnings.append(f"{ch.style}/{ch.difficulty}: {len(ch.notes)} step records, more than any shipped chart ({MAX_SHIPPED_RECORDS})")
        if len(ch.notes) > 0xFFFF:
            raise ImportError_(f"{ch.style}/{ch.difficulty}: more than 65535 records")

    # --- audio plan
    sample_start = _float(song.tag("SAMPLESTART"), None)
    if sample_start is None:
        sample_start = _pos_time(tempo, end // 2)
        warnings.append("no #SAMPLESTART: preview starts mid-chart")
    else:
        sample_start += pad
    plan = AudioPlan(src_audio, pad, max(0.0, sample_start), preview_length, audio_duration, new_duration)
    if pad < 0:
        warnings.append(f"audio trimmed by {-pad:.3f} s at the start")

    video, video_start = None, None
    for item in song.tag("BGCHANGES").split(","):
        parts = item.split("=")
        if len(parts) > 1 and parts[1].strip().lower().endswith(VIDEO_EXT):
            video = os.path.join(song.folder, parts[1].strip())
            try:   # the video starts at this beat; in game-audio seconds:
                video_start = float(timing.time(Fraction(parts[0].strip()))) + pad
            except (ValueError, ZeroDivisionError):
                video_start = pad
            break
    if video is None:
        for key in ("BACKGROUND", "PREVIEWVID"):
            if song.tag(key).lower().endswith(VIDEO_EXT):
                video = os.path.join(song.folder, song.tag(key))
                video_start = pad          # plays from the start of the music

    res = ImportResult(c, data, title, artist, meters, plan, K, grid, os.path.basename(tdir),
                       video=video, video_start=video_start, warnings=_dedupe(warnings), filled=filled)
    for style in ("single", "double"):
        res.ratings[style] = {}
        for d in ("basic", "difficult", "expert", "challenge"):
            key = f"{style}/{d}"
            src = filled.get(key, key)
            have = any((ch.style, ch.difficulty) == (style, d) for ch in charts)
            res.ratings[style][d] = max(1, min(10, meters.get(src, 1))) if have else 0
    res.bpm_display = _display_bpm(song, tempo)
    if art:
        _make_art(res, song, tdir)
    return res


def _display_bpm(song, tempo):
    """mdb shows (bpm_min, bpm_max); (999, 999) displays '???'."""
    v = song.tag("DISPLAYBPM")
    if v:
        if "*" in v:
            return (999, 999)
        nums = [_float(x, None) for x in v.split(":")]
        nums = [round(x) for x in nums if x is not None]
        if nums:
            return (min(nums), max(nums))
    bpms = [round(b) for b in _segment_bpms(tempo)]
    return (min(bpms), max(bpms)) if bpms else (0, 0)


def _segment_bpms(tempo):
    """BPM of every tempo segment longer than one beat (short ones are stop/rounding artefacts)."""
    out = []
    for (p0, t0), (p1, t1) in zip(tempo, tempo[1:]):
        if p1 - p0 >= BEAT and t1 > t0:
            out.append((p1 - p0) / BEAT * 60 * TICKS / (t1 - t0))
    return out


def _dedupe(warnings):
    counts = {}
    for w in warnings:
        counts[w] = counts.get(w, 0) + 1
    return [w if n == 1 else f"{w} (x{n})" for w, n in counts.items()]


def _float(s, default):
    try:
        return float(s)
    except (TypeError, ValueError):
        return default


def _tempo_map(timing, shift_beats, pad, end, grid, warnings):
    """[(position, tick)] from position 0 to `end`, a point at every BPM change, stops doubled."""
    tk = lambda t: int(math.floor((t + pad) * TICKS + 0.5))  # noqa: E731
    pts = {}                                   # position -> [tick_in, tick_out]

    def add(beat_sm, t_in, t_out):
        p = _snap((Fraction(beat_sm).limit_denominator(1 << 20) + shift_beats) * BEAT, grid)
        if p > end or p < 0:
            return
        if p in pts:
            pts[p][0] = min(pts[p][0], tk(t_in))
            pts[p][1] = max(pts[p][1], tk(t_out))
        else:
            pts[p] = [tk(t_in), tk(t_out)]

    add(-shift_beats, timing.time(-shift_beats), timing.time(-shift_beats))
    for b, _ in timing.bpms:
        if b > 0:
            add(b, timing.time(b), timing.time(b))
    for b, s in timing.stops:
        add(b, timing.time(b), timing.time(b, stops_at_beat=True))
    step = Fraction(grid, BEAT)
    for b, s in timing.delays:
        bb = Fraction(b).limit_denominator(1 << 20) - step
        add(bb, timing.time(bb, delays_at_beat=False), timing.time(bb, delays_at_beat=False) + s)
    end_beat = Fraction(end, BEAT) - shift_beats
    add(end_beat, timing.time(end_beat, stops_at_beat=False, delays_at_beat=False),
        timing.time(end_beat, stops_at_beat=False, delays_at_beat=False))
    out = []
    for p in sorted(pts):
        a, b = pts[p]
        out.append((p, a))
        if b != a:
            out.append((p, b))
    if out[0] != (0, 0):
        raise ImportError_(f"internal: first tempo point {out[0]} is not (0, 0)")
    for (p0, t0), (p1, t1) in zip(out, out[1:]):
        if t1 <= t0:
            raise ImportError_(f"tempo segment {p0}->{p1} takes no time (ticks {t0}->{t1}); BPM too high to represent")
    # positions are always rounded up/down to the grid: report when a change itself moved
    return out


def _pos_time(tempo, pos):
    for (p0, t0), (p1, t1) in zip(tempo, tempo[1:]):
        if pos <= p1 and p1 > p0:
            return (t0 + (pos - p0) * (t1 - t0) / (p1 - p0)) / TICKS
    (p0, t0), (p1, t1) = tempo[-2], tempo[-1]
    return (t1 + (pos - p1) * (t1 - t0) / max(1, p1 - p0)) / TICKS


# ---------------------------------------------------------------- art
def _find_image(song, keys, patterns):
    for key in keys:
        v = song.tag(key)
        if v and v.lower().endswith(IMAGE_EXT):
            p = os.path.join(song.folder, v)
            if os.path.isfile(p):
                return p
    files = sorted(f for f in os.listdir(song.folder) if f.lower().endswith(IMAGE_EXT))
    for pat in patterns:
        for f in files:
            if re.search(pat, f, re.I):
                return os.path.join(song.folder, f)
    return None


def _open(path):
    from PIL import Image
    try:
        im = Image.open(path)
        im.seek(0)
        return im.convert("RGB")
    except OSError:
        return None


def fit_cover(img, size):
    from PIL import Image
    w, h = size
    s = max(w / img.width, h / img.height)
    im = img.resize((max(w, round(img.width * s)), max(h, round(img.height * s))), Image.LANCZOS)
    x, y = (im.width - w) // 2, (im.height - h) // 2
    return im.crop((x, y, x + w, y + h))


def fit_contain(img, size):
    """Whole image, centered, over a blurred and darkened cover of itself (no hard letterbox bars)."""
    from PIL import Image, ImageEnhance, ImageFilter
    w, h = size
    bg = ImageEnhance.Brightness(fit_cover(img, size).filter(ImageFilter.GaussianBlur(6))).enhance(0.45)
    s = min(w / img.width, h / img.height)
    fg = img.resize((max(1, round(img.width * s)), max(1, round(img.height * s))), Image.LANCZOS)
    bg.paste(fg, ((w - fg.width) // 2, (h - fg.height) // 2))
    return bg


def _font(size, text, bold=True):
    from PIL import ImageFont
    fonts = os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts")
    ascii_ = all(ord(ch) < 0x250 for ch in text)
    names = (["arialbd.ttf", "arial.ttf"] if bold else ["arial.ttf"]) if ascii_ else []
    names += ["NotoSansCJKjp_Regular.otf", "NotoSansJP_Regular.otf", "msgothic.ttc", "meiryo.ttc", "YuGothB.ttc"]
    for n in names:
        p = os.path.join(fonts, n)
        if os.path.isfile(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def _text_line(text, height, width, bold=True):
    """An 'L' mask of `text` `height` px tall, squeezed horizontally to fit `width` (as DDR does)."""
    from PIL import Image, ImageDraw
    font = _font(height * 4, text, bold)
    l, t, r, b = font.getbbox(text)
    big = Image.new("L", (max(1, r - l + 8), font.size + font.size // 2), 0)
    ImageDraw.Draw(big).text((4 - l, 0), text, fill=255, font=font)
    # crop to the cap height region actually inked
    bbox = big.getbbox() or (0, 0, 1, 1)
    big = big.crop((bbox[0], bbox[1], bbox[2], bbox[3]))
    s = height / big.height
    w = round(big.width * s)
    return big.resize((min(w, width), height), Image.LANCZOS)


def render_title(title, artist, size=(192, 32)):
    """Yellow-on-black two-line title in the shipped style (16 shades of yellow, 4bpp-ready)."""
    from PIL import Image
    w, h = size
    out = Image.new("L", size, 0)
    shadow = Image.new("L", size, 0)
    for text, y, hh in ((title, 2, 12), ("/ " + artist if artist else "", 18, 10)):
        if not text:
            continue
        m = _text_line(text, hh, w - 4)
        out.paste(m, (2, y))
        shadow.paste(m, (3, y + 1))
    px = []
    for v, s in zip(out.tobytes(), shadow.tobytes()):
        k = round(v / 255 * 15)
        if k == 0 and s > 96:
            k = 3                                     # dark-yellow drop shadow, as in the shipped art
        px.append((k * 17, k * 17, 0))
    img = Image.new("RGB", size)
    img.putdata(px)
    return img


def text_banner(title, artist, size=(256, 80)):
    from PIL import Image, ImageDraw
    w, h = size
    img = Image.new("RGB", size)
    d = ImageDraw.Draw(img)
    for y in range(h):
        d.line([(0, y), (w, y)], fill=(20 + y, 10, 60 + y * 2))
    for text, y, hh, col in ((title, 18, 26, (255, 255, 255)), (artist, 54, 14, (255, 230, 120))):
        if text:
            m = _text_line(text, hh, w - 16)
            img.paste(Image.new("RGB", m.size, col), ((w - m.width) // 2, y), m)
    return img


# Per-song image files the active mix stores: (art key, name pattern). tools/mixes/mixprofile.py
# activate() sets this from the mix profile; the default is EXTREME's (and MAX2's) four.
ART_FILES = (("th", "{c}_th.tim"), ("ta", "{c}_ta.tim"), ("nm", "{c}_nm.tim"), ("bk", "{c}_bk.cmt"))


def _tim_dims(t: bytes):
    flags = struct.unpack_from("<I", t, 4)[0]
    o = 8 + (struct.unpack_from("<I", t, 8)[0] if flags & 8 else 0)
    w, h = struct.unpack_from("<HH", t, o + 8)
    return w * {0: 4, 1: 2, 2: 1}[flags & 3], h


def _make_art(res: ImportResult, song: SmSong, tdir):
    from PIL import ImageFilter, ImageEnhance
    code = os.path.basename(tdir)
    bn = _find_image(song, ["BANNER"], [r"(^|[^a-z])(bn|banner)([^a-z]|$)", r"banner"])
    bg = _find_image(song, ["BACKGROUND"], [r"(^|[^a-z])(bg|background)([^a-z]|$)", r"background"])
    jk = _find_image(song, ["JACKET"], [r"jacket"])
    banner_src = _open(bn) if bn else None
    bg_src = _open(bg) if bg else None
    if banner_src is None:
        res.warnings.append("no banner image: text banner generated")
        th = text_banner(res.title, res.artist)
    else:
        aspect = banner_src.width / banner_src.height
        th = fit_cover(banner_src, (256, 80)) if abs(aspect / 3.2 - 1) < 0.15 else fit_contain(banner_src, (256, 80))
    if bg_src is None:
        src = _open(jk) if jk else banner_src
        if src is not None:
            bk = ImageEnhance.Brightness(fit_cover(src, (320, 240)).filter(ImageFilter.GaussianBlur(3))).enhance(0.6)
            res.warnings.append("no background image: blurred banner/jacket used")
        else:
            bk = fit_contain(th, (320, 240))
            res.warnings.append("no background image: generated")
    else:
        bk = fit_cover(bg_src, (320, 240))
    from PIL import Image
    if banner_src is None:
        wh = fit_contain(th, (192, 55))
    else:
        wh = fit_cover(banner_src, (192, 55)) if abs(banner_src.width / banner_src.height / 3.49 - 1) < 0.15 \
            else fit_contain(banner_src, (192, 55))
    res.art = {"th": th, "ta": th.resize((128, 40), Image.LANCZOS), "bk": bk,
               "nm": render_title(res.title, res.artist), "wh": wh}
    for k, pattern in ART_FILES:
        tpl = open(os.path.join(tdir, pattern.format(c=code)), "rb").read()
        if k == "nm":
            tpl = _nm_template(tpl)
        img = res.art[k]
        if img.size != _tim_dims(tpl):
            img = fit_contain(img, _tim_dims(tpl))
        res.tims[k] = tim.png_to_tim(img, tpl)


def _nm_template(tpl):
    """3 shipped title TIMs are 33 rows tall; use the common 32-row shape."""
    o = 8 + struct.unpack_from("<I", tpl, 8)[0]
    bl, x, y, w, h = struct.unpack_from("<IHHHH", tpl, o)
    if h == 32:
        return tpl
    body = tpl[o + 12:o + 12 + w * 2 * 32]
    return tpl[:o] + struct.pack("<IHHHH", 12 + len(body), x, y, w, 32) + body


# ---------------------------------------------------------------- output
LAME_DELAY = 1105   # samples from encoder input to raw decoder output (576 encoder + 529 decoder)


def render_audio(plan: AudioPlan, full_out, preview_out=None, bitrate="160k"):
    """Apply the plan with ffmpeg: 44.1 kHz stereo MP3, padded/trimmed; preview with fades."""
    if not plan.source:
        raise ImportError_("no source audio")
    # The arcade's decoder plays the raw MPEG stream: it doesn't skip a LAME "Info" frame or the
    # encoder delay the way ffmpeg does (measured in MAME: imported songs judged ~50 ms late).
    # So write no Info frame and start the source LAME_DELAY samples early: the raw decoded
    # stream then has the song's first sample at time 0, like Konami's untagged files.
    n = round(plan.pad * 44100) - LAME_DELAY
    if n >= 0:
        af = f"aresample=44100,adelay=delays={n}S:all=1"
    else:
        af = f"aresample=44100,atrim=start_sample={-n},asetpts=N/SR/TB"
    base = ["ffmpeg", "-y", "-v", "error", "-i", plan.source, "-vn", "-ac", "2", "-ar", "44100", "-c:a", "libmp3lame",
            "-b:a", bitrate, "-write_xing", "0"]
    subprocess.run(base + ["-af", af, full_out], check=True)
    if preview_out:
        L = plan.preview_length
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{plan.preview_start:.3f}", "-t", f"{L:.3f}", "-i", full_out,
                        "-ac", "2", "-ar", "44100", "-c:a", "libmp3lame", "-b:a", bitrate, "-write_xing", "0",
                        "-af", f"afade=t=in:d=0.3,afade=t=out:st={max(0, L - 1.5):.3f}:d=1.5", preview_out], check=True)


def write_song(res: ImportResult, out_dir, code, audio=True):
    """Write a workspace-shaped song folder: all.csq, the four TIMs (+ PNG previews), import.json,
    and (audio=True) full.mp3 / preview.mp3."""
    os.makedirs(out_dir, exist_ok=True)
    open(os.path.join(out_dir, "all.csq"), "wb").write(res.csq_bytes)
    names = {k: pattern.format(c=code) for k, pattern in ART_FILES}
    for k, n in names.items():
        if k in res.tims:
            open(os.path.join(out_dir, n), "wb").write(res.tims[k])
            img, _ = tim.tim_to_image(res.tims[k])
            img.save(os.path.join(out_dir, n + ".png"))
    if audio and res.audio.source:
        render_audio(res.audio, os.path.join(out_dir, "full.mp3"), os.path.join(out_dir, "preview.mp3"))
    meta = dict(code=code, title=res.title, artist=res.artist, meters=res.meters, ratings=res.ratings,
                bpm_display=res.bpm_display, measure_shift=res.measure_shift,
                grid=res.grid, template=res.template, audio=res.audio.as_dict(), video=res.video,
                video_start=res.video_start,
                filled=res.filled, end=max(p for p, e in res.csq.events if e == 0x0402),
                csq_bytes=len(res.csq_bytes), warnings=res.warnings)
    with open(os.path.join(out_dir, "import.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2, ensure_ascii=False)
    return meta


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("sm")
    ap.add_argument("--out", required=True)
    ap.add_argument("--code", default="newx")
    ap.add_argument("--template")
    ap.add_argument("--mdb", default=DEFAULT_MDB)
    ap.add_argument("--measure-shift", type=int)
    ap.add_argument("--grid", type=int, default=GRID)
    ap.add_argument("--no-fill", action="store_true")
    ap.add_argument("--no-audio", action="store_true")
    a = ap.parse_args(argv)
    try:
        res = convert(a.sm, a.template, mdb_dir=a.mdb, measure_shift=a.measure_shift, grid=a.grid,
                      fill_missing=not a.no_fill)
    except ImportError_ as e:
        print(f"REFUSED: {e}")
        return 2
    meta = write_song(res, a.out, a.code, audio=not a.no_audio)
    print(f"{res.title} / {res.artist}: {len(res.csq.charts)} charts, {len(res.csq_bytes)} bytes, "
          f"shift {res.measure_shift} measures, audio pad {res.audio.pad:+.3f} s, template {res.template}")
    for w in res.warnings:
        print("  warning:", w)
    return 0


if __name__ == "__main__":
    sys.exit(main())
