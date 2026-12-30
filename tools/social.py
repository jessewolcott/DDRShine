"""GitHub social preview cards (1280x640) for DDRShine and its sister repos, in the DDR SHINE look.

  python tools/social.py [--only REPO ...]
  python tools/social.py --logo DIR        the DDR SHINE logo for video: SVG, 3840-wide PNG, title cards

Each card is the DDR SHINE boot screen's stage (dark violet, turning rays) with the repo's name
set in the logo's own letters (polygons on a 1-unit stroke, 5-unit cap grid, sheared forward:
the same construction as DDRSN2Shine/art/logo/build.py, with the extra letters these names need),
the top word in the HOT ramp and the bottom word in ICE, speed lines and sparkles, a tagline and
feature chips in Press Start 2P, and a framed screenshot. Headless Chrome renders the SVG.

Writes <repo>/.github/social-preview.png. GitHub can't take it from the repo: upload it under
Settings > General > Social preview.
"""
import argparse
import base64
import html
import os
import subprocess
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
GH = os.path.dirname(REPO)
FONT = os.path.join(REPO, "lib", "k573tools", "k573", "fonts", "PressStart2P-Regular.ttf")
CHROME = next((p for p in (r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                           r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
               if os.path.exists(p)), "chrome")
W, H = 1280, 640
INK = "#14082e"

# glyph: (advance, [polygon, hole, ...]) in grid units, y down, cap height 5, stroke 1.
# D R S H I N E are the logo's own; the rest are drawn to match.
GLYPHS = {
    "D": (4, [[(0, 0), (3, 0), (4, 1), (4, 4), (3, 5), (0, 5)],
              [(1, 1), (2.6, 1), (3, 1.4), (3, 3.6), (2.6, 4), (1, 4)]]),
    "R": (4, [[(0, 0), (3.2, 0), (4, 0.8), (4, 2.2), (3.35, 2.85), (4.3, 5), (3.1, 5),
               (2.25, 3), (1, 3), (1, 5), (0, 5)],
              [(1, 1), (2.75, 1), (3, 1.25), (3, 1.75), (2.75, 2), (1, 2)]]),
    "S": (4, [[(0.8, 0), (4, 0), (4, 1), (1, 1), (1, 2), (3.2, 2), (4, 2.8), (4, 4.2),
               (3.2, 5), (0, 5), (0, 4), (3, 4), (3, 3), (0.8, 3), (0, 2.2), (0, 0.8)]]),
    "H": (4, [[(0, 0), (1, 0), (1, 2), (3, 2), (3, 0), (4, 0), (4, 5), (3, 5), (3, 3),
               (1, 3), (1, 5), (0, 5)]]),
    "I": (1, [[(0, 0), (1, 0), (1, 5), (0, 5)]]),
    "N": (4, [[(0, 0), (1, 0), (3, 3.1), (3, 0), (4, 0), (4, 5), (3, 5), (1, 1.9),
               (1, 5), (0, 5)]]),
    "E": (4, [[(0, 0), (4, 0), (4, 1), (1, 1), (1, 2), (3.3, 2), (3.3, 3), (1, 3), (1, 4),
               (4, 4), (4, 5), (0, 5)]]),
    "T": (4, [[(0, 0), (4, 0), (4, 1), (2.5, 1), (2.5, 5), (1.5, 5), (1.5, 1), (0, 1)]]),
    "M": (5, [[(0, 0), (1, 0), (2.5, 1.8), (4, 0), (5, 0), (5, 5), (4, 5), (4, 1.9), (2.5, 3.1),
               (1, 1.9), (1, 5), (0, 5)]]),
    "X": (4, [[(0, 0), (1.15, 0), (2, 1.65), (2.85, 0), (4, 0), (2.6, 2.5), (4, 5), (2.85, 5),
               (2, 3.35), (1.15, 5), (0, 5), (1.4, 2.5)]]),
    "F": (4, [[(0, 0), (4, 0), (4, 1), (1, 1), (1, 2), (3.3, 2), (3.3, 3), (1, 3), (1, 5), (0, 5)]]),
    "K": (4, [[(0, 0), (1, 0), (1, 2), (2.8, 0), (4.1, 0), (1.95, 2.4), (4.2, 5), (2.9, 5),
               (1.3, 3.1), (1, 3.4), (1, 5), (0, 5)]]),
    "O": (4, [[(0.8, 0), (3.2, 0), (4, 0.8), (4, 4.2), (3.2, 5), (0.8, 5), (0, 4.2), (0, 0.8)],
              [(1, 1), (3, 1), (3, 4), (1, 4)]]),
    "L": (4, [[(0, 0), (1, 0), (1, 4), (4, 4), (4, 5), (0, 5)]]),
    "B": (4, [[(0, 0), (3.2, 0), (4, 0.8), (4, 1.9), (3.6, 2.5), (4, 3.1), (4, 4.2), (3.2, 5), (0, 5)],
              [(1, 1), (2.8, 1), (3, 1.2), (3, 1.8), (2.8, 2), (1, 2)],
              [(1, 3), (2.8, 3), (3, 3.2), (3, 3.8), (2.8, 4), (1, 4)]]),
    "2": (4, [[(0, 0), (3.2, 0), (4, 0.8), (4, 2.2), (3.2, 3), (1, 3), (1, 4), (4, 4), (4, 5),
               (0, 5), (0, 2.8), (0.8, 2), (3, 2), (3, 1), (0, 1)]]),
    "3": (4, [[(0, 0), (3.2, 0), (4, 0.8), (4, 1.9), (3.6, 2.5), (4, 3.1), (4, 4.2), (3.2, 5),
               (0, 5), (0, 4), (3, 4), (3, 3), (1, 3), (1, 2), (3, 2), (3, 1), (0, 1)]]),
    "5": (4, [[(0, 0), (4, 0), (4, 1), (1, 1), (1, 2), (3.2, 2), (4, 2.8), (4, 4.2), (3.2, 5),
               (0, 5), (0, 4), (3, 4), (3, 3), (0, 3)]]),
    "7": (4, [[(0, 0), (4, 0), (4, 1), (2.1, 5), (0.95, 5), (2.85, 1), (0, 1)]]),
}
SHEAR = -0.22


def word_path(text, x0, y0, u, gap):
    d, x = [], 0.0
    for ch in text:
        adv, polys = GLYPHS[ch]
        for poly in polys:
            pts = [f"{x0 + (x + px + SHEAR * (py - 5)) * u:.2f},{y0 + py * u:.2f}" for px, py in poly]
            d.append("M" + " L".join(pts) + " Z")
        x += adv + gap
    return " ".join(d)


def word_width(text, gap):
    return sum(GLYPHS[c][0] for c in text) + gap * (len(text) - 1)


def sparkle(cx, cy, r, fill, sw):
    w = r * 0.18
    pts = [(cx, cy - r), (cx + w, cy - w), (cx + r * 0.8, cy), (cx + w, cy + w),
           (cx, cy + r), (cx - w, cy + w), (cx - r * 0.8, cy), (cx - w, cy - w)]
    return (f'<path d="M{" L".join(f"{x:.1f},{y:.1f}" for x, y in pts)} Z" fill="{fill}" '
            f'stroke="{INK}" stroke-width="{sw}" paint-order="stroke"/>')


def lockup(top, bottom, x0, y0, width):
    """The two-word title, `width` wide: top word in HOT, bottom in ICE matched to its width
    (like DDR over SHINE). Returns (svg, height, sparkle point)."""
    g1, g2 = 0.7, 0.55
    big, small = (top, bottom) if word_width(top, g1) >= word_width(bottom, g2) else (bottom, top)
    u = width / (word_width(top, g1) + 0.5)
    su = word_width(top, g1) * u / word_width(bottom, g2)
    if su > u:                       # a short bottom word (FIX) stays the top word's size
        su = u
    elif su < u * 0.55:              # a long bottom word: shrink both to give it room
        su = width / (word_width(bottom, g2) + 0.5)
        u = min(u, su * 1.8)
    p1 = word_path(top, x0 + 0.45 * u, y0, u, g1)
    y1 = y0 + 5 * u + 0.9 * min(u, su)
    p2 = word_path(bottom, x0, y1, su, g2)
    sw = min(u, su) * 0.5
    ex = min(u, su) * 0.28
    lines = []
    for dy, ln in [(0.9, 2.6), (2.1, 4.2), (3.3, 2.1), (4.2, 3.4)]:
        y = y0 + dy * u
        x1 = x0 - 0.4 * u + SHEAR * (dy - 5) * u
        lines.append(f'<rect x="{x1 - ln * u:.1f}" y="{y:.1f}" width="{ln * u:.1f}" height="{u * 0.32:.1f}" '
                     f'rx="{u * 0.16:.1f}" fill="#ff2e88" opacity="0.9"/>')
    tw = word_width(top, g1) * u
    spark = (x0 + 0.45 * u + tw - 0.6 * u + SHEAR * -5 * u, y0 + 0.5 * u)
    svg = f"""{''.join(lines)}
  <g transform="translate({ex:.1f},{ex:.1f})" fill="{INK}" stroke="{INK}" stroke-width="{sw:.1f}" stroke-linejoin="round">
    <path d="{p1}" fill-rule="evenodd"/><path d="{p2}" fill-rule="evenodd"/></g>
  <g stroke="{INK}" stroke-width="{sw:.1f}" stroke-linejoin="round" paint-order="stroke">
    <path d="{p1}" fill="url(#hot)" fill-rule="evenodd"/>
    <path d="{p2}" fill="url(#ice)" fill-rule="evenodd"/></g>
  {sparkle(spark[0], spark[1], u * 1.9, "#ffffff", 5)}
  {sparkle(spark[0] + u * 1.5, spark[1] + u * 1.3, u * 0.7, "#fff36b", 3)}"""
    return svg, y1 + 5 * su - y0, spark


def data_uri(path):
    ext = os.path.splitext(path)[1].lstrip(".").replace("jpg", "jpeg")
    return f"data:image/{ext};base64," + base64.b64encode(open(path, "rb").read()).decode()


def card(c):
    import math
    cx, cy = (430, 330) if c.get("shot") else (640, 330)
    rays = "".join(
        f'<polygon points="{cx},{cy} {cx + 1600 * math.cos(a):.0f},{cy + 1600 * math.sin(a):.0f} '
        f'{cx + 1600 * math.cos(a + .22):.0f},{cy + 1600 * math.sin(a + .22):.0f}" fill="url(#ray)"/>'
        for a in (i * math.pi / 6 + .13 for i in range(12)))
    font = data_uri(FONT).replace("data:image/ttf", "data:font/ttf")
    shot = ""
    if c.get("shot"):
        from PIL import Image
        iw, ih = Image.open(c["shot"]).size
        bw, bh = 560, 420
        s = min(bw / iw, bh / ih)
        sw_, sh_ = iw * s, ih * s
        sx, sy = 680 + (bw - sw_) / 2, 110 + (bh - sh_) / 2
        shot = f"""<rect x="{sx - 14:.0f}" y="{sy - 14:.0f}" width="{sw_ + 28:.0f}" height="{sh_ + 28:.0f}" rx="10" fill="#27c8ff" opacity="0.18" filter="url(#glow)"/>
  <rect x="{sx - 9:.0f}" y="{sy - 9:.0f}" width="{sw_ + 18:.0f}" height="{sh_ + 18:.0f}" rx="6" fill="{INK}" stroke="#ff2e88" stroke-width="4"/>
  <image href="{data_uri(c['shot'])}" x="{sx:.1f}" y="{sy:.1f}" width="{sw_:.1f}" height="{sh_:.1f}" preserveAspectRatio="none" style="image-rendering:pixelated"/>"""
    if c.get("shot"):
        lx, lw, ly = 120, 440, 70
    else:
        lx, lw, ly = 400, 520, 80
    title, th, _ = lockup(c["top"], c["bottom"], lx, ly, lw)
    ty = ly + th + 52
    left = 60 if c.get("shot") else W / 2
    anchor = "start" if c.get("shot") else "middle"
    tag = "".join(f'<text x="{left}" y="{ty + i * 30}" class="tag" text-anchor="{anchor}">{html.escape(t)}</text>'
                  for i, t in enumerate(c["tagline"]))
    chips, x, y = [], left, ty + len(c["tagline"]) * 30 + 22
    widths = [len(t) * 12 + 24 for t in c["chips"]]
    if not c.get("shot"):
        x = W / 2 - (sum(widths) + 12 * (len(widths) - 1)) / 2
    for t, w in zip(c["chips"], widths):
        if c.get("shot") and x + w > 640:
            x, y = left, y + 40
        chips.append(f'<rect x="{x}" y="{y}" width="{w}" height="30" rx="6" fill="{INK}" stroke="#27c8ff" stroke-width="2"/>'
                     f'<text x="{x + w / 2}" y="{y + 21}" class="chip" text-anchor="middle">{html.escape(t)}</text>')
        x += w + 12
    # centre the title, tagline and chips block on the card's height
    dy = (H - 8) / 2 - (ly + (y + 30)) / 2
    left_block = f'<g transform="translate(0,{dy:.0f})">{title}{tag}{"".join(chips)}</g>'
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">
  <defs>
    <style>@font-face {{ font-family: P2P; src: url({font}); }}
      .tag {{ font: 16px P2P; fill: #fff36b; }} .chip {{ font: 12px P2P; fill: #bff6ff; }}</style>
    <linearGradient id="hot" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff36b"/>
      <stop offset="0.45" stop-color="#ff9a1f"/><stop offset="1" stop-color="#ff2e88"/></linearGradient>
    <linearGradient id="ice" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffffff"/>
      <stop offset="0.5" stop-color="#bff6ff"/><stop offset="1" stop-color="#27c8ff"/></linearGradient>
    <radialGradient id="ray" gradientUnits="userSpaceOnUse" cx="{cx}" cy="{cy}" r="900">
      <stop offset="0" stop-color="#2e1468"/><stop offset="1" stop-color="#1a0a3f"/></radialGradient>
    <radialGradient id="vig" cx="0.5" cy="0.5" r="0.75"><stop offset="0.6" stop-color="#0b0420" stop-opacity="0"/>
      <stop offset="1" stop-color="#0b0420" stop-opacity="0.85"/></radialGradient>
    <filter id="glow" x="-20%" y="-20%" width="140%" height="140%"><feGaussianBlur stdDeviation="12"/></filter>
  </defs>
  <rect width="{W}" height="{H}" fill="#0b0420"/>
  {rays}
  <rect width="{W}" height="{H}" fill="url(#vig)"/>
  {shot}
  {left_block}
  <rect x="0" y="{H - 8}" width="{W}" height="8" fill="url(#rule)"/>
  <linearGradient id="rule"><stop offset="0" stop-color="#ff2e88"/><stop offset="1" stop-color="#27c8ff"/></linearGradient>
</svg>"""


CARDS = {
    "DDRShine": dict(top="DDR", bottom="SHINE", shot=os.path.join(REPO, "docs/images/battery-extreme-max2-list-version-folders.png"),
                     tagline=["New DDR mixes for", "Konami's System 573"],
                     chips=["OMNIMIX", "THEME SWAPS", "SUPERDISC", "TEST MODE"]),
    "DDRShine/lib/k573tools": dict(top="K573", bottom="TOOLS",
                                   shot=os.path.join(REPO, "docs/images/installer-shine-menu.png"),
                                   tagline=["System 573 disc tools"],
                                   chips=["INSTALLER MENU", "BOOT INSTALLED", "TEST MODE", "DISC BUILDER"]),
    "DDR5thMixFix": dict(top="5THMIX", bottom="FIX",
                         shot=os.path.join(GH, "DDR5thMixFix/docs/images/select-music-60s-all-1st-pass-songs.png"),
                         tagline=["DDR 5thMIX, fixed"],
                         chips=["60 SECOND WHEEL", "1ST PASS UNLOCKED", "SUPERDISC"]),
    "DDR3rdMixFix": dict(top="3RDMIX", bottom="FIX",
                         shot=os.path.join(GH, "DDR3rdMixFix/docs/images/all-songs-overview.png"),
                         tagline=["DDR 3rdMIX, fixed"],
                         chips=["SSR BY DEFAULT", "VIVID", "EVERY 3RDMIX SONG"]),
    "700a01": dict(top="SHINE", bottom="BIOS", shot=os.path.join(GH, "700a01/boot-art/screenshots/ddr-shine.png"),
                   tagline=["A boot screen for the", "System 573's 700A01 BIOS"],
                   chips=["ANIMATED LOGO", "FULL BIOS MAP"]),
    "DDRSN2Shine": dict(top="SN2", bottom="SHINE",
                        tagline=["New mixes for DDR SuperNOVA 2"],
                        chips=["PS2 DISK TOOLS", "SONG EXPORT", "E-AMUSEMENT SERVER"]),
}


DEFS = """<linearGradient id="hot" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff36b"/>
      <stop offset="0.45" stop-color="#ff9a1f"/><stop offset="1" stop-color="#ff2e88"/></linearGradient>
    <linearGradient id="ice" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffffff"/>
      <stop offset="0.5" stop-color="#bff6ff"/><stop offset="1" stop-color="#27c8ff"/></linearGradient>"""


def logo_svg(top="DDR", bottom="SHINE", stage=None):
    """The lockup alone (transparent), or on the boot-screen stage when stage=(w, h)."""
    import math
    t, th, sp = lockup(top, bottom, 0, 0, 1000)
    # bounds: speed lines reach ~-5.5 units left, sparkle ~2.5 units right and up
    x0, y0, x1, y1 = -330, -150, 1280, th + 60
    if not stage:
        return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x0} {y0} {x1 - x0} {y1 - y0}" '
                f'width="{x1 - x0}" height="{y1 - y0}"><defs>{DEFS}</defs>{t}</svg>'), (x1 - x0, y1 - y0)
    sw, sh = stage
    k = min(sw * .62 / (x1 - x0), sh * .62 / (y1 - y0))
    tx, ty = (sw - (x1 - x0) * k) / 2 - x0 * k, (sh - (y1 - y0) * k) / 2 - y0 * k
    cx, cy = sw / 2, sh / 2
    R = max(sw, sh) * 1.3
    rays = "".join(
        f'<polygon points="{cx},{cy} {cx + R * math.cos(a):.0f},{cy + R * math.sin(a):.0f} '
        f'{cx + R * math.cos(a + .22):.0f},{cy + R * math.sin(a + .22):.0f}" fill="url(#ray)"/>'
        for a in (i * math.pi / 6 + .13 for i in range(12)))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{sw}" height="{sh}" viewBox="0 0 {sw} {sh}"><defs>{DEFS}'
            f'<radialGradient id="ray" gradientUnits="userSpaceOnUse" cx="{cx}" cy="{cy}" r="{R * .6:.0f}">'
            f'<stop offset="0" stop-color="#2e1468"/><stop offset="1" stop-color="#1a0a3f"/></radialGradient>'
            f'<radialGradient id="vig" cx="0.5" cy="0.5" r="0.75"><stop offset="0.6" stop-color="#0b0420" stop-opacity="0"/>'
            f'<stop offset="1" stop-color="#0b0420" stop-opacity="0.85"/></radialGradient></defs>'
            f'<rect width="{sw}" height="{sh}" fill="#0b0420"/>{rays}<rect width="{sw}" height="{sh}" fill="url(#vig)"/>'
            f'<g transform="translate({tx:.1f},{ty:.1f}) scale({k:.4f})">{t}</g></svg>'), (sw, sh)


def cmd_logo(outdir, width=3840):
    """High-res DDR SHINE logo for video: SVG, a transparent PNG `width` wide, and 4K/1080p title cards."""
    os.makedirs(outdir, exist_ok=True)
    svg, (lw, lh) = logo_svg()
    open(os.path.join(outdir, "ddrshine-logo.svg"), "w", encoding="utf-8").write(svg)
    k = width / lw
    big = svg.replace(f'width="{lw}" height="{lh}"', f'width="{width}" height="{round(lh * k)}"', 1)
    render(big, os.path.join(outdir, f"ddrshine-logo-{width}.png"), (width, round(lh * k)), transparent=True)
    for w_, h_ in ((3840, 2160), (1920, 1080)):
        render(logo_svg(stage=(w_, h_))[0], os.path.join(outdir, f"ddrshine-title-{w_}x{h_}.png"), (w_, h_))
    for f in sorted(os.listdir(outdir)):
        print(os.path.join(outdir, f))


def render(svg, out, size=(W, H), transparent=False):
    with tempfile.TemporaryDirectory() as d:
        page = os.path.join(d, "card.html")
        open(page, "w", encoding="utf-8").write(
            f"<!DOCTYPE html><html><body style='margin:0;background:{'transparent' if transparent else '#0b0420'}'>"
            f"{svg}</body></html>")
        shot = os.path.join(d, "card.png")
        subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=1",
                        f"--window-size={size[0]},{size[1]}", f"--screenshot={shot}", "file:///" + page.replace(os.sep, "/")]
                       + (["--default-background-color=00000000"] if transparent else []),
                       check=True, capture_output=True, timeout=120)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        from PIL import Image
        Image.open(shot).convert("RGBA" if transparent else "RGB").crop((0, 0) + tuple(size)).save(out, optimize=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--out", help="write every card here instead of <repo>/.github/")
    ap.add_argument("--logo", metavar="DIR", help="instead: write the high-res DDR SHINE logo files to DIR")
    a = ap.parse_args()
    if a.logo:
        return cmd_logo(a.logo)
    for repo, c in CARDS.items():
        if a.only and repo not in a.only and os.path.basename(repo) not in a.only:
            continue
        out = (os.path.join(a.out, os.path.basename(repo) + ".png") if a.out
               else os.path.join(GH, repo, ".github", "social-preview.png"))
        render(card(c), out)
        print(out, f"{os.path.getsize(out) / 1e3:.0f} kB")


if __name__ == "__main__":
    main()
