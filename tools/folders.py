"""Custom Select Music folders for EXTREME builds (build --folders FILE).

The version sort (Select Music's folder view, the omnimix default) normally files each song under
the mix of its lowest series bit. With --folders, the build decides every song's folder: custom
folders listed in FILE take their songs first, and every other song stays in its version folder.
The program side is tools/patch/folderwheel.py; see docs/builder.md "Custom folders".

FILE is JSON:

    {"place": "first",                       # custom folders before the version folders (or "last")
     "folders": [
       {"name": "LICENSED", "licensed": true},
       {"name": "CONSOLE", "mix": ["cs-*"]},
       {"name": "KONAMI|ORIGINALS", "songs": ["abso", "maxx"]},
       {"name": "OTHER BEMANI", "version": ["beatmania", "beatmania IIDX", "pop'n music"]}]}

or TSV, one folder per line: NAME, a tab, then items separated by spaces or tabs:

    @place	first
    LICENSED	licensed
    CONSOLE	mix:cs-*
    KONAMI|ORIGINALS	abso maxx

Rules (a song matching any rule of a folder is in it; the first folder that matches wins):
  songs / a bare code        those song codes
  mix / mix:GLOB             songs imported from a mix (library.json "mix", e.g. max2, cs-*)
  version / version:NAME     songs whose version folder is NAME (mdb.SERIES_BITS names, any case)
  licensed / licensed        licensed songs (record icon 26..29, the game's own random filter)
  stock / stock, added       the engine's own songs / every imported song

A song is in one folder only: a custom folder takes its songs out of their version folders.
"|" in a name breaks the label onto two lines. Labels are drawn here (Arial Black, the label
texture's own 16 colours) into free cells of the label texture gpct/select/msla2_16: the one cell
the stock game leaves empty, plus the cells of version folders this build leaves empty.
"""
import fnmatch
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "patch"))
sys.path.insert(0, os.path.join(HERE, "disc"))

import folderwheel as fpatch      # noqa: E402  tools/patch/folderwheel.py

LABEL_TEX = "gpct/select/msla2_16"
CELL_W, CELL_H = 192, 32
CELLS = [(u, v) for u in (0, 192, 384) for v in range(0, 224, 32)]    # 21 cells, 3x7
LICENSED_ICONS = range(26, 30)
RANDOM_FLAG = 0x2                 # the version sort leaves these out (docs/mixes-newer.md)
FONTS = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
FONT = "ariblk.ttf"


class FolderError(Exception):
    pass


def _version_names():
    import mdb
    bits = [b for b in sorted(mdb.SERIES_BITS) if b >= 0x200]
    return bits, [mdb.SERIES_BITS[b] for b in bits]


def version_index(flags, bits):
    """Index of the song's version folder (lowest series bit from 0x200 up), or None."""
    for i, b in enumerate(bits):
        if flags & b:
            return i
    return None


# ---------------------------------------------------------------- the folder file
def load(path):
    text = open(path, encoding="utf-8-sig").read()
    if path.lower().endswith(".json") or text.lstrip().startswith("{"):
        spec = json.loads(text)
    else:
        spec = {"place": "last", "folders": []}
        for n, line in enumerate(text.splitlines(), 1):
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            if "\t" not in line:
                raise FolderError(f"{path}:{n}: NAME, a tab, then the songs or rules")
            name, rest = line.split("\t", 1)
            items = rest.replace("\t", " ").split()
            if name.strip() == "@place":
                spec["place"] = items[0] if items else "last"
                continue
            f = {"name": name.strip()}
            for it in items:
                k, _, v = it.partition(":")
                if k in ("mix", "version") and v:
                    f.setdefault(k, []).append(v.replace("_", " ") if k == "version" else v)
                elif k in ("licensed", "stock", "added") and not v:
                    f[k] = True
                else:
                    f.setdefault("songs", []).append(it)
            spec["folders"].append(f)
    if spec.get("place", "last") not in ("first", "last"):
        raise FolderError(f"{path}: place is first or last, not {spec.get('place')!r}")
    seen = set()
    for f in spec.get("folders", []):
        name = (f.get("name") or "").strip()
        if not name or len(name) > 40:
            raise FolderError(f"{path}: every folder needs a name of 1-40 characters ({name!r})")
        if name.upper() in seen:
            raise FolderError(f"{path}: folder {name!r} is listed twice")
        seen.add(name.upper())
        if not any(f.get(k) for k in ("songs", "mix", "version", "licensed", "stock", "added")):
            raise FolderError(f"{path}: folder {name!r} has no songs or rules")
    return spec


# ---------------------------------------------------------------- assignment
class Plan:
    def __init__(self):
        self.folders = []        # [(name, kind 'version'|'custom', count)] in wheel order
        self.entries = []        # label table entries [(slot, u, v)], folder 1..n
        self.labels = []         # [(name, (u, v))] cells to draw
        self.songs = {}          # code -> folder number
        self.report = []


