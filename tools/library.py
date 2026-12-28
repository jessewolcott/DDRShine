"""Song library for a DDRShine workspace: which stock songs stay, which StepMania songs are added.

The library is `<workspace>/library.json`:
    {"remove": ["radu", ...], "add": [{"code": "x001", "source": "<folder>", ...}, ...]}
An empty file (or no file) is the stock game. Each added song keeps its inputs in
`<workspace>/library/<code>/source/` (a copy of the StepMania folder) and its derived files in
`<workspace>/library/<code>/built/` (chart, TIMs, MP3s, import.json, check.txt). The build
re-derives nothing it doesn't need to; `library add --refresh` re-imports from the source copy.

`plan()` turns the library into concrete changes the build applies:
    mdb.bin and mp3_tab.bin contents, flash files to add/remove, DAT files to add, and whether
    the program needs Clarity's record-141 write disabled.
"""
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "disc"))
sys.path.insert(0, os.path.join(HERE, "..", "lib", "k573tools", "k573"))   # the shared k573 library (git submodule)
sys.path.insert(0, os.path.join(HERE, "mixes"))

import csq  # noqa: E402
import mdb as mdbmod  # noqa: E402
import onsets  # noqa: E402
import radar  # noqa: E402
import sbs  # noqa: E402
import songmovie  # noqa: E402
import smimport  # noqa: E402
import mixprofile  # noqa: E402  (mixprofile.CURRENT: the workspace's mix, set by ddrshine.py)

SONG_FILES = ("all.csq", "{c}_th.tim", "{c}_ta.tim", "{c}_nm.tim", "{c}_bk.cmt")
# Flags a stock song's files use (observed on every song): charts and backgrounds are LZ-compressed.
FILE_FLAGS = {"all.csq": 1, "_bk.cmt": 1, "_th.tim": 0, "_ta.tim": 0, "_nm.tim": 0}
NEW_FILE_DEVICE = 1                    # PC card: where every stock song's files live
MP3_ENTRY = 24
PREVIEW_PRIORITY = 1                   # mp3_tab byte 14, as on every stock preview
FULL_PRIORITY = 0xFF                   # as on every stock full track (streamed, not preloaded)
SUNS_RECORD = 141                      # Clarity's boot hook writes a rating into this record
SUNS_RATING = 0x8744                   # ... this value, into +0x1c (sw at 0x8003a7e8)
SUNS_STORE = 0x8003a7e8
DEMO_TABLE, DEMO_COUNT = 0x80010b04, 5   # attract demo: 5 pointers to song codes (FUN_800221e8 picks one
                                         # by code; a missing record is a NULL song and crashes the attract)
# Attract demo tables per engine: (address, stock codes). MAX2 picks one of its five at random; a removed
# one leaves the attract on a black screen (scene 0x25) for good, so a build that drops tran or thew
# hung on some boots (battery restore-max2-from-extreme).
DEMO_TABLES = {
    "extreme": (DEMO_TABLE, ["laco", "spee", "idoi", "hype", "ddre"]),
    "max2": (0x80010b00, ["tran", "long", "secr", "waka", "thew"]),
    # MAX: seven pointers; FUN_800258ac copies them to the stack and indexes by rand() % 7
    # (multiply by 0x24924925), then sets scene 0x800d9758 = 0x25. 5th and 4th PLUS have no table.
    "max": (0x80010b58, ["roov", "nori", "then", "wwwb", "twil", "byeb", "witc"]),
}
PROGRAM_FILE_OFFSET = 0x80800            # the program's 0x80010000 in the onboard image
UNLOCK_STORE = 0x8003a7fc   # Clarity's boot hook: sw 0xffffffff to the unlock mask 0x8014ba9c
MP3_CAP_SONGCAP = 1500                 # mp3 table entries with build --songcap (tools/patch/idcap.py)
MP3_CAP_MAX2_SONGCAP = 640             # the same for MAX2 (tools/patch/max2_idcap.py MP3_CAP)
DEFAULT_TEMPLATE = "radu"              # record fields copied for new songs (icon, unk_0a, flags)


