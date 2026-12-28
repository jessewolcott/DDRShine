"""Design packs for the art no theme has (docs/art-wanted.md).

    python tools/artpack.py            # writes Source/artpack/<theme>/ and Source/artpack/<theme>.zip

One pack per theme (extreme, max2, max, 5th). Each holds:
  prompt.md          the prompt for Claude Design, with this theme's piece list filled in
  pieces.csv         every piece: id, size, colours, what it is, the text it shows, where it goes
  pieces.png         a contact sheet of the pieces as the engine shows them today (2x)
  current/, current_x4/   each piece as the engine draws it now (the stand-in): its layout,
                     silhouette and text, at 1x and 4x. Pieces with no stand-in have none.
  style/             the theme's own textures (2x): the art the new pieces must match
  screens/           the theme's own screens from MAME (style), and now-*.png: the screen where
                     the pieces go, as a themed build shows it today
Finished PNGs go in Source/artpack/out/<theme>/<id>.png. Hooking them into the build
(tools/mixes/theme_rects.py) is a separate step: pieces.csv gives each one's texture and rectangle.
"""
import csv
import os
import shutil
import sys

from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
SOURCE = os.environ.get("DDRSHINE_SOURCE") or os.path.join(REPO, "Source")
THEMES = os.path.join(SOURCE, "themes")
OUT = os.path.join(SOURCE, "artpack")
DOCIMG = os.path.join(REPO, "docs", "images")
AGENTS = os.path.join(SOURCE, "agents")

NAMES = {"extreme": "DDR EXTREME", "max2": "DDRMAX2 7thMIX", "max": "DDRMAX 6thMIX", "5th": "DDR 5thMIX"}
ALL3 = ("max2", "max", "5th")

# (id, engine, texture, rect or None for the whole texture, themes, title, text shown, notes)
# The engine is the game program whose screen the piece goes on; its own sprite there is the stand-in.
P = []


def piece(pid, engine, tex, rect, themes, title, text="", notes=""):
    P.append(dict(id=pid, engine=engine, texture=tex, rect=rect, themes=themes, title=title,
                  text=text, notes=notes))


CARD = ("Illustrated card: original dancer character art filling the card, the level name in the "
        "top-left with a small four-arrow icon, as the theme draws its own LIGHT/STANDARD/HEAVY cards.")
LABEL = ("Label row: a square kanji tile on the left (the level's kanji, in the level's colour) and "
         "the level name beside it, on the theme's label background.")
CAPTION = "Caption: two lines of Japanese explanation text on the theme's caption background."

# --- Select Difficulty, EXTREME engine ---------------------------------------------------------
X = "extreme"
piece("dsl-card-beginner", X, "gpct/select/dslbe_25", None, ALL3, "BEGINNER card", "BEGINNER", CARD)
piece("dsl-card-nonstop", X, "gpct/select/dslno_25", None, ALL3, "NONSTOP card", "NONSTOP", CARD)
piece("dsl-card-challenge", X, "gpct/select/dslch_25", None, ("max", "5th"), "CHALLENGE card", "CHALLENGE",
      CARD + " Also used, scaled, for the MAX2 engine's ONI card.")
for n, f in (("light", "dslli"), ("standard", "dslst"), ("heavy", "dslhe")):
    piece(f"dsl-card-{n}", X, f"gpct/select/{f}_25", None, ("5th",), f"{n.upper()} card", n.upper(),
          CARD + " 5thMIX has no Select Difficulty screen, so it needs every card.")
for i, (n, k) in enumerate((("light", "楽"), ("standard", "踊"), ("heavy", "激"), ("challenge", "鬼"),
                            ("beginner", "習"))):
    th = ("5th",) if i < 3 else (("max", "5th") if n == "challenge" else ALL3)
    piece(f"dsl-label-{n}", X, "gpct/select/dslob_25", (0, 46 * i, 176, 46 * i + 46), th,
          f"{n.upper()} label", f"kanji {k}, then {n.upper()}", LABEL)
piece("dsl-label-nonstop", X, "gpct/select/dslo3_25", None, ALL3, "NONSTOP label", "kanji 連, then NONSTOP",
      LABEL + " Shown at the top of the NONSTOP card and as the NONSTOP tab.")
piece("dsl-tabbar", X, "gpct/select/dslo2_25", None, ALL3, "Difficulty tab bar names",
      "BEGINNER, STANDARD, NONSTOP (left column); LIGHT, HEAVY, CHALLENGE (right column), each with "
      "its small kanji tile (習 踊 連 / 楽 激 鬼)",
      "Six small tab labels drawn over the tab bar along the bottom of the screen. Keep each label in "
      "its place; everything between them stays transparent.")
