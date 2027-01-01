"""Import songs from mix exports (docs/mix-export.md) into a DDRShine workspace library.

Used by `python tools/ddrshine.py library add-mix <export dir> ...`. Each chosen song becomes a
library entry `{"code", "kind": "mix", "source": <export song folder>, "mix", "mix_code"}`
whose `library/<code>/built/` folder has exactly what the build reads for a StepMania import
(all.csq, the four art files, full.mp3, preview.mp3, import.json), so library.plan() needs no
special case.
"""
import difflib
import json
import os
import re
import shutil
import subprocess
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "disc"))
sys.path.insert(0, os.path.join(HERE, ".."))

import csq  # noqa: E402
import onsets  # noqa: E402
import sbs  # noqa: E402
import smimport  # noqa: E402
import tim  # noqa: E402
import mixprofile  # noqa: E402

ART = (("th", "_th.tim", "banner.png", (256, 80)), ("ta", "_ta.tim", "banner_small.png", (128, 40)),
       ("nm", "_nm.tim", "title.png", (192, 32)), ("bk", "_bk.cmt", "bg.png", (320, 240)))
# Extreme's series bits (mdb.SERIES_BITS): the version folder an imported song is sorted into.
# Mainline: the song's first mainline mix (int(mix_order): 3rd PLUS, 3rd Korea and EuroMix -> 3rdMIX,
# 4th PLUS -> 4thMIX, EuroMix2 -> MAX2). Solo -> "DDR Solo". Spin-offs (Disney's Rave, Dreams Come
# True, TRUE KiSS DESTiNATiON) -> 0x80000, the folder labelled 家庭用 DDR (home DDR): each had a
# PlayStation release, and the program has labels for only these 20 bits (a song with none gets a
# garbled folder label). 0x400000, used before, is the beatmania III folder.
SERIES = {1: 0x200, 2: 0x400, 3: 0x800, 4: 0x1000, 5: 0x2000, 6: 0x4000, 7: 0x8000}
SOLO_BIT, SPINOFF_BIT = 0x20000, 0x80000
OLD_SPINOFF_BIT = 0x400000
SOLO = {"solo2000", "solobass", "solo"}
# 1stMIX and 2ndMIX songs reach us only through 3rd-era and later exports, so by mix_order they
# would land in 3rdMIX. The 3rd-era records mark them as carried over (flags bit 0); RemyWiki's
# arcade song lists give the mix they first appeared in (docs/mixes-newer.md, "Version folders").
EARLY_ORIGIN = {**dict.fromkeys(("have", "kung", "myfi", "stri", "that"), 0x200),
                **dict.fromkeys(("ajam", "badg", "boom", "boys", "dubi", "hero", "love", "make2", "puty2",
                                 "smok", "stom", "tubt"), 0x400)}


def early_origin(code, bit):
    """The 1st/2ndMIX bit for a song in EARLY_ORIGIN that would otherwise go to 3rdMIX."""
    return EARLY_ORIGIN.get(code, bit) if bit == 0x800 else bit


def fix_origin(mix, code, bit):
    """A stored series bit corrected for the folder fixes (songs imported before them)."""
    if mix in SPINOFFS and bit == OLD_SPINOFF_BIT:
        return SPINOFF_BIT
    return early_origin(code, bit)


def engine_art():
    """[(art key, file suffix, (w, h))] the current engine keeps per song: EXTREME, MAX and MAX2
    use ART's four files; 5thMIX and 4thMIX PLUS use compressed TIMs (.cmt) of their own sizes."""
    out = []
    for f, k, size, _flags in mixprofile.CURRENT.song_files:
        if k:
            out.append((k, f.format(c=""), tuple(size[:2])))
    return out


FILES_PER_SONG = 5                  # all.csq, _th.tim, _ta.tim, _nm.tim, _bk.cmt
FILE_TABLE_MAX = 3072               # with tools/patch/filetable.py (applied by the build when needed): 3,071 files
FILE_LIMIT = int(os.environ.get("DDRS_FILE_LIMIT", "3071"))   # override to test a lower limit
                                    # (the old BOOT CHECK hang was the 12-sector /DAT read: docs/file-table.md)


def is_console(mix):
    """A home version export (tools/mixes/ps2.py: mix ids cs-<mix>-<region>)."""
    return mix.startswith("cs-")


def mix_class(mix):
    """Fill priority class: 0 mainline, 1 Solo, 2 spin-off or home version. A song only a home
    version has goes, like the spin-offs' songs, to the 家庭用 DDR (home DDR) folder."""
    return 2 if mix in SPINOFFS or is_console(mix) else 1 if mix in SOLO else 0


# Home version songs that also had a System 573 arcade chart (RemyWiki's chart tables), on an arcade
# game we have no export of (2ndMIX CLUB VERSiON 2). They are not console exclusives: never imported.
ARCADE_ELSEWHERE = {"22dunk", "gambol", "deepinyou", "ruggedash", "paranoiamaxdirtymixclubanotherver"}


