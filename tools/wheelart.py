#!/usr/bin/env python3
"""Dump every mix's song-select art as PNG, one folder per mix, plus a to-do list per theme.

    python tools/wheelart.py dump [--out Source/wheelart] [--songlist docs/songlists/extreme-omnimix.csv]
    python tools/wheelart.py design [--workspace WS]    # after dump: Claude Design packs, see below

Reads the art that is already decoded to PNG: the stock workspaces (Source/refs/ws-<mix>,
made by tools/stockcheck.py) for the five engines, and the mix exports (Source/exports/<mix>)
for the mixes that only supply songs. Writes Konami data, so the output goes under Source/.

Layout:
    <out>/<mix>/<kind>/<code>.png      the mix's own art, at its own size
    <out>/<mix>/songs.csv              code, title, artist, and which kinds the song has
                                       (artists from Source/catalogue.csv: tools/catalogue.py build)
    <out>/<mix>/todo.csv               (theme mixes) songs on the song list with no art in this
                                       mix, and which other mixes have art for them
    <out>/kinds.csv                    every kind: size, colours, where the game draws it
    <out>/design/<theme>/              (design) EXTREME, MAX2, MAX, 5th: style.md (measured from the
                                       theme's real title strips), prompt.md (for Claude Design),
                                       reference/ + reference_x4/ (24 strips and what they say),
                                       sheets/ (every real strip), songs.csv (every picked song in
                                       Source/catalogue.csv, under the build's codes with --workspace),
                                       redo.csv + redo.md (strips to recreate: the codes in
                                       <out>/strip-titles.tsv, code/title/artist/reason, whose text
                                       overrides the catalogue's)

Kinds:
    banner        256x80   EXTREME/MAX2/MAX/EuroMIX2 _th: big banner of the highlighted song
    banner_small  128x40   _ta: small banner (stage, result; 5thMIX's Select Music banner)
    title_strip   192x32   _nm: the title/artist row on the wheel, at most 16 colours
    wheel_banner  192x55   4thMIX PLUS / 3rdMIX / EuroMIX _ta.cmt: the slanted wheel banner
    solo_logo     192x96   Solo 2000 _ta.cmt
    disc_label    112x40   DS featuring TRUE KiSS DESTiNATiON mussel_label_NN.lz
"""
import argparse
import csv
import glob
import json
import os
import shutil

from PIL import Image

sys_path = os.path.dirname(os.path.abspath(__file__))

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCE = os.environ.get("DDRSHINE_SOURCE") or os.path.join(REPO, "Source")

KINDS = {
    "banner": ((256, 80), 256, "big banner of the highlighted song (EXTREME, MAX2, MAX)"),
    "banner_small": ((128, 40), 256, "small banner: stage and result; 5thMIX's Select Music banner"),
    "title_strip": ((192, 32), 16, "title/artist row on the song wheel; black background, 16 colours"),
    "wheel_banner": ((192, 55), 256, "slanted banner on the song wheel (4thMIX PLUS, 3rdMIX, EuroMIX)"),
    "solo_logo": ((192, 96), 256, "Solo 2000 song logo"),
    "disc_label": ((112, 40), 256, "DS featuring TRUE KiSS DESTiNATiON: the song's disc label on the select wheel"),
}

# engines: (workspace, {file suffix: kind}); the theme mixes, which get a to-do list
ENGINES = {
    "extreme": ("ws-extreme", {"_th.tim": "banner", "_ta.tim": "banner_small", "_nm.tim": "title_strip"}),
    "max2": ("ws-max2", {"_th.tim": "banner", "_ta.tim": "banner_small", "_nm.tim": "title_strip"}),
    "max": ("ws-max", {"_th.tim": "banner", "_ta.tim": "banner_small", "_nm.tim": "title_strip"}),
    "5th": ("ws-5th", {"_ta.cmt": "banner_small", "_nm.cmt": "title_strip"}),
    "4thplus": ("ws-4thplus", {"_ta.cmt": "wheel_banner"}),
}
# export-only mixes: {export file: kind}; only files decoded from the mix's own art
EXPORTS = {
    "euromix2": {"banner.png": "banner", "banner_small.png": "banner_small", "title.png": "title_strip"},
    "3rdplus": {"logo.png": "wheel_banner"},
    "3rdkorea": {"logo.png": "wheel_banner"},
    "euromix1": {"logo.png": "wheel_banner"},
    "solo2000": {"logo.png": "solo_logo"},
    "dr": {},
    "dct": {},
    "tkd": {"label.png": "disc_label"},
}


