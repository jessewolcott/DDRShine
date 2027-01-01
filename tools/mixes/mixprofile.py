"""Build profiles: what the builder needs to know to work on one mix.

A workspace records its mix in manifest.json ("mix"; missing = extreme). Every command calls
activate() once with the workspace's profile, which sets the module-level settings the disc
tools read (file key, song-record layout, limits). Extreme's values are the defaults those
modules already have, so activate(PROFILES["extreme"]) changes nothing.

Facts for MAX2 come from docs/mix-max2.md (MAME RAM dumps and the program at 7G 0x80000).
"""
import os
from dataclasses import dataclass, field

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
SOURCE = os.environ.get("DDRSHINE_SOURCE") or os.path.join(REPO, "Source")
CD = os.path.join(SOURCE, "clarity-with-stage2-cd.iso")
DVD = os.path.join(SOURCE, "clarity-with-stage2-dvd.iso")


@dataclass(frozen=True)
class Profile:
    id: str
    name: str
    disc: str                      # default disc image
    onboard: str                   # IN/<onboard>: 16 MB onboard flash image (also the workspace/build file name)
    card: str                      # IN/<card>: 32 MB PC card image
    key: int                       # flash-file XOR key (ddrfs.crypt)
    record: int                    # bytes per mdb.bin record
    radar_slots: int               # difficulty slots per style in the record's radar block
    rating_slots: tuple            # slots the game shows (rating nibbles in order)
    tick_rate: int                 # all.csq tempo chunk ticks per second
    chart_slots: tuple             # difficulties an imported chart may keep, in the mix's names
    audio_dir: str                 # CD folder of the encrypted MP3s
    movie_dir: str                 # CD folder of the background movies
    menu_presses: int              # SuperDisc installer: menu-right presses to reach the mix
    clarity: bool                  # Extreme (Clarity) program: record-141 write, unlock hook, idcap apply
    template: str                  # stock song whose record fields new songs copy
    new_flags: int                 # flags OR-ed into new songs (colour class)
    max_records: int               # loader record limit (keep one spare)
    max_song_id: int               # highest song id the wheel takes
    max_save_index: int
    max_file_size: int             # mdb.bin buffer
    mp3_cap: int                   # mp3_tab entries the loader copies (incl. terminator)
    max_chart_size: int            # all.csq: keep new charts within this (largest stock chart)
    nav: dict = field(default_factory=dict)   # MAME navigation (tools/mame/lua/navigate.lua env)
    extra_ids: range = range(0)    # record ids outside the wheel (not allocated, not counted)
    empty_charts: tuple = ()       # slots every stock chart file carries as empty placeholders
    # per-song flash files: (name pattern, art key, (width, height, bpp), file flags). Art keys are the
    # images the importer renders (smimport.ART_KEYS): th 256x80 banner, ta 128x40 small banner,
    # nm 192x32 title, bk 320x240 background, wh 192x55 (4thMIX song-wheel banner).
    song_files: tuple = (("all.csq", None, None, 1), ("{c}_th.tim", "th", (256, 80, 8), 0),
                         ("{c}_ta.tim", "ta", (128, 40, 8), 0), ("{c}_nm.tim", "nm", (192, 32, 4), 0),
                         ("{c}_bk.cmt", "bk", (320, 240, 8), 1))
    couple_battle: bool = False    # every stock chart file has couple + battle charts: synthesize them
    program: int = 0x80000         # onboard offset of the program image (loads at 0x80010000)
    # record flag bit for a long version (costs two stages outside event mode); 0 = the engine
    # has no such bit. Found at each engine's stage-cost check, docs/mdb.md "Long versions".
    long_flag: int = 0
    # flash file-table entries the stock program keeps in RAM (docs/file-table.md): EXTREME's loader
    # reads 16 sectors and counts up to 0x800, the build allows 2,047 (3,071 with filetable.py). MAX2,
    # MAX, 5thMIX and 4thMIX PLUS read 8 sectors (16 KB) into RAM and count up to 0x400: files past
    # the 1,024th hash are not found and the reader runs through RAM (docs/mix-max2.md).
    file_table: int = 0x7FF

    @property
    def title_off(self):           # title, title_alt pointers follow the radar block
        return 0x28 + 5 * 2 * 2 * self.radar_slots

    def file_names(self, code):
        return [f.format(c=code) for f, *_ in self.song_files]

    def art_spec(self):
        """smcheck --art: the per-song images this mix stores."""
        return ",".join(f"{f[len('{c}'):]}={w}x{h}x{bpp}" for f, art, (w, h, bpp), _ in
                        (x for x in self.song_files if x[1]))