# The omnimix takes only these console exclusives (norm titles); naming a cs- mix with --from-mix
# imports all of that disc's exclusives.
CONSOLE_KEEP = {
    "darkblackforestshorttrip",   # DARK BLACK FOREST (SHORT TRIP)
    "iliketomoveit",   # I Like To Move It
    "logicaldash",   # Logical Dash
    "sandstorm",   # Sand Storm
    "takeittothemorninglightextendedvocal",   # TAKE IT TO THE MORNING LIGHT (EXTENDED VOCAL)
    "busychild",   # Busy Child
    "daysgoby",   # DAYS GO BY
    "theshiningpolaris",   # THE SHINING POLARIS
    "simplybeinglovedsomnambulist",   # Simply Being Loved "Somnambulist"
    "astupidbarber",   # A Stupid Barber
    "maximizer",   # MAXIMIZER
    "moveyourfeet",   # Move Your Feet
    "jammarmalade",   # Jam & Marmalade
    "wannabe",   # Wannabe
    "goodluck",   # Good Luck
    "insertionmachinegunkellymix",   # INSERTiON (Machine Gun Kelly Mix)
    "max300supermaxmemix",   # MAX 300 (Super-Max-Me Mix)
    "midnightspecial",   # Midnight Special
    "starmine",   # Starmine
}


def console_exclusives(exports, every_export):
    """Keep a home version song only if it is a console exclusive: no arcade export has it (any
    arcade mix found, even one left out of this import) and it is not in ARCADE_ELSEWHERE.
    Returns (kept exports, dropped [(meta, reason)])."""
    arcade = [m for m, _ in every_export if not is_console(m["mix"])]
    kept, dropped = [], []
    for meta, d in exports:
        if is_console(meta["mix"]):
            if norm(meta["title"]) in ARCADE_ELSEWHERE:
                dropped.append((meta, "had a 573 arcade chart (2ndMIX CLUB VERSiON 2)"))
                continue
            hit = next((m for m in arcade if same_song(meta["code"], meta["title"], m["code"], m["title"])), None)
            if hit:
                dropped.append((meta, f"arcade song ({hit['mix']}/{hit['code']})"))
                continue
        kept.append((meta, d))
    return kept, dropped


def origin_bit(versions):
    """Series bit from all versions of a song [meta]: its first mainline mix, else Solo, else spin-off."""
    main = [m["mix_order"] for m in versions if mix_class(m["mix"]) == 0]
    if main:
        bit = SERIES.get(int(min(main)), 0x8000)
        return next((early_origin(m["code"], bit) for m in versions if m["code"] in EARLY_ORIGIN), bit)
    return SOLO_BIT if any(mix_class(m["mix"]) == 1 for m in versions) else SPINOFF_BIT
# Audio budget (tools/remaster.py: the I/O board preload cache holds every preloaded preview plus
# the largest full track). Mix songs' previews are streamed like full tracks (not preloaded), so
# the stock previews keep their room; a full track may then be up to about 2.4 MB.
MAX_FULL_BYTES = 2_400_000
PREVIEW_STREAMED = 0xFF
PREVIEW_KBPS = 112          # stock previews' rate; used when a preview must be re-encoded
EXPORT_LAG_MS = 38.0        # stock songs' onset lag (tools/disc/onsets.py STOCK_LAG_MS): exports keep stock audio
SYNC_TOLERANCE_MS = 45.0


# ------------------------------------------------------------------ reading exports
# Spin-off mixes (Disney's Rave, Dreams Come True, TRUE KiSS DESTiNATiON): they fill after mainline and Solo.
SPINOFFS = {"dr", "dct", "tkd"}
# Mixes add-mix leaves out unless named with --from-mix: not wanted in the omnimix (DCT, TKD, Solo).
NOT_BY_DEFAULT = {"dct", "tkd"} | SOLO


def find_exports(root, mixes=None, exclude=None):
    """[(meta, folder)] for every song under an export root, a mix folder or a song folder.
    mixes: only these mix ids; otherwise every mix except `exclude`."""
    exclude = set(exclude or ())
    out = []
    for dirpath, dirs, files in os.walk(root):
        if "meta.json" in files:
            meta = json.load(open(os.path.join(dirpath, "meta.json"), encoding="utf-8"))
            if meta.get("format") == 1 and (meta["mix"] in mixes if mixes else meta["mix"] not in exclude):
                out.append((meta, dirpath))
            dirs[:] = []
    return out


def norm(title):
    """Letters and digits only, accents folded: 'La Señorita Virtual' -> 'lasenoritavirtual'."""
    t = "".join(c for c in unicodedata.normalize("NFKD", title) if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]", "", t.lower())


def norm_base(title):
    """Title without bracketed parts: '20,NOVEMBER(D.D.R. version)' -> '20november'."""
    return norm(re.sub(r"[(\[].*?[)\]]", "", title))


def _related(ta, tb):
    a, b = norm(ta), norm(tb)
    if not a or not b:
        return False
    if norm_base(ta) == norm_base(tb) or a in b or b in a:
        return True
    n = 0
    while n < min(len(a), len(b)) and a[n] == b[n]:
        n += 1
    # or a misspelling on a disc: BIZZARE/BIZARRE LOVE TRIANGLE, TOMMOROW/Tomorrow PERFUME
    return n >= 5 or difflib.SequenceMatcher(None, a, b).ratio() >= 0.9


# Different songs that share a title (checked against RemyWiki's artists, tools/catalogue.py):
# EuroMIX2 titles N.M.R's 20,NOVEMBER(D.D.R. version) plain "20,NOVEMBER", the title of DJ nagureo's
# 20,November on EXTREME; LUCYFER's SKY HIGH (4thMIX PLUS, kyhi) is not DJ MIKO's (Solo 2000, skyh).
DIFFERENT_SONGS = {frozenset(("nove", "twen")), frozenset(("kyhi", "skyh"))}
# Different songs that share a code (norm titles): DCT's Peace! and DDRMAX's PEACE-OUT are both peac.
DIFFERENT_TITLES = {frozenset(("peace", "peaceout"))}