# ---------------------------------------------------------------- library file
OPEN_ON = None        # build --open-on: the only song in EXTREME's opening list
LIBRARY_FILE = None   # build --library: read this file instead of <workspace>/library.json


def lib_path(ws):
    return LIBRARY_FILE or os.path.join(ws, "library.json")


def load(ws):
    p = lib_path(ws)
    if not os.path.exists(p):
        if LIBRARY_FILE:   # a named song list that isn't there would silently build a stock mix
            raise SystemExit(f"library file not found: {LIBRARY_FILE}")
        return {"remove": [], "add": []}
    return json.load(open(p, encoding="utf-8"))


def save(ws, lib):
    json.dump(lib, open(lib_path(ws), "w", encoding="utf-8"), indent=1, ensure_ascii=False)


def stock_mdb(ws):
    return mdbmod.parse(open(os.path.join(ws, "files", "data", "mdb", "mdb.bin"), "rb").read())


def song_dir(ws, code):
    return os.path.join(ws, "library", code)


# ---------------------------------------------------------------- codes
def _existing_hashes(ws):
    man = json.load(open(os.path.join(ws, "manifest.json")))
    return {int(e["hash"], 16) for e in man["files"]}


def make_code(title, taken, ws):
    """4 lowercase letters/digits from the title, unique among song codes, audio keys and flash
    name hashes. The game matches 4 characters + an optional digit."""
    from ddrfs import khash
    hashes = _existing_hashes(ws)
    keys = {mdbmod.audio_key(c) for c in taken}
    base = re.sub(r"[^a-z0-9]", "", title.lower()) + "xxxx"
    cands = [base[:4]] + [base[:3] + ch for ch in "abcdefghijklmnopqrstuvwxyz0123456789"]
    cands += [f"z{i:03d}" for i in range(1000)]
    for c in cands:
        if not c[0].isalpha() or c in taken or mdbmod.audio_key(c) in keys:
            continue
        if any(khash(f"data/mdb/{c}/" + f) in hashes for f in mixprofile.CURRENT.file_names(c)):
            continue
        return c
    raise ValueError("no free song code")


# ---------------------------------------------------------------- import
def import_song(ws, source, code=None, template=None):
    """Copy a StepMania song folder (or the folder of a .sm/.ssc file) into the library and
    convert it. Returns the import metadata."""
    src = source if os.path.isdir(source) else os.path.dirname(source)
    sms = [f for f in os.listdir(src) if f.lower().endswith((".sm", ".ssc"))]
    if not sms:
        raise SystemExit(f"{source}: no .sm or .ssc file")
    sm_name = os.path.basename(source) if not os.path.isdir(source) else \
        sorted(sms, key=lambda f: (not f.lower().endswith(".sm"), f))[0]
    lib = load(ws)
    taken = {r.code for r in stock_mdb(ws).records} | {a["code"] for a in lib["add"]}
    if code is None:
        title = smimport.parse_sm(os.path.join(src, sm_name)).tag("TITLE") or sm_name
        code = make_code(title, taken, ws)
    elif code in taken:
        raise SystemExit(f"code {code} is already used")
    d = song_dir(ws, code)
    if os.path.exists(d):
        shutil.rmtree(d)
    shutil.copytree(src, os.path.join(d, "source"),
                    ignore=shutil.ignore_patterns("*.avi", "*.mp4", "*.mpg", "*.mpeg", "*.wmv"))
    entry = {"code": code, "source": os.path.abspath(src), "sm": sm_name, "template": template}
    meta = _convert(ws, entry)
    lib["add"].append(entry)
    save(ws, lib)
    return meta


