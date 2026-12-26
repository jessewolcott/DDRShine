"""DDR Extreme music database (data/mdb/mdb.bin, decrypted and decompressed): read, edit, write.

Layout (see docs/mdb.md for evidence per field):
    N records of 128 bytes, then one all-zero record (the loader stops at the first record
    whose code byte is 0), then the string table. Each record's two u32 string offsets
    (+0x78 title, +0x7c display title) count from the start of the string table,
    i.e. from (N + 1) * 128. The stock file has N = 249, so the table starts at 32000.

The string table starts with one empty string (offset 0, used by the system records).
Strings are unique (a title shared by two fields or records is stored once).

Round-trip: `parse(data).build() == data` for the shipped file. The builder keeps the
original string order and appends new strings at the end, so unedited files stay
byte-identical.

Usage:
    python tools/disc/mdb.py test  [mdb.bin]      round-trip + add/remove self-test
    python tools/disc/mdb.py dump  [mdb.bin]      one line per record
    python tools/disc/mdb.py json  [mdb.bin]      JSON dump of all records
"""
import json
import struct
import sys
from dataclasses import dataclass, field, asdict

RECORD = 0x80
ENCODING = "latin-1"           # titles are ASCII plus \r (line break) and \t (line break before a "(...)" subtitle)

# Record kinds (+0x06). The loader indexes only kind 5 records by song id.
KIND_SONG = 5
KIND_HIDDEN = 6                # skipped by song wheel/random/attract lists (no stock record uses it)
# System records (non-song BGM): (kind, id) -> code, looked up by FUN_800a88f8(kind, id).
SYSTEM_KINDS = {0: "screen BGM (scal)", 2: "song select BGM (sele/selc)", 3: "instructions (inst)",
                4: "name entry / ranking / staff (name rank stae staf)"}

# Flags (+0x24, u32 little-endian). Bits tested by the game code.
F_DISABLED = 0x00000001        # song does not exist for the game (FUN_800a8fc0 returns false)
F_NO_RANDOM = 0x00000002       # not picked by random / course / attract lists; RANDOM itself has it
F_BIT2 = 0x00000004            # set on every song; no code test found
F_BIT3 = 0x00000008            # set on every song except RANDOM; no code test found
F_LONG = 0x00000010            # long version: costs 2 stages outside event mode
F_EXTRA = 0x00000020           # Extra Stage song (forced on extra stage 1)
F_ENCORE = 0x00000040          # Encore / One More Extra Stage song (forced on extra stage 2)
F_EXTRA_OPEN = 0x00000080      # boss song also selectable in normal stages without the stage-28 unlock
F_SURVIVOR_A = 0x20000000      # hidden until unlock stage 29 (bit 0x10000000) unless special condition
F_CHALLENGE_LOCK = 0x40000000  # song (and its Challenge chart) locked until unlock stage 29
F_SURVIVOR_B = 0x80000000      # locked until stage 29, or until stage counter condition
F_SERIES_MASK = 0x1fffff00     # bits 8..28: origin bitmask; FUN_800a9050 turns it into a title colour class

SERIES_BITS = {                # bit -> version folder; names from the folder labels seen in MAME (docs/mixes-newer.md)
    0x00000100: "new in EXTREME",
    0x00000200: "1stMIX", 0x00000400: "2ndMIX", 0x00000800: "3rdMIX", 0x00001000: "4thMIX",
    0x00002000: "5thMIX", 0x00004000: "MAX", 0x00008000: "MAX2",
    0x00010000: "DDR EXTREME",                       # 1998, bag, GRADUATION, LA COPA DE LA VIDA
    0x00020000: "DDR Solo",                          # CELEBRATE NITE, DROP OUT, HYSTERIA
    0x00040000: "DDR Club Version",                  # 20,November, 5.1.1., Dr.LOVE, R3
    0x00080000: "home DDR",                          # label 家庭用 DDR: CUTIE CHASER, Do It Right, Groove
    0x00100000: "beatmania",                         # 321STARS, air, HYSTERIA 2001
    0x00200000: "beatmania IIDX",                    # .59, A, ABSOLUTE, era
    0x00400000: "beatmania III",                     # TwinBee, feeling of love
    0x00800000: "pop'n music",                       # DAIKENKAI, White Lovers
    0x01000000: "GuitarFreaks/drummania",            # Across the nightmare, MIKENEKO ROCK
    0x02000000: "Dance Maniax",                      # JANEJANA, MATSURI JAPAN
    0x04000000: "Keyboardmania",                     # Frozen Ray, Pink Rose
    0x08000000: "ParaParaParadise",                  # HOLD ON ME
    0x10000000: "MAMBO A GO GO",                     # Gamelan de Couple, LA BAMBA
}