def same_song(code_a, title_a, code_b, title_b):
    """Konami keeps a song's 4-letter code across mixes; a 5th character marks a variant
    (afro3 = AFRONOVA's challenge-only NONSTOP version), which is a different song."""
    ba, va, bb, vb = code_a[:4], code_a[4:], code_b[:4], code_b[4:]
    if frozenset((ba, bb)) in DIFFERENT_SONGS or frozenset((norm(title_a), norm(title_b))) in DIFFERENT_TITLES:
        return False
    if ba == bb:
        return va == vb and _related(title_a, title_b)
    return va == vb and bool(norm(title_a)) and norm(title_a) == norm(title_b)


# ------------------------------------------------------------------ choosing songs
def choose(exports, stock, prefer="newest", include_stock=False, existing=()):
    """Group exports into songs and pick one version each.

    stock: [(code, title)] of the Extreme songs in the workspace.
    existing: [(mix, mix_code)] already imported (skipped).
    Returns (chosen [(meta, dir)], decisions [dict])."""
    groups = []                       # [[(meta, dir), ...]]
    for meta, d in sorted(exports, key=lambda x: (-x[0]["mix_order"], x[0]["mix"], x[0]["code"])):
        for g in groups:
            if any(same_song(meta["code"], meta["title"], m["code"], m["title"]) for m, _ in g):
                g.append((meta, d))
                break
        else:
            groups.append([(meta, d)])
    chosen, decisions = [], []
    existing = set(existing)
    for g in groups:
        g.sort(key=lambda x: x[0]["mix_order"], reverse=(prefer == "newest"))
        g.sort(key=lambda x: is_console(x[0]["mix"]))   # an arcade version wins over a home one
        meta, d = g[0]
        others = [f"{m['mix']}/{m['code']}" for m, _ in g[1:]]
        dec = dict(title=meta["title"], pick=f"{meta['mix']}/{meta['code']}", others=others,
                   series=origin_bit([m for m, _ in g]))
        meta = dict(meta, _series=dec["series"])
        st = next(((c, t) for c, t in stock if same_song(meta["code"], meta["title"], c, t)), None)
        if (meta["mix"], meta["code"]) in existing or any((m["mix"], m["code"]) in existing for m, _ in g):
            dec["action"] = "skip: already imported"
        elif st and not include_stock:
            dec["action"] = f"skip: Extreme has it ({st[0]} {st[1]!r})"
            dec["extreme"] = st[0]
        else:
            dec["action"] = "add" + (f" (Extreme also has {st[0]})" if st else "")
            chosen.append((meta, d))
            dec["_chosen"] = len(chosen) - 1
        near = [c for c, t in stock if not st and norm_base(t) == norm_base(meta["title"]) and norm_base(t)]
        if near:
            dec["near_extreme"] = near
        decisions.append(dec)
    # fill order: mainline newest first, then Solo, then spin-offs
    order = sorted(range(len(chosen)), key=lambda i: (mix_class(chosen[i][0]["mix"]), -chosen[i][0]["mix_order"],
                                                     chosen[i][0]["mix"], chosen[i][0]["code"]))
    for dec in decisions:
        if "_chosen" in dec:
            dec["_chosen"] = order.index(dec.pop("_chosen"))
    chosen = [chosen[i] for i in order]
    return chosen, decisions


# ------------------------------------------------------------------ converting one song
def _valid_clips(mdb_dir, cache={}):  # noqa: B006 - deliberate cache
    """Movie clip names the Extreme disc has (every name a stock song's script uses)."""
    if mdb_dir not in cache:
        names, use = set(), {}
        for code in os.listdir(mdb_dir):
            p = os.path.join(mdb_dir, code, "all.csq")
            if os.path.isfile(p):
                try:
                    for n in sbs.song_movies(open(p, "rb").read())[2]:
                        names.add(n)
                        use[n] = use.get(n, 0) + 1
                except Exception:  # noqa: BLE001
                    pass
        popular = sorted((n for n in names if use[n] >= 3), key=lambda n: (-use[n], n))
        cache[mdb_dir] = (names, popular)
    return cache[mdb_dir]


def repair_movie(c, mdb_dir, seed):
    """Replace clip names the Extreme disc lacks with stock clips; replace a script in another
    format (4thMIX, 5thMIX) with a generated one. Returns notes."""
    import struct
    valid, popular = _valid_clips(mdb_dir)
    if not popular:
        # an engine with no movie clips of this kind (5thMIX, 4thMIX PLUS: 3D dancers, no
        # movies on the disc): there is nothing to stand in, and the engine ignores the script
        return ["movie: this engine has no movie clips; the chart's script is left as it is"]
    for i, (typ, body) in enumerate(c.raw):
        if typ != 5:
            continue
        try:
            if body[:2] != b"\0\0":
                raise ValueError("not Extreme's script format")
            pos, cmd, names = sbs.timeline(body)
        except (ValueError, struct.error) as e:
            c.raw[i] = (typ, generated_script(c, popular, seed))
            return [f"movie: the mix's script can't be used ({e}); a beat-locked script of stock clips was made"]
        if all(n in valid for n in names):
            return []
        h = sum(map(ord, seed))
        new, changed = [], []
        for k, n in enumerate(names):
            if n in valid:
                new.append(n)
            else:
                r = popular[(h + 7 * k) % len(popular)]
                while r in new:
                    r = popular[(popular.index(r) + 1) % len(popular)]
                new.append(r)
                changed.append(f"{n}->{r}")
        o = 6 + 8 * len(pos) + 4
        body = body[:o] + struct.pack(f"<{len(new)}I", *[sbs.pack_name(n) for n in new]) + body[o + 4 * len(new):]
        c.raw[i] = (typ, body)
        return [f"movie: {len(changed)} of {len(names)} clips are not on the Extreme disc; "
                f"stock clips stand in ({', '.join(changed)})"]
    c.raw.append((5, generated_script(c, popular, seed)))
    c.order.append(5)
    return ["movie: the chart had no movie script; a beat-locked script of stock clips was made"]


