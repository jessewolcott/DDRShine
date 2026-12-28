"""Theme textures: export the game's UI graphics to PNG and rebuild them from edited PNGs.

The program loads its UI textures through the bind table data/tex/rembind.bin (151 entries:
id, VRAM x/y, size, 4/8-bit, name). Each name N is the flash file data/N.cmt, an LZ-compressed
PlayStation TIM (the flash table stores only the hash, so these show up as _unnamed/*.bin in the
workspace). See docs/theme.md for which texture draws what.

  python tools/theme.py export DIR [--workspace WS]      PNGs + DIR/theme.json (stock hashes)
  python tools/theme.py fit PNG --like NAME [--theme DIR] reduce an edited PNG to the texture's palette size
  python tools/theme.py check DIR                         validate every edited PNG without building
  python tools/ddrshine.py build --theme DIR              apply the edited PNGs

PNG rules (exact round trip: an unedited export rebuilds byte-identically):
  - size must equal the texture's (the program places it in VRAM at a fixed spot);
  - colours are PlayStation 15-bit: each channel is stored as (v >> 3);
  - alpha 0 = transparent (colour 0); alpha 255 = opaque; alpha 1-254 = the STP bit (exported as
    254, so it looks opaque): such pixels blend where the game draws the sprite translucent.
    When a texture's palette has to be rebuilt, new opaque colours get the STP bit if most of the
    stock texture's colours had it;
  - 4-bit textures take 16 colours, 8-bit 256: more is refused (use `fit`);
  - textures with several palettes (fonts, hold arrows: 16 each) export DIR/N.palettes.png too
    (one row per palette). The image's pixels must use palette-0 colours; the other rows are
    the colour variants and can be edited in the swatch.
"""
import argparse
import hashlib
import json
import os
import struct
import sys
import warnings

warnings.filterwarnings("ignore", category=DeprecationWarning, module="PIL")
warnings.filterwarnings("ignore", message=".*getdata.*")

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
SOURCE = os.environ.get("DDRSHINE_SOURCE") or os.path.join(REPO, "Source")
sys.path.insert(0, os.path.join(HERE, "disc"))
sys.path.insert(0, os.path.join(HERE, "..", "lib", "k573tools", "k573"))   # the shared k573 library (git submodule)

from ddrfs import khash  # noqa: E402

DEFAULT_WS = os.path.join(SOURCE, "workspace")
BIND = "data/tex/rembind.bin"
REC = 48
STP_ALPHA = 254       # a colour with the PlayStation STP (semi-transparency) bit


class ThemeError(Exception):
    pass


# ---------------------------------------------------------------- bind table
def bind_table(data):
    """[(id, x, y, w, h, depth, name)] from rembind.bin (w in pixels as the program places them)."""
    out = []
    for o in range(0, len(data) - REC + 1, REC):
        tid, _, x, y, w, h, depth = struct.unpack_from("<HHHHHHI", data, o)
        name = data[o + 16:o + 40].split(b"\0")[0].decode("ascii")
        if not name:
            break
        out.append((tid, x, y, w, h, depth, name))
    return out


def textures(ws):
    """Theme textures with their manifest entries."""
    man = json.load(open(os.path.join(ws, "manifest.json")))
    byhash = {int(e["hash"], 16): e for e in man["files"]}
    bind = open(os.path.join(ws, "files", BIND), "rb").read()
    out = []
    for tid, x, y, w, h, depth, name in bind_table(bind):
        e = byhash.get(khash(f"data/{name}.cmt"))
        if e is None:
            raise ThemeError(f"{name}: data/{name}.cmt isn't in the flash table")
        out.append({"name": name, "id": tid, "vram": [x, y, w, h], "depth": depth, "entry": e})
    return out


# ---------------------------------------------------------------- TIM <-> pixels
def parse_tim(d):
    magic, flags = struct.unpack_from("<II", d, 0)
    if magic != 0x10:
        raise ThemeError("not a TIM")
    bpp = flags & 3
    o = 8
    clut = None
    if flags & 8:
        blen, cx, cy, cw, ch = struct.unpack_from("<IHHHH", d, o)
        clut = (cx, cy, cw, ch, list(struct.unpack_from(f"<{cw * ch}H", d, o + 12)))
        o += blen
    blen, x, y, w, h = struct.unpack_from("<IHHHH", d, o)
    pix = d[o + 12:o + blen]
    width = {0: w * 4, 1: w * 2, 2: w}[bpp]
    return {"flags": flags, "bpp": bpp, "clut": clut, "x": x, "y": y, "w": w, "h": h,
            "width": width, "pix": pix, "tail": d[o + blen:]}


def ncolors(t):
    return 16 if t["bpp"] == 0 else 256


def palettes(t):
    n = ncolors(t)
    cl = t["clut"][4]
    return [cl[i:i + n] for i in range(0, len(cl), n)]


def indices(t):
    if t["bpp"] == 0:
        return [(b >> s) & 15 for b in t["pix"] for s in (0, 4)][:t["width"] * t["h"]]
    return list(t["pix"][:t["width"] * t["h"]])