def _convert(ws, entry):
    if entry.get("kind") == "mix":                 # a song from another mix (tools/mixes/mix_import.py)
        sys.path.insert(0, os.path.join(HERE, "mixes"))
        import mix_import
        return mix_import.convert(ws, entry)
    d = song_dir(ws, entry["code"])
    sm = os.path.join(d, "source", entry["sm"])
    res = smimport.convert(sm, entry.get("template"), mdb_dir=os.path.join(ws, "files", "data", "mdb"))
    built = os.path.join(d, "built")
    if os.path.exists(built):
        shutil.rmtree(built)
    meta = smimport.write_song(res, built, entry["code"])
    # independent check, saved next to the output
    a = meta["audio"]
    cmd = [sys.executable, os.path.join(HERE, "disc", "smcheck.py"), sm, built]
    if mixprofile.CURRENT.id != "extreme":
        cmd += ["--art", mixprofile.CURRENT.art_spec()]
    r = subprocess.run(cmd, capture_output=True, text=True)
    open(os.path.join(built, "check.txt"), "w", encoding="utf-8").write(r.stdout + r.stderr)
    meta["check"] = "PASS" if "RESULT: PASS" in r.stdout else "FAIL"
    # sync against the music itself (independent of the chart's offset bookkeeping)
    lag, strength = onsets.lag_ms(os.path.join(built, "full.mp3"), open(os.path.join(built, "all.csq"), "rb").read())
    meta["onset_lag_ms"] = round(lag, 1)
    if strength >= 3 and abs(lag - SM_LAG_MS) > SYNC_TOLERANCE_MS:
        meta["warnings"].append(f"sync: the music's beats land {lag:+.0f} ms from the notes (imports usually "
                                f"{SM_LAG_MS:+.0f} ms): the .sm offset looks wrong; fix #OFFSET and refresh")
    # the song's own video, as background clips (encoded now; clip names are given out at build)
    video = meta.get("video")
    if video:
        orig = os.path.join(entry["source"], os.path.basename(video))
        if os.path.isfile(orig) and meta.get("video_start") is not None:
            try:
                songmovie.encode(orig, open(os.path.join(built, "all.csq"), "rb").read(), meta["video_start"],
                                 os.path.join(built, "movie"))
                meta["movie"] = "movie/movie.json"
            except (SystemExit, subprocess.CalledProcessError) as e:
                meta["warnings"].append(f"video not encoded: {e}")
    json.dump(meta, open(os.path.join(built, "import.json"), "w", encoding="utf-8"), indent=2, ensure_ascii=False)
    return meta


def refresh(ws, code):
    lib = load(ws)
    entry = next(a for a in lib["add"] if a["code"] == code)
    return _convert(ws, entry)


def remove_song(ws, code):
    lib = load(ws)
    added = [a for a in lib["add"] if a["code"] == code]
    if added:
        lib["add"] = [a for a in lib["add"] if a["code"] != code]
        shutil.rmtree(song_dir(ws, code), ignore_errors=True)
    elif stock_mdb(ws).find(code) and code not in lib["remove"]:
        lib["remove"].append(code)
    else:
        raise SystemExit(f"{code}: not in the library")
    save(ws, lib)


def keep_song(ws, code):
    """Undo the removal of one stock song."""
    lib = load(ws)
    if code not in lib["remove"]:
        raise SystemExit(f"{code}: not removed")
    lib["remove"].remove(code)
    save(ws, lib)


def restore(ws):
    lib = load(ws)
    for a in lib["add"]:
        shutil.rmtree(song_dir(ws, a["code"]), ignore_errors=True)
    save(ws, {"remove": [], "add": []})


def is_stock(lib):
    return not lib["remove"] and not lib["add"]


# ---------------------------------------------------------------- mp3_tab
def parse_mp3_tab(tab: bytes):
    ents = []
    for o in range(0, len(tab) - MP3_ENTRY + 1, MP3_ENTRY):
        e = tab[o:o + MP3_ENTRY]
        if not e[5]:
            break
        ents.append(bytearray(e))
    return ents


def build_mp3_tab(ents, term=None):
    if term is None:
        term = bytearray(MP3_ENTRY)
        term[14] = 0xFF
    return b"".join(bytes(e) for e in ents) + bytes(term)


def stock_terminator(tab: bytes):
    """The entry after the last one (4thMIX PLUS ends with ff ff at bytes 14-15, the others ff)."""
    return bytes(tab[len(parse_mp3_tab(tab)) * MP3_ENTRY:][:MP3_ENTRY])