def generated_script(c, popular, seed, every=8, clips=4):
    """A movie script like the StepMania import's: a stock clip per `every` measures, beat-locked
    (op 4, one pass per 8 beats), from the first step to the song end; stop at the end."""
    import songmovie
    end = max((p for p, e in c.events if e == 0x0402), default=None)
    first = min((p for ch in c.charts for p, _ in ch.notes), default=0)
    if end is None:
        end = max(p for ch in c.charts for p, _ in ch.notes) + csq.MEASURE
    start = max(0, first // csq.MEASURE * csq.MEASURE)
    parts = [dict(position=p, beats=8) for p in range(start, end, every * csq.MEASURE)] or [dict(position=0, beats=8)]
    h = sum(map(ord, seed))
    names = []
    for k in range(min(clips, len(parts))):
        n = popular[(h + 7 * k) % len(popular)]
        while n in names:
            n = popular[(popular.index(n) + 1) % len(popular)]
        names.append(n)
    body, _ = songmovie.script(dict(clips=parts, stop=end), names)
    return body


def sample_rate(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=sample_rate",
                          "-of", "csv=p=0", path], capture_output=True, text=True).stdout.strip()
    return int(out) if out.isdigit() else None


def encode_aligned(src, dst, kb):
    """Encode `src` to a 44.1 kHz MP3 at `kb` kbit/s keeping its timing in the game: ffmpeg decodes the
    raw stream from sample 0 (no tag, so no delay skipped), and the encode starts LAME_DELAY samples
    early without an Info frame (smimport.render_audio's rule), so the game's raw decode of the new
    file lines up with its raw decode of the old one. Also the resampler for 32 kHz sources: stock
    audio is all 44.1 kHz, and MAME stops when the I/O board switches rates mid-stream."""
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", src, "-ac", "2", "-ar", "44100",
                    "-af", f"aresample=44100,atrim=start_sample={smimport.LAME_DELAY},asetpts=N/SR/TB",
                    "-c:a", "libmp3lame", "-b:a", f"{kb}k", "-write_xing", "0", dst], check=True)


def reencode_to_fit(src, dst, limit):
    """Re-encode an untagged arcade MP3 so it's at most `limit` bytes, keeping its timing: ffmpeg
    decodes the raw stream from sample 0 (no tag, so no delay skipped), and the encode starts
    LAME_DELAY samples early without an Info frame (smimport.render_audio's rule), so the game's
    raw decode of the new file lines up with its raw decode of the old one."""
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", src],
                         capture_output=True, text=True).stdout.strip()
    dur = float(out)
    for kb in (160, 144, 128, 112, 96, 80, 64):
        if dur * kb * 1000 / 8 + 4096 > limit:
            continue
        encode_aligned(src, dst, kb)
        if os.path.getsize(dst) <= limit:
            return kb
    raise ValueError(f"{src}: can't fit {limit} bytes")


def fill_charts(c, warnings):
    """Fill Extreme's required chart slots (copies of the nearest difficulty) and put the charts
    in the shipped order."""
    filled = {}
    charts = smimport._fill(c.charts, warnings, filled)
    first = c.order.index(3) if 3 in c.order else len(c.order)
    rest = [t for t in c.order if t != 3]
    c.order = rest[:first] + [3] * len(charts) + rest[first:]
    c.charts = charts
    return filled


# Licensed songs. Extreme gives them wheel icons 26-29, and RANDOM DANCEMANIA picks only those
# (FUN_800a8008: icon-26 < 4); RANDOM BEMANI picks everything else. The source mix's icon says which
# songs are licensed, checked against every song the mix shares with Extreme:
#   MAX, MAX2: 0-1 = Konami, 2 and up = licensed
#   5th, 4th Plus: 40 and up (42, 43, 252, 255) = Konami, below 40 = licensed
LICENSED_ICON = 26


def is_licensed(mix, icon):
    if icon is None:
        return False
    if mix in ("max", "max2"):
        return 2 <= icon < 252
    if mix in ("5th", "4thplus"):
        return icon < 40
    return False


def source_icon(meta, _cache={}):  # noqa: B006 - deliberate cache
    """The song's icon in its source mix; exports made before the icon was recorded re-read the disc."""
    icon = meta.get("mix_record", {}).get("icon")
    if icon is not None or meta["mix"] not in ("max", "max2", "5th", "4thplus"):
        return icon
    if meta["mix"] not in _cache:
        try:
            import newer, newer_disc
            _cache[meta["mix"]] = {r["code"]: r["icon"] for r in newer.records(newer_disc.mix(meta["mix"]))}
        except Exception:
            _cache[meta["mix"]] = {}
    return _cache[meta["mix"]].get(meta["code"])


def _template_dir(mdb_dir, template):
    return os.path.join(mdb_dir, template)