STYLES = ("single", "double")
RATING_SLOTS = ("basic", "difficult", "expert", "challenge")   # nibbles 0..3 of the rating word
RADAR = ("voltage", "stream", "air", "chaos", "freeze")        # +0x28 + 0x10*radar; names derived from data

# Limits found in the program (see docs/mdb.md).
MAX_RECORDS = 399              # FUN_800a78cc stops counting after 400; keep one spare
MAX_SONG_ID = 248              # id -> record table has 0xf9 entries (ids 0..248); songs use 1..248
MAX_SAVE_INDEX = 248           # +0x16 is iterated 0..0xf8 by the card/edit code
MAX_FILE_SIZE = 0xC800         # buffer 0x801b2f58..0x801bf758 (path prefix lives right after)

# With tools/patch/idcap.py applied (build --songcap N) the limits grow; configure() sets them.
SONGCAP = None                 # None: stock program
ID_HOLE = range(0xF9, 0x119)   # with idcap: ids the library never assigns (old wheel sentinels)
CARD_SAVE_INDEX = 248          # save_index 0..248: card slots; songs past them get >= 0x100,
EXTRA_SAVE_INDEX = 0x100       # ... which play counts / edit data skip (guarded < 0x100)
SHARED_EXTRA_SAVE = False      # MAX2 with max2_idcap: songs past the card share save_index 0xffff
CAP_STYLE = "extreme"          # which program patch build --songcap applies (set_layout)
_STOCK_LIMITS = (MAX_RECORDS, MAX_SONG_ID, MAX_SAVE_INDEX, MAX_FILE_SIZE)

# Record layout. Extreme: 128-byte records, radar 5 x 2 styles x 4 slots, titles at +0x78.
# Older mixes differ (tools/mixes/profile.py calls set_layout); MAX2: 108 bytes, 3 slots, +0x64.
RADAR_SLOTS_N = 4
TITLE_OFF = 0x78
EXTRA_IDS = range(0)           # ids of records outside the wheel (MAX2: Nonstop/Oni versions, save_index 0xffff)
# Short layouts (5thMIX 48 bytes, 4thMIX PLUS 44): no radar, fields elsewhere. FIELDS maps a Record
# attribute to (offset, struct format); bytes not in the map are kept from the parsed record
# (Record.raw), or from the template record for a new song. None = the 108/128-byte layouts.
FIELDS = None
SHORT_LAYOUTS = {
    48: {"kind": (6, "B"), "icon": (7, "B"), "id": (8, "H"), "rating_single": (0x10, "I"),
         "rating_double": (0x14, "I"), "flags": (0x18, "I"), "unk_1c": (0x1c, "I"),
         "bpm_min": (0x20, "H"), "bpm_max": (0x22, "H"), "series_id": (0x24, "H"),
         "save_index": (0x26, "H"), "title": (0x28, "S"), "title_alt": (0x2c, "S")},
    44: {"kind": (6, "B"), "icon": (7, "B"), "id": (8, "H"), "rating_single": (0x10, "I"),
         "rating_double": (0x14, "I"), "rating_couple": (0x18, "I"), "flags": (0x1c, "I"),
         "unk_1c": (0x20, "I"), "title": (0x24, "S"), "title_alt": (0x28, "S")},
    # DDRMAX 6thMIX: no foot ratings at all (the game shows only the groove radar); radar 5 x 2 x 3
    # u16 at 0x20 ("R": radar block), titles at 0x5c (docs/mix-max.md).
    100: {"kind": (6, "B"), "icon": (7, "B"), "id": (8, "H"), "unk_0a": (0x0a, "H"),
          "bpm_min": (0x10, "H"), "bpm_max": (0x12, "H"), "series_id": (0x14, "H"),
          "save_index": (0x16, "H"), "unlock_stage": (0x18, "H"), "flags": (0x1c, "I"),
          "radar": (0x20, "R"), "title": (0x5c, "S"), "title_alt": (0x60, "S")},
}
RADAR_N_SHORT = 3                      # radar slots per style in a short layout's "R" block
_STOCK_EXTRA_IDS = range(0)