def titles(mix):
    """code -> title from the mix's export (every song of the mix is exported)."""
    out = {}
    for f in glob.glob(os.path.join(SOURCE, "exports", mix, "*", "meta.json")):
        m = json.load(open(f, encoding="utf-8"))
        out[m["code"]] = m["title"]
    return out


def native_art(mix, export_files):
    """code -> {kind: native file path} for an export-only mix; skips art the exporter made."""
    art = {}
    for d in glob.glob(os.path.join(SOURCE, "exports", mix, "*", "")):
        meta = os.path.join(d, "meta.json")
        if not os.path.exists(meta):
            continue
        m = json.load(open(meta, encoding="utf-8"))
        src = (m.get("source") or {}).get("files", {})
        for fn, kind in export_files.items():
            p = os.path.join(d, fn)
            if os.path.exists(p) and fn in src:          # listed in source.files = decoded, not generated
                art.setdefault(m["code"], {})[kind] = p
    return art


def engine_art(ws, suffixes):
    art = {}
    for suf, kind in suffixes.items():
        for p in glob.glob(os.path.join(SOURCE, "refs", ws, "files", "data", "mdb", "*", "*" + suf + ".png")):
            code = os.path.basename(p)[: -len(suf + ".png")]
            art.setdefault(code, {})[kind] = p
    return art


def songlist(path):
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def artists():
    """(mix, code) and code -> artist, from Source/catalogue.csv (tools/catalogue.py build)."""
    import sys
    sys.path.insert(0, sys_path)
    import catalogue
    out = {}
    for r in catalogue.rows():                     # every row: spin-offs reuse codes (DCT's them, snow)
        if not r["code"]:
            continue
        out.setdefault(r["code"], r["artist"])
        out["title:" + catalogue.norm(r["title"])] = r["artist"]
        for v in r["versions"].split():
            out[tuple(v.split("/", 1))] = r["artist"]
    return out, catalogue.norm