def plan(records, added, stock_entries, spec):
    """records: the build's song records (mdb.Record); added: {code: library.json add entry};
    stock_entries: the program's 20 label entries (fpatch.stock_entries)."""
    bits, vnames = _version_names()
    lowered = {n.lower(): i for i, n in enumerate(vnames)}
    custom = spec.get("folders", [])
    for f in custom:
        for v in f.get("version", []):
            if v.lower() not in lowered:
                raise FolderError(f"folder {f['name']!r}: no version folder {v!r} "
                                  f"(one of: {', '.join(vnames)})")
    codes = {r.code for r in records}
    for f in custom:
        missing = [c for c in f.get("songs", []) if c not in codes]
        if missing:
            print(f"folders: {f['name']}: not in this build: {', '.join(missing)}")

    def matches(f, r, vi):
        if r.code in f.get("songs", []):
            return True
        a = added.get(r.code)
        if a and any(fnmatch.fnmatchcase(a.get("mix") or "", g) for g in f.get("mix", [])):
            return True
        if vi is not None and vnames[vi].lower() in [v.lower() for v in f.get("version", [])]:
            return True
        if f.get("licensed") and r.icon in LICENSED_ICONS:
            return True
        if f.get("stock") and r.code not in added:
            return True
        return bool(f.get("added") and r.code in added)

    members = {("c", i): [] for i in range(len(custom))}
    members.update({("v", i): [] for i in range(len(vnames))})
    other, hidden = [], []
    for r in records:
        if r.flags & RANDOM_FLAG:                  # RANDOM: never on the version wheel
            hidden.append(r)
            continue
        vi = version_index(r.flags, bits)
        for i, f in enumerate(custom):
            if matches(f, r, vi):
                members[("c", i)].append(r)
                break
        else:
            (members[("v", vi)] if vi is not None else other).append(r)

    p = Plan()
    vorder = [("v", i) for i in range(len(vnames)) if members[("v", i)]]
    corder = [("c", i) for i in range(len(custom)) if members[("c", i)]]
    for i in range(len(custom)):
        if not members[("c", i)]:
            p.report.append(f"folder {custom[i]['name']!r} has no songs in this build; left out")
    order = corder + vorder if spec.get("place") == "first" else vorder + corder
    groups = [(k, members[k]) for k in order]
    if other:                                      # no series bit: stock shows a garbled label
        groups.append((("o", 0), other))
    if len(groups) > fpatch.MAX_FOLDERS:
        raise FolderError(f"{len(groups)} folders; the program's table holds {fpatch.MAX_FOLDERS}")
    used = {tuple(stock_entries[i][1:]) for kind, i in vorder}
    free = [(384, 192)] + [tuple(e[1:]) for e in stock_entries]          # the stock spare cell first
    free = [c for c in dict.fromkeys(free) if c not in used]
    need = sum(1 for (kind, _), _ in groups if kind != "v")
    if need > len(free):
        raise FolderError(f"{need} custom folder labels but only {len(free)} free cells in {LABEL_TEX} "
                          f"(21 cells; {len(vorder)} taken by version folders). Merge version folders "
                          "into a custom folder with a version rule to free their cells")
    for n, ((kind, i), recs) in enumerate(groups, 1):
        if kind == "v":
            name, entry = vnames[i], tuple(stock_entries[i])
        else:
            name = custom[i]["name"] if kind == "c" else "OTHER"
            cell = free.pop(0)
            entry = (fpatch.LABEL_SLOT, cell[0], cell[1])
            p.labels.append((name, cell))
        p.entries.append(entry)
        p.folders.append((name, "version" if kind == "v" else "custom", len(recs)))
        for r in recs:
            p.songs[r.code] = n
    for r in hidden:
        p.songs[r.code] = 1
    p.report.append("folders: " + ", ".join(f"{name.replace('|', ' ')} ({c})" for name, _, c in p.folders))
    return p


def set_records(mdb_obj, p):
    """Record +0x1a = rank | folder << 10 (the rank wheelsort.set_ranks wrote)."""
    for r in mdb_obj.songs():
        r.pad_1a = fpatch.pack(r.pad_1a & ((1 << fpatch.RANK_BITS) - 1), p.songs[r.code])


# ---------------------------------------------------------------- label art
def _font(size):
    from PIL import ImageFont
    return ImageFont.truetype(os.path.join(FONTS, FONT), size)