def set_layout(record=0x80, radar_slots=4, rating_slots=None, limits=None, extra_ids=range(0),
               cap_style="extreme"):
    """Use another mix's record layout and stock limits (defaults: Extreme)."""
    global RECORD, RADAR_SLOTS_N, TITLE_OFF, RATING_SLOTS, _STOCK_LIMITS, CARD_SAVE_INDEX, EXTRA_IDS, FIELDS
    global _STOCK_EXTRA_IDS, CAP_STYLE
    RECORD, RADAR_SLOTS_N, EXTRA_IDS, _STOCK_EXTRA_IDS = record, radar_slots, extra_ids, extra_ids
    FIELDS = SHORT_LAYOUTS.get(record)          # 48/44 (no radar) and 100 (MAX); None for 108/128
    CAP_STYLE = cap_style
    TITLE_OFF = 0x28 + 5 * 2 * 2 * radar_slots
    if FIELDS is None and TITLE_OFF + 8 != record:
        raise ValueError(f"record {record} doesn't fit {radar_slots} radar slots")
    RATING_SLOTS = tuple(rating_slots or ("basic", "difficult", "expert", "challenge"))
    if limits:
        _STOCK_LIMITS = tuple(limits)
        CARD_SAVE_INDEX = limits[2]
    configure(SONGCAP)


def configure(songcap=None):
    """Set the limits for a program patched by idcap.py (Extreme) or max2_idcap.py (MAX2) for
    `songcap` songs (None: stock)."""
    global SONGCAP, MAX_RECORDS, MAX_SONG_ID, MAX_SAVE_INDEX, MAX_FILE_SIZE, EXTRA_IDS, \
        EXTRA_SAVE_INDEX, SHARED_EXTRA_SAVE
    SONGCAP = songcap
    EXTRA_IDS, EXTRA_SAVE_INDEX, SHARED_EXTRA_SAVE = _STOCK_EXTRA_IDS, 0x100, False
    if songcap is None:
        MAX_RECORDS, MAX_SONG_ID, MAX_SAVE_INDEX, MAX_FILE_SIZE = _STOCK_LIMITS
        return
    if CAP_STYLE == "max2":
        # max2_idcap: ids 1..songcap on the wheel, the Nonstop/Oni-only records move to
        # songcap+1.. (renumber_extras); the mdb buffer and record count stay stock. Card slots
        # stay 0..119: songs past them share save_index 0xffff, like the Nonstop/Oni records.
        MAX_RECORDS, _, _, MAX_FILE_SIZE = _STOCK_LIMITS
        MAX_SONG_ID, MAX_SAVE_INDEX = songcap, 0xFFFF
        EXTRA_IDS = range(songcap + 1, 0x100)
        EXTRA_SAVE_INDEX, SHARED_EXTRA_SAVE = 0xFFFF, True
        return
    nid = max(songcap, 248) + 33                    # idcap.songs_to_nid
    MAX_SONG_ID = nid - 1
    MAX_SAVE_INDEX = 0x7FFF
    MAX_FILE_SIZE = 0x80228000 - 0x80210400         # idcap.MDB..MDB_END
    MAX_RECORDS = MAX_FILE_SIZE // RECORD - 1


def renumber_extras(m):
    """MAX2 with max2_idcap: move the Nonstop/Oni-only records (stock ids 120..) above the cap,
    to SONGCAP+1.. in their stock order, so the wheel's id range is free for songs."""
    if CAP_STYLE != "max2" or SONGCAP is None:
        return
    extra = sorted((r for r in m.songs() if r.id in _STOCK_EXTRA_IDS), key=lambda r: r.id)
    for k, r in enumerate(extra):
        r.id = SONGCAP + 1 + k
    if extra and extra[-1].id >= 199:
        raise ValueError(f"Nonstop/Oni-only ids reach {extra[-1].id} (ROULETTE is 199)")