def convert(ws, entry, template="radu"):
    """Build library/<code>/built/ from the export folder `entry['source']`. Returns import.json."""
    src = entry["source"]
    code = entry["code"]
    meta = json.load(open(os.path.join(src, "meta.json"), encoding="utf-8"))
    mdb_dir = os.path.join(ws, "files", "data", "mdb")
    built = os.path.join(ws, "library", code, "built")
    if os.path.exists(built):
        shutil.rmtree(built)
    os.makedirs(built)
    warnings = []

    # chart
    c = csq.parse(open(os.path.join(src, "all.csq"), "rb").read())
    if c.tick_rate != csq.TICK_RATE:
        raise ValueError(f"{src}: tick rate {c.tick_rate}, the export must use {csq.TICK_RATE}")
    filled = fill_charts(c, warnings)
    warnings += repair_movie(c, mdb_dir, code)
    import lamps
    if lamps.get(c) is None:
        # no lamp timeline: the cabinet lights would stay dark for the song (docs/lights.md)
        lamps.put(c, lamps.from_chart(c))
        warnings.append("lamps: the export has no lamp timeline (chunk 4); one was made from the chart "
                        "(tools/disc/lamps.py backfill keeps a 3rd-era mix's own .lmp)")
    data = csq.build(c)
    csq.parse(data)
    open(os.path.join(built, "all.csq"), "wb").write(data)

    # art
    tdir = _template_dir(mdb_dir, template)
    imgs = {}
    from PIL import Image, ImageEnhance, ImageFilter
    for k, suf, png, size in ART:
        p = os.path.join(src, png)
        if os.path.isfile(p):
            imgs[k] = Image.open(p).convert("RGB")
    title = meta["title"].replace("\r", " ").replace("\t", " ")
    own = os.path.join(os.environ.get("DDRSHINE_ART") or os.path.join(HERE, "..", "..", "art"),
                       "banners", code + ".png")
    if "ta" not in imgs and os.path.isfile(own):   # original art for a banner the mix's file can't give
        imgs["ta"] = Image.open(own).convert("RGB")
        warnings.append(f"art: banner from art/banners/{code}.png")
    if "th" not in imgs:
        imgs["th"] = (smimport.fit_contain(imgs["ta"], (256, 80)) if "ta" in imgs
                      else smimport.text_banner(title, meta.get("artist", "")))
        warnings.append("art: no banner in the mix; " + ("scaled from the small one" if "ta" in imgs else "text banner"))
    if "ta" not in imgs:
        imgs["ta"] = imgs["th"].resize((128, 40), Image.LANCZOS)
    if "nm" not in imgs:
        imgs["nm"] = smimport.render_title(title, meta.get("artist", ""))
        warnings.append("art: no title image in the mix; rendered from the title")
    if "bk" not in imgs:
        imgs["bk"] = ImageEnhance.Brightness(smimport.fit_cover(imgs["th"], (320, 240)).filter(
            ImageFilter.GaussianBlur(3))).enhance(0.6)
        warnings.append("art: no background in the mix; dimmed banner used")
    if "wh" not in imgs:                 # 4thMIX PLUS's wheel banner (192x55)
        imgs["wh"] = smimport.fit_cover(imgs["th"], (192, 55))
    for k, suf, size in engine_art():
        ext = os.path.join(src, "extreme", meta["code"] + suf)
        out = os.path.join(built, code + suf)
        if os.path.isfile(ext):
            shutil.copyfile(ext, out)
        else:
            tpl = open(os.path.join(tdir, f"{template}{suf}"), "rb").read()
            if k == "nm":
                tpl = smimport._nm_template(tpl)
            img = imgs[k] if imgs[k].size == size else smimport.fit_cover(imgs[k], size)
            open(out, "wb").write(tim.png_to_tim(img, tpl))
        tim.tim_to_image(open(out, "rb").read())[0].save(out + ".png")

    # audio
    full_src = os.path.join(src, "full.mp3")
    full_rate = sample_rate(full_src)
    if os.path.getsize(full_src) > MAX_FULL_BYTES or full_rate != 44100:
        kb = reencode_to_fit(full_src, os.path.join(built, "full.mp3"), MAX_FULL_BYTES)
        why = (f"is bigger than the preload budget allows ({os.path.getsize(full_src) // 1024} KB)"
               if os.path.getsize(full_src) > MAX_FULL_BYTES else f"is {full_rate} Hz")
        warnings.append(f"audio: the full track {why}; re-encoded at 44.1 kHz, {kb} kbps (same timing)")
    else:
        shutil.copyfile(full_src, os.path.join(built, "full.mp3"))
    prev_src = os.path.join(src, "preview.mp3")
    if os.path.isfile(prev_src) and sample_rate(prev_src) != 44100:
        encode_aligned(prev_src, os.path.join(built, "preview.mp3"), PREVIEW_KBPS)
        warnings.append(f"audio: the preview is {sample_rate(prev_src)} Hz; re-encoded at 44.1 kHz, "
                        f"{PREVIEW_KBPS} kbps (same timing)")
    elif os.path.isfile(prev_src):
        shutil.copyfile(prev_src, os.path.join(built, "preview.mp3"))
    else:
        st, ln = float(meta.get("preview_start", 30.0)), float(meta.get("preview_length", 15.0))
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{st:.3f}", "-t", f"{ln:.3f}", "-i",
                        os.path.join(built, "full.mp3"), "-ac", "2", "-ar", "44100", "-c:a", "libmp3lame",
                        "-b:a", "112k", "-write_xing", "0", "-af",
                        f"afade=t=in:d=0.3,afade=t=out:st={max(0, ln - 1.5):.3f}:d=1.5",
                        os.path.join(built, "preview.mp3")], check=True)
        warnings.append(f"preview cut from the full track at {st:.1f} s")

    # checks
    problems = []
    for k, suf, size in engine_art():
        if not os.path.isfile(os.path.join(built, code + suf)):
            problems.append(f"missing {code}{suf}")
    have = {(ch.style, ch.difficulty) for ch in c.charts}
    for slot in smimport.REQUIRED:
        if slot not in have:
            problems.append(f"missing chart {slot[0]}/{slot[1]}")
    lag, strength = onsets.lag_ms(os.path.join(built, "full.mp3"), data)
    if strength >= 3 and abs(lag - EXPORT_LAG_MS) > SYNC_TOLERANCE_MS:
        warnings.append(f"sync: the music's beats land {lag:+.0f} ms from the notes (stock songs "
                        f"{EXPORT_LAG_MS:+.0f} ms): check this song in MAME")
    warnings += [f"from the mix: {n}" for n in meta.get("notes", [])]
    if meta.get("dropped_charts"):
        warnings.append("charts Extreme can't show were left out: " + ", ".join(meta["dropped_charts"]))

    out = dict(code=code, title=meta["title"], title_alt=meta.get("title_alt") or meta["title"],
               artist=meta.get("artist", ""),
               ratings={st: {sl: f for sl, f in v.items() if sl != "beginner"} for st, v in meta["ratings"].items()},
               bpm_display=[meta["bpm_min"], meta["bpm_max"]], kind="mix", mix=meta["mix"],
               mix_name=meta["mix_name"], mix_code=meta["code"], series_flag=entry.get("series") or SERIES.get(int(meta["mix_order"]), 0x8000),
               long=bool(meta.get("long")), licensed=is_licensed(meta["mix"], source_icon(meta)), filled=filled, preview_priority=PREVIEW_STREAMED, onset_lag_ms=round(lag, 1),
               check="PASS" if not problems else "FAIL", problems=problems, warnings=warnings,
               ratings_estimated=meta.get("ratings_estimated", False), source=src)
    open(os.path.join(built, "check.txt"), "w", encoding="utf-8").write(
        "RESULT: " + out["check"] + "\n" + "\n".join(problems + warnings) + "\n")
    json.dump(out, open(os.path.join(built, "import.json"), "w", encoding="utf-8"), indent=2, ensure_ascii=False)
    return out


