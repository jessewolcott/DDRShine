"""Sprite rectangles for theme swaps between atlases laid out differently.

Mixes of one engine family often keep a texture's name and size but move the sprites around
inside it (EXTREME's result atlas `rslob_25` has MARVELOUS on top and its digits 24 px apart;
MAX2's starts with PERFECT and spaces its digits 20 px apart). Copying the whole picture then
puts the wrong sprite under each of the engine's UVs. For those textures the engine's own
picture is the base, and each source sprite is pasted into the rectangle where the engine's
program reads that sprite. Sprites the source mix doesn't have stay the engine's own.

Rectangles are (x0, y0, x1, y1) in texture pixels, measured from the stock exports (the sprite
cells the engine samples: the result screen's judgment rows, digit cells and labels).

  RECTS[(engine, texture)][source_mix] = [(dst_rect, src), ...]

src is a rectangle in the source mix's texture of the same name, (other_texture, rectangle)
for a sprite stored in another texture, or None to clear the engine's sprite (transparent).
A source sprite smaller than its cell is pasted centred, unscaled; a larger one is scaled to the
cell keeping its aspect (nearest neighbour, keeping the pixel art sharp).

NEUTRAL: engine textures with no counterpart in the source mix whose stock colours clash with
any other theme (EXTREME's white groove-radar panel on the result screen). With a theme mapped
they are drawn as a dark grey version of themselves (luminance inverted), so the lines and
captions the engine draws over keep their places but no longer show EXTREME's white and green.
"""

# --- EXTREME result atlas (gpct/result/rslob_25, 320x240) -------------------------------------
_X_JUDGE = [(0, 24 * i, 96, 24 * i + 24) for i in range(7)]       # MARVELOUS PERFECT GREAT GOOD BOO MISS OK
_X_SCORE = (0, 168, 96, 192)
_X_MAXCOMBO = (184, 120, 238, 144)
_X_DOUBLE = (96, 118, 184, 144)
_X_NODATA = (96, 24, 226, 40)
_X_GAUGE = (96, 0, 234, 24)                                          # the two gradient bars
_X_RING = (268, 0, 320, 88)
_X_PASSWORD = (0, 204, 320, 240)
_X_DIG_RED = (96, 144, 236, 162)
_X_DIG_GREY = (96, 162, 250, 182)
_X_DIG_BIG = [(96 + 24 * i, 184, 120 + 24 * i, 204) for i in range(9)] + [(288, 162, 312, 184)]   # 0-8, 9

# MAX2 and MAX share one layout: PERFECT..O.K. from the top, BONUS, SCORE; 20 px yellow digits.
_M_JUDGE = [(0, 24 * i, 96, 24 * i + 24) for i in range(6)]
_M_SCORE = (0, 168, 96, 192)
_M_MAXCOMBO = (96, 34, 150, 56)
_M_DOUBLE = (96, 120, 184, 144)
_M_GAUGE = (96, 10, 234, 36)
_M_RING = (268, 0, 320, 88)
_M_DIG_BIG = [(96 + 20 * i, 184, 116 + 20 * i, 204) for i in range(10)]


def _m_result(nodata):
    pairs = [(_X_JUDGE[i + 1], _M_JUDGE[i]) for i in range(6)]       # PERFECT..O.K.; MARVELOUS stays
    pairs += [(_X_SCORE, _M_SCORE), (_X_MAXCOMBO, _M_MAXCOMBO), (_X_DOUBLE, _M_DOUBLE),
              (_X_GAUGE, _M_GAUGE), (_X_RING, _M_RING), (_X_PASSWORD, _X_PASSWORD),
              (_X_DIG_RED, _X_DIG_RED), (_X_DIG_GREY, _X_DIG_GREY)]
    pairs += list(zip(_X_DIG_BIG, _M_DIG_BIG))
    if nodata:
        pairs.append((_X_NODATA, nodata))
    return pairs


# 5thMIX: PERFECT..MISS, MAX COMBO, SCORE, BONUS!! as 104x28 buttons; no O.K., no digits here.
_F_JUDGE = [(0, 28 * i, 104, 28 * i + 28) for i in range(5)]