piece("dst-prompt", X, "lang/japa/dstxt_25", (0, 0, 236, 24), ("5th",), "Prompt bar",
      "難易度を選択してください。 and a return-arrow box at the right",
      "The instruction bar under the screen title.")
for n, r, th, txt in (
        ("beginner", (0, 24, 224, 62), ALL3, "初心者の人大歓迎。／習って慣れよう！ with a beginner leaf mark each side"),
        ("light", (0, 62, 224, 102), ("5th",), "誰でも気軽に楽しめる難度。／まずはここから始めてみよう！"),
        ("standard", (0, 102, 224, 142), ("5th",), "最もダンスらしいステップを集めた難度／ダンサブルなステップの真髄ここにあり"),
        ("heavy", (0, 142, 224, 182), ("5th",), "上級者御用達のスーパー難度！／まさに人間を超えた、究極のDANCE！"),
        ("challenge", (0, 182, 224, 222), ("max", "5th"), "a caution sign and キケン！")):
    piece(f"dst-caption-{n}", X, "lang/japa/dstxt_25", r, th, f"{n.upper()} caption", txt, CAPTION)
piece("dst-caption-nonstop", X, "lang/japa/dstx2_25", None, ALL3, "NONSTOP caption",
      "ノンストップダンシング。／4曲最後まで踊りきれ！", CAPTION)
piece("dsl-ok-1p", X, "gpct/select/dslob_25", (184, 172, 252, 240), ("5th",), "OK, player 1", "OK / PLAYER 1",
      "Shown on a card once player 1 has chosen.")
piece("dsl-ok-2p", X, "gpct/select/dslob_25", (252, 172, 320, 240), ("5th",), "OK, player 2", "OK / PLAYER 2",
      "As the player 1 OK, in the player 2 colour.")
piece("dsl-2p-panel", X, "gpct/select/grnbk_16", None, ALL3, "2P placeholder panel",
      "none",
      "Fills the right card slot while player 2 hasn't joined: a patterned panel in the theme's colours. "
      "Today's has the game's logo across the top: leave it out (no logos), the pattern can fill the panel.")
piece("dsl-nextback", X, "gpct/select/dsnxt_16", None, ("max", "5th"), "BACK / NEXT DIFFICULTY",
      "BACK DIFFICULTY with a left arrow (top), NEXT DIFFICULTY with a right arrow (bottom)",
      "Two 128x32 buttons stacked.")

# --- Select Difficulty, MAX2 engine ------------------------------------------------------------
piece("m2-difflevel-bar", "max2", "gpct/select/dslob_25", (0, 0, 232, 15), ("extreme", "max", "5th"),
      "DIFFICULTY LEVEL bar", "DIFFICULTY LEVEL", "The thin header bar on top of each card.")
piece("m2-difflevel-corner", "max2", "gpct/select/dslob_25", (181, 15, 232, 40), ("extreme", "max", "5th"),
      "Card header corner", "", "The slanted corner piece at the right end of the DIFFICULTY LEVEL bar.")
piece("m2-explanation-tag", "max2", "lang/japa/dstxt_25", (0, 0, 95, 14), ("extreme", "max", "5th"),
      "EXPLANATION tag", "EXPLANATION", "Small tag at the left of the prompt bar.")

# --- Select Difficulty, MAX engine -------------------------------------------------------------
piece("mx-panel-frame", "max", "gpct/select/dslob_25", (0, 0, 192, 96), ("extreme", "max2", "5th"),
      "Card panel header", "DIFFICULTY LEVEL (top-left), EXPLANATION (left, about y 60)",
      "The top of the white panel with a slanted outline that holds a card's level label and caption: "
      "the level label sits just below it. Keep the silhouette (the cut top-right corner and the edge line).")
piece("mx-explanation-tab", "max", "gpct/select/dslob_25", (192, 0, 280, 32), ("extreme", "max2", "5th"),
      "EXPLANATION tab", "EXPLANATION", "The tab behind the prompt text at the top of the screen.")
piece("mx-ok-white", "max", "gpct/select/dslob_25", (227, 186, 289, 231), ("extreme", "max2", "5th"),
      "O.K. (white)", "O.K.", "Slanted O.K. word shown when a player has chosen.")