def chart_diff(a_path, b_path):
    """Per chart slot: step counts that differ between two chart files ([] = same steps)."""
    def steps(p):
        c = csq.parse(open(p, "rb").read())
        return {f"{ch.style}/{ch.difficulty}": [(pos, st) for pos, st in ch.notes] for ch in c.charts}
    a, b = steps(a_path), steps(b_path)
    out = []
    for slot in sorted(set(a) | set(b)):
        if slot not in a:
            out.append(f"{slot}: only in Extreme")
        elif slot not in b:
            out.append(f"{slot}: only in the mix")
        elif a[slot] != b[slot]:
            out.append(f"{slot}: differs ({len(a[slot])} vs Extreme {len(b[slot])} rows)")
    return out


# ------------------------------------------------------------------ the library action
CARD_BYTES = 0x2000000              # the PC card image (8C)
MAX_SONGS = 505                     # build --songcap's RAM layout limit (docs/song-cap.md)


def _sectors(n):
    return (n + 0x7FF) // 0x800 * 0x800


EST_SONG_BYTES = 76 * 1024          # average stored cost of an imported song (measured over 134: 74.6 KB)
ART_CD = "off"                      # build --art-cd: off, added or all (backgrounds on the CD, not the card)
EST_BK_BYTES = 38 * 1024            # the average stored _bk.cmt, which --art-cd leaves off the card


def est_song_bytes():
    return EST_SONG_BYTES - (EST_BK_BYTES if ART_CD != "off" else 0)


def files_per_song():
    """Flash files one imported song adds on the current engine (EXTREME, MAX2, MAX 5; 5thMIX 4;
    4thMIX PLUS 3), less the background when --art-cd keeps it on the CD."""
    return len(mixprofile.CURRENT.song_files) - (1 if ART_CD != "off" else 0)


def song_flash_parts(built, code=None):
    """What one built song costs on the flash as the build stores it: each song file compressed when
    the engine profile's flags say so, rounded up to whole 2 KB sectors. {kind: bytes, "total": ...}"""
    import konami_lz
    code = code or os.path.basename(os.path.dirname(os.path.abspath(built)))
    parts = {"total": 0}
    for f, _art, _size, flags in mixprofile.CURRENT.song_files:
        name = f.format(c=code)
        path = os.path.join(built, name)
        if not os.path.isfile(path) or (ART_CD != "off" and name.endswith("_bk.cmt")):
            continue
        data = open(path, "rb").read()
        if flags & 0xFF == 1:
            data = konami_lz.compress(data)
        kind = name.replace(code, "").lstrip("_").split(".")[0] or name
        parts[kind] = _sectors(len(data))
        parts["total"] += parts[kind]
    return parts


def song_flash_bytes(built, code=None):
    return song_flash_parts(built, code)["total"]


