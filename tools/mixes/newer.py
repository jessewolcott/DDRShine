"""Extract every song from the SuperDisc's newer mixes into the mix export format (docs/mix-export.md).

Mixes: 4thplus, 5th, max, max2, euromix2 (ids from tools/mixes/superdisc.py). All of them use
Extreme's flash filesystem, chart file (data/mdb/<code>/all.csq), audio table
(data/mp3/mp3_tab.bin) and audio cipher; they differ in the song record layout, the chart
tick rate and modes, and where the art lives. Details: docs/mixes-newer.md.

    python tools/mixes/newer.py list  [MIX ...]          song records as the mix stores them
    python tools/mixes/newer.py export [MIX ...] [--out DIR] [--code CODE ...] [--no-audio]
    python tools/mixes/newer.py check  [--out DIR]        re-read an export and summarize it

Default --out: $DDRSHINE_SOURCE/exports (Konami data: keep it out of git).
"""
import argparse
import json
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "disc"))
sys.path.insert(0, os.path.join(HERE, "..", "..", "lib", "k573tools", "k573"))   # the shared k573 library (git submodule)

import newer_disc as nd  # noqa: E402
import superdisc as sd  # noqa: E402
import csq  # noqa: E402
import k573mp3  # noqa: E402
import mdb as mdbmod  # noqa: E402
import sbs  # noqa: E402
import tim  # noqa: E402

NEWER = ("4thplus", "5th", "max", "max2", "euromix2")
MIX_ORDER = {"4thplus": 4, "5th": 5, "max": 6, "max2": 7, "euromix2": 7.5, "extreme": 8}
# CD folder holding each mix's encrypted audio (mp3_tab byte 15 = 0)
AUDIO_DIR = {"4thplus": "4PL", "5th": "5TH", "max": "6TH/D", "max2": "7TH/D", "euromix2": "E2"}
SLOTS = ("basic", "difficult", "expert", "challenge")        # rating nibbles 0..3, as in Extreme
KIND_SONG = 5
# record flag bit of a long version (costs two stages), per engine: mixprofile.Profile.long_flag.
# EuroMIX 2's program hasn't been checked; none of its songs carries 0x20 either way.
LONG_FLAG = {"extreme": 0x10, "max2": 0x20, "max": 0x20, "5th": 0x1000}

# Record layouts: offsets of the fields Extreme's Record also has (None = the mix lacks it).
# Worked out from songs present in several mixes (AFRONOVA, .59, CANDY): see docs/mixes-newer.md.
LAYOUT = {
    44:  dict(id=0x08, rs=0x10, rd=0x14, rc=0x18, flags=0x1C, bpm=None, series=None, save=None,
              unlock=None, titles=0x24),                    # 4thMIX PLUS (rc: couple ratings)
    48:  dict(id=0x08, rs=0x10, rd=0x14, rc=None, flags=0x18, bpm=0x20, series=0x24, save=0x26,
              unlock=None, titles=0x28),                    # 5thMIX
    100: dict(id=0x08, rs=None, rd=None, rc=None, flags=0x1C, bpm=0x10, series=0x14, save=0x16,
              unlock=0x18, titles=0x5C),                    # DDRMAX: no foot ratings at all
    108: dict(id=0x08, rs=0x1C, rd=0x20, rc=None, flags=0x24, bpm=0x10, series=0x14, save=0x16,
              unlock=0x18, titles=0x64),                    # DDRMAX2, EuroMIX 2
}
STYLE = {0x14: "single", 0x18: "double", 0x16: "couple", 0x24: "battle"}
DIFF = {1: "basic", 2: "difficult", 3: "expert", 4: "beginner", 6: "challenge"}


def default_out():
    return os.path.join(sd.SOURCE if os.path.isdir(sd.SOURCE) else os.path.dirname(nd.dvd_path()),
                        "exports")