def render_label(name, fill_top=(255, 176, 40), fill_bottom=(200, 96, 0), ink=(0, 0, 0)):
    """An RGBA 192x32 label: heavy capitals in an orange ramp with a black outline, as the stock
    labels. '|' breaks the line; a long single name wraps at its middle space."""
    from PIL import Image, ImageDraw
    S = 4                                                     # drawn 4x, then reduced
    W, H = CELL_W * S, CELL_H * S
    text = name.upper()
    lines = [l.strip() for l in text.split("|")] if "|" in text else [text]
    probe = ImageDraw.Draw(Image.new("L", (1, 1)))
    if len(lines) == 1 and " " in text and probe.textlength(text, font=_font(20 * S)) > (CELL_W - 8) * S:
        words = text.split()
        best = min(range(1, len(words)), key=lambda k: abs(len(" ".join(words[:k])) - len(" ".join(words[k:]))))
        lines = [" ".join(words[:best]), " ".join(words[best:])]
    lh = min((CELL_H - 2) * S // len(lines), 22 * S)          # line box; one line no taller than stock
    size = int(lh * 1.25)
    while size > 6 * S:
        f = _font(size)
        if max(probe.textlength(l, font=f) for l in lines) <= (CELL_W - 8) * S and \
                f.getbbox("H")[3] - f.getbbox("H")[1] <= lh - 3 * S:
            break
        size -= S // 2
    f = _font(size)
    cap_top, cap_bot = f.getbbox("H")[1], f.getbbox("H")[3]
    capH = cap_bot - cap_top
    mask = Image.new("L", (W, H), 0)
    md = ImageDraw.Draw(mask)
    outline = Image.new("L", (W, H), 0)
    od = ImageDraw.Draw(outline)
    total = lh * len(lines)
    y0 = (H - total) // 2
    for k, l in enumerate(lines):
        x = (W - probe.textlength(l, font=f)) / 2
        y = y0 + k * lh + (lh - capH) / 2 - cap_top
        od.text((x, y), l, font=f, fill=255, stroke_width=int(1.6 * S), stroke_fill=255)
        md.text((x, y), l, font=f, fill=255)
    grad = Image.new("RGB", (W, H))
    gd = ImageDraw.Draw(grad)
    for y in range(H):
        t = min(1.0, max(0.0, (y - y0) / max(1, total)))
        gd.line([(0, y), (W, y)], fill=tuple(int(a + (b - a) * t) for a, b in zip(fill_top, fill_bottom)))
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    img.paste(Image.new("RGBA", (W, H), ink + (255,)), (0, 0), outline)
    img.paste(grad, (0, 0), mask)
    return img.resize((CELL_W, CELL_H), Image.LANCZOS)


def draw_labels(tim_bytes, labels):
    """New TIM bytes with each (name, (u, v)) label drawn into its cell, in the texture's palette."""
    import theme
    t = theme.parse_tim(tim_bytes)
    if t["bpp"] != 0 or t["width"] < 576 or t["h"] < 224:
        raise FolderError(f"{LABEL_TEX}: expected a 4-bit 576x224 texture, got {t['width']}x{t['h']}")
    pals = theme.palettes(t)
    pal = pals[0]
    opaque = [(i, theme.to_rgba(c)[:3]) for i, c in enumerate(pal) if c != 0]
    if not opaque:
        raise FolderError(f"{LABEL_TEX}: its palette has no opaque colour")
    idx = theme.indices(t)
    W = t["width"]

    def nearest(rgb):
        return min(opaque, key=lambda o: sum((a - b) ** 2 for a, b in zip(o[1], rgb)))[0]

    cache = {}
    for name, (u, v) in labels:
        im = render_label(name)
        for y in range(CELL_H):
            for x in range(CELL_W):
                r, g, b, a = im.getpixel((x, y))
                if a < 110:
                    c = 0
                else:
                    if a < 255:                            # edge: blend toward the outline colour
                        r, g, b = (r * a) // 255, (g * a) // 255, (b * a) // 255
                    c = cache.get((r, g, b))
                    if c is None:
                        c = cache[(r, g, b)] = nearest((r, g, b))
                idx[(v + y) * W + u + x] = c
    return theme.build_tim(t, idx, pals)


def preview(labels, path):
    """A PNG of the labels as drawn (for reports), before palette reduction."""
    from PIL import Image
    sheet = Image.new("RGBA", (CELL_W, CELL_H * len(labels)), (40, 40, 40, 255))
    for k, (name, _) in enumerate(labels):
        im = render_label(name)
        sheet.paste(im, (0, k * CELL_H), im)
    sheet.save(path)


def label_png(tim_bytes, path):
    """The whole label texture as a PNG, after palette reduction."""
    import theme
    from PIL import Image
    t = theme.parse_tim(tim_bytes)
    pal0 = theme.palettes(t)[0]
    im = Image.new("RGBA", (t["width"], t["h"]))
    im.putdata([theme.to_rgba(pal0[i]) for i in theme.indices(t)])
    im.save(path)


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "preview":
        preview([(n, None) for n in sys.argv[3:]], sys.argv[2])
        print("wrote", sys.argv[2])
    elif len(sys.argv) == 3 and sys.argv[1] == "check":
        s = load(sys.argv[2])
        print(f"{len(s['folders'])} folders, place {s.get('place', 'last')}")
    else:
        print(__doc__)
        print("  python tools/folders.py check FILE\n  python tools/folders.py preview OUT.png NAME [NAME ...]")
        sys.exit(2)