def card_free(ws, lib):
    """PC card bytes the build can use before the songs already added: free (all-0xFF, untabled)
    sectors of the base card image, plus the files of the stock songs the library removes."""
    P = mixprofile.CURRENT
    man = json.load(open(os.path.join(ws, "manifest.json"), encoding="utf-8"))
    img = open(os.path.join(ws, "base", P.card), "rb").read()
    used = set()
    for e in man["files"]:
        if e["device"] == 1:
            used.update(range(e["sector"], e["sector"] + (e["size"] + 0x7FF) // 0x800))
    ff = b"\xff" * 0x800
    free = sum(0x800 for s in range(len(img) // 0x800) if s not in used and img[s * 0x800:(s + 1) * 0x800] == ff)
    gone = {f"data/mdb/{c}/" for c in lib["remove"]}
    freed = sum(_sectors(e["size"]) for e in man["files"]
                if e["device"] == 1 and any((e.get("path") or "").startswith(g) for g in gone))
    if ART_CD == "all":   # every kept stock background moves to the CD too
        freed += sum(_sectors(e["size"]) for e in man["files"]
                     if e["device"] == 1 and (e.get("path") or "").startswith("data/mdb/")
                     and e["path"].endswith("_bk.cmt") and not any(e["path"].startswith(g) for g in gone))
    return free + freed


def table_files(songcap=True):
    """Flash files the current engine's table can hold: EXTREME 3,071 (with tools/patch/filetable.py);
    MAX2 1,024 (2,048 with --songcap: tools/patch/max2_idcap.py moves the table); MAX, 5thMIX and
    4thMIX PLUS 1,024, all their programs keep in RAM (mixprofile file_table, docs/file-table.md)."""
    P = mixprofile.CURRENT
    if P.clarity:
        return FILE_TABLE_MAX - 1
    return 0x800 if P.id == "max2" and songcap else P.file_table


def limits(ws, lib, max_songs=MAX_SONGS):
    """What is left of each limit before the songs already in the library: dict of counts/bytes."""
    import library
    man = json.load(open(os.path.join(ws, "manifest.json"), encoding="utf-8"))
    P = mixprofile.CURRENT
    # wheel songs only: MAX2's Nonstop/Oni-only records (P.extra_ids) don't count toward --songcap
    n_songs = sum(1 for r in library.stock_mdb(ws).songs()
                  if r.code not in lib["remove"] and r.id not in P.extra_ids) + len(lib["add"])
    used = 0
    for a in lib["add"]:
        b = os.path.join(ws, "library", a["code"], "built")
        used += song_flash_bytes(b, a["code"]) if os.path.isdir(b) else est_song_bytes()
    n_removed_files = (files_per_song() if ART_CD == "all" else len(P.song_files)) * sum(1 for c in lib["remove"] if library.stock_mdb(ws).find(c))   # build drops them
    return dict(songs=max_songs - n_songs,
                files=min(FILE_LIMIT, table_files(max_songs > P.max_song_id)) - len(man["files"]) + n_removed_files
                - files_per_song() * len(lib["add"])
                + (sum(1 for e in man["files"] if (e.get("path") or "").endswith("_bk.cmt")) if ART_CD == "all" else 0),
                card=card_free(ws, lib) - used)


def add_mix(ws, root, mixes=None, prefer="newest", include_stock=False, dry_run=False, limit=None,
            codes=None, exclude=None, log=print, max_songs=MAX_SONGS):
    """Import songs from one or more export roots (root: a path or a list), by priority (mainline
    newest first, then Solo, then spin-offs) until a limit is reached: the song cap (max_songs), the
    flash file table, or the PC card's space. Writes mix-import-report.json/.txt."""
    import library
    lib = library.load(ws)
    m = library.stock_mdb(ws)
    stock = [(r.code, r.title) for r in m.songs() if r.code not in lib["remove"]]
    roots = [root] if isinstance(root, str) else list(root)
    if not mixes:     # dct and tkd only when named with --from-mix
        exclude = set(exclude or ()) | NOT_BY_DEFAULT
    exports = [x for r in roots for x in find_exports(r, mixes, exclude)]
    # home versions bring only console exclusives, never a stand-in for an arcade song
    exports, not_exclusive = console_exclusives(exports, [x for r in roots for x in find_exports(r)])
    if not mixes:     # the omnimix: only the console songs on CONSOLE_KEEP
        not_exclusive += [(m, "not on the omnimix's console list (CONSOLE_KEEP)") for m, _ in exports
                          if is_console(m["mix"]) and norm(m["title"]) not in CONSOLE_KEEP]
        exports = [(m, d) for m, d in exports if not is_console(m["mix"]) or norm(m["title"]) in CONSOLE_KEEP]
    if codes:
        exports = [(mt, d) for mt, d in exports if mt["code"] in codes or f"{mt['mix']}/{mt['code']}" in codes]
    existing = [(a.get("mix"), a.get("mix_code")) for a in lib["add"] if a.get("kind") == "mix"]
    chosen, decisions = choose(exports, stock, prefer, include_stock, existing)
    if limit:
        chosen = chosen[:limit]
    # chart differences against Extreme's version of the songs it already has
    mdb_dir = os.path.join(ws, "files", "data", "mdb")
    dirs = {f"{mt['mix']}/{mt['code']}": d for mt, d in exports}
    for dec in decisions:
        if "extreme" in dec and dec["pick"] in dirs:
            try:
                dec["chart_diff"] = chart_diff(os.path.join(dirs[dec["pick"]], "all.csq"),
                                               os.path.join(mdb_dir, dec["extreme"], "all.csq"))
            except Exception as e:  # noqa: BLE001
                dec["chart_diff"] = [f"not compared: {e}"]
    left = limits(ws, lib, max_songs)
    report = dict(root=[os.path.abspath(r) for r in roots], prefer=prefer, limits_before=dict(left), include_stock=include_stock,
                  mixes=sorted({mt["mix"] for mt, _ in exports}), exports=len(exports),
                  songs=len(decisions), added=[], left_out=[], decisions=decisions,
                  not_exclusive=[dict(song=f"{m['mix']}/{m['code']}", title=m["title"], reason=why)
                                 for m, why in not_exclusive])
    # the limits, checked in fill order; the card estimate for a song not yet built is the export's size
    full = None
    for i, (meta, d) in enumerate(chosen):
        need = est_song_bytes()                     # refined after convert, from the built files
        full = full or ("song cap" if left["songs"] < 1 else "flash file table" if left["files"] < files_per_song()
                        else "PC card space" if left["card"] < need else None)
        if full:
            report["left_out"].append(dict(song=f"{meta['mix']}/{meta['code']}", title=meta["title"], reason=full))
            continue
        left["songs"] -= 1
        left["files"] -= files_per_song()
        left["card"] -= need
    keep = len(chosen) - len(report["left_out"])
    chosen = chosen[:keep]
    for dec in decisions:
        if dec.get("_chosen", -1) >= keep:
            dec["action"] = "left out: " + next((x["reason"] for x in report["left_out"] if x["song"] == dec["pick"]),
                                                "past --limit")
        dec.pop("_chosen", None)
    report["limits_after"] = left
    if not dry_run:
        taken = {r.code for r in m.records} | {a["code"] for a in lib["add"]}
        card_left = limits(ws, lib, max_songs)["card"]
        card_full = False
        for meta, d in chosen:
            if card_full:
                report["left_out"].append(dict(song=f"{meta['mix']}/{meta['code']}", title=meta["title"],
                                               reason="PC card space"))
                continue
            code = meta["code"] if meta["code"] not in taken and re.fullmatch(r"[a-z][a-z0-9]{3}", meta["code"]) \
                else library.make_code(meta["title"], taken, ws)
            taken.add(code)
            entry = dict(code=code, kind="mix", source=os.path.abspath(d), mix=meta["mix"], mix_code=meta["code"],
                         series=meta.get("_series"))
            try:
                out = convert(ws, entry, template=mixprofile.CURRENT.template)
            except Exception as e:  # noqa: BLE001
                log(f"  ! {meta['mix']}/{meta['code']}: {type(e).__name__}: {e}")
                report["added"].append(dict(code=code, from_=f"{meta['mix']}/{meta['code']}", error=str(e)))
                shutil.rmtree(os.path.join(ws, "library", code), ignore_errors=True)
                continue
            cost = song_flash_parts(os.path.join(ws, "library", code, "built"), code)
            if cost["total"] > card_left:
                log(f"  ! {meta['mix']}/{meta['code']}: needs {cost['total'] // 1024} KB of PC card, "
                    f"{max(0, card_left) // 1024} KB left; stopping here")
                report["left_out"].append(dict(song=f"{meta['mix']}/{meta['code']}", title=meta["title"],
                                               reason="PC card space", bytes=cost["total"]))
                shutil.rmtree(os.path.join(ws, "library", code), ignore_errors=True)
                card_full = True
                continue
            card_left -= cost["total"]
            lib["add"].append(entry)
            library.save(ws, lib)
            report["added"].append(dict(code=code, from_=f"{meta['mix']}/{meta['code']}", title=meta["title"],
                                        check=out["check"], warnings=out["warnings"]))
            log(f"  + {code}  {meta['title'][:40]:40} from {meta['mix']}/{meta['code']}  {out['check']}")
    json.dump(report, open(os.path.join(ws, "mix-import-report.json"), "w", encoding="utf-8"), indent=1,
              ensure_ascii=False)
    with open(os.path.join(ws, "mix-import-report.txt"), "w", encoding="utf-8") as f:
        f.write(f"mixes: {', '.join(report['mixes'])}\n")
        f.write(f"room before: {report['limits_before']}; after: {report['limits_after']}\n")
        f.write(f"{len(exports)} exported versions, {len(decisions)} distinct songs, "
                f"{sum(1 for x in decisions if x['action'].startswith('add'))} to add\n\n")
        for x in decisions:
            f.write(f"{x['action'][:60]:60} {x['pick']:16} {x['title']}"
                    + (f"   (also {', '.join(x['others'])})" if x["others"] else "")
                    + (f"   [near Extreme {x['near_extreme']}]" if x.get("near_extreme") else "") + "\n")
            for dline in x.get("chart_diff", []):
                f.write(f"{'':62}chart {dline}\n")
        if report["left_out"]:
            f.write(f"\nLeft out ({len(report['left_out'])}; fill order: mainline newest first, Solo, spin-offs):\n")
            for x in report["left_out"]:
                f.write(f"  {x['song']:18} {x['title'][:40]:40} {x['reason']}\n")
        if report["not_exclusive"]:
            f.write(f"\nHome version songs not imported, not console exclusives ({len(report['not_exclusive'])}):\n")
            for x in report["not_exclusive"]:
                f.write(f"  {x['song']:22} {x['title'][:40]:40} {x['reason']}\n")
        if report["added"]:
            f.write("\nImported songs and their warnings (sync, art, charts, audio, notes from the export):\n")
            for a in report["added"]:
                f.write(f"{a['code']:6} {a['from_']:18} {a.get('title', '')}  "
                        f"{a.get('check', 'ERROR ' + a.get('error', ''))}\n")
                for w in a.get("warnings", []):
                    f.write(f"{'':8}- {w}\n")
    return report