# The scene variable (u16, DDRS_STATE_ADDR per mix) shares its values across the engines found so far
# (MAME RAM dumps, docs/testing.md): 0x1e title, 0x1c caution, 9 Select Style, 0xd Select Difficulty,
# 0xc Select Music, 3 how-to-play demo, 1 stage intro, 4 the stage, 5 CLEARED/FAILED, 6 Result.
SCENES = dict(DDRS_STATE_BITS="16", DDRS_STATES="c=select,4=play,5=stageend,6=result")

PROFILES = {
    "extreme": Profile(
        id="extreme", long_flag=0x10, name="DDR EXTREME (Clarity)", disc=CD, onboard="8GP", card="8C", key=153,
        record=128, radar_slots=4, rating_slots=("basic", "difficult", "expert", "challenge"),
        tick_rate=150, chart_slots=("beginner", "basic", "difficult", "expert", "challenge"),
        audio_dir="DAT", movie_dir="MOV", menu_presses=1, clarity=True, template="radu",
        new_flags=0x100, max_records=399, max_song_id=248, max_save_index=248, max_file_size=0xC800,
        mp3_cap=500, max_chart_size=0,
        # highlighted song u32 (0xffffffff outside Select Music); scene u16 at 0x800f0028 (SCENES).
        # LIGHT is poked on Select Difficulty: BEGINNER's wheel has only its 84 beginner songs.
        nav=dict(DDRS_SELECTED_ADDR="800ebf44", DDRS_SELECTED_BITS="32", DDRS_COIN_AT="110",
                 DDRS_START_EVERY="3", DDRS_WAIT_SELECT="1", DDRS_RIGHT_UNTIL="400", DDRS_RIGHT_EVERY="0.3",
                 DDRS_STATE_ADDR="800f0028", DDRS_SCENE_POKE="d:800f00b0=1", **SCENES)),
    "max2": Profile(
        id="max2", long_flag=0x20, name="DDRMAX2 7thMIX", disc=DVD, onboard="7G", card="7C", key=67,
        record=108, radar_slots=3, rating_slots=("basic", "difficult", "expert"),
        tick_rate=75, chart_slots=("basic", "difficult", "expert"),
        audio_dir="7TH/D", movie_dir="7TH", menu_presses=8, clarity=False, template="amin",
        new_flags=0, max_records=255, max_song_id=119, max_save_index=119, max_file_size=0x6C00,
        mp3_cap=320, max_chart_size=20416, extra_ids=range(120, 0x100), empty_charts=("challenge",), file_table=0x400,
        # Song select is open once the highlighted id (u16) leaves 0xffff; ROULETTE is 199.
        nav=dict(DDRS_SELECTED_ADDR="800e68f6", DDRS_SELECTED_BITS="16", DDRS_COIN_AT="110",
                 DDRS_START_EVERY="3", DDRS_WAIT_SELECT="1", DDRS_RIGHT_EVERY="0.3",
                 DDRS_RIGHT_UNTIL="400", DDRS_STATE_ADDR="800e68d8", **SCENES)),
    # DDRMAX 6thMIX: Extreme's per-song files and TIM art, MAX2's 75 Hz charts, 100-byte records with no
    # foot ratings (mdb.SHORT_LAYOUTS[100]). Song ids 1..119: the program bounds ids at 0x78 like MAX2;
    # save slots 0..119 too (the card loops at 0x80070e88.. bound at 0x78, as MAX2). docs/mix-max.md.
    "max": Profile(
        id="max", long_flag=0x20, name="DDRMAX 6thMIX", disc=DVD, onboard="6G", card="6C", key=58,
        record=100, radar_slots=3, rating_slots=("basic", "difficult", "expert"),
        tick_rate=75, chart_slots=("basic", "difficult", "expert"),
        audio_dir="6TH/D", movie_dir="6TH", menu_presses=9, clarity=False, template="lovi",
        new_flags=0x40000, max_records=255, max_song_id=119, max_save_index=119, max_file_size=0x6400,
        mp3_cap=320, max_chart_size=15532, file_table=0x400,
        nav=dict(DDRS_SELECTED_ADDR="800d4754", DDRS_SELECTED_BITS="16", DDRS_COIN_AT="110",
                 DDRS_START_EVERY="3", DDRS_WAIT_SELECT="1", DDRS_RIGHT_EVERY="0.3",
                 DDRS_RIGHT_UNTIL="400", DDRS_STATE_ADDR="800d9758", **SCENES)),
    # 5thMIX and 4thMIX PLUS: short records without radar (mdb.SHORT_LAYOUTS), program at 0x60000,
    # per-song art as LZ-compressed TIMs (.cmt). See docs/mix-5th.md and docs/mix-4thplus.md.
    "5th": Profile(
        id="5th", long_flag=0x1000, name="DDR 5thMIX", disc=DVD, onboard="5G", card="5C", key=58,
        record=48, radar_slots=0, rating_slots=("basic", "difficult", "expert"),
        tick_rate=75, chart_slots=("basic", "difficult", "expert"),
        audio_dir="5TH", movie_dir="5TH", menu_presses=10, clarity=False, template="abso",
        new_flags=0, max_records=129, max_song_id=122, max_save_index=122, max_file_size=0x2FA0,
        mp3_cap=252, max_chart_size=25860, program=0x60000, file_table=0x400,
        song_files=(("all.csq", None, None, 1), ("{c}_ta.cmt", "ta", (128, 40, 8), 1),
                    ("{c}_nm.cmt", "nm", (192, 32, 4), 1), ("{c}_bk.cmt", "bk", (320, 240, 8), 1)),
        # highlighted song: u16, 0xffff outside song select (MAME RAM dumps; docs/mix-5th.md)
        nav=dict(DDRS_SELECTED_ADDR="800d8ca0", DDRS_SELECTED_BITS="16",
                 DDRS_COIN_AT="110", DDRS_START_EVERY="3", DDRS_WAIT_SELECT="1",
                 DDRS_RIGHT_EVERY="0.3", DDRS_RIGHT_UNTIL="400", DDRS_STATE_ADDR="800d8c88", **SCENES)),
    "4thplus": Profile(
        id="4thplus", name="DDR 4thMIX PLUS", disc=DVD, onboard="4PG", card="4PC", key=0,
        record=44, radar_slots=0, rating_slots=("basic", "difficult", "expert"),
        tick_rate=75, chart_slots=("basic", "difficult", "expert"),
        audio_dir="4PL", movie_dir="4PL", menu_presses=11, clarity=False, template="afro",
        new_flags=0, max_records=159, max_song_id=150, max_save_index=150, max_file_size=0x2C00,
        mp3_cap=308, max_chart_size=22884, program=0x60000, couple_battle=True, file_table=0x400,
        song_files=(("all.csq", None, None, 1), ("{c}_ta.cmt", "wh", (192, 55, 8), 1),
                    ("{c}_bk.cmt", "bk", (320, 240, 8), 1)),
        # highlighted song u16 (0xffff outside Select Music). SELECT GENRE opens at ~124 s with the
        # cursor on POPS -SIDE A-; four rights take it up to ALL MUSIC (a fifth wraps to PLAYER'S BEST), and
        # its timer then opens Select Music (~150 s). No START on the genre screen.
        nav=dict(DDRS_SELECTED_ADDR="800e8656", DDRS_SELECTED_BITS="16",
                 DDRS_COIN_AT="110", DDRS_START_EVERY="3", DDRS_START_UNTIL="123",
                 DDRS_RIGHT_AT="130,132,134,136", DDRS_WAIT_SELECT="1",
                 DDRS_RIGHT_EVERY="0.3", DDRS_RIGHT_UNTIL="420", DDRS_STATE_ADDR="800e8640", **SCENES)),
}