def cmd_dump(args):
    out = os.path.abspath(args.out)
    os.makedirs(out, exist_ok=True)
    mixes = {}
    for mix, (ws, sufs) in ENGINES.items():
        if not os.path.isdir(os.path.join(SOURCE, "refs", ws)):
            print(f"  {mix}: no {ws} (run tools/stockcheck.py {mix} once); skipped")
            continue
        mixes[mix] = engine_art(ws, sufs)
    for mix, files in EXPORTS.items():
        if os.path.isdir(os.path.join(SOURCE, "exports", mix)):
            mixes[mix] = native_art(mix, files)

    sl = songlist(args.songlist)
    art_of, tnorm = artists()
    title_of = {r["code"]: r["title"] for r in sl}

    def who(mix, code):                # the importer renames a code that clashes (maka, puta): by title then
        return (art_of.get((mix, code)) or art_of.get(code)
                or art_of.get("title:" + tnorm(title_of.get(code, ""))) or "")
    ext_titles = {r["code"]: r["title"] for r in sl}
    for mix, art in mixes.items():
        d = os.path.join(out, mix)
        shutil.rmtree(d, ignore_errors=True)
        names = titles(mix) or {}
        if mix == "extreme":
            names = {r["code"]: r["title"] for r in sl if r["origin"] == "stock EXTREME"}
        kinds = sorted({k for a in art.values() for k in a})
        for code, a in art.items():
            for kind, p in a.items():
                os.makedirs(os.path.join(d, kind), exist_ok=True)
                Image.open(p).convert("RGBA").save(os.path.join(d, kind, code + ".png"))
        codes = sorted(set(art) | set(names))
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "songs.csv"), "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["code", "title", "artist"] + kinds)
            for c in codes:
                w.writerow([c, names.get(c, ""), who(mix, c)] + ["y" if k in art.get(c, {}) else "" for k in kinds])
        n = sum(len(a) for a in art.values())
        print(f"  {mix}: {len(codes)} songs, {n} images ({', '.join(kinds) or 'no art decoded'})")

    # to-do per theme: every song on the list without this mix's art, and where other art exists
    for mix in ENGINES:
        if mix not in mixes:
            continue
        need = sorted({k for a in mixes[mix].values() for k in a})
        rows = []
        for r in sl:
            have = mixes[mix].get(r["code"], {})
            missing = [k for k in need if k not in have]
            if not missing:
                continue
            elsewhere = [m for m, a in mixes.items() if m != mix and r["code"] in a]
            rows.append([r["id"], r["code"], r["title"], who("extreme", r["code"]), r["origin"], " ".join(missing),
                         " ".join(elsewhere)])
        with open(os.path.join(out, mix, "todo.csv"), "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["id", "code", "title", "artist", "origin", "missing", "art_in_other_mixes"])
            w.writerows(rows)
        print(f"  {mix} theme: {len(rows)} of {len(sl)} songs need art ({' '.join(need)})")

    with open(os.path.join(out, "kinds.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["kind", "width", "height", "max_colours", "where"])
        for k, ((wd, ht), cols, where) in KINDS.items():
            w.writerow([k, wd, ht, cols, where])
    print("wrote", out)


# ---- design packs: a style per theme from its real title strips, and the whole song list to draw

STYLES = {
    "extreme": dict(
        name="DDR EXTREME", slash="/ ",
        face="upright (not italic), very wide, extra-heavy extended sans: rounded, chunky letters with "
             "tight spacing (close free fonts: Archivo Black or Arial Black, stretched wider)",
        glow="a soft dark-olive glow/outline 1-2 px wide around every letter",
        notes="Short titles are set huge and wide. Long titles keep the weight and get narrower, or wrap onto "
              "two smaller lines before the artist line."),
    "max2": dict(
        name="DDRMAX2", slash="/ ",
        face="heavy italic grotesque (like Helvetica Black Oblique or Arial Black Italic), slightly "
             "condensed, strong forward slant",
        glow="a dark-olive outline/glow about 1-2 px wide",
        notes="Subtitles in parentheses are small italic caps squeezed between the title and artist lines, "
              "often touching both."),
    "max": dict(
        name="DDRMAX", slash="/",
        face="heavy italic grotesque, the same family as DDRMAX2 (Helvetica Black Oblique / Arial Black "
             "Italic), with a slightly softer, wider glow",
        glow="a dark-olive glow about 2 px wide",
        notes="The artist line has no space after the slash: /ARTIST."),
    "5th": dict(
        name="DDR 5thMIX", slash="/",
        face="squared techno display italic: square counters, cut corners, extended letters, strongly "
             "slanted (in the family of Eurostile Extended Black Italic, Microgramma or Orbitron Black, "
             "slanted)",
        glow="a thick dark-olive outline about 2 px wide (more outline than the other themes)",
        notes="Long titles are squeezed horizontally hard rather than shrunk; the artist line uses the same "
              "techno italic, with no space after the slash: /Artist."),
}
REF_COUNT = 24


def split_title(t):
    """'LOVIN' YOU (ROB SEARLE CLUB MIX)' -> ('LOVIN' YOU', '(ROB SEARLE CLUB MIX)')."""
    t = t.strip()
    if t.endswith(")") and "(" in t[1:]:
        i = t.rfind("(")
        if t[:i].strip():
            return t[:i].strip(), t[i:]
    return t, ""


def strip_bands(path):
    """rows of bright fill, as (top, bottom) bands: one band per text line."""
    im = Image.open(path).convert("L")
    w, h = im.size
    px = im.load()
    rows = [any(px[x, y] >= 200 for x in range(w)) for y in range(h)]
    out, start = [], None
    for y, r in enumerate(rows + [False]):
        if r and start is None:
            start = y
        if not r and start is not None:
            out.append((start, y - 1))
            start = None
    return out


def sheet(paths, labels, dest, scale=2, cols=3):
    cw, ch = 192 * scale, 32 * scale + 14
    rows = (len(paths) + cols - 1) // cols
    img = Image.new("RGB", (cols * (cw + 6), rows * ch), (48, 48, 48))
    from PIL import ImageDraw
    d = ImageDraw.Draw(img)
    for i, (p, lab) in enumerate(zip(paths, labels)):
        x, y = (i % cols) * (cw + 6), (i // cols) * ch
        img.paste(Image.open(p).convert("RGB").resize((192 * scale, 32 * scale), Image.NEAREST), (x, y))
        d.text((x + 2, y + 32 * scale + 1), lab[:60], fill=(200, 200, 200))
    img.save(dest)


def cmd_design(args):
    sys_import = __import__("sys")
    sys_import.path.insert(0, sys_path)
    import catalogue
    root = os.path.abspath(args.out)
    out = os.path.join(root, "design")
    picks = [r for r in catalogue.rows() if r["pick"] == "1"]
    over = {}                                      # code -> (title, artist): strip text overrides
    op = os.path.join(root, "strip-titles.tsv")
    if os.path.exists(op):
        with open(op, encoding="utf-8") as f:
            for r in csv.DictReader((l for l in f if not l.startswith("#")), delimiter="\t"):
                over[r["code"]] = (r["title"], r.get("artist") or "", r.get("reason") or "")
    built = {}                                     # (mix, mix code) -> code in the build (clashes renamed)
    if args.workspace:
        lib = json.load(open(os.path.join(args.workspace, "library.json"), encoding="utf-8"))
        built = {(a["mix"], a["mix_code"]): a["code"] for a in lib.get("add", []) if a.get("mix")}
    if not picks:
        raise SystemExit("no picked songs in Source/catalogue.csv (tools/catalogue.py build; pick column)")
    import statistics
    for th, st in STYLES.items():
        src = os.path.join(root, th, "title_strip")
        strips = sorted(glob.glob(os.path.join(src, "*.png")))
        if not strips:
            print(f"  {th}: no title strips in {src} (run: wheelart.py dump); skipped")
            continue
        with open(os.path.join(root, th, "songs.csv"), encoding="utf-8") as f:
            known = {r["code"]: r for r in csv.DictReader(f)}
        d = os.path.join(out, th)
        shutil.rmtree(d, ignore_errors=True)
        for sub in ("reference", "reference_x4", "sheets"):
            os.makedirs(os.path.join(d, sub))

        # measure: palette, colours per strip, line bands
        from collections import Counter
        pal, ncol, bands = Counter(), [], Counter()
        info = {}
        for p in strips:
            px = list(Image.open(p).convert("RGB").getdata())
            pal.update(px)
            ncol.append(len(set(px)))
            b = tuple(strip_bands(p))
            bands[b] += 1
            info[p] = b
        tot = sum(pal.values())

        # references: spread over the layouts (1 line, title+subtitle, two-line title) and title lengths
        code_of = lambda p: os.path.basename(p)[:-4]
        def text_of(p):
            k = known.get(code_of(p), {})
            return k.get("title", ""), k.get("artist", "")
        cand = [p for p in strips if text_of(p)[0]]
        three = [p for p in cand if len(info[p]) == 3]
        two = sorted([p for p in cand if len(info[p]) == 2], key=lambda p: len(text_of(p)[0]))
        n3 = min(len(three), REF_COUNT // 3)
        pick3 = three[:: max(1, len(three) // n3)][:n3] if n3 else []
        n2 = REF_COUNT - len(pick3)
        pick2 = two[:: max(1, len(two) // n2)][:n2]
        refs = sorted(set(pick2 + pick3), key=code_of)
        with open(os.path.join(d, "reference", "index.csv"), "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["file", "title", "artist", "what the strip shows"])
            for p in refs:
                t, a = text_of(p)
                main, subt = split_title(t)
                shows = f"line 1: {main}" + (f" | small line: {subt}" if subt else "") + f" | artist line: {st['slash']}{a}"
                w.writerow([code_of(p) + ".png", t, a, shows])
                shutil.copy(p, os.path.join(d, "reference", code_of(p) + ".png"))
                Image.open(p).convert("RGB").resize((768, 128), Image.NEAREST).save(
                    os.path.join(d, "reference_x4", code_of(p) + ".png"))
        # every real strip on contact sheets, 60 a page, labelled
        for i in range(0, len(strips), 60):
            part = strips[i:i + 60]
            sheet(part, [f"{code_of(p)}  {text_of(p)[0]}" for p in part],
                  os.path.join(d, "sheets", f"all-{i // 60 + 1:02d}.png"))

        # the whole song list, under the codes the build uses
        have = {code_of(p) for p in strips}
        rows = []
        for n, r in enumerate(picks, 1):
            vers = [tuple(v.split("/", 1)) for v in r["versions"].split()]
            code = r["code"]
            if r["status"] != "stock":
                code = next((built[v] for v in vers if v in built), code)
            r = dict(r)
            if code in over:
                r["title"] = over[code][0]
                r["artist"] = over[code][1] or r["artist"]
            main, subt = split_title(r["title"])
            orig = (r["status"] == "stock" and th == "extreme" and r["code"] in have) or \
                any(m == th and c in have for m, c in vers)
            rows.append([n, code, r["title"], main, subt, r["artist"],
                         (st["slash"] + r["artist"]) if r["artist"] else "",
                         "y" if orig else "", code + ".png"])
        dup = sorted({r[1] for r in rows if sum(1 for q in rows if q[1] == r[1]) > 1})
        if dup:
            print(f"  ! {th}: codes shared by two songs (pass --workspace of the omnimix build): {' '.join(dup)}")
        with open(os.path.join(d, "songs.csv"), "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["n", "code", "title", "title_main", "subtitle", "artist", "artist_line",
                        "has_original_strip", "file"])
            w.writerows(rows)
        redo = [r + [over[r[1]][2]] for r in rows if r[1] in over]
        with open(os.path.join(d, "redo.csv"), "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["n", "code", "title", "title_main", "subtitle", "artist", "artist_line",
                        "has_original_strip", "file", "why"])
            w.writerows(redo)
        if redo:
            gen = os.path.join(root, "generated", th, "title_strip")
            open(os.path.join(d, "redo.md"), "w", encoding="utf-8").write(
                f"# Redo: {len(redo)} {st['name']} title strips\n\n"
                f"Upload to Claude Design (all in {d}):\n"
                f"- {os.path.join(d, 'redo.csv')}\n"
                f"- {os.path.join(d, 'style.md')}\n"
                f"- {os.path.join(d, 'reference_x4')} (the whole folder) and "
                f"{os.path.join(d, 'reference', 'index.csv')}\n\n"
                f"Save the exported PNGs into {gen}\n"
                f"(they replace the strips of the same name).\n\n"
                f"## Prompt\n\n"
                f"Same style and rules as before (style.md, the references and the generator you built). Re-render "
                f"only the {len(redo)} rows of redo.csv: their text changed to the game's own spelling (Japanese "
                f"and Korean titles in their own script, and the symbols in BRE∀K DOWN!, CANDY☆ and CANDY♥). "
                f"Use a font with Japanese and Korean glyphs that matches the theme's weight and slant, draw the "
                f"symbols (∀ ☆ ♥ ² →) as glyphs in the same yellow, and export the same way (code.png, 192x32).\n")
        no_artist = [f"{r[1]} ({r[2]})" for r in rows if not r[5]]

        # style sheet
        common = bands.most_common(1)[0][0]
        one = [b for b in bands.elements() if len(b) == 2]
        t_top = statistics.median(b[0][0] for b in one) if one else 2
        t_bot = statistics.median(b[0][1] for b in one) if one else 17
        a_top = statistics.median(b[1][0] for b in one) if one else 22
        a_bot = statistics.median(b[1][1] for b in one) if one else 29
        top_cols = ", ".join(f"#{c[0]:02X}{c[1]:02X}{c[2]:02X} {100 * k / tot:.1f}%" for c, k in pal.most_common(10))
        style = f"""# {st['name']} title strip style (measured from {len(strips)} real strips)

The title strip is the song's row on the Select Music wheel: 192 x 32 pixels, the song title on
top and "{st['slash']}ARTIST" underneath, bright yellow on black.

## Canvas and colour
- Exactly 192 x 32 px, solid black background (#000000), no transparency.
- One colour family only: a yellow ramp where red = green and blue = 0, from black up to #FFFF00.
  At most 16 colours in the final file (real strips use {min(ncol)}-{max(ncol)}).
- Most-used colours: {top_cols}.
- Letter fill: bright yellow #FFFF00 (with a slightly darker yellow, about #E6E600, toward the
  bottom of the letters). Edges: {st['glow']}, in the dark olives (#313100, #202000, #525200).

## Type
- Typeface: {st['face']}.
- {st['notes']}
- Left aligned, starting at x = 0-4 px. Text may run almost to the right edge but never past it;
  long text is narrowed horizontally to fit, never made shorter.

## Layout (pixel rows of the bright letter fill, measured)
- Title + artist (most songs): title rows {t_top:g}-{t_bot:g} (letters about {t_bot - t_top + 1:g} px tall),
  artist rows {a_top:g}-{a_bot:g} (about {a_bot - a_top + 1:g} px tall). Most common exact layout: {list(common)}.
- Title + subtitle + artist: title on top, smaller, then the subtitle in parentheses on a small
  line (about 4-6 px letters), then the artist line at the bottom.
- Long title: two smaller title lines (about 9-10 px letters each) above the artist line, or one
  line narrowed horizontally.
- Artist line: "{st['slash']}" then the artist exactly as written, in the same typeface, smaller.

## Text
Use each song's title and artist exactly as given (case, punctuation, symbols). Japanese titles
stay in Japanese. A song with no artist gets no artist line.
"""
        open(os.path.join(d, "style.md"), "w", encoding="utf-8").write(style)

        prompt = f"""I'm remaking the song-select title strips for an arcade rhythm game theme ({st['name']}),
so every song in my song list has one in the same style. Attached:
- reference_x4/*.png: real strips from this theme, enlarged 4x (the real size is 192x32), with
  reference/index.csv saying exactly what text each one shows;
- sheets/*.png: every real strip of the theme, for the overall feel;
- style.md: the measured style (colours, type, pixel layout);
- songs.csv: all {len(rows)} songs to draw (title_main, subtitle, artist_line, file).

Step 1 - the style. Study the references and style.md and describe the style back to me in a short
list: typeface character, slant, weight, width, the glow/outline, the yellow shading, the line
layouts. Then build a title-strip generator: one 192x32 canvas that draws any title, subtitle and
artist in this style. Use free web fonts (suggestions in style.md) and canvas/CSS effects for the
shading and glow. Show it next to 8 of the references, re-drawing those same songs, so we can
compare them; adjust until they're close. Don't trace or copy the reference pixels: match the
style.

Step 2 - the whole list. Render every row of songs.csv:
- title_main on the title line (fit to the width by narrowing letters horizontally, never by
  making them shorter; if it's very long, use two smaller title lines, as in the references);
- subtitle, if any, on the small line between title and artist;
- artist_line on the bottom line (leave it out when empty);
- text exactly as given, including case, symbols and Japanese.
Show them as a scrollable contact sheet at 2x, 3 per row, with the code under each.

Step 3 - export. A button that downloads a zip of every strip as PNG, 192x32, named by the file
column (code.png), black background, no transparency, yellow only (red = green, blue = 0). I
quantize them to 16 colours afterwards, so keep everything on the yellow ramp.
"""
        open(os.path.join(d, "prompt.md"), "w", encoding="utf-8").write(prompt)
        print(f"  {th}: {len(redo)} strips to redo (redo.csv)")
        print(f"  {th}: {len(strips)} real strips, {len(refs)} references, {len(rows)} songs to draw"
              f" ({sum(1 for r in rows if r[7])} have a real strip in this theme)")
    if picks:
        miss = [f"{r['code']} ({r['title']})" for r in picks if not r["artist"]]
        if miss:
            print(f"  songs with no artist in the catalogue ({len(miss)}): " + ", ".join(miss))
    print("wrote", out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("dump")
    d.add_argument("--out", default=os.path.join(SOURCE, "wheelart"))
    d.add_argument("--songlist", default=os.path.join(REPO, "docs", "songlists", "extreme-omnimix.csv"),
                   help="songs the to-do lists are checked against (default: the 444-song EXTREME omnimix)")
    g = sub.add_parser("design", help="per theme (EXTREME, MAX2, MAX, 5th): references, measured style, "
                                      "the picked song list and a Claude Design prompt, in <out>/design/<theme>/")
    g.add_argument("--out", default=os.path.join(SOURCE, "wheelart"), help="the dump folder (default Source/wheelart)")
    g.add_argument("--workspace", help="the omnimix build's workspace: song codes as the build renamed them")
    args = ap.parse_args()
    {"dump": cmd_dump, "design": cmd_design}[args.cmd](args)


if __name__ == "__main__":
    main()