# ------------------------------------------------------------------ records
def records(m):
    """Song database records of a mix as dicts (all kinds, file order)."""
    R = m.info["record"]
    L = LAYOUT[R]
    data = m.read("data/mdb/mdb.bin")
    n = 0
    while n * R < len(data) and data[n * R] != 0:
        n += 1
    table = data[(n + 1) * R:]

    def s(off):
        end = table.index(b"\0", off)
        return table[off:end].decode("latin-1")

    out = []
    for i in range(n):
        r = data[i * R:(i + 1) * R]
        u16 = lambda o: struct.unpack_from("<H", r, o)[0]  # noqa: E731
        u32 = lambda o: struct.unpack_from("<I", r, o)[0]  # noqa: E731
        t1, t2 = struct.unpack_from("<II", r, L["titles"])
        out.append(dict(
            index=i, code=r[:6].split(b"\0")[0].decode("ascii"), kind=r[6], icon=r[7], id=u16(L["id"]),
            bpm=(u16(L["bpm"]), u16(L["bpm"] + 2)) if L["bpm"] is not None else None,
            series=u16(L["series"]) if L["series"] is not None else None,
            unlock=u16(L["unlock"]) if L["unlock"] is not None else None,
            rs=u32(L["rs"]) if L["rs"] is not None else None,
            rd=u32(L["rd"]) if L["rd"] is not None else None,
            rc=u32(L["rc"]) if L["rc"] is not None else None,
            flags=u32(L["flags"]), title=s(t1), title_alt=s(t2)))
    return out


# ------------------------------------------------------------------ charts
def read_chart(data: bytes):
    """Parse a mix's all.csq into an Extreme-format Csq: tick rate 150, only single/double
    charts with Extreme's difficulties. Returns (Csq, dropped chart names)."""
    o = 0
    tempo, events, charts, raw, order, dropped = [], [], [], [], [], []
    tick_rate, events_head = 150, 1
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
            style, diff = STYLE.get(mode & 0xFF), DIFF.get(mode >> 8)
            if style not in ("single", "double") or diff is None:
                dropped.append(f"{style or hex(mode & 0xFF)}/{diff or hex(mode >> 8)}")
                o += ln
                continue
            pos = struct.unpack_from(f"<{n}i", body, 6)
            steps = body[6 + 4 * n:6 + 5 * n]
            x = 6 + 5 * n
            x += x & 1
            ends = []
            for st in steps:
                if st == 0:
                    ends.append(body[x])
                    x += 2
            if not any(steps):
                dropped.append(f"{style}/{diff} (empty)")
                o += ln
                continue
            charts.append(csq.Chart(style, diff, list(zip(pos, steps)), ends))
        else:
            raw.append((typ, body))
        order.append(typ)
        o += ln
    if tick_rate != csq.TICK_RATE:
        tempo = [(p, round(t * csq.TICK_RATE / tick_rate)) for p, t in tempo]
    c = csq.Csq(tempo, events, charts, raw, order, csq.TICK_RATE, events_head)
    return c, dropped


def chart_bpms(c):
    """Display BPM range from the tempo map (stops ignored), rounded."""
    vals = []
    for (p0, t0), (p1, t1) in zip(c.tempo, c.tempo[1:]):
        if p1 > p0 and t1 > t0:
            vals.append((p1 - p0) / csq.MEASURE * 4 / ((t1 - t0) / csq.TICK_RATE) * 60)
    if not vals:
        return 0, 0
    return round(min(vals)), round(max(vals))


# ------------------------------------------------------------------ ratings
def nibbles(word):
    return [(word >> (4 * i)) & 0xF for i in range(4)] if word is not None else [0, 0, 0, 0]


def estimate_feet(c, ch):
    """Feet estimate for mixes without ratings (DDRMAX): least-squares fit of Extreme's stock
    ratings on the groove-radar values (radar.compute), 1404 charts; 51% exact, 95% within one foot."""
    import radar
    v, s, a, x, f = radar.compute(c, ch)
    feet = 0.91624 + 0.02122 * s + 0.0038 * v + 0.00107 * x + 0.01812 * a + 0.00016 * f
    return max(1, min(10, round(feet)))


