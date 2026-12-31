"""Song banners for every catalogue song: plug the holes left by the older mixes' art.

  python tools/banners.py [--force] [--only CODE ...] [--sheet]

Writes Source/wheelart/generated/banners/banner/<code>.png (256x80, the _th.tim banner) and
banner_small/<code>.png (128x40, _ta.tim) for every non-stock song in Source/catalogue.csv that has
a code, taking the best art any of its mixes' exports has (Source/exports/<mix>/<code>/):

* copy     a real 256x80 banner (MAX, MAX2, EuroMIX 2, 4thMIX PLUS, the console discs): as it is.
* logo     3rdMIX PLUS, 3rdMIX Korea, EuroMIX, Solo 2000: their 192x55 title logo over the song's
           dimmed background, scaled up to fill the banner (the import puts it on unscaled, small).
* jacket   5thMIX: its banners are tight crops of the jacket. This finds the lettering in the full
           320x240 jacket (bright edges, row by row) and frames it: a band of the jacket when the
           lettering fits at full width, else the lettering shrunk onto a blurred, dimmed jacket.
* text     no art at all (Disney's RAVE, Dreams Come True, TRUE KiSS DESTiNATiON, ...): a DDR SHINE
           style banner drawn from the title and artist.

Codes are the ones the omnimix build gives the songs (Source/workspace/library.json), as in
tools/strips.py. Only missing banners are written; --force rewrites them all. sources.csv records
each banner's method and source; --sheet writes a contact sheet (sheet-<method>.png) to review.
Build with them: ddrshine.py build ... --banners generated (docs/builder.md).

Writes Konami-derived art only into Source/ (git-ignored).
"""
import argparse
import csv
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
SOURCE = os.environ.get("DDRSHINE_SOURCE") or os.path.join(REPO, "Source")
EXPORTS = os.path.join(SOURCE, "exports")
OUT = os.path.join(SOURCE, "wheelart", "generated", "banners")
W, H = 256, 80
COPY = ("max2", "max", "euromix2", "cs-max2-na", "cs-max-na", "cs-extreme-na", "cs-festival-jp",
        "cs-strike-jp", "cs-fusion-eu", "cs-fever-eu", "cs-megamix-eu", "4thplus")
LOGO = ("3rdplus", "3rdkorea", "euromix1", "solo2000")
JACKET = ("5th",)
FONTS = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
sys.path.insert(0, HERE)


# ---------------------------------------------------------------- songs
def songs():
    """Every non-stock catalogue song with a code: (code, title, artist, [(mix, mix_code), ...])."""
    from strips import remy_artists, norm
    built = {}
    lp = os.path.join(SOURCE, "workspace", "library.json")
    if os.path.exists(lp):
        lib = json.load(open(lp, encoding="utf-8"))
        built = {(a["mix"], a["mix_code"]): a["code"] for a in lib.get("add", []) if a.get("mix")}
    rows = list(csv.DictReader(open(os.path.join(SOURCE, "catalogue.csv"), encoding="utf-8")))
    # stock codes are taken: a song not in the build that shares one is written as <mix>_<code>
    remy, out = remy_artists(), []
    seen = {(r["code"] or "").rsplit("/", 1)[-1] for r in rows if r["status"] == "stock"} - {""}
    seen |= set(built.values())            # codes the build gives its imported songs are theirs
    for r in rows:
        if r["status"] == "stock" or not r["title"].strip():
            continue
        vers = [(v.split("/", 1)[0], v.rsplit("/", 1)[1]) for v in r["versions"].split() if "/" in v]
        code = (r["code"] or (vers[0][1] if vers else "")).rsplit("/", 1)[-1]
        if not code:
            continue
        mine = next((built[v] for v in vers if v in built), None)
        code = mine or code
        if mine:
            out.append((code, r["title"], r["artist"] or remy.get(norm(r["title"]), ""), vers))
            continue
        if code in seen:
            code = f"{vers[0][0]}_{code}" if vers else code
            if code in seen:
                continue
        seen.add(code)
        out.append((code, r["title"], r["artist"] or remy.get(norm(r["title"]), ""), vers))
    return out