def _mp3_name(e):
    return e[5:13].split(b"\0")[0].decode()


def _keys_for(code, kind):
    h = hashlib.sha1(f"{code}:{kind}".encode()).digest()
    k1, k2, k3 = struct.unpack_from("<HHB", h)
    return k1 | 1, k2 | 1, k3


def _new_entry(letter, mid, key, keys, priority):
    e = bytearray(MP3_ENTRY)
    struct.pack_into("<HHB", e, 0, *keys)
    name = f"{letter}{mid}{key}".encode()
    assert len(name) == 8
    e[5:13] = name
    e[14] = priority
    return e


# ---------------------------------------------------------------- plan
class Plan:
    def __init__(self):
        self.mdb = None              # new mdb.bin bytes
        self.mp3_tab = None          # new mp3_tab.bin bytes
        self.remove_files = []       # flash names to drop
        self.add_files = {}          # flash name -> (decoded bytes, flags, device)
        self.add_dats = {}           # "NAME.DAT" -> (plain mp3 bytes, (k1, k2, k3))
        self.patch_suns = False      # disable Clarity's record-141 write
        self.demo_table = DEMO_TABLE
        self.demo_count = DEMO_COUNT
        self.demo_codes = {}         # attract demo songs the library removed -> kept songs in their place
        self.movies = {}             # "NAME.SBS" (in MOV/) -> clip bytes
        self.problems = []
        self.summary = []


SM_LAG_MS = -14.0          # onsets vs notes, median of 12 good StepMania imports (tools/disc/onsets.py)
SYNC_TOLERANCE_MS = 45.0
RADAR_SLOTS = ("basic", "difficult", "expert", "challenge")