# ------------------------------------------------------------------ audio
def mp3_entries(m):
    tab = m.read("data/mp3/mp3_tab.bin")
    out = {}
    for o in range(0, len(tab) - 23, 24):
        e = tab[o:o + 24]
        if not e[5]:
            break
        name = e[5:13].split(b"\0")[0].decode("ascii")
        out.setdefault((name[0], name[3:]), []).append((name, e))
    return out


def read_audio(m, entry_name, entry):
    k1, k2, k3 = k573mp3.keys_from_entry(entry)
    if entry[15] == 1:                       # stored in flash, not on the CD
        data, src = m.read(f"data/mp3/enc/{entry_name.lower()}.dat"), f"flash data/mp3/enc/{entry_name.lower()}.dat"
    else:
        path = f"{AUDIO_DIR[m.id]}/{entry_name}.DAT"
        data, src = nd.iso().read_file(path), path
    return k573mp3.decrypt_fast(data, k1, k2, k3), src


# ------------------------------------------------------------------ art
ART = {  # export name: (Extreme file suffix, size)
    "banner.png": ("_th.tim", (256, 80)),
    "banner_small.png": ("_ta.tim", (128, 40)),
    "title.png": ("_nm.tim", (192, 32)),
    "bg.png": ("_bk.cmt", (320, 240)),
}


def tim_size(d):
    flags = struct.unpack_from("<I", d, 4)[0]
    o = 8
    if flags & 8:
        o += struct.unpack_from("<I", d, 8)[0]
    _, _, _, w, h = struct.unpack_from("<IHHHH", d, o)
    bpp = {0: 4, 1: 8, 2: 16, 3: 24}[flags & 3]
    return w * 16 // bpp, h, bpp


def read_art(m, code):
    """{export png name: (PIL image, Extreme-format bytes or None, flash name)}"""
    out = {}
    base = f"data/mdb/{code}/{code}"
    cands = {"banner.png": ["_th.tim"], "banner_small.png": ["_ta.tim", "_ta.cmt"],
             "title.png": ["_nm.tim", "_nm.cmt"], "bg.png": ["_bk.cmt"]}
    for png, sufs in cands.items():
        for suf in sufs:
            name = base + suf
            if not m.has(name):
                continue
            try:
                d = m.read(name)
                img, _ = tim.tim_to_image(d)
            except Exception as e:  # noqa: BLE001 - a broken file: carry on without it
                out.setdefault("_errors", []).append(f"{name}: {type(e).__name__}")
                continue
            want_suffix, want_size = ART[png]
            ext = d if (suf == want_suffix and tim_size(d)[:2] == want_size) else None
            out[png] = (img, ext, name)
            break
    return out


