"""Print-ready DDR SHINE marquee / translite art: the logo over the purple pinwheel.

  python tools/marquee.py [--out DIR] [--only A B ...] [--trim 27x26] [--bleed 0.25] [--dpi 300]

For each design writes:
  marquee-<id>.pdf        vector, page = trim + bleed on every side (send this to the printer)
  marquee-<id>.tif        the same at --dpi, LZW, sRGB, for printers that want pixels
  marquee-<id>-proof.png  small preview with the trim (red) and safe area (cyan) drawn on

The logo is the one in tools/social.py (polygons, so it's sharp at any size). The pinwheel is the
boot-screen stage: rays turning around a centre in two purples. Headless Chrome makes the PDF and
the pixels. Default output: Source/art/marquee (git-ignored).
"""
import argparse
import html
import math
import os
import subprocess
import tempfile

import social

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
OUT = os.path.join(REPO, "Source", "art", "marquee")
U = 100          # SVG user units per inch
SAFE = 0.75      # inches inside the trim kept clear of the logo

# purples: the stage's own, lifted a little because a translite is lit from behind
DARK, MID, LIGHT, INK = "#150735", "#341878", "#5a28b4", "#0b0420"


def pinwheel(cx, cy, R, n, twist, c1, c2, c3):
    """n curved blades (c1 -> c2 radial) around (cx, cy); twist bends each blade (radians)."""
    out = []
    step = 2 * math.pi / n
    for i in range(n):
        a0 = i * step + 0.13
        a1 = a0 + step / 2
        pts = []
        for a in (a0, a1):
            # the blade edge curves: control point at half radius, turned by `twist`
            qx, qy = cx + R * .5 * math.cos(a + twist), cy + R * .5 * math.sin(a + twist)
            ex, ey = cx + R * math.cos(a + twist * 1.6), cy + R * math.sin(a + twist * 1.6)
            pts.append((qx, qy, ex, ey))
        (q0x, q0y, e0x, e0y), (q1x, q1y, e1x, e1y) = pts
        out.append(f'<path d="M{cx:.1f},{cy:.1f} Q{q0x:.1f},{q0y:.1f} {e0x:.1f},{e0y:.1f} '
                   f'L{e1x:.1f},{e1y:.1f} Q{q1x:.1f},{q1y:.1f} {cx:.1f},{cy:.1f} Z" fill="url(#blade)"/>')
    return (f'<radialGradient id="blade" gradientUnits="userSpaceOnUse" cx="{cx:.0f}" cy="{cy:.0f}" r="{R * .62:.0f}">'
            f'<stop offset="0" stop-color="{c3}"/><stop offset=".35" stop-color="{c2}"/>'
            f'<stop offset="1" stop-color="{c1}"/></radialGradient>', "".join(out))


def stars(w, h, n, seed, keep_out):
    """Small four-point sparkles scattered over the field, away from the logo box."""
    import random
    r = random.Random(seed)
    out = []
    while len(out) < n:
        x, y = r.uniform(0, w), r.uniform(0, h)
        kx0, ky0, kx1, ky1 = keep_out
        if kx0 < x < kx1 and ky0 < y < ky1:
            continue
        s = r.uniform(.12, .38) * U
        col = r.choice(["#ffffff", "#fff36b", "#bff6ff", "#ff9ad0"])
        out.append(social.sparkle(x, y, s, col, s * .12).replace(f'stroke="{social.INK}"', f'stroke="{INK}" opacity="{r.uniform(.45, .95):.2f}"'))
    return "".join(out)


BATTLE_TITLE = os.path.join(os.path.dirname(REPO), "DDRShine-BattleMode", "tools", "makeart_title.py")
# the title screen's letters: (glyph, colour, tilt), None = the space between the words
BATTLE_LETTERS = [("B", "pink", -7), ("A", "orange", 5), ("T", "yellow", -5), ("T", "green", 7), ("L", "teal", -4),
                  ("E", "purple", 6), None, ("M", "purple", -5), ("O", "pink", 0), ("D", "yellow", 4), ("E", "blue", -6),
                  ("!", "orange", 9)]