def plan(ws, mp3_tab_bytes):
    lib = load(ws)
    p = Plan()
    if is_stock(lib) and not (mdbmod.CAP_STYLE == "max2" and mdbmod.SONGCAP):
        return p
    P = mixprofile.CURRENT
    m = stock_mdb(ws)
    mdbmod.renumber_extras(m)                  # MAX2 --songcap: Nonstop/Oni-only ids above the cap
    suns_before = next((i for i, r in enumerate(m.records) if r.code == "suns"), None)
    ents = parse_mp3_tab(mp3_tab_bytes)

    for code in lib["remove"]:
        rec = m.remove(code)
        key = mdbmod.audio_key(code)
        ents = [e for e in ents if not (_mp3_name(e)[0] in "SM" and _mp3_name(e)[3:] == key)]
        p.remove_files += [f"data/mdb/{code}/" + f for f in P.file_names(code)]
        p.summary.append(f"- {code}  {rec.title}")

    if P.id == "max":
        # MAX's hidden songs stay off the wheel until unlocked: CANDY 0x40098, MAX 300 0x40258 and
        # true... Trance Sunrise Mix 0x40318 against every other song's 0x40018 (docs/mix-max.md).
        # A changed library opens them, as the Clarity program does for EXTREME; otherwise a
        # library of only hidden songs shows an all-ROULETTE wheel.
        for r in m.songs():
            r.flags &= ~0x3C0

    tpl = m.find(P.template) or next(iter(m.songs()))
    alnum ="0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    mids = iter(f"{a}{b}" for a in reversed(alnum) for b in alnum)   # Z0..ZZ, Y0..YZ, ...
    used_mids = {_mp3_name(e)[1:3] for e in ents}
    for a in lib["add"]:
        code = a["code"]
        built = os.path.join(song_dir(ws, code), "built")
        meta = json.load(open(os.path.join(built, "import.json"), encoding="utf-8"))
        if meta.get("check") != "PASS":
            p.problems.append(f"{code}: the import check failed (see {built}\\check.txt)")
        rec = mdbmod.Record(code=code, kind=tpl.kind, icon=tpl.icon, unk_0a=tpl.unk_0a,
                            flags=tpl.flags & 0xFF, save_index=-1,
                            bpm_min=meta["bpm_display"][0], bpm_max=meta["bpm_display"][1],
                            title=meta["title"], title_alt=meta.get("title_alt") or meta["title"], raw=tpl.raw)
        if P.id == "extreme":
            series = meta.get("series_flag", P.new_flags)   # version folder: origin bit (mix imports) or "new in EXTREME"
            if meta.get("kind") == "mix":                   # imported before the folder fixes: correct it here
                import mix_import
                series = mix_import.fix_origin(meta.get("mix"), meta.get("mix_code"), series)
            rec.flags |= series
            if meta.get("licensed"):
                rec.icon = 26                              # licensed: RANDOM DANCEMANIA's pool (docs/mods.md)
        else:
            rec.flags |= P.new_flags                            # the mix profile's flags
        if meta.get("long"):                                    # long version: costs two stages
            if P.long_flag:
                rec.flags |= P.long_flag
            else:
                p.summary.append(f"- {code}: long version, but {P.name} has no long-version flag; "
                                 "it costs one stage here")
        for style in ("single", "double"):
            for slot, feet in meta["ratings"].get(style, {}).items():
                if slot in P.rating_slots:
                    rec.set_rating(style, slot, min(int(feet), 15))
        chart = csq.parse(open(os.path.join(built, "all.csq"), "rb").read())
        for ch in chart.charts:
            if ch.difficulty in P.rating_slots and ch.style in ("single", "double"):
                vals = radar.compute(chart, ch)
                for k in range(5):
                    rec.radar[k][("single", "double").index(ch.style)][RADAR_SLOTS.index(ch.difficulty)] = vals[k]
        m.add(rec)
        for f, _art, _size, flags in P.song_files:
            name = f.format(c=code)
            data = open(os.path.join(built, name), "rb").read()
            if name == "all.csq" and P.id != "extreme":      # the import is in Extreme's form
                data = mixprofile.adapt_chart(data, P)
                if P.max_chart_size and len(data) > P.max_chart_size:
                    p.problems.append(f"{code}: all.csq is {len(data)} bytes, more than the largest stock "
                                      f"{P.name} chart ({P.max_chart_size})")
            p.add_files[f"data/mdb/{code}/{name}"] = (data, flags, NEW_FILE_DEVICE)
        key = mdbmod.audio_key(code)
        mid = next(x for x in mids if x not in used_mids)
        for letter, fname, prio in (("S", "preview.mp3", meta.get("preview_priority", PREVIEW_PRIORITY)),
                                    ("M", "full.mp3", FULL_PRIORITY)):
            keys = _keys_for(code, letter)
            e = _new_entry(letter, mid, key, keys, prio)
            if P.id != "extreme":           # bytes 13-23 as the mix's stock entries of this kind
                like = next((x for x in ents if chr(x[5]) == letter and x is not e), None)
                if like is not None:
                    e[13:24] = like[13:24]
                    if prio >= 0x80:        # keep a streamed preview streamed: the copy above would
                        e[14] = prio        # make it preload, and many added songs overflow the cache
            ents.append(e)
            p.add_dats[f"{_mp3_name(e)}.DAT"] = (open(os.path.join(built, fname), "rb").read(), keys)
        p.summary.append(f"+ {code}  {meta['title']} / {meta.get('artist') or meta.get('mix_name', '')}  "
                         f"(check {meta.get('check')})")

    _plan_movies(ws, lib, m, p)

    if P.id in DEMO_TABLES:
        p.demo_table = DEMO_TABLES[P.id][0]
        p.demo_count = len(DEMO_TABLES[P.id][1])
        p.demo_codes = demo_replacements(m, DEMO_TABLES[P.id][1])
    if P.clarity:
        # Select Music opens on the songs with the "new in EXTREME" bit (0x100); with none, the wheel
        # holds only ROULETTE. Give the bit to the added songs (or to every song if none was added).
        if P.new_flags and not any(r.flags & P.new_flags for r in m.songs()):
            added = {a["code"] for a in lib["add"]}
            for r in m.songs():
                if r.code in added or not added:
                    r.flags |= P.new_flags
            p.summary.append(f"  no song was in EXTREME's opening list (flag {P.new_flags:#x}); "
                             f"added it to {'the added songs' if added else 'every song'}")
        if OPEN_ON:   # build --open-on CODE[,CODE...]: the opening list is those songs (testing, demos)
            codes = [c for c in OPEN_ON.split(",") if c]
            for c in codes:
                if not m.find(c):
                    raise SystemExit(f"--open-on: {c} isn't in the library")
            for r in m.songs():
                r.flags = (r.flags | P.new_flags) if r.code in codes else (r.flags & ~P.new_flags)
            p.summary.append(f"  Select Music opens on {', '.join(codes)} (--open-on)")
    suns_after = next((i for i, r in enumerate(m.records) if r.code == "suns"), None)
    if P.clarity and (suns_after != suns_before or suns_before != SUNS_RECORD):
        p.patch_suns = True
        if suns_after is not None:
            m.records[suns_after].rating_single = SUNS_RATING
    if P.clarity:
        # EXTREME's ABC and version sorts order by record +0x1a with tools/patch/wheelsort.py
        sys.path.insert(0, os.path.join(HERE, "patch"))
        import wheelsort
        wheelsort.set_ranks(m)
    p.problems += m.validate()
    mp3_cap = (MP3_CAP_MAX2_SONGCAP if P.id == "max2" else MP3_CAP_SONGCAP) if mdbmod.SONGCAP else P.mp3_cap
    if len(ents) + 1 > mp3_cap:
        p.problems.append(f"mp3_tab has {len(ents)} entries; the program reads at most {mp3_cap - 1}"
                          + ("" if mdbmod.SONGCAP else " (build --songcap raises it)"))
    p.mdb = m.build()
    p.mp3_tab = build_mp3_tab(ents, None if P.id == "extreme" else stock_terminator(mp3_tab_bytes))
    return p