def song_ids():
    """Ids a song may use under the current limits, in allocation order."""
    if SONGCAP is None:
        return range(1, MAX_SONG_ID + 1)
    return [i for i in range(1, MAX_SONG_ID + 1) if i not in ID_HOLE]


@dataclass
class Record:
    code: str                  # +0x00: 4 letters + optional digit; also the folder data/mdb/<code>/
    kind: int = KIND_SONG      # +0x06
    icon: int = 0              # +0x07: 64x40 cell index in a 5-column icon atlas; 26..29 = licensed
    id: int = 0                # +0x08: song id (1..248), index of the game's id->record table
    unk_0a: int = 0            # +0x0a: "new"-sort order (signed; higher first, flag 0x100 songs only; docs/mdb.md)
    mp3_full: int = 0          # +0x0c: filled at load (mp3_tab index of M?? track); 0 in the file
    mp3_preview: int = 0       # +0x0e: filled at load (S?? preview); 0 in the file
    bpm_min: int = 0           # +0x10: display BPM low  (999/999 shows "???")
    bpm_max: int = 0           # +0x12: display BPM high
    series_id: int = 0xFFFF    # +0x14: series-wide song number, stored in card/edit data
    save_index: int = 0        # +0x16: unique 0..248 slot for card scores / edit data
    unlock_stage: int = 0      # +0x18: 0 = always; n = locked until unlock bit (n-1) is set
    pad_1a: int = 0            # +0x1a
    rating_single: int = 0     # +0x1c: nibbles basic, difficult, expert, challenge (feet 1..10)
    rating_double: int = 0     # +0x20
    flags: int = 0             # +0x24
    radar: list = field(default_factory=lambda: [[[0] * 4 for _ in STYLES] for _ in RADAR])
    title: str = ""            # +0x78 -> string
    title_alt: str = ""        # +0x7c -> string (line-broken form)
    # short layouts only (FIELDS): the 4thMIX couple rating word, an unknown word, the raw record
    rating_couple: int = 0
    unk_1c: int = 0
    raw: bytes = field(default=None, repr=False, compare=False)

    # ---- convenience
    def rating(self, style, slot):
        word = self.rating_single if style == "single" else self.rating_double
        return word >> (4 * RATING_SLOTS.index(slot)) & 0xF

    def set_rating(self, style, slot, feet):
        sh = 4 * RATING_SLOTS.index(slot)
        attr = "rating_single" if style == "single" else "rating_double"
        setattr(self, attr, getattr(self, attr) & ~(0xF << sh) | (feet & 0xF) << sh)

    def series(self):
        return [n for b, n in SERIES_BITS.items() if self.flags & b]

    @property
    def is_song(self):
        return self.kind == KIND_SONG


def _cstr(table: bytes, off: int) -> str:
    return table[off:table.index(b"\0", off)].decode(ENCODING)


def _parse_short(r: bytes, table: bytes) -> Record:
    x = Record(r[:6].split(b"\0")[0].decode("ascii"), raw=bytes(r))
    for name, (off, fmt) in FIELDS.items():
        if fmt == "R":
            n = RADAR_N_SHORT
            x.radar = [[list(struct.unpack_from(f"<{n}H", r, off + 4 * n * k + 2 * n * s)) + [0] * (4 - n)
                        for s in range(2)] for k in range(5)]
            continue
        v = struct.unpack_from("<I" if fmt == "S" else "<" + fmt, r, off)[0]
        setattr(x, name, _cstr(table, v) if fmt == "S" else v)
    return x


def _build_short(x: Record, offsets: dict) -> bytes:
    out = bytearray(x.raw if x.raw is not None else bytes(RECORD))
    out[:6] = b"\0" * 6
    code = x.code.encode("ascii")
    out[:len(code)] = code
    for name, (off, fmt) in FIELDS.items():
        if fmt == "R":
            n = RADAR_N_SHORT
            for k in range(5):
                for s in range(2):
                    struct.pack_into(f"<{n}H", out, off + 4 * n * k + 2 * n * s, *x.radar[k][s][:n])
            continue
        v = getattr(x, name)
        struct.pack_into("<I" if fmt == "S" else "<" + fmt, out, off, offsets[v] if fmt == "S" else v)
    return bytes(out)