def get(mix):
    try:
        return PROFILES[mix or "extreme"]
    except KeyError:
        raise SystemExit(f"unknown mix {mix!r}; the builder supports {', '.join(PROFILES)}")


def for_workspace(ws):
    import json
    path = os.path.join(ws, "manifest.json")
    mix = json.load(open(path)).get("mix") if os.path.exists(path) else None
    return get(mix)


CURRENT = PROFILES["extreme"]


def activate(p: Profile):
    """Point the disc tools at this mix (module-level settings; Extreme = their defaults)."""
    import sys
    global CURRENT
    CURRENT = p
    sys.path.insert(0, os.path.join(HERE, "..", "disc"))
    sys.path.insert(0, os.path.join(HERE, "..", "..", "lib", "k573tools", "k573"))   # the shared k573 library (git submodule)
    import ddrfs
    import mdb
    import smimport
    ddrfs.DEFAULT_KEY = p.key
    smimport.ART_FILES = tuple((art, f) for f, art, _, _ in p.song_files if art)
    mdb.set_layout(record=p.record, radar_slots=p.radar_slots, rating_slots=p.rating_slots,
                   limits=(p.max_records, p.max_song_id, p.max_save_index, p.max_file_size),
                   extra_ids=p.extra_ids, cap_style=p.id if p.id in ("extreme", "max2") else None)
    return p