def to_rgba(c):
    if c == 0:
        return (0, 0, 0, 0)
    r, g, b = (c & 31) << 3, ((c >> 5) & 31) << 3, ((c >> 10) & 31) << 3
    return (r, g, b, STP_ALPHA if c & 0x8000 and (c & 0x7fff) else 255)


def from_rgba(p, stp=False):
    r, g, b, a = p
    if a == 0:
        return 0
    c = (r >> 3) | ((g >> 3) << 5) | ((b >> 3) << 10)
    if a < 255 or (stp and c):   # STP bit: blended where the game draws the sprite translucent
        return c | 0x8000
    return c if c else 0x8000   # opaque black is 0x8000 (0 would be transparent)


def build_tim(t, idx=None, pals=None, direct=None):
    out = struct.pack("<II", 0x10, t["flags"])
    if t["clut"]:
        cx, cy, cw, ch, _ = t["clut"]
        flat = [c for p in pals for c in p]
        body = struct.pack(f"<{cw * ch}H", *flat)
        out += struct.pack("<IHHHH", 12 + len(body), cx, cy, cw, ch) + body
    if t["bpp"] == 0:
        body = bytes(idx[i] | (idx[i + 1] << 4) for i in range(0, len(idx), 2))
    elif t["bpp"] == 1:
        body = bytes(idx)
    else:
        body = struct.pack(f"<{len(direct)}H", *direct)
    body += t["pix"][len(body):]                       # keep any padding the original had
    out += struct.pack("<IHHHH", 12 + len(body), t["x"], t["y"], t["w"], t["h"]) + body
    return out + t["tail"]


# ---------------------------------------------------------------- export
def export(ws, out_dir):
    from PIL import Image
    os.makedirs(out_dir, exist_ok=True)
    index = {}
    for tx in textures(ws):
        data = open(os.path.join(ws, "files", tx["entry"]["path"]), "rb").read()
        t = parse_tim(data)
        png = os.path.join(out_dir, tx["name"] + ".png")
        os.makedirs(os.path.dirname(png), exist_ok=True)
        if t["bpp"] == 2:
            px = [to_rgba(c) for c in struct.unpack_from(f"<{t['width'] * t['h']}H", t["pix"])]
        else:
            pal0 = palettes(t)[0]
            px = [to_rgba(pal0[i]) for i in indices(t)]
        im = Image.new("RGBA", (t["width"], t["h"]))
        im.putdata(px)
        im.save(png)
        rec = {"file": tx["name"] + ".png", "flash": tx["entry"]["path"], "id": tx["id"],
               "vram": tx["vram"], "bpp": [4, 8, 16][t["bpp"]], "size": [t["width"], t["h"]],
               "png_sha1": _sha1(png)}
        if t["clut"] and len(palettes(t)) > 1:
            pals = palettes(t)
            sw = Image.new("RGBA", (len(pals[0]), len(pals)))
            sw.putdata([to_rgba(c) for p in pals for c in p])
            swp = os.path.join(out_dir, tx["name"] + ".palettes.png")
            sw.save(swp)
            rec["palettes"] = len(pals)
            rec["palettes_sha1"] = _sha1(swp)
        index[tx["name"]] = rec
    json.dump({"source": "stock", "textures": index}, open(os.path.join(out_dir, "theme.json"), "w"), indent=1)
    return index


def _sha1(path):
    return hashlib.sha1(open(path, "rb").read()).hexdigest()


# ---------------------------------------------------------------- import
def encode(png_path, stock_tim, swatch_path=None):
    """New TIM bytes for an edited PNG (and optional palette swatch), shaped like stock_tim."""
    from PIL import Image
    t = parse_tim(stock_tim)
    im = Image.open(png_path).convert("RGBA")
    if im.size != (t["width"], t["h"]):
        raise ThemeError(f"must be {t['width']}x{t['h']} (it's placed at a fixed spot in VRAM), "
                         f"got {im.size[0]}x{im.size[1]}")
    cols = [from_rgba(p) for p in im.getdata()]
    if t["bpp"] == 2:
        return build_tim(t, direct=cols)
    n = ncolors(t)
    pals = palettes(t)
    stock0 = pals[0]
    if swatch_path:
        sw = Image.open(swatch_path).convert("RGBA")
        if sw.size != (n, len(pals)):
            raise ThemeError(f"palette swatch must be {n}x{len(pals)}, got {sw.size[0]}x{sw.size[1]}")
        new = [from_rgba(p) for p in sw.getdata()]
        pals = [new[i * n:(i + 1) * n] for i in range(len(pals))]
    if len(pals) > 1:
        # several palettes share the pixels: pixels must be palette-0 colours (first match wins,
        # preferring each pixel's original index so untouched pixels keep it exactly)
        # (the PNG may still show the exported palette-0 colours while the swatch changed them)
        old = indices(t)
        lookup = {}
        for pal in (pals[0], stock0):
            for i, c in enumerate(pal):
                lookup.setdefault(c, i)
        idx = []
        for k, c in enumerate(cols):
            if pals[0][old[k]] == c or stock0[old[k]] == c:
                idx.append(old[k])
            elif c in lookup:
                idx.append(lookup[c])
            else:
                raise ThemeError(f"pixel {k % t['width']},{k // t['width']}: colour {to_rgba(c)} isn't in "
                                 f"palette 0 (this texture has {len(pals)} palettes sharing its pixels; "
                                 f"edit colours in the .palettes.png swatch)")
        return build_tim(t, idx=idx, pals=pals)
    # one palette: keep the stock palette and indices where they still fit, else rebuild
    pal = pals[0]
    used = set(cols)
    if used <= set(pal):
        old = indices(t)
        first = {}
        for i, c in enumerate(pal):
            first.setdefault(c, i)
        idx = [old[k] if pal[old[k]] == c else first[c] for k, c in enumerate(cols)]
        return build_tim(t, idx=idx, pals=[pal])
    if len(used) > n:
        raise ThemeError(f"{len(used)} colours; a {[4, 8][t['bpp']]}-bit texture holds {n}. "
                         f"Run `theme.py fit` to reduce it, and check the result")
    opaque = [c for c in set(pal) if c and c != 0x8000]
    if opaque and sum(1 for c in opaque if c & 0x8000) * 2 > len(opaque):
        cols = [from_rgba(p, stp=True) for p in im.getdata()]     # inherit the stock STP habit
        used = set(cols)
    newpal = ([0] if 0 in used else []) + sorted(c for c in used if c != 0)
    newpal += [0] * (n - len(newpal))
    pos = {}
    for i, c in enumerate(newpal):
        pos.setdefault(c, i)
    return build_tim(t, idx=[pos[c] for c in cols], pals=[newpal])