def parse_record(r: bytes, table: bytes) -> Record:
    if FIELDS is not None:
        return _parse_short(r, table)
    code = r[:6].split(b"\0")[0].decode("ascii")
    kind, icon, sid, u0a, m_full, m_prev, bmin, bmax, ser, sav, stage, p1a, rs, rd, fl = \
        struct.unpack_from("<BBHHHHHHHHHHIII", r, 6)
    n = RADAR_SLOTS_N
    radar = [[list(struct.unpack_from(f"<{n}H", r, 0x28 + 4 * n * k + 2 * n * s)) + [0] * (4 - n)
              for s in range(2)] for k in range(5)]
    t, t2 = struct.unpack_from("<II", r, TITLE_OFF)
    return Record(code, kind, icon, sid, u0a, m_full, m_prev, bmin, bmax, ser, sav, stage, p1a,
                  rs, rd, fl, radar, _cstr(table, t), _cstr(table, t2))


def build_record(x: Record, offsets: dict) -> bytes:
    code = x.code.encode("ascii")
    if not 1 <= len(code) <= 5:
        raise ValueError(f"song code {x.code!r}: 1..5 ASCII chars")
    if FIELDS is not None:
        return _build_short(x, offsets)
    out = bytearray(RECORD)
    out[:len(code)] = code
    struct.pack_into("<BBHHHHHHHHHHIII", out, 6, x.kind, x.icon, x.id, x.unk_0a, x.mp3_full,
                     x.mp3_preview, x.bpm_min, x.bpm_max, x.series_id, x.save_index,
                     x.unlock_stage, x.pad_1a, x.rating_single, x.rating_double, x.flags)
    n = RADAR_SLOTS_N
    for k in range(5):
        for s in range(2):
            struct.pack_into(f"<{n}H", out, 0x28 + 4 * n * k + 2 * n * s, *x.radar[k][s][:n])
    struct.pack_into("<II", out, TITLE_OFF, offsets[x.title], offsets[x.title_alt])
    return bytes(out)