def _nop(img, addr, expect, what):
    off = 0x80800 + (addr - 0x80010000)
    word = struct.unpack_from("<I", img, off)[0]
    if word == 0:
        return
    if word != expect:
        raise SystemExit(f"unexpected instruction {word:#x} at {addr:#x}; not patching {what}")
    struct.pack_into("<I", img, off, 0)


def patch_unlocks(img: bytearray):
    """NOP Clarity's 'unlock everything' store, so Extreme's own unlock progression runs:
    the mask lives in RTC NVRAM, each of 30 stages opens after 600-750 plays (table at
    0x800173e0), and songs with mdb unlock_stage n need bit n-1."""
    _nop(img, UNLOCK_STORE, 0xAC24BA9C, "the unlock store")


def free_clips(ws, lib):
    """Disc clip names an imported song may take: no stock song uses them, or only removed ones do."""
    mdb_dir = os.path.join(ws, "files", "data", "mdb")
    kept, removed = set(), set()
    for r in stock_mdb(ws).songs():
        path = os.path.join(mdb_dir, r.code, "all.csq")
        if os.path.isfile(path):
            (removed if r.code in lib["remove"] else kept).update(sbs.song_movies(open(path, "rb").read())[2])
    return list(songmovie.UNUSED_CLIPS) + sorted(removed - kept - set(songmovie.UNUSED_CLIPS))


