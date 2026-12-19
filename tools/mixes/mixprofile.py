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

    @property
    def title_off(self):           # title, title_alt pointers follow the radar block
        return 0x28 + 5 * 2 * 2 * self.radar_slots


PROFILES = {
    "extreme": Profile(
        id="extreme", name="DDR EXTREME (Clarity)", disc=CD, onboard="8GP", card="8C", key=153,
        record=128, radar_slots=4, rating_slots=("basic", "difficult", "expert", "challenge"),
        tick_rate=150, chart_slots=("beginner", "basic", "difficult", "expert", "challenge"),
        audio_dir="DAT", movie_dir="MOV", menu_presses=1, clarity=True, template="radu",
        new_flags=0x100, max_records=399, max_song_id=248, max_save_index=248, max_file_size=0xC800,
        mp3_cap=500, max_chart_size=0,
        nav=dict(DDRS_SELECTED_ADDR="800ebf44", DDRS_SELECTED_BITS="32", DDRS_COIN_AT="110",
                 DDRS_START_EVERY="3", DDRS_START_UNTIL="138", DDRS_RIGHT_FROM="142",
                 DDRS_RIGHT_UNTIL="400", DDRS_RIGHT_EVERY="1.0")),
    "max2": Profile(
        id="max2", name="DDRMAX2 7thMIX", disc=DVD, onboard="7G", card="7C", key=67,
        record=108, radar_slots=3, rating_slots=("basic", "difficult", "expert"),
        tick_rate=75, chart_slots=("basic", "difficult", "expert"),
        audio_dir="7TH/D", movie_dir="7TH", menu_presses=8, clarity=False, template="amin",
        new_flags=0, max_records=255, max_song_id=119, max_save_index=119, max_file_size=0x6C00,
        mp3_cap=320, max_chart_size=20416, extra_ids=range(120, 0x100), empty_charts=("challenge",),
        # Song select is open once the highlighted id (u16) leaves 0xffff; ROULETTE is 199.
        nav=dict(DDRS_SELECTED_ADDR="800e68f6", DDRS_SELECTED_BITS="16", DDRS_COIN_AT="110",
                 DDRS_START_EVERY="3", DDRS_WAIT_SELECT="1", DDRS_RIGHT_EVERY="1.0",
                 DDRS_RIGHT_UNTIL="400")),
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
    import ddrfs
    import mdb
    ddrfs.DEFAULT_KEY = p.key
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
    charts = [keep[(st, sl)] for sl in p.chart_slots for st in ("single", "double") if (st, sl) in keep]
    charts += [csq.Chart(st, sl, []) for sl in p.empty_charts for st in ("single", "double")]
    c.charts = charts
    c.order = [1, 2] + [3] * len(charts) + [t for t, _ in c.raw]
    return csq.build(c)