@dataclass
class Mdb:
    records: list
    string_order: list = field(default_factory=list)   # table order of the source file

    # ---- I/O
    @classmethod
    def parse(cls, data: bytes) -> "Mdb":
        n = 0
        while n * RECORD < len(data) and data[n * RECORD] != 0:
            n += 1
        base = (n + 1) * RECORD
        table = data[base:]
        recs = [parse_record(data[i * RECORD:(i + 1) * RECORD], table) for i in range(n)]
        order = [s.decode(ENCODING) for s in table.split(b"\0")[:-1]]
        return cls(recs, order)

    def build(self) -> bytes:
        used = {s for r in self.records for s in (r.title, r.title_alt)} | {""}
        order = [s for s in self.string_order if s in used]
        seen = set(order)
        for r in self.records:
            for s in (r.title, r.title_alt):
                if s not in seen:
                    seen.add(s)
                    order.append(s)
        if "" in order:                     # the empty string always sits at offset 0
            order.remove("")
        order.insert(0, "")
        offsets, table, o = {}, bytearray(), 0
        for s in order:
            b = s.encode(ENCODING)
            if b"\0" in b:
                raise ValueError(f"NUL in string {s!r}")
            offsets[s] = o
            table += b + b"\0"
            o += len(b) + 1
        body = b"".join(build_record(r, offsets) for r in self.records)
        return body + bytes(RECORD) + bytes(table)

    # ---- queries
    def songs(self):
        return [r for r in self.records if r.is_song]

    def find(self, code):
        for r in self.records:
            if r.code == code:
                return r
        return None

    # ---- editing
    def free_id(self):
        used = {r.id for r in self.songs()}
        free = next((i for i in song_ids() if i not in used), None)
        if free is None:
            raise ValueError(f"no free song id (the program allows {len(song_ids())} songs; "
                             "build --songcap raises it)")
        return free

    def free_save_index(self):
        used = {r.save_index for r in self.songs()}
        free = next((i for i in range(0, CARD_SAVE_INDEX + 1) if i not in used), None)
        if free is None and SHARED_EXTRA_SAVE:
            free = EXTRA_SAVE_INDEX
        if free is None and SONGCAP is not None:     # past the card: scores/edits not saved
            free = next(i for i in range(EXTRA_SAVE_INDEX, MAX_SAVE_INDEX + 1) if i not in used)
        if free is None:
            raise ValueError("no free save_index")
        return free

    def free_series_id(self, start=1000):
        used = {r.series_id for r in self.songs()}
        return next(i for i in range(start, 0xFFFF) if i not in used)

    def add(self, rec: Record, position=None):
        """Insert a song record. Missing id / save_index / series_id (0 or 0xFFFF) are allocated.
        Songs go before the system records by default (the stock order)."""
        if self.find(rec.code):
            raise ValueError(f"code {rec.code!r} already in mdb")
        if rec.is_song:
            if not rec.id:
                rec.id = self.free_id()
            if rec.save_index in (None, -1) or (any(
                    r.save_index == rec.save_index for r in self.songs())
                    and not (SHARED_EXTRA_SAVE and rec.save_index == EXTRA_SAVE_INDEX)):
                rec.save_index = self.free_save_index()
            if rec.series_id in (0, 0xFFFF):
                rec.series_id = self.free_series_id()
        if position is None:
            position = next((i for i, r in enumerate(self.records) if not r.is_song), len(self.records))
        self.records.insert(position, rec)
        return rec

    def remove(self, code):
        rec = self.find(code)
        if rec is None:
            raise KeyError(code)
        self.records.remove(rec)
        return rec

    def unlock_all(self):
        """Data-side 'everything open': clear unlock stages and the boss/survivor lock bits.
        Extra/Encore songs keep F_EXTRA/F_ENCORE but get F_EXTRA_OPEN so they are also
        selectable in normal stages. (The PRO/Clarity program already forces every unlock
        bit on at boot; see docs/mdb.md.)"""
        for r in self.songs():
            r.unlock_stage = 0
            r.flags &= ~(F_SURVIVOR_A | F_CHALLENGE_LOCK | F_SURVIVOR_B)
            if r.flags & (F_EXTRA | F_ENCORE):
                r.flags |= F_EXTRA_OPEN

    def validate(self):
        """Return a list of problems against the limits the program imposes."""
        errs = []
        if len(self.records) > MAX_RECORDS:
            errs.append(f"{len(self.records)} records > {MAX_RECORDS}")
        songs = [r for r in self.songs() if r.id not in EXTRA_IDS]
        ids, hint = set(song_ids()), "" if SONGCAP else " (build --songcap raises the limit)"
        if len(songs) > len(ids):
            errs.append(f"{len(songs)} songs > {len(ids)}{hint}")
        save_ok = lambda v: 0 <= v <= CARD_SAVE_INDEX or (SONGCAP is not None and EXTRA_SAVE_INDEX <= v <= MAX_SAVE_INDEX)
        for name, key, ok, rng in (("id", "id", lambda v: v in ids,
                                    f"1..{min(MAX_SONG_ID, 248)}" + (f", {ID_HOLE.stop}..{MAX_SONG_ID}" if SONGCAP else "")),
                                   ("save_index", "save_index", save_ok,
                                    f"0..{CARD_SAVE_INDEX}" + (f", {EXTRA_SAVE_INDEX}.." if SONGCAP else ""))):
            if FIELDS is not None and key not in FIELDS:     # 4thMIX PLUS records have no save index
                continue
            vals = [getattr(r, key) for r in songs
                    if not (key == "save_index" and SHARED_EXTRA_SAVE and r.save_index == EXTRA_SAVE_INDEX)]
            if len(set(vals)) != len(vals):
                errs.append(f"duplicate {name}")
            bad = [r.code for r in songs if not ok(getattr(r, key))]
            if bad:
                errs.append(f"{name} out of range {rng}{hint}: {bad[:8]}{' ...' if len(bad) > 8 else ''}")
        ser = [r.series_id for r in songs]
        if (FIELDS is None or "series_id" in FIELDS) and len(set(ser)) != len(ser):
            errs.append("duplicate series_id")
        codes = [r.code for r in self.records]
        if len(set(codes)) != len(codes):
            errs.append("duplicate code")
        for r in self.records:
            c = r.code
            if not (len(c) in (4, 5) and c[:4].isalnum() and (len(c) == 4 or c[4].isdigit())):
                errs.append(f"code {c!r}: the matcher compares 4 chars + optional digit")
        size = len(self.build())
        if size > MAX_FILE_SIZE:
            errs.append(f"mdb.bin {size} bytes > {MAX_FILE_SIZE} buffer")
        return errs