def _plan_movies(ws, lib, m, p):
    """Give imported songs with a video clip names from the free pool, evenly, and write their
    movie scripts. A song that gets none keeps its template's script (stock clips)."""
    wants = []
    for a in lib["add"]:
        built = os.path.join(song_dir(ws, a["code"]), "built")
        mj = os.path.join(built, "movie", "movie.json")
        if os.path.isfile(mj):
            wants.append((a["code"], built, json.load(open(mj))))
    if not wants:
        return
    if mixprofile.CURRENT.id != "extreme":
        for code, _, _ in wants:
            p.summary.append(f"  {code}: its own video isn't supported on {mixprofile.CURRENT.name} yet; "
                             f"it uses its template's movies")
        return
    pool = free_clips(ws, lib)
    share = {code: 0 for code, _, _ in wants}
    left = len(pool)
    while left and any(share[c] < min(len(mv["clips"]), 10) for c, _, mv in wants):
        for code, _, mv in wants:
            if left and share[code] < min(len(mv["clips"]), 10):
                share[code] += 1
                left -= 1
    it = iter(pool)
    for code, built, mv in wants:
        k = share[code]
        if k == 0:
            p.summary.append(f"  {code}: no free movie clip names left; it uses its template's movies")
            continue
        names = [next(it) for _ in range(k)]
        body, use = songmovie.script(mv, names)
        key = f"data/mdb/{code}/all.csq"
        data, flags, dev = p.add_files[key]
        p.add_files[key] = (songmovie.set_script(data, body), flags, dev)
        for n, ci in zip(names, use):
            p.movies[n.upper() + ".SBS"] = open(os.path.join(built, "movie", mv["clips"][ci]["file"]), "rb").read()
        p.summary.append(f"  {code}: video in {k} clip{'s' if k > 1 else ''} ({', '.join(names)})")


def demo_codes(img, table=DEMO_TABLE, count=DEMO_COUNT) -> list:
    """The attract demo's song codes, read from the program in an onboard image."""
    out = []
    for i in range(count):
        ptr = struct.unpack_from("<I", img, PROGRAM_FILE_OFFSET + table - 0x80010000 + 4 * i)[0]
        off = PROGRAM_FILE_OFFSET + ptr - 0x80010000
        out.append(bytes(img[off:off + 8]).split(b"\0")[0].decode("ascii"))
    return out


def demo_replacements(m, stock) -> dict:
    """{removed demo code: kept song code} for the stock attract demo songs (DEMO_TABLES, as
    demo_codes reads them from the base image) the library drops. A replacement is written over the
    old code string, so it is no longer than it."""
    have = {r.code for r in m.songs()}
    pool = [r.code for r in m.songs() if r.code not in stock and len(r.code) <= 4]
    kept = [c for c in stock if c in have] + pool
    out = {}
    i = 0
    for c in stock:
        if c not in have:
            if pool:
                out[c] = pool.pop(0)
            elif kept:   # fewer songs than demo slots (e.g. a one-song build): repeat kept ones
                out[c] = kept[i % len(kept)]
                i += 1
    return out


def patch_demo(img: bytearray, mapping: dict, table=DEMO_TABLE, count=DEMO_COUNT):
    """Write each replacement code over the removed demo song's code string in the program."""
    for i in range(count):
        ptr = struct.unpack_from("<I", img, PROGRAM_FILE_OFFSET + table - 0x80010000 + 4 * i)[0]
        off = PROGRAM_FILE_OFFSET + ptr - 0x80010000
        old = bytes(img[off:off + 8]).split(b"\0")[0].decode("ascii")
        new = mapping.get(old)
        if new is None:
            continue
        if len(new) > len(old):
            raise SystemExit(f"demo song {new} is longer than {old}; not patching")
        img[off:off + len(old) + 1] = new.encode("ascii").ljust(len(old) + 1, b"\0")


def patch_program(img: bytearray):
    """NOP Clarity's write into mdb record 141 (the record order changed)."""
    off = 0x80800 + (SUNS_STORE - 0x80010000)
    word = struct.unpack_from("<I", img, off)[0]
    if word == 0:
        return
    if word != 0xAC4475F4:
        raise SystemExit(f"unexpected instruction {word:#x} at {SUNS_STORE:#x}; not patching")
    struct.pack_into("<I", img, off, 0)


def art_cd_auto(ws, adding=False):
    """build/add-mix --art-cd auto: "all" (every song background on the CD, docs/art-from-cd.md) on
    EXTREME when the library differs from stock, or when add-mix is about to add songs; else "off",
    so stock builds stay byte-identical. Other engines have no CD art patch: always "off"."""
    if mixprofile.CURRENT.id != "extreme":
        return "off"
    lib = load(ws)
    return "all" if (adding or lib["add"] or lib["remove"]) else "off"