def derive_art(art, title):
    """Fill in Extreme's missing image sizes from what the mix has."""
    from PIL import Image
    imgs = {k: v[0] for k, v in art.items()}
    notes = []
    if "banner.png" not in imgs:
        src = imgs.get("banner_small.png")
        if src is not None:
            if src.size == (192, 55):           # 4thMIX: the song-wheel banner is 192x55
                b = Image.new("RGB", (256, 80))
                s = src.convert("RGB").resize((256, round(55 * 256 / 192)), Image.LANCZOS)
                b.paste(s, (0, (80 - s.height) // 2))
                imgs["banner.png"] = b
                imgs["banner_small.png"] = b.resize((128, 40), Image.LANCZOS)
                notes.append("banner: 4thMIX 192x55 wheel banner scaled to 256 wide, letterboxed to 256x80")
            else:
                imgs["banner.png"] = src.convert("RGB").resize((256, 80), Image.LANCZOS)
                notes.append(f"banner: scaled up from the mix's {src.size[0]}x{src.size[1]} banner")
    return imgs, notes


# ------------------------------------------------------------------ export
def song_list(m):
    """Song records with a chart file; duplicates of a code merged (MAX2 keeps a second record
    for a song's Challenge charts). Returns [(code, [records])], plus skipped [(code, reason)]."""
    by, skipped, order = {}, [], []
    for r in records(m):
        if r["kind"] != KIND_SONG:
            skipped.append((r["code"], f"system record (kind {r['kind']})"))
            continue
        if not m.has(f"data/mdb/{r['code']}/all.csq"):
            skipped.append((r["code"], "no chart file in this mix (song listed but not shipped)"))
            continue
        if r["code"] not in by:
            order.append(r["code"])
        by.setdefault(r["code"], []).append(r)
    return [(c, by[c]) for c in order], skipped


def export_song(m, code, recs, out_dir, audio=True, entries=None):
    os.makedirs(out_dir, exist_ok=True)
    main = recs[0]
    notes = []
    raw_chart = m.read(f"data/mdb/{code}/all.csq")
    c, dropped = read_chart(raw_chart)
    if not c.events or c.events[-1][1] != 0x0402 and not any(e == 0x0402 for _, e in c.events):
        notes.append("chart has no song-end event 0x0402")
    open(os.path.join(out_dir, "all.csq"), "wb").write(csq.build(c))

    # ratings: merge every record of the code (max per nibble)
    have = {(ch.style, ch.difficulty) for ch in c.charts}
    ratings = {"single": {}, "double": {}}
    estimated = False
    for style, key in (("single", "rs"), ("double", "rd")):
        best = [0, 0, 0, 0]
        for r in recs:
            best = [max(a, b) for a, b in zip(best, nibbles(r[key]))]
        for i, slot in enumerate(SLOTS):
            if (style, slot) in have:
                if best[i]:
                    ratings[style][slot] = best[i]
                else:
                    ch = next(x for x in c.charts if (x.style, x.difficulty) == (style, slot))
                    ratings[style][slot] = estimate_feet(c, ch)
                    estimated = True
        if (style, "beginner") in have:
            ratings[style]["beginner"] = 1
    if estimated:
        notes.append("feet estimated from step density (the mix stores none)")

    bpm = main["bpm"] if main["bpm"] and main["bpm"][0] else chart_bpms(c)
    if bpm[0] == 999 or bpm[1] == 999:
        notes.append("display BPM is ??? in the mix (999)")

    # audio
    files = {"all.csq": f"data/mdb/{code}/all.csq"}
    key = mdbmod.audio_key(code)
    entries = entries if entries is not None else mp3_entries(m)
    if audio:
        for letter, fname in (("M", "full.mp3"), ("S", "preview.mp3")):
            cand = entries.get((letter, key))
            if not cand:
                if letter == "M":
                    raise ValueError(f"{code}: no full track (M??{key}) in the mix's mp3_tab")
                notes.append("no preview clip in the mix")
                continue
            name, e = cand[0]
            data, src = read_audio(m, name, e)
            open(os.path.join(out_dir, fname), "wb").write(data)
            files[fname] = src

    # art
    art = read_art(m, code)
    notes += [f"art file unreadable, left out: {x}" for x in art.pop("_errors", [])]
    imgs, art_notes = derive_art(art, main["title"])
    notes += art_notes
    for png, img in imgs.items():
        img.save(os.path.join(out_dir, png))
    exts = {png: v for png, v in art.items() if v[1] is not None}
    if exts:
        os.makedirs(os.path.join(out_dir, "extreme"), exist_ok=True)
        for png, (_, data, name) in exts.items():
            open(os.path.join(out_dir, "extreme", code + ART[png][0]), "wb").write(data)
    for png, v in art.items():
        files[png] = v[2]

    clips = []
    for typ, body in c.raw:
        if typ == 5:
            try:
                clips = sbs.timeline(body)[2]
            except struct.error:
                notes.append("movie script unreadable")

    meta = dict(
        format=1, code=code, mix=m.id, mix_name=m.info["name"], mix_order=MIX_ORDER[m.id],
        title=main["title"], title_alt=main["title_alt"] or main["title"], artist="",
        bpm_min=bpm[0], bpm_max=bpm[1], ratings={k: v for k, v in ratings.items() if v},
        ratings_estimated=estimated,
        charts=[f"{ch.style}/{ch.difficulty}" for ch in c.charts], dropped_charts=dropped,
        movie_clips=clips, long=bool(main["flags"] & LONG_FLAG.get(m.id, 0)), notes=notes,
        source=dict(disc=os.path.basename(nd.dvd_path()), onboard="IN/" + m.info["g"],
                    card=("IN/" + m.info["c"]) if m.info["c"] else None, files=files),
        mix_record=dict(id=main["id"], icon=main["icon"], flags=main["flags"], series=main["series"], unlock=main["unlock"],
                        records=len(recs)))
    json.dump(meta, open(os.path.join(out_dir, "meta.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    return meta


def export_mix(mid, out_root, codes=None, audio=True, log=print):
    m = nd.mix(mid)
    songs, skipped = song_list(m)
    entries = mp3_entries(m)
    mix_dir = os.path.join(out_root, mid)
    os.makedirs(mix_dir, exist_ok=True)
    cat = dict(format=1, mix=mid, mix_name=m.info["name"], mix_order=MIX_ORDER[mid], songs=[],
               skipped=[dict(code=c, reason=r) for c, r in skipped])
    for code, recs in songs:
        if codes and code not in codes:
            continue
        try:
            meta = export_song(m, code, recs, os.path.join(mix_dir, code), audio=audio, entries=entries)
            cat["songs"].append(dict(code=code, title=meta["title"], dir=code))
            log(f"  {mid}/{code:5} {meta['title'][:40]:40} {len(meta['charts'])} charts"
                + (f"  dropped {len(meta['dropped_charts'])}" if meta["dropped_charts"] else "")
                + (f"  [{'; '.join(meta['notes'])}]" if meta["notes"] else ""))
        except Exception as e:  # noqa: BLE001
            cat["skipped"].append(dict(code=code, reason=f"export failed: {type(e).__name__}: {e}"))
            log(f"  {mid}/{code}: FAILED {type(e).__name__}: {e}")
    if not codes:
        json.dump(cat, open(os.path.join(mix_dir, "catalogue.json"), "w", encoding="utf-8"), indent=1,
                  ensure_ascii=False)
    return cat


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("list")
    a.add_argument("mix", nargs="*", default=list(NEWER))
    a = sub.add_parser("export")
    a.add_argument("mix", nargs="*", default=list(NEWER))
    a.add_argument("--out", default=None)
    a.add_argument("--code", nargs="*")
    a.add_argument("--no-audio", action="store_true")
    a = sub.add_parser("check")
    a.add_argument("--out", default=None)
    args = ap.parse_args(argv)
    if args.cmd == "list":
        for mid in args.mix:
            m = nd.mix(mid)
            for r in records(m):
                print(f"{mid:9} {r['index']:3} {r['code']:6} kind {r['kind']} id {r['id']:4} bpm {r['bpm']} "
                      f"rs {r['rs'] if r['rs'] is None else hex(r['rs'])} rd {r['rd'] if r['rd'] is None else hex(r['rd'])} "
                      f"flags {r['flags']:#x}  {r['title']!r}")
    elif args.cmd == "export":
        out = args.out or default_out()
        for mid in args.mix:
            cat = export_mix(mid, out, args.code, audio=not args.no_audio)
            print(f"{mid}: {len(cat['songs'])} songs exported, {len(cat['skipped'])} skipped -> {out}")
    elif args.cmd == "check":
        out = args.out or default_out()
        for mid in sorted(os.listdir(out)):
            p = os.path.join(out, mid, "catalogue.json")
            if os.path.isfile(p):
                cat = json.load(open(p, encoding="utf-8"))
                print(f"{mid}: {len(cat['songs'])} songs, {len(cat['skipped'])} skipped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