def battle_row(px_unit, cache_dir):
    """BATTLE MODE! in Battle Mode's own balloon letters (its makeart_title.py, read-only), rendered at
    px_unit pixels per letter height, 2x supersampled, with soft edges instead of the game's 1-bit
    alpha. Returns (RGBA image, pixels per unit)."""
    import importlib.util
    import numpy as np
    from PIL import Image
    cache = os.path.join(cache_dir, f"battle-row-{px_unit}-v2.png")
    if os.path.exists(cache) and os.path.getmtime(cache) > os.path.getmtime(BATTLE_TITLE):
        return Image.open(cache).convert("RGBA"), px_unit
    # Battle Mode's file, read-only, with its curves drawn with more points for print (the game's
    # 14-point arcs show as facets at this size); executed as a module of our own
    src = open(BATTLE_TITLE, encoding="utf-8").read()
    src = (src.replace("a0, a1, n=14)", "a0, a1, n=96)").replace(", 14) +", ", 96) +").replace(", 14)]", ", 96)]")
           .replace("0, 360, 30)", "0, 360, 192)"))
    mod = type(importlib)("bm_title")
    mod.__file__ = BATTLE_TITLE
    exec(compile(src, BATTLE_TITLE, "exec"), mod.__dict__)
    ss = 2

    def field(strokes, X, Y, k=.05):
        """As the game's, but the smooth union only between strokes: within one stroke the distance is
        the plain minimum, so the joints of a curve don't each swell into a bump."""
        o = None
        for st in strokes:
            ds = None
            for (x0, y0), (x1, y1) in zip(st, st[1:]):
                dx, dy = x1 - x0, y1 - y0
                t = np.clip(((X - x0) * dx + (Y - y0) * dy) / max(1e-9, dx * dx + dy * dy), 0, 1)
                d = np.hypot(X - x0 - t * dx, Y - y0 - t * dy)
                ds = d if ds is None else np.minimum(ds, d)
            if o is None:
                o = ds
            else:
                h = np.maximum(k - np.abs(o - ds), 0) / k
                o = np.minimum(o, ds) - h * h * k / 4
        return o

    shade0 = mod.shade

    def shade(h, base, gloss=1.0):
        """Soften the height map a little first, so the ridges where strokes meet read as rounded seams."""
        r = max(1, int(px_unit * ss * .012))
        for _ in range(3):                  # three box blurs ~ a Gaussian
            for ax in (0, 1):
                c = np.cumsum(np.pad(h, [(r + 1, r) if a == ax else (0, 0) for a in (0, 1)], mode="edge"), axis=ax)
                h = (np.take(c, range(2 * r + 1, c.shape[ax]), axis=ax) - np.take(c, range(0, c.shape[ax] - 2 * r - 1), axis=ax)) / (2 * r + 1)
        return shade0(h, base, gloss)
    mod.field, mod.shade = field, shade

    def soft_shrink(a, k=ss):          # the game's shrink, but alpha kept as coverage
        im = np.asarray(a); h, w = im.shape[0] // k * k, im.shape[1] // k * k; im = im[:h, :w]; al = im[..., 3:]
        f = lambda q: q.reshape(h // k, k, w // k, k, -1).mean((1, 3))
        A = f(al); C = f(im[..., :3] * al) / np.maximum(A, 1e-6)
        return Image.fromarray((np.dstack([np.clip(C, 0, 1), np.clip(A, 0, 1)]) * 255 + .5).astype(np.uint8), "RGBA")
    mod.K, mod.shrink = ss, soft_shrink
    ims = [None if L is None else mod.balloon(L[0], px_unit, [L[1]], r=.215, tilt=L[2]) for L in BATTLE_LETTERS]
    # spacing from the title screen: centres 1.23 letter heights apart, ! tucked closer, a word gap
    xs, x = [], 0.0
    for i, im in enumerate(ims):
        if im is None:
            x += .55; xs.append(None); continue
        if xs and BATTLE_LETTERS[i][0] == "!":
            x -= .37
        xs.append(x); x += 1.23
    bounce = .14
    left = min(xs[i] * px_unit - im.width / 2 for i, im in enumerate(ims) if im)
    right = max(xs[i] * px_unit + im.width / 2 for i, im in enumerate(ims) if im)
    top = min(-im.height / 2 - bounce * px_unit for im in ims if im)
    bot = max(im.height / 2 + bounce * px_unit for im in ims if im)
    row = Image.new("RGBA", (int(right - left) + 2, int(bot - top) + 2), (0, 0, 0, 0))
    n = 0
    for i, im in enumerate(ims):
        if im is None:
            continue
        dy = (bounce if n % 2 else -bounce) * px_unit
        row.alpha_composite(im, (int(xs[i] * px_unit - im.width / 2 - left), int(dy - im.height / 2 - top)))
        n += 1
    os.makedirs(cache_dir, exist_ok=True)
    row.save(cache)
    return row, px_unit


DESIGNS = {
    # id: centre of the pinwheel (fraction of the sheet), blades, twist, logo width (fraction of the
    # safe width), logo centre y (fraction), extras
    "A": dict(name="Stage", centre=(.5, .5), n=12, twist=0.0, logo_w=.92, logo_y=.5, glow=True),
    "B": dict(name="Pinwheel", centre=(.5, .56), n=16, twist=.55, logo_w=1.0476, logo_y=.5, glow=True, stars=38,
              tagline="The brightest star of all"),
    # B's background, logo and placement, with Battle Mode's balloon BATTLE MODE! where the tagline was
    "battle": dict(name="Battle", centre=(.5, .56), n=16, twist=.55, logo_w=1.0476, logo_y=.5, glow=True, stars=38,
                   battle=True),
    "C": dict(name="Sunrise", centre=(.5, 1.02), n=20, twist=.0, logo_w=.86, logo_y=.40, glow=True,
              frame=True, stars=24),
}


BATTLE_PPU = 720            # balloon letter height in pixels (about 390 dpi at the marquee's size)
CACHE = os.path.join(OUT, "cache")


def png_uri(im):
    import base64, io
    b = io.BytesIO(); im.save(b, "PNG", optimize=False)
    return "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()


def design_svg(d, trim, bleed):
    tw, th = trim
    W, H = (tw + 2 * bleed) * U, (th + 2 * bleed) * U
    cx, cy = W * d["centre"][0], H * d["centre"][1]
    R = math.hypot(max(cx, W - cx), max(cy, H - cy)) * 1.05
    bdefs, blades = pinwheel(cx, cy, R, d["n"], d["twist"], DARK, MID, LIGHT)

    # logo, scaled to the safe width
    lock, lh, _ = social.lockup("DDR", "SHINE", 0, 0, 1000)
    bx0, by0, bx1, by1 = -330, -150, 1280, lh + 60           # social.logo_svg's bounds
    safe_w = (tw - 2 * SAFE) * U
    k = safe_w * d["logo_w"] / (bx1 - bx0)
    lw_, lh_ = (bx1 - bx0) * k, (by1 - by0) * k
    lx = (W - lw_) / 2 - bx0 * k
    ly = H * d["logo_y"] - lh_ / 2 - by0 * k
    box = ((W - lw_) / 2, H * d["logo_y"] - lh_ / 2, (W + lw_) / 2, H * d["logo_y"] + lh_ / 2)

    glow = ""
    if d.get("glow"):        # a soft halo behind the logo (gradient, not a blur: stays vector in the PDF)
        gx, gy = W / 2, H * d["logo_y"]
        # an elliptical gradient over the whole sheet: it fades to nothing, so there is no edge
        gdef = (f'<radialGradient id="halo" gradientUnits="userSpaceOnUse" cx="{gx:.0f}" cy="{gy:.0f}" r="{lw_ * .62:.0f}" '
                f'gradientTransform="translate({gx:.0f},{gy:.0f}) scale(1,{lh_ * .9 / (lw_ * .62):.3f}) translate({-gx:.0f},{-gy:.0f})">'
                f'<stop offset="0" stop-color="#7a3cff" stop-opacity=".55"/><stop offset=".5" stop-color="#5a24c8" stop-opacity=".22"/>'
                f'<stop offset="1" stop-color="#5a24c8" stop-opacity="0"/></radialGradient>')
        glow = f'<rect width="{W:.0f}" height="{H:.0f}" fill="url(#halo)"/>'
    else:
        gdef = ""

    frame = ""
    if d.get("frame"):       # neon rule just inside the safe line: HOT on top, ICE below
        m = (bleed + SAFE * .65) * U
        frame = (f'<linearGradient id="rule" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ff2e88"/>'
                 f'<stop offset="1" stop-color="#27c8ff"/></linearGradient>'
                 f'<rect x="{m:.0f}" y="{m:.0f}" width="{W - 2 * m:.0f}" height="{H - 2 * m:.0f}" rx="{.5 * U:.0f}" '
                 f'fill="none" stroke="{INK}" stroke-width="{.34 * U:.0f}"/>'
                 f'<rect x="{m:.0f}" y="{m:.0f}" width="{W - 2 * m:.0f}" height="{H - 2 * m:.0f}" rx="{.5 * U:.0f}" '
                 f'fill="none" stroke="url(#rule)" stroke-width="{.16 * U:.0f}"/>')

    tag, fontdef = "", ""
    if d.get("tagline"):     # Press Start 2P (the social cards' face), yellow with the logo's ink outline
        fs = .62 * U
        tx = lx + 500 * k                    # centre of the letters, not of the speed lines
        ty = ly + (lh + 30) * k + fs * 1.9   # baseline, under SHINE's drop shadow
        font = social.data_uri(social.FONT).replace("data:image/ttf", "data:font/ttf")
        fontdef = f"<style>@font-face {{ font-family: P2P; src: url({font}); }}</style>"
        tag = (f'<text x="{tx:.1f}" y="{ty:.1f}" text-anchor="middle" font-family="P2P" font-size="{fs:.1f}" '
               f'letter-spacing="{fs * .08:.1f}" fill="#fff36b" stroke="{INK}" stroke-width="{fs * .22:.1f}" '
               f'stroke-linejoin="round" paint-order="stroke">{html.escape(d["tagline"])}</text>')
        box = (box[0], box[1], box[2], max(box[3], ty + fs * .4))

    if d.get("battle"):      # one bouncing row under SHINE, as wide as the safe area allows
        row, ppu = battle_row(BATTLE_PPU, CACHE)
        top = ly + (lh + 40) * k
        avail_h = (bleed + th - SAFE) * U - top
        rw = min(safe_w, avail_h * row.width / row.height)
        rh = rw * row.height / row.width
        tx = lx + 500 * k                    # centred on the letters, like the tagline
        ry = top + (avail_h - rh) / 2
        tag = (f'<image href="{png_uri(row)}" x="{tx - rw / 2:.1f}" y="{ry:.1f}" width="{rw:.1f}" height="{rh:.1f}" '
               f'preserveAspectRatio="none"/>')
        box = (box[0], box[1], box[2], max(box[3], ry + rh))
        print(f"  BATTLE MODE! row: {rw / U:.2f} x {rh / U:.2f} in, {row.width / (rw / U):.0f} dpi")

    sp = stars(W, H, d.get("stars", 0), 573, (box[0] - U, box[1] - U, box[2] + U, box[3] + U)) if d.get("stars") else ""

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W:.0f} {H:.0f}" width="WIDTH" height="HEIGHT">
  <defs>{fontdef}{social.DEFS}{bdefs}{gdef}
    <radialGradient id="vig" cx="0.5" cy="0.5" r="0.75"><stop offset="0.62" stop-color="{INK}" stop-opacity="0"/>
      <stop offset="1" stop-color="{INK}" stop-opacity="0.8"/></radialGradient></defs>
  <rect width="{W:.0f}" height="{H:.0f}" fill="{DARK}"/>
  {blades}
  <rect width="{W:.0f}" height="{H:.0f}" fill="url(#vig)"/>
  {sp}{glow}{frame}
  <g transform="translate({lx:.1f},{ly:.1f}) scale({k:.5f})">{lock}</g>
  {tag}