# --- Result screen, EXTREME engine ----------------------------------------------------------------
R = "gpct/result/rslob_25"
JUDGE = "A judgment row label on the Result screen, in the same style as the theme's PERFECT/GREAT rows."
piece("rs-marvelous", X, R, (0, 0, 96, 24), ALL3, "Result: MARVELOUS", "MARVELOUS", JUDGE)
piece("rs-ok", X, R, (0, 144, 96, 168), ("5th",), "Result: O.K.", "O.K", JUDGE)
piece("rs-fast", X, R, (96, 63, 192, 85), ALL3, "Result: FAST", "FAST", "A label like the judgment rows.")
piece("rs-slow", X, R, (96, 96, 192, 118), ALL3, "Result: SLOW", "SLOW", "A label like the judgment rows.")
piece("rs-nodata", X, R, (96, 24, 226, 40), ("max", "5th"), "Result: No Data", "No Data",
      "Shown in place of a high score when there is none.")
piece("rs-data-1p", X, R, (96, 40, 248, 52), ALL3, "Result: DATA/1P", "DATA/1P", "Small header label.")
piece("rs-data-2p", X, R, (96, 52, 248, 64), ALL3, "Result: 2P/DATA", "2P/DATA", "Small header label.")
piece("rs-groove-panel", X, "gpct/result/rslw1_16", None, ("max", "5th"), "Groove radar panel",
      "", "The panel behind the groove radar: player 1 in the top half, player 2 in the bottom half. "
      "The game draws the radar lines and captions over it, so keep it plain in the middle.")

# --- Gameplay, EXTREME engine (and MAX2/MAX/5th engines with build --marvelous) -------------------
G = "gpct/dance/gmob_25"
JW = ("A gameplay judgment word, drawn like the theme's PERFECT!!/GREAT! words in style/gmob_25: same "
      "letter height, slant, gradient and outline. Transparent background.")
piece("gp-marvelous", X, G, (0, 143, 96, 158), ALL3, "Gameplay: MARVELOUS!!", "MARVELOUS!!",
      JW + " It ranks above PERFECT, so make it the most brilliant of the set (white/gold or a rainbow sheen).")
piece("gp-fast", X, G, (0, 158, 64, 172), ALL3, "Gameplay: FAST", "FAST", "Small timing word under the judgment.")
piece("gp-slow", X, G, (0, 186, 64, 200), ALL3, "Gameplay: SLOW", "SLOW", "Small timing word under the judgment.")
piece("gp-combo-green", X, G, (0, 172, 64, 185), ALL3, "Gameplay: combo (green)", "combo",
      "The combo word shown with FAST/SLOW, in the lettering of the theme's own combo sprite.")

# --- Songs ------------------------------------------------------------------------------------
for code, title, artist in (("iwas", "I Was The One", "good-cool"), ("seve", "THE 7 JUMP", "KEN D")):
    piece(f"banner-{code}", None, None, (0, 0, 128, 40), ("5th",), f"Song banner: {title}",
          f"{title} / {artist}",
          "A 5thMIX Select Music banner. The song's own banner can't be decoded; make new, original art "
          "in the style of the other 5thMIX banners in style/banners/.")

STYLE = {
    "extreme": ["gpct/select/dslob_25", "lang/japa/dstxt_25", "lang/japa/dstx2_25", "gpct/select/dslo2_25",
                "gpct/select/dslo3_25", "gpct/select/dsnxt_16", "gpct/select/dslli_25", "gpct/select/dslbe_25",
                "gpct/result/rslob_25", "gpct/dance/gmob_25"],
    "max2": ["gpct/select/dslob_25", "lang/japa/dstxt_25", "gpct/select/dslli_25", "gpct/select/dslst_25",
             "gpct/select/dslhe_25", "gpct/select/dslch_25", "gpct/result/rslob_25", "gpct/result/rslw1_16",
             "gpct/dance/gmob_25", "gpct/select/mslob_25", "gpct/select/sslob_25", "gpct/select/selob_25"],
    "max": ["gpct/select/dslob_25", "lang/japa/dstxt_25", "gpct/select/dslli_25", "gpct/select/dslst_25",
            "gpct/select/dslhe_25", "gpct/result/rslob_25", "gpct/dance/gmob_25", "gpct/select/mslob_25",
            "gpct/select/sslob_25", "gpct/select/selob_25"],
    "5th": ["gpct/result/rslob_25", "gpct/result/rsldl_25", "gpct/result/rslbk_16", "gpct/dance/gmob_25",
            "gpct/select/sslob_25", "gpct/select/sslop_25", "gpct/select/sslbk_16", "gpct/select/mslob_25",
            "gpct/select/mslbk_16", "gpct/select/cslob_25", "gpct/select/cslbk_16", "gpct/select/selic_25",
            "lang/japa/sstxt_25", "lang/japa/cstxt_25", "lang/japa/mstxt_25"],
}
# The theme's own screens (MAME runs): its look as a whole.
OWN_SCREENS = {
    "extreme": [("diffsel-extreme-max2.png", DOCIMG)],
    "max2": [("boot_sheet.png", os.path.join(AGENTS, "themecheck", "max2stock"))],
    "max": [("boot_sheet.png", os.path.join(AGENTS, "themecheck", "maxstock"))],
    "5th": [("boot_sheet.png", os.path.join(AGENTS, "longtest", "t-5th")),
            ("inst_0001.png", os.path.join(AGENTS, "longtest", "t-5th", "snap"))],
}