def parse(data: bytes) -> Mdb:
    return Mdb.parse(data)


# ---------------------------------------------------------------- audio name link
def _audio_char(c: int) -> int:
    """FUN_800a91e4."""
    if 0x30 <= c <= 0x39:
        return (c - 0x30) * 2 + 0x41
    u = c - 0x41
    if 0 <= u < 26:
        if u < 10:
            return u * 2 + 0x42
        if u < 20:
            return c - 0x1B
    return c


def audio_key(code: str) -> str:
    """The 5-char suffix the game derives from a song code (FUN_800a7714) to find its audio:
    mp3_tab names 'M??<key>' (full), 'S??<key>' (preview), 'E??<key>' (system), where ?? are
    any two characters (the matcher skips them). Verified for all 249 stock records."""
    s = [c - 0x20 if 0x61 <= c <= 0x7A else c for c in code.encode("ascii")]
    total = sum(s)
    while len(s) < 5:
        s.append(total % 26 + 0x41)
    n = len(s)
    s = [s[-1]] + s[:-1]
    s[n - 2], s[1] = s[1], s[n - 2]
    return bytes(_audio_char(c) for c in s).decode("ascii")


# ---------------------------------------------------------------- CLI / self-test
def _default_path():
    import os
    here = os.path.dirname(os.path.abspath(__file__))
    src = os.environ.get("DDRSHINE_SOURCE") or os.path.join(here, "..", "..", "Source")
    return os.path.join(src, "workspace", "files", "data", "mdb", "mdb.bin")


def _selftest(path):
    data = open(path, "rb").read()
    m = parse(data)
    out = m.build()
    assert out == data, "round-trip differs"
    print(f"round-trip OK: {len(m.records)} records ({len(m.songs())} songs), {len(data)} bytes")
    assert not m.validate(), m.validate()

    # remove + re-add the same song: must give the original bytes back
    i = next(i for i, r in enumerate(m.records) if r.code == "radu")
    r = m.remove("radu")
    smaller = m.build()
    assert len(smaller) < len(data) and parse(smaller).find("radu") is None
    m.add(r, position=i)
    assert m.build() == data, "remove/add round-trip differs"
    print("remove/add round-trip OK")

    # add a new song with a new title
    m2 = parse(data)
    new = Record(code="ddrs", icon=3, bpm_min=150, bpm_max=150, title="DDRShine Test",
                 title_alt="DDRShine\rTest", flags=0x0000010C, rating_single=0x00000753,
                 rating_double=0x00000753, unk_0a=75)
    m2.add(new)
    blob = m2.build()
    back = parse(blob)
    got = back.find("ddrs")
    assert got and got.title == "DDRShine Test" and got.title_alt == "DDRShine\rTest"
    assert got.id == 242 and back.find("radu").title == "GRADUATION"
    assert not back.validate(), back.validate()
    assert back.build() == blob
    print(f"add OK: new id {got.id}, save_index {got.save_index}, series_id {got.series_id}, "
          f"{len(blob)} bytes (limit {MAX_FILE_SIZE})")

    # audio key link
    assert audio_key("teng") == "63J9N"   # preview S6363J9N
    print("audio_key('radu') =", audio_key("radu"))


def main(argv):
    cmd = argv[1] if len(argv) > 1 else "test"
    path = argv[2] if len(argv) > 2 else _default_path()
    if cmd == "test":
        _selftest(path)
    elif cmd == "dump":
        m = parse(open(path, "rb").read())
        for r in m.records:
            rs = " ".join(f"{r.rating('single', s)}" for s in RATING_SLOTS)
            rd = " ".join(f"{r.rating('double', s)}" for s in RATING_SLOTS)
            print(f"{r.code:6} k{r.kind} id{r.id:3} icon{r.icon:3} bpm {r.bpm_min}-{r.bpm_max} "
                  f"ser{r.series_id:4} sav{r.save_index:3} stage{r.unlock_stage:2} "
                  f"flags {r.flags:08x} S[{rs}] D[{rd}] {r.title!r}")
    elif cmd == "json":
        m = parse(open(path, "rb").read())
        print(json.dumps([{k: v for k, v in asdict(r).items() if k != "raw"} for r in m.records], indent=1))
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv)