</svg>""", (W, H)


def chrome(args):
    subprocess.run([social.CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars"] + args,
                   check=True, capture_output=True, timeout=600)


def render(did, d, trim, bleed, dpi, out):
    from PIL import Image, ImageDraw
    svg, (W, H) = design_svg(d, trim, bleed)
    win, hin = W / U, H / U
    base = os.path.join(out, f"marquee-{did}")
    with tempfile.TemporaryDirectory() as tmp:
        # vector PDF, page exactly trim + bleed
        page = os.path.join(tmp, "p.html")
        open(page, "w", encoding="utf-8").write(
            f"<!DOCTYPE html><html><head><style>@page {{ size: {win}in {hin}in; margin: 0 }} html,body {{ margin:0 }}"
            f" svg {{ display:block }}</style></head><body>"
            f"{svg.replace('WIDTH', f'{win}in').replace('HEIGHT', f'{hin}in')}</body></html>")
        chrome(["--no-pdf-header-footer", f"--print-to-pdf={base}.pdf", "file:///" + page.replace(os.sep, "/")])
        # pixels at dpi: CSS px are 1/96 in, so scale the device
        cw, ch = round(win * 96), round(hin * 96)
        open(page, "w", encoding="utf-8").write(
            f"<!DOCTYPE html><html><body style='margin:0;background:{DARK}'>"
            f"{svg.replace('WIDTH', str(cw)).replace('HEIGHT', str(ch))}</body></html>")
        shot = os.path.join(tmp, "s.png")
        chrome([f"--force-device-scale-factor={dpi / 96}", f"--window-size={cw},{ch}", f"--screenshot={shot}",
                "file:///" + page.replace(os.sep, "/")])
        px = (round(win * dpi), round(hin * dpi))
        im = Image.open(shot).convert("RGB")
        im = im.crop((0, 0) + px) if im.size[0] >= px[0] and im.size[1] >= px[1] else im.resize(px, Image.LANCZOS)
    im.save(base + ".tif", compression="tiff_lzw", dpi=(dpi, dpi))
    # proof: trim and safe lines
    pr = im.resize((900, round(900 * px[1] / px[0])), Image.LANCZOS)
    s = pr.size[0] / win
    dr = ImageDraw.Draw(pr)
    b, sf = bleed * s, (bleed + SAFE) * s
    dr.rectangle([b, b, pr.size[0] - b, pr.size[1] - b], outline="#ff3040", width=2)
    dr.rectangle([sf, sf, pr.size[0] - sf, pr.size[1] - sf], outline="#30e0ff", width=1)
    pr.save(base + "-proof.png")
    return base, px


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--trim", default="27x26", help="finished size in inches, WxH")
    ap.add_argument("--bleed", type=float, default=0.25, help="inches added on every side")
    ap.add_argument("--dpi", type=int, default=300)
    a = ap.parse_args()
    trim = tuple(float(v) for v in a.trim.lower().split("x"))
    os.makedirs(a.out, exist_ok=True)
    for did, d in DESIGNS.items():
        if a.only and did not in a.only:
            continue
        base, px = render(did, d, trim, a.bleed, a.dpi, a.out)
        print(f"{did} {d['name']:9s} {base}.pdf  .tif {px[0]}x{px[1]} @ {a.dpi} dpi  -proof.png")


if __name__ == "__main__":
    main()