# --- Select Music option-label atlas (gpct/select/mslic_25, 320x80) ------------------------------
# The small labels the option row shows sit in the same 18x12 cells in EXTREME, MAX2 and MAX (row A
# x1.5..STE at y 48, row B MIR..RE-VERSE at y 60); only DARK moved (EXTREME row B cell 10, MAX2 row A
# cell 8; MAX has none). Everything else (the big option labels, the 1P/2P tags and MAX2/MAX's empty
# option slot at 252,60, where EXTREME keeps its small DARK) stays the engine's own.
_IC_CELLS = ([(72 + 18 * k, 48, 90 + 18 * k, 60) for k in range(8)]
             + [(72 + 18 * k, 60, 90 + 18 * k, 72) for k in range(10)])
_IC_DARK_X, _IC_DARK_M2 = (252, 60, 270, 72), (216, 48, 234, 60)
_ICONS = [(r, r) for r in _IC_CELLS]

# --- Select Music radar captions (lang/japa/mstxt_25, 120x240) ----------------------------------
# EXTREME stacks the five captions (Japanese name over the English one) 28 px apart, MAX2 24 px
# apart; both keep the INFORMATION panel at the bottom.
_TX_X = [(0, 28 * i + 2, 120, 28 * i + 26) for i in range(5)]
_TX_M2 = [(0, 24 * i, 120, 24 * i + 24) for i in range(5)]
_TX_INFO = (0, 166, 120, 240)

RECTS = {
    ("extreme", "gpct/select/mslic_25"): {"max2": _ICONS + [(_IC_DARK_X, _IC_DARK_M2)], "max": _ICONS},
    ("max2", "gpct/select/mslic_25"): {"extreme": _ICONS + [(_IC_DARK_M2, _IC_DARK_X)]},
    ("max", "gpct/select/mslic_25"): {"extreme": _ICONS},
    ("extreme", "lang/japa/mstxt_25"): {"max2": [((0, 28 * i, 120, 28 * i + 28), _TX_M2[i]) for i in range(5)]
                                         + [(_TX_INFO, _TX_INFO)]},
    ("max2", "lang/japa/mstxt_25"): {"extreme": list(zip(_TX_M2, _TX_X)) + [(_TX_INFO, _TX_INFO)]},
    ("extreme", "gpct/result/rslob_25"): {
        "max2": _m_result((198, 118, 308, 142)),
        "max": _m_result(None),
        "5th": [(_X_JUDGE[i + 1], _F_JUDGE[i]) for i in range(5)]
               + [(_X_SCORE, (0, 168, 104, 196))],
    },
    # Screen-title atlas: EXTREME's rows are a 64 px icon + title at x 64; MAX's a 48 px icon +
    # title at x 48 (sampled at EXTREME's x, MAX's titles showed a fragment of the icon column).
    ("extreme", "gpct/select/selob_25"): {
        "max": [p for i in range(5) for p in (((0, 32 * i, 48, 32 * i + 32), (0, 32 * i, 48, 32 * i + 32)),
                                               ((48, 32 * i, 64, 32 * i + 32), None),
                                               ((64, 32 * i, 320, 32 * i + 32), (48, 32 * i, 304, 32 * i + 32)))]
               + [((0, 192, 256, 240), (0, 192, 256, 240))],
    },
    # Rank letters AAA..E sit in the same cells in both; the rest (5th's DANCE level tags, EXTREME's
    # level panel) differs and stays 5th's.
    ("5th", "gpct/result/rsldl_25"): {
        "extreme": [(r, r) for r in ((0, 0, 104, 64), (104, 0, 212, 64), (212, 0, 320, 64), (0, 64, 104, 128),
                                     (104, 64, 212, 128), (212, 64, 320, 128), (0, 128, 104, 208))],
    },
    # Gameplay frame: 5thMIX's score digits are 16 px cells at y 56 (cyan 0-9, then orange 0-9 from
    # x 160); EXTREME's are 10 px cells at y 64 (teal from x 0, orange from x 220). Sampled whole,
    # the score read "0 10 10 10". The gauge frame on top and the gauge stars are kept in place.
    ("5th", "gpct/dance/mfrm_25"): {
        "extreme": [((0, 0, 320, 56), (0, 0, 320, 56)), ((0, 72, 128, 120), (0, 76, 128, 124)),
                    ((160, 72, 320, 92), (128, 80, 288, 96))]
                   + [((16 * k, 56, 16 * k + 16, 72), (10 * k, 64, 10 * k + 10, 76)) for k in range(10)]
                   + [((160 + 16 * k, 56, 176 + 16 * k, 72), (220 + 10 * k, 64, 230 + 10 * k, 76))
                      for k in range(10)],
    },
    # MAX2 splits the groove panel in two textures (1P, 2P); EXTREME stacks both in one.
    ("extreme", "gpct/result/rslw1_16"): {
        "max2": [((0, 0, 152, 125), ("gpct/result/rslw1_16", (0, 0, 160, 128))),
                 ((0, 125, 152, 250), ("gpct/result/rslw2_16", (0, 0, 160, 128)))],
    },
}