def pick(vers):
    """The best export for a song's banner: (method, mix, export dir) or ('text', None, None)."""
    have = {m: os.path.join(EXPORTS, m, c) for m, c in vers}
    for method, mixes, need in (("copy", COPY, "banner.png"), ("logo", LOGO, "logo.png"),
                                ("jacket", JACKET, "bg.png")):
        for m in mixes:
            if m in have and os.path.isfile(os.path.join(have[m], need)):
                return method, m, have[m]
    return "text", None, None


# ---------------------------------------------------------------- the methods
def from_logo(d):
    """The title logo, scaled up left of the version badge, over the background's dimmed middle band."""
    from PIL import Image, ImageEnhance, ImageFilter
    bg = Image.open(os.path.join(d, "bg.png")).convert("RGB")
    s = W / bg.width
    bg = bg.resize((W, round(bg.height * s)), Image.LANCZOS)
    top = (bg.height - H) // 2
    b = ImageEnhance.Brightness(bg.crop((0, top, W, top + H)).filter(ImageFilter.GaussianBlur(1.2))).enhance(0.45)
    b = b.convert("RGBA")
    lg = Image.open(os.path.join(d, "logo.png")).convert("RGBA")
    px = lg.load()                                # Solo 2000: pure magenta is the transparent key
    for yy in range(lg.height):
        for xx in range(lg.width):
            if px[xx, yy][:3] == (255, 0, 255):
                px[xx, yy] = (0, 0, 0, 0)
    box = lg.getchannel("A").point(lambda a: 255 if a > 24 else 0).getbbox()
    if box:
        lg = lg.crop(box)                         # the lettering, without the logo's empty margins
    # the game draws the song's version badge over the top right (about x 185-255, y 0-45): the
    # logo keeps to the left of it, as the text banners' title does (x 6..182)
    TW, TX = 176, 6
    r = min(TW / lg.width, (H - 8) / lg.height)
    lg = lg.resize((max(1, round(lg.width * r)), max(1, round(lg.height * r))), Image.LANCZOS)
    shadow = Image.new("RGBA", lg.size, (0, 0, 0, 0))
    shadow.putalpha(lg.getchannel("A").point(lambda a: a * 3 // 4))
    shadow = shadow.filter(ImageFilter.GaussianBlur(2))
    x, y = TX + (TW - lg.width) // 2, (H - lg.height) // 2
    b.alpha_composite(shadow, (x + 1, y + 2))
    b.alpha_composite(lg, (x, y))
    return b.convert("RGB")


def _energy_rows(im):
    import numpy as np
    a = np.asarray(im.convert("RGB")).astype(float)
    lum = a.mean(2)
    gx = np.abs(np.diff(lum, axis=1, append=lum[:, -1:]))
    gy = np.abs(np.diff(lum, axis=0, append=lum[-1:]))
    hsv = np.asarray(im.convert("HSV")).astype(float)
    bright = np.clip((np.maximum(lum, hsv[..., 1] * hsv[..., 2] / 255) - 120) / 100, 0, 1)   # light or vivid: lettering
    return ((gx + gy) * bright).sum(1)


def from_jacket(d, share=0.72, pad=0.10):
    """A banner from a 5thMIX jacket: the smallest band of rows holding `share` of the lettering's
    edge energy, padded, at full width when it fits, else shrunk onto a blurred cover."""
    import numpy as np
    from PIL import Image, ImageEnhance, ImageFilter
    jk = Image.open(os.path.join(d, "bg.png")).convert("RGB")
    w, h = jk.size
    e = np.convolve(_energy_rows(jk), np.ones(5) / 5, "same")
    tot = e.sum() or 1
    a, hh = 0, h
    for n in range(40, h + 1, 4):
        win = np.convolve(e, np.ones(n), "valid")
        i = int(win.argmax())
        if win[i] >= share * tot:
            a, hh = i, n
            break
    p = int(hh * pad)
    a = max(0, a - p)
    hh = min(h - a, hh + 2 * p)
    s = W / w
    if hh * s <= H:                                    # fits at full width: a band of the jacket
        bh = H / s
        top = min(max(0, a + hh / 2 - bh / 2), h - bh)
        return jk.crop((0, round(top), w, round(top + bh))).resize((W, H), Image.LANCZOS)
    s = H / hh                                         # taller: shrink the band onto a blurred fill
    band = jk.crop((0, a, w, a + hh)).resize((round(w * s), H), Image.LANCZOS)
    k = max(W / w, H / h)
    cov = jk.resize((round(w * k), round(h * k)), Image.LANCZOS)
    cy = min(max(H // 2, round((a + hh / 2) * k)), cov.height - H // 2)
    x0 = (cov.width - W) // 2
    cov = cov.crop((x0, cy - H // 2, x0 + W, cy - H // 2 + H))
    bg = ImageEnhance.Brightness(cov.filter(ImageFilter.GaussianBlur(5))).enhance(0.5)
    bg.paste(band, ((W - band.width) // 2, 0))
    return bg


def _font(name, size):
    from PIL import ImageFont
    return ImageFont.truetype(os.path.join(FONTS, name), size)


def _fit(draw, text, name, size, maxw, minsize=9):
    while size > minsize:
        f = _font(name, size)
        if draw.textlength(text, font=f) <= maxw:
            return f
        size -= 1
    return _font(name, minsize)


def _wrap(draw, text, name, size, maxw):
    """One line if it fits at a readable size, else two balanced lines."""
    f = _fit(draw, text, name, size, maxw, 15)
    if draw.textlength(text, font=f) <= maxw or " " not in text:
        return [text], _fit(draw, text, name, size, maxw)
    words = text.split()
    best = min(range(1, len(words)), key=lambda i: abs(len(" ".join(words[:i])) - len(" ".join(words[i:]))))
    lines = [" ".join(words[:best]), " ".join(words[best:])]
    f = min((_fit(draw, l, name, size * 3 // 4, maxw) for l in lines), key=lambda f: f.size)
    return lines, f


def text_banner(code, title, artist):
    """A DDR SHINE style banner for a song with no art: rays in a per-song hue on deep violet,
    the title in heavy white with an ink outline, the artist in the HOT yellow."""
    import colorsys
    import math
    from PIL import Image, ImageDraw, ImageFilter
    hue = int(hashlib.md5(code.encode()).hexdigest()[:4], 16) / 65535
    img = Image.new("RGB", (W, H), (11, 4, 32))
    d = ImageDraw.Draw(img)
    for y in range(H):                                 # a vertical wash of the song's hue
        t = y / (H - 1)
        r, g, b = colorsys.hsv_to_rgb(hue, 0.85, 0.42 - 0.26 * t)
        d.line([(0, y), (W, y)], fill=(int(r * 255), int(g * 255), int(b * 255)))
    rays = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    rd = ImageDraw.Draw(rays)
    cx, cy = W * 0.18, H * 1.15
    r2, g2, b2 = colorsys.hsv_to_rgb((hue + 0.08) % 1, 0.7, 1.0)
    for i in range(18):                                # sunburst from below left, as the logo art
        a0 = math.pi + i * math.pi / 18
        a1 = a0 + math.pi / 36
        rd.polygon([(cx, cy), (cx + 400 * math.cos(a0), cy + 400 * math.sin(a0)),
                    (cx + 400 * math.cos(a1), cy + 400 * math.sin(a1))],
                   fill=(int(r2 * 255), int(g2 * 255), int(b2 * 255), 38))
    img.paste(rays, (0, 0), rays)
    d = ImageDraw.Draw(img)
    d.rectangle([0, H - 3, W, H], fill=(255, 46, 136))           # HOT edge
    d.rectangle([0, H - 5, W, H - 4], fill=(255, 154, 31))
    from wheelart import split_title
    main, sub = split_title(title)
    main = main.strip()
    # the game draws the song's version badge over the top right (about x 185-255, y 0-45):
    # the title keeps to the left of it
    TW, TX = 176, 6
    lines, f = _wrap(d, main, "ariblk.ttf", 30, TW)
    art = (artist or "").strip()
    fa = _fit(d, art, "arialbd.ttf", 12, TW) if art else None
    asc, desc = f.getmetrics()
    lh = asc + desc - 4                                # line pitch: the font's own, a little tight
    th = lh * (len(lines) - 1) + asc + 2               # caps sit on the ascent; little descent shown
    gap = 4
    ah = fa.getmetrics()[0] if fa else 0
    block = th + (gap + ah if fa else 0)
    y = (H - 5 - block) // 2 - (asc - f.getbbox("H")[3] + f.getbbox("H")[1]) // 2
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    for i, l in enumerate(lines):
        x = TX + (TW - d.textlength(l, font=f)) / 2
        gd.text((x, y + i * lh), l, font=f, fill=(39, 200, 255, 200), stroke_width=3, stroke_fill=(39, 200, 255, 200))
    g = glow.filter(ImageFilter.GaussianBlur(3))
    img.paste(g, (0, 0), g)
    d = ImageDraw.Draw(img)
    for i, l in enumerate(lines):
        x = TX + (TW - d.textlength(l, font=f)) / 2
        d.text((x, y + i * lh), l, font=f, fill=(255, 255, 255), stroke_width=2, stroke_fill=(20, 8, 46))
    if fa:
        bottom = y + (len(lines) - 1) * lh + f.getbbox("H")[3] + 2   # the last line's baseline, stroke included
        ya = bottom + gap - fa.getbbox("H")[1]
        x = TX + (TW - d.textlength(art, font=fa)) / 2
        d.text((x, ya), art, font=fa, fill=(255, 243, 107), stroke_width=1, stroke_fill=(20, 8, 46))
    return img


# ---------------------------------------------------------------- main
def make(code, title, artist, vers):
    from PIL import Image
    method, mix, d = pick(vers)
    if method == "copy":
        img = Image.open(os.path.join(d, "banner.png")).convert("RGB")
        small = os.path.join(d, "banner_small.png")
        sm = Image.open(small).convert("RGB") if os.path.isfile(small) else None
    elif method == "logo":
        img, sm = from_logo(d), None
    elif method == "jacket":
        img, sm = from_jacket(d), None
    else:
        img, sm = text_banner(code, title, artist), None
    if img.size != (W, H):
        import smimport
        img = smimport.fit_cover(img, (W, H))
    if sm is None or sm.size != (128, 40):
        sm = img.resize((128, 40), Image.LANCZOS)
    return method, mix, img, sm


def sheet(rows, method, path):
    from PIL import Image, ImageDraw
    rows = [r for r in rows if r[1] == method]
    if not rows:
        return
    cols = 4
    n = (len(rows) + cols - 1) // cols
    out = Image.new("RGB", (cols * (W + 6) + 6, n * (H + 18) + 6), (20, 8, 46))
    d = ImageDraw.Draw(out)
    for i, (code, _m, mix, _t) in enumerate(rows):
        x, y = 6 + (i % cols) * (W + 6), 6 + (i // cols) * (H + 18)
        out.paste(Image.open(os.path.join(OUT, "banner", code + ".png")), (x, y))
        d.text((x, y + H + 2), f"{code}  {mix or ''}", fill=(200, 190, 255))
    out.save(path)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--force", action="store_true", help="rewrite banners that already exist")
    ap.add_argument("--only", nargs="*", help="(re)draw only these codes")
    ap.add_argument("--sheet", action="store_true", help="write contact sheets of the results")
    a = ap.parse_args()
    for sub in ("banner", "banner_small"):
        os.makedirs(os.path.join(OUT, sub), exist_ok=True)
    rows, counts, wrote = [], {}, 0
    for code, title, artist, vers in songs():
        if a.only and code not in a.only:
            continue
        p = os.path.join(OUT, "banner", code + ".png")
        method, mix, _ = pick(vers)
        if a.force or a.only or not os.path.exists(p):
            method, mix, img, sm = make(code, title, artist, vers)
            img.save(p)
            sm.save(os.path.join(OUT, "banner_small", code + ".png"))
            wrote += 1
        counts[method] = counts.get(method, 0) + 1
        rows.append((code, method, mix, title))
    if not a.only:
        with open(os.path.join(OUT, "sources.csv"), "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["code", "method", "mix", "title"])
            w.writerows(rows)
    print(f"banners: wrote {wrote} -> {OUT}; " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
    if a.sheet:
        for m in ("logo", "jacket", "text"):
            sheet(rows, m, os.path.join(OUT, f"sheet-{m}.png"))
        print(f"contact sheets: {OUT}{os.sep}sheet-*.png")


if __name__ == "__main__":
    main()