def changes(ws, theme_dir):
    """{flash path: new TIM bytes} for every PNG/swatch in theme_dir that differs from its export."""
    meta = json.load(open(os.path.join(theme_dir, "theme.json")))["textures"]
    out, problems = {}, []
    for name, rec in meta.items():
        png = os.path.join(theme_dir, rec["file"])
        sw = os.path.join(theme_dir, name + ".palettes.png") if rec.get("palettes") else None
        if not os.path.isfile(png):
            continue                      # deleted from the theme folder: keep stock
        edited = _sha1(png) != rec["png_sha1"] or (sw and os.path.isfile(sw) and _sha1(sw) != rec["palettes_sha1"])
        if not edited:
            continue
        stock = open(os.path.join(ws, "files", rec["flash"]), "rb").read()
        try:
            out[rec["flash"]] = encode(png, stock, sw if sw and os.path.isfile(sw) else None)
        except ThemeError as e:
            problems.append(f"{rec['file']}: {e}")
    if problems:
        raise ThemeError("theme problems:\n  " + "\n  ".join(problems))
    return out


def fit(png, stock_tim, out=None):
    """Quantize an edited PNG to the texture's colour count, keeping transparency."""
    from PIL import Image
    t = parse_tim(stock_tim)
    n = ncolors(t)
    im = Image.open(png).convert("RGBA")
    alpha = [p[3] for p in im.getdata()]
    has_t = any(a == 0 for a in alpha)
    q = im.convert("RGB").quantize(colors=n - (1 if has_t else 0), method=Image.Quantize.MEDIANCUT,
                                   dither=Image.Dither.NONE)
    pal = q.getpalette()
    # one STP state per palette entry (the majority), or an entry seen both ways would count twice
    votes = {}
    for i, a in zip(q.getdata(), alpha):
        if a:
            votes[i] = votes.get(i, 0) + (1 if a < 255 else -1)
    px = [(0, 0, 0, 0) if a == 0 else (pal[i * 3], pal[i * 3 + 1], pal[i * 3 + 2],
                                       STP_ALPHA if votes[i] > 0 else 255)
          for i, a in zip(q.getdata(), alpha)]
    res = Image.new("RGBA", im.size)
    res.putdata(px)
    res.save(out or png)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("export")
    e.add_argument("dir")
    e.add_argument("--workspace", default=DEFAULT_WS)
    c = sub.add_parser("check")
    c.add_argument("dir")
    c.add_argument("--workspace", default=DEFAULT_WS)
    f = sub.add_parser("fit")
    f.add_argument("png")
    f.add_argument("--like", required=True, help="texture name, e.g. gpct/select/mslob_25")
    f.add_argument("--workspace", default=DEFAULT_WS)
    f.add_argument("--out")
    a = ap.parse_args()
    if a.cmd == "export":
        idx = export(a.workspace, a.dir)
        print(f"exported {len(idx)} textures to {a.dir}")
    elif a.cmd == "check":
        ch = changes(a.workspace, a.dir)
        print(f"{len(ch)} edited textures OK" + "".join(f"\n  {p}" for p in ch))
    elif a.cmd == "fit":
        tx = {t["name"]: t for t in textures(a.workspace)}[a.like]
        fit(a.png, open(os.path.join(a.workspace, "files", tx["entry"]["path"]), "rb").read(), a.out)
        print("fitted", a.out or a.png)


if __name__ == "__main__":
    try:
        main()
    except ThemeError as e:
        raise SystemExit(str(e))