def adapt_chart(data: bytes, p: Profile) -> bytes:
    """An Extreme-format all.csq (150 ticks, Beginner..Challenge) in this mix's form: its tick
    rate, only the slots it shows, its placeholders, in the stock order (basic s/d, difficult
    s/d, expert s/d, then placeholders). Background chunks (4, 5) are kept as they are."""
    import csq
    c = csq.parse(data)
    if c.tick_rate != p.tick_rate:
        c.tempo = [(pos, round(t * p.tick_rate / c.tick_rate)) for pos, t in c.tempo]
        c.tick_rate = p.tick_rate
    keep = {(ch.style, ch.difficulty): ch for ch in c.charts
            if ch.style in ("single", "double") and ch.difficulty in p.chart_slots}
    if p.couple_battle:
        # 4thMIX PLUS: every stock file has single, couple, double per slot, then one battle
        # chart. Couple = the single chart for both players (P2 in the high nibble); battle =
        # Difficult single for both, as the game expects them to exist.
        both = lambda ch: [(pos, s | s << 4) for pos, s in ch.notes]
        both_ends = lambda ch: [a | a << 4 for a in ch.freeze_ends]
        charts = []
        for sl in p.chart_slots:
            single = keep.get(("single", sl))
            if single is None:
                continue
            charts.append(single)
            charts.append(csq.Chart("couple", sl, both(single), both_ends(single)))
            if ("double", sl) in keep:
                charts.append(keep[("double", sl)])
        src = keep.get(("single", "difficult")) or keep.get(("single", "basic"))
        if src is not None:
            charts.append(csq.Chart("battle", "0x10", both(src), both_ends(src)))
    else:
        charts = [keep[(st, sl)] for sl in p.chart_slots for st in ("single", "double") if (st, sl) in keep]
    charts += [csq.Chart(st, sl, []) for sl in p.empty_charts for st in ("single", "double")]
    c.charts = charts
    c.order = [1, 2] + [3] * len(charts) + [t for t, _ in c.raw]
    return csq.build(c)