# Same name and size, but the sprites sit elsewhere and no rectangle table exists yet: the engine's
# own picture is kept (an engine look beats sprites cut from the wrong places). 5thMIX's select atlas
# mslob_25 holds its song-wheel bar shading at the bottom, where EXTREME's has sort tabs (the green and
# yellow stripes over the wheel); scrob_25 is the Best Ranking atlas (garbled left column); albm0_25
# is each mix's own series-logo set (EXTREME's would label 5th's songs with the wrong series);
# gmob_25 holds the gameplay judgment words (5th showed EXTREME's "FreeZe" in its stage-tag cell).
# Among EXTREME, MAX2 and MAX: Select Difficulty's atlas and caption text (dslob_25, dstxt_25: MAX's
# cards overlapped their captions), Select Style's atlas and pad sprites (sslob_25, sslop_16: the
# noise streak on MAX), Best Ranking (scrob_25: header clipped) and the series logos.
_DMX_PAIRS = ("gpct/select/dslob_25", "lang/japa/dstxt_25", "gpct/select/sslob_25", "gpct/select/sslop_16",
              "gpct/demo/scrob_25", "gpct/select/albm0_25")
KEEP_OWN = {
    ("5th", "extreme"): {"gpct/select/mslob_25", "gpct/select/sslob_25", "gpct/select/albm0_25",
                         "gpct/demo/scrob_25", "gpct/dance/gmob_25"},
    ("4thplus", "extreme"): {"gpct/select/albm0_25"},
}
for _e in ("extreme", "max2", "max"):
    for _s in ("extreme", "max2", "max"):
        if _e != _s:
            KEEP_OWN[(_e, _s)] = set(_DMX_PAIRS)
for _s in ("max2", "max", "5th"):
    KEEP_OWN.setdefault(("extreme", _s), set()).update({"gpct/demo/scrob_25", "gpct/select/albm0_25"})

# Engine sprites cleared (transparent) whenever a theme is mapped, whatever the source has there:
# the "1P" tag EXTREME draws at the left end of the lime Select Music stripe (BLANK_UNMAPPED in
# themes.py clears the stripe itself). MAX/MAX2 keep their own "2P" tag at that spot, so a themed
# build showed a stray "2P" on the blanked strip.
BLANK_RECTS = {("extreme", "gpct/select/mslic_25"): [(288, 24, 320, 48)]}

NEUTRAL = {("extreme", "gpct/result/rslw1_16")}


def keep_own(engine, name, source):
    return name in KEEP_OWN.get((engine, source), ())


def lookup(engine, name, source):
    return RECTS.get((engine, name), {}).get(source)


def compose(base_png, src_dir, name, pairs):
    """The engine's picture (base_png) with the source sprites pasted into their cells."""
    import os
    from PIL import Image
    out = Image.open(base_png).convert("RGBA")
    cache = {}
    for dst, src in pairs:
        dw, dh = dst[2] - dst[0], dst[3] - dst[1]
        out.paste((0, 0, 0, 0), dst)
        if src is None:
            continue
        tex, rect = (src if isinstance(src[0], str) else (name, src))
        if tex not in cache:
            cache[tex] = Image.open(os.path.join(src_dir, tex + ".png")).convert("RGBA")
        piece = cache[tex].crop(rect)
        sw, sh = piece.size
        if sw > dw or sh > dh:                       # scaled down to fit, aspect kept
            k = min(dw / sw, dh / sh)
            sw, sh = max(1, round(sw * k)), max(1, round(sh * k))
            piece = piece.resize((sw, sh), Image.NEAREST)
        out.paste(piece, (dst[0] + (dw - sw) // 2, dst[1] + (dh - sh) // 2))
    return out


def neutral(png):
    """A dark grey version of a picture: luminance inverted, transparency kept."""
    from PIL import Image, ImageOps
    im = Image.open(png).convert("RGBA")
    g = ImageOps.invert(im.convert("L"))
    g = g.point(lambda v: 24 + v * 200 // 255)
    out = Image.merge("RGBA", (g, g, g, im.getchannel("A")))
    return out