def where(p, theme):
    """docs/images screenshot of the screen the piece goes on, as a themed build shows it today."""
    kind = ("difficulty" if p["texture"] and "/select/" in p["texture"] or (p["texture"] or "").startswith("lang")
            else "result" if p["texture"] and "/result/" in p["texture"]
            else "gameplay" if p["texture"] and "/dance/" in p["texture"] else None)
    if not kind:
        return None
    f = f"theme-{p['engine']}-{theme}-{kind}.png"
    return f if os.path.exists(os.path.join(DOCIMG, f)) else None


def colours(p):
    t = p["texture"] or "_25"
    return 16 if t.endswith("_16") else 256


def crop(p):
    if not p["texture"]:
        return None
    src = os.path.join(THEMES, p["engine"], p["texture"] + ".png")
    if not os.path.exists(src):
        return None
    im = Image.open(src).convert("RGBA")
    return im.crop(p["rect"]) if p["rect"] else im


def size(p):
    if p["rect"]:
        r = p["rect"]
        return r[2] - r[0], r[3] - r[1]
    return Image.open(os.path.join(THEMES, p["engine"], p["texture"] + ".png")).size


def up(im, k):
    return im.resize((im.width * k, im.height * k), Image.NEAREST)


def checker(im):
    bg = Image.new("RGBA", im.size, (90, 90, 90, 255))
    d = ImageDraw.Draw(bg)
    for y in range(0, im.height, 8):
        for x in range(0, im.width, 8):
            if (x // 8 + y // 8) % 2:
                d.rectangle([x, y, x + 7, y + 7], fill=(120, 120, 120, 255))
    bg.alpha_composite(im)
    return bg


def sheet(rows, path):
    """rows: [(label, image)] -> one tall sheet, 2x, labels above each piece."""
    ims = [(l, up(checker(i), 2) if i else None) for l, i in rows]
    W = max(560, max((i.width for _, i in ims if i), default=0) + 16)
    H = sum((i.height if i else 0) + 30 for _, i in ims) + 8
    sh = Image.new("RGB", (W, H), (24, 24, 28))
    d = ImageDraw.Draw(sh)
    y = 6
    for l, i in ims:
        d.text((8, y), l, fill=(255, 255, 255))
        y += 16
        if i:
            sh.paste(i, (8, y))
            y += i.height
        y += 14
    sh.save(path)


PROMPT = """I'm filling the gaps in a theme for an arcade rhythm game mod: screen pieces that the
{name} theme never had, so the game falls back to another mix's art there. I need each piece
redrawn as new, original art in the {name} style, at an exact pixel size, to drop into the game's
textures. Attached:

- pieces.csv: every piece to make: id, size (exact pixels), colour limit, what it is, the text it
  shows, notes. pieces.png shows all of them as the game draws them today (2x).
- current/ and current_x4/ (1x and 4x): each piece as it is today, from another mix. Use it for the
  layout, the silhouette, where the text sits and what it says, NOT for the style.
- style/ (2x): the {name} theme's own textures. This is the look to match: lettering, colours,
  outlines, gradients, panel shapes, illustration style.
- screens/: the {name} theme's own screens (its look as a whole), and now-*.png, the screens these
  pieces go on, as they look today with the gaps.

Rules for every piece:
- Exactly the size in pieces.csv. The game shows them at 1x on a 320x240 screen, so they must read
  at that size: crisp pixel edges, no blur, no soft shadows that turn to mush when shrunk.
- Transparent where today's piece is transparent; keep the silhouette of current/ unless the notes
  say otherwise. Hard alpha only (each pixel fully clear or fully solid).
- Colour limit: "16" pieces use at most 16 colours in total; "256" pieces at most 256. Flat
  colours and short ramps survive best (I quantize without dithering).
- Original art: match the style, don't trace or copy pixels from the references. Text exactly as
  pieces.csv gives it, upper/lower case included; Japanese stays Japanese.

Step 1, the style. Study style/ and screens/ and describe the {name} look back to me in a short list:
lettering (weight, slant, width, outline, gradient direction and colours), panels and frames (shape,
corner cuts, line weights), the palette (main colours with hex values), and the illustration style
of the character cards. Then draw these three first and show each next to the closest
real piece from style/ at 4x so I can compare: {first}. Adjust until they sit with the originals.

Step 2, everything. Draw every row of pieces.csv. Show a contact sheet grouped by the "group"
column, each piece at 3x with its id and size under it, and a 1x row so I can see them at the
real size. Lettering pieces in a set (judgment words, labels, captions) must match each other.

Step 3, export. A button that downloads a zip of every piece as a PNG named <id>.png, at its exact
size, RGBA with hard alpha, within its colour limit.
"""

FIRST = {"extreme": "m2-difflevel-bar, m2-explanation-tag, mx-ok-white",
         "max2": "gp-marvelous, rs-marvelous, dsl-label-beginner",
         "max": "gp-marvelous, rs-marvelous, dsl-label-beginner",
         "5th": "gp-marvelous, dsl-label-light, dsl-card-light"}


def group(p):
    i = p["id"]
    return ("gameplay" if i.startswith("gp-") else "result" if i.startswith("rs-")
            else "song banners" if i.startswith("banner-") else
            f"select difficulty ({p['engine'].upper()} engine)")


def build(theme):
    d = os.path.join(OUT, theme)
    if os.path.isdir(d):
        shutil.rmtree(d)
    for sub in ("current", "current_x4", "style", "screens"):
        os.makedirs(os.path.join(d, sub))
    os.makedirs(os.path.join(OUT, "out", theme), exist_ok=True)
    mine = [p for p in P if theme in p["themes"]]
    rows, sheet_rows = [], []
    for p in mine:
        w, h = size(p) if p["texture"] else (p["rect"][2], p["rect"][3])
        im = crop(p)
        if im:
            im.save(os.path.join(d, "current", p["id"] + ".png"))
            up(im, 4).save(os.path.join(d, "current_x4", p["id"] + ".png"))
        now = where(p, theme)
        if now and not os.path.exists(os.path.join(d, "screens", "now-" + now)):
            shutil.copy(os.path.join(DOCIMG, now), os.path.join(d, "screens", "now-" + now))
        rows.append({"id": p["id"], "group": group(p), "width": w, "height": h, "colours": colours(p),
                     "title": p["title"], "text": p["text"], "notes": p["notes"],
                     "stand_in": f"current/{p['id']}.png" if im else "",
                     "screen_now": f"screens/now-{now}" if now else "",
                     "engine": p["engine"] or "5th", "texture": p["texture"] or f"data/mdb/{p['id'][7:]}/{p['id'][7:]}_ta",
                     "rect": " ".join(map(str, p["rect"])) if p["rect"] else "whole"})
        sheet_rows.append((f"{p['id']}  {w}x{h}  {colours(p)} colours  - {p['title']}", im))
    with open(os.path.join(d, "pieces.csv"), "w", newline="", encoding="utf-8") as f:
        wr = csv.DictWriter(f, fieldnames=list(rows[0]))
        wr.writeheader()
        wr.writerows(rows)
    sheet(sheet_rows, os.path.join(d, "pieces.png"))
    for t in STYLE[theme]:
        src = os.path.join(THEMES, theme, t + ".png")
        if os.path.exists(src):
            up(Image.open(src).convert("RGBA"), 2).save(os.path.join(d, "style", t.split("/")[-1] + ".png"))
    if any(p["id"].startswith("banner-") for p in mine):
        bdir = os.path.join(SOURCE, "wheelart", "5th", "banner_small")
        os.makedirs(os.path.join(d, "style", "banners"))
        for n in sorted(os.listdir(bdir))[:: max(1, len(os.listdir(bdir)) // 16)][:16]:
            up(Image.open(os.path.join(bdir, n)).convert("RGBA"), 2).save(os.path.join(d, "style", "banners", n))
    for n, src in OWN_SCREENS[theme]:
        if os.path.exists(os.path.join(src, n)):
            shutil.copy(os.path.join(src, n), os.path.join(d, "screens", f"{theme}-own-{n}"))
    with open(os.path.join(d, "prompt.md"), "w", encoding="utf-8") as f:
        f.write(PROMPT.format(name=NAMES[theme], first=FIRST[theme]))
    z = shutil.make_archive(os.path.join(OUT, f"artpack-{theme}"), "zip", d)
    return len(mine), z


def main():
    for theme in ("max2", "max", "5th", "extreme"):
        n, z = build(theme)
        print(f"{theme}: {n} pieces -> {z}")


if __name__ == "__main__":
    sys.exit(main())
