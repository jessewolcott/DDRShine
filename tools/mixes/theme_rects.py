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
cell keeping its aspect (nearest neighbour, keeping the pixel art sharp). A third element picks
another fit: STRETCH scales the sprite to the whole cell (card art, labels and captions whose
aspect nearly matches), PAD fills the cell with the sprite's corner colour and scales the sprite
to fit inside it (a caption bar of another shape).

DIFFSEL holds the Select Difficulty tables, (engine, texture, source) -> pairs, built from each
mix's sprite positions (_DL labels, _DOK OK sprites, _DPL player badges, _DP/_DC captions).

NEUTRAL: engine textures with no counterpart in the source mix whose stock colours clash with
any other theme (EXTREME's white groove-radar panel on the result screen). With a theme mapped
they are drawn as a dark grey version of themselves (luminance inverted), so the lines and
captions the engine draws over keep their places but no longer show EXTREME's white and green.

ART: original pieces for what no theme has (art/themes/<theme>/<id>.png), pasted last.
"""
import os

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

STRETCH, PAD, FIT, KEY, BOTTOM_LEFT = "stretch", "pad", "fit", "key", "bottom-left"

# --- Select Difficulty (gpct/select/dslob_25, lang/japa/dstxt_25, the dsl??_25 cards) ------------
# Each mix lays its difficulty atlas out its own way. Mapped by meaning: LIGHT, STANDARD, HEAVY in all
# three; MAX2's oni (NONSTOP CHALLENGE, the oni kanji) stands for EXTREME's CHALLENGE (same kanji) and
# back. EXTREME's BEGINNER and NONSTOP, and MAX2's oni under MAX, have no counterpart and stay the
# engine's own, as do each engine's frame pieces, 1P/2P bars and badges the theme has nothing like.
# Labels (kanji tile + name): EXTREME 176x46 rows LIGHT STANDARD HEAVY CHALLENGE BEGINNER;
# MAX2 181x46 from y 16, LIGHT STANDARD HEAVY NONSTOP-CHALLENGE;
# MAX 156x40 from y 96 (top-right corner cut), LIGHT STANDARD HEAVY.
_DL = {"extreme": [(0, 46 * i, 176, 46 * i + 46) for i in range(5)],
       "max2": [(0, 16 + 48 * i, 181, 62 + 48 * i) for i in range(4)],
       "max": [(0, 96 + 40 * i, 156, 136 + 40 * i) for i in range(3)]}
# OK sprites, 1P then 2P: EXTREME's OK PLAYER tiles, MAX2's O.K. tiles, MAX's slanted O.K. words.
_DOK = {"extreme": [(184, 172, 252, 240), (252, 172, 320, 240)],
        "max2": [(252, 104, 320, 172), (252, 172, 320, 240)],
        "max": [(227, 90, 289, 135), (227, 138, 289, 183)]}
# Player badges (1P, 2P): MAX2's arrow tiles, MAX's arrow buttons; EXTREME has none.
_DPL = {"max2": [(184, 104, 252, 172), (184, 172, 252, 240)],
        "max": [(156, 96, 224, 164), (156, 164, 224, 232)]}
# Captions (lang/japa/dstxt_25): the "select a difficulty" prompt, then one explanation per level
# (LIGHT STANDARD HEAVY, then CHALLENGE / oni).
_DP = {"extreme": (0, 0, 204, 24), "max2": (96, 0, 288, 24), "max": (0, 0, 240, 20)}
_DC = {"extreme": [(0, 62, 224, 102), (0, 102, 224, 142), (0, 142, 224, 182), (0, 182, 224, 222)],
       "max2": [(0, 72 + 32 * i, 176, 104 + 32 * i) for i in range(4)],
       "max": [(0, 20 + 32 * i, 176, 52 + 32 * i) for i in range(3)]}
_DCARD = {"extreme": (232, 176), "max2": (180, 136), "max": (192, 168)}


def _dsl(e, s):
    """dslob_25 for engine e from theme s: labels and OK sprites by meaning, badges where both have them."""
    n = min(len(_DL[e]), len(_DL[s]), 4)                    # LIGHT STANDARD HEAVY (+ CHALLENGE/oni)
    pairs = [(_DL[e][i], _DL[s][i], STRETCH) for i in range(n)]
    pairs += list(zip(_DOK[e], _DOK[s]))
    if e in _DPL and s in _DPL:
        pairs += [(d, r, STRETCH) for d, r in zip(_DPL[e], _DPL[s])]
    return pairs


def _dst(e, s):
    n = min(len(_DC[e]), len(_DC[s]))
    pairs = [(_DP[e], _DP[s], PAD)] + [(_DC[e][i], _DC[s][i], STRETCH) for i in range(n)]
    if (e, s) == ("max2", "extreme"):                       # NEXT / BACK DIFFICULTY from EXTREME's dsnxt_16
        pairs += [(_M2_NEXT, ("gpct/select/dsnxt_16", _X_NEXT), PAD), (_M2_BACK, ("gpct/select/dsnxt_16", _X_BACK), PAD)]
    return pairs


# NEXT / BACK DIFFICULTY: EXTREME's own texture (dsnxt_16, BACK over NEXT), MAX2's two bars in dstxt_25.
_X_BACK, _X_NEXT = (0, 0, 128, 32), (0, 32, 128, 64)
_M2_NEXT, _M2_BACK = (0, 24, 200, 48), (0, 48, 200, 72)
_DSNXT = [(_X_BACK, ("lang/japa/dstxt_25", _M2_BACK), PAD), (_X_NEXT, ("lang/japa/dstxt_25", _M2_NEXT), PAD)]


_DMIX = ("extreme", "max2", "max")
DIFFSEL = {}
for _e in _DMIX:
    for _s in _DMIX:
        if _e != _s:
            DIFFSEL[(_e, "gpct/select/dslob_25", _s)] = _dsl(_e, _s)
            DIFFSEL[(_e, "lang/japa/dstxt_25", _s)] = _dst(_e, _s)
            if "max" in (_e, _s):       # MAX's cards are squarer; EXTREME <-> MAX2 ones are scaled whole
                for _c in ("dslli", "dslst", "dslhe"):
                    DIFFSEL[(_e, f"gpct/select/{_c}_25", _s)] = [((0, 0) + _DCARD[_e], (0, 0) + _DCARD[_s], STRETCH)]
DIFFSEL[("extreme", "gpct/select/dsnxt_16", "max2")] = _DSNXT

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
# Among EXTREME, MAX2 and MAX: Select Style's atlas and pad sprites (sslob_25, sslop_16: the noise
# streak on MAX), Best Ranking (scrob_25: header clipped) and the series logos. (Select Difficulty's
# atlas and captions are mapped sprite by sprite: DIFFSEL above.)
_DMX_PAIRS = ("gpct/select/sslob_25", "gpct/select/sslop_16",
              "gpct/demo/scrob_25", "gpct/select/albm0_25")
KEEP_OWN = {}
for _s in ("extreme", "max2", "max"):           # 5th's mslob_25, sslob_25 and gmob_25: OLDER_RECTS below
    KEEP_OWN[("5th", _s)] = {"gpct/select/albm0_25", "gpct/demo/scrob_25"}
    KEEP_OWN[("4thplus", _s)] = {"gpct/select/albm0_25"}
for _e in ("extreme", "max2", "max"):
    for _s in ("extreme", "max2", "max"):
        if _e != _s:
            KEEP_OWN[(_e, _s)] = set(_DMX_PAIRS)
for _s in ("max2", "max", "5th"):
    KEEP_OWN.setdefault(("extreme", _s), set()).update({"gpct/demo/scrob_25", "gpct/select/albm0_25"})
# MAX's 18 px text font puts its glyphs elsewhere in the cells (half its ink differs from EXTREME's;
# MAX2's is within 16%): on EXTREME's glyph metrics (wfont_w.bin) Select Option's values (OFF, ON,
# BRAKE, VISIBLE...) came out garbled under the MAX theme.
KEEP_OWN[("extreme", "max")].add("tim/wfont/acxx18")

# Engine sprites cleared (transparent) whenever a theme is mapped, whatever the source has there:
# the "1P" tag EXTREME draws at the left end of the lime Select Music stripe (BLANK_UNMAPPED in
# themes.py clears the stripe itself). MAX/MAX2 keep their own "2P" tag at that spot, so a themed
# build showed a stray "2P" on the blanked strip.
BLANK_RECTS = {("extreme", "gpct/select/mslic_25"): [(288, 24, 320, 48)]}

# Engine sprites put back over a mapped texture whenever a theme from another mix is mapped: the
# other mixes have no such sprite, so the theme's picture there is blank (MAX2) or something else
# (MAX's LIGHT badge, 5th's stage tags). EXTREME draws MARVELOUS!! from row 144 of its gameplay
# judgment atlas (docs/mods.md "Marvelous on older engines"; rows 144-156, 96 wide), then FAST
# (159-170), SLOW (187-198) and the green "combo" sprite under each (173-183, 201-211), all within
# 57 pixels. The sprites don't sit on 16-pixel rows, so the block is taken whole.
# EXTREME's Select Music foot-rating panel ("/1 PLAYER  2 PLAYER/" bar over a black box, mslob_25
# rows 208-236) is the only thing drawn under the feet and the rating digit, and the screen doesn't
# clear that area each frame: the opaque panel is what wipes the last song's feet. MAX2's atlas is
# transparent there, so under the MAX2 theme the feet piled up (the most feet of any song passed)
# until a folder change redrew the screen (GitHub issue #4). MAX's atlas has its STAGE/SPEED bar
# there and 5th's a gradient, so the panel is EXTREME's own for every theme.
KEEP_RECTS = {("extreme", "gpct/dance/gmob_25"): [(0, 143, 96, 158), (0, 158, 64, 213)],
              ("extreme", "gpct/select/mslob_25"): [(32, 208, 272, 237)]}

NEUTRAL = {("extreme", "gpct/result/rslw1_16")}

# --- Gameplay judgment atlas (gpct/dance/gmob_25, 128x240) among EXTREME, MAX2, MAX ------------
# Same name and size, other row pitch, so copied whole every sprite was sampled a few rows off: on
# EXTREME + MAX2 the MISS showed BOO's last rows over its own cut-off top (GitHub issue #1) and
# "combo" came out as FreeZe!'s bottom over half the word (#3). From each program's drawers:
#   judgment  EXTREME V = 15 * (type - 2), 14 rows, width from 0x80013d8c (PERFECT..FreeZe!);
#             MAX2/MAX V = 16 * (type - 1), 15 rows, widths 0x80013d1c / 0x80013c8c. The quad is
#             centred on the judgment point, so a narrower word is centred in the cell.
#   combo     EXTREME (0, 120) 50x13 (0x80051e10); MAX2 (0, 128) 42x10 (0x8005106c); MAX as MAX2.
#   stage tag EXTREME U 76, V 78 + 11 * stage, 52x11 (0x8004961c); MAX2 U 84, V 72 + 8 * stage,
#             44x8 (0x80048c20); MAX U 64, V 72 + 12 * stage, 64x12 (0x80048ac8).
#   options   the gameplay option marks, 24x6 rows at x 104: EXTREME x0.25 x0.5 x1.5 ... FLAT from
#             y 0; MAX2/MAX start at x1.5 from y 6 (no x0.25/x0.5: those stay the engine's).
# Each word is its drawn pixels, centred (FIT: scaled down only when larger than the cell); "combo"
# sits on the cell's bottom-left, where the word meets the combo digits. MARVELOUS!!, FAST and SLOW
# (EXTREME only) stay the engine's (KEEP_RECTS, ART); MAX's LIGHT/STANDARD/HEAVY badges and small
# tags stay MAX's.
_GP_WORDS = {"extreme": [(0, 15 * k, w, 15 * k + 14) for k, w in enumerate((96, 68, 49, 38, 53, 43, 36, 74))],
             "max2": [(0, 16 * k, w, 16 * k + 15) for k, w in enumerate((82, 62, 44, 38, 50, 42, 36, 56))]}
_GP_WORDS["max"] = _GP_WORDS["max2"]
_GP_COMBO = {"extreme": (0, 120, 50, 132), "max2": (0, 128, 42, 138), "max": (0, 128, 42, 138)}
_GP_TAGS = {"extreme": [(76, 78 + 11 * k, 128, 89 + 11 * k) for k in range(6)],
            "max2": [(84, 72 + 8 * k, 128, 80 + 8 * k) for k in range(6)],
            "max": [(64, 72 + 12 * k, 128, 84 + 12 * k) for k in range(6)]}
_GP_OPTS = {"extreme": {k: (104, 6 * i, 128, 6 * i + 6) for i, k in enumerate(
    ("x0.25", "x0.5", "x1.5", "x2", "x3", "x5", "x8", "MIRR", "LEFT", "RIGH", "SHUF", "LITT", "FLAT"))}}
_GP_OPTS["max2"] = {k: (104, r[1] - 6, 128, r[3] - 6) for k, r in _GP_OPTS["extreme"].items() if r[1] >= 12}
_GP_OPTS["max"] = _GP_OPTS["max2"]
# 5thMIX as a source: its words are 18 px apart (PERFECT..MISS, then "combo"; _GM below); the rest of
# its atlas (stage tags, BASIC/TRICK/MANIAC, option names) has no counterpart here.
_GP_5TH = [(0, 0, 86, 16), (0, 18, 62, 34), (0, 36, 45, 52), (0, 54, 37, 71), (0, 72, 56, 88)]
_GP_5TH_COMBO = (0, 90, 45, 103)


def _gp_pairs(e, s):
    if s == "5th":
        return ([(d, r, FIT) for d, r in zip(_GP_WORDS[e], _GP_5TH)]
                + [(_GP_COMBO[e], _GP_5TH_COMBO, BOTTOM_LEFT)])
    pairs = [(d, r, FIT) for d, r in zip(_GP_WORDS[e], _GP_WORDS[s])]
    pairs.append((_GP_COMBO[e], _GP_COMBO[s], BOTTOM_LEFT))
    pairs += [(d, r, FIT) for d, r in zip(_GP_TAGS[e], _GP_TAGS[s])]
    pairs += [(_GP_OPTS[e][k], _GP_OPTS[s][k]) for k in _GP_OPTS[e] if k in _GP_OPTS[s]]
    return pairs


for _e in ("extreme", "max2", "max"):
    for _s in ("extreme", "max2", "max", "5th"):
        if _e != _s:
            RECTS.setdefault((_e, "gpct/dance/gmob_25"), {})[_s] = _gp_pairs(_e, _s)


def _flip(pairs):
    """The same sprites the other way round (engine and source swapped), fitted to the cell."""
    return [(s, d, FIT) if s != d else (s, d) for d, s, *_ in pairs]


# Gameplay frame (mfrm_25): MAX2's has a 2x10 dark mark at (111, 53) that its own engine never
# samples; EXTREME draws the bottom frame from a taller strip, so under the MAX2 theme a dark line
# crossed the bottom frame and the CREDIT row. Everything else is copied as is.
# It is covered with the plain black beside it (cleared to transparent, the strip showed whatever
# was drawn under it).
RECTS[("extreme", "gpct/dance/mfrm_25")] = {"max2": [((0, 0, 320, 240), (0, 0, 320, 240)),
                                                     ((108, 51, 116, 64), (100, 51, 108, 64))]}

# --- Nonstop/Oni gameplay frame (gpct/dance/mfrmo_25, EXTREME and MAX2 only) --------------------
# The frame (rows 0-64), the teal and orange score digits keep their places; TIME (EXTREME x 110,
# MAX2 x 120, the orange one under MAX2's ".") and the two GAME OVER plates moved (EXTREME 1P teal
# at y 76 and 2P orange at y 128, 38 tall; MAX2 orange at y 95, blue at y 128, 33 tall). Copied
# whole, the battery-life cells, small digits and plates were sampled from other sprites. The white
# progress bars, small digits and battery cells, laid out otherwise, stay the engine's.
_MO = [((0, 0, 320, 64), (0, 0, 320, 64)), ((0, 64, 110, 76), (0, 64, 110, 76)),
       ((210, 64, 320, 76), (210, 64, 320, 76)),
       ((110, 64, 170, 76), (120, 64, 180, 76)), ((110, 76, 170, 88), (120, 76, 180, 88)),
       ((192, 76, 320, 114), (192, 128, 320, 161)), ((192, 128, 320, 166), (192, 95, 320, 128))]
RECTS[("extreme", "gpct/dance/mfrmo_25")] = {"max2": _MO}
RECTS[("max2", "gpct/dance/mfrmo_25")] = {"extreme": _flip(_MO)}

# --- Nonstop/Oni result atlas (gpct/result/orsob_25): laid out like each mix's rslob_25 ----------
# Judgment rows as on the Result screen (EXTREME from MARVELOUS, MAX2 from PERFECT), the same digit
# rows and password panel. EXTREME's TIME, SINGLE/DOUBLE (+oni), MAX COMBO, COMPLETE bars and
# course icons have no counterpart in MAX2's (SCORE, its own SINGLE/ONI rows) and stay the engine's.
_OR = ([(_X_JUDGE[i + 1], _M_JUDGE[i]) for i in range(6)]
       + [(_X_RING, _M_RING), (_X_PASSWORD, _X_PASSWORD), (_X_DIG_RED, _X_DIG_RED), (_X_DIG_GREY, _X_DIG_GREY),
          ((96, 85, 196, 100), (96, 85, 196, 100))])
RECTS[("extreme", "gpct/result/orsob_25")] = {"max2": _OR}
RECTS[("max2", "gpct/result/orsob_25")] = {"extreme": _flip(_OR)}
# The Result atlas the other way (MAX2/MAX engine, EXTREME theme): copied whole, MAX2's PERFECT row
# showed EXTREME's MARVELOUS and every row below was one off.
for _e in ("max2", "max"):
    RECTS.setdefault((_e, "gpct/result/rslob_25"), {})["extreme"] = _flip(
        _m_result((198, 118, 308, 142) if _e == "max2" else None))

# --- Result rank letters and level panel (gpct/result/rsldl_25) ---------------------------------
# AAA..E and the three kanji tiles sit in the same cells in EXTREME, MAX2 and MAX. The level panel
# beside them differs: EXTREME stacks 1P/2P LEVEL and 1P/2P POINT bars (rows 184-240), MAX2 two
# LEVEL bars on black plates; copied whole, EXTREME's POINT rows showed MAX2's plate. The panel stays
# the engine's own.
_RD = [(r, r) for r in ((0, 0, 104, 64), (104, 0, 212, 64), (212, 0, 320, 64), (0, 64, 104, 136),
                        (104, 64, 212, 136), (212, 64, 320, 136), (0, 136, 104, 208),
                        (272, 144, 320, 240))]
for _e, _s in (("extreme", "max2"), ("extreme", "max"), ("max2", "extreme"), ("max", "extreme")):
    RECTS.setdefault((_e, "gpct/result/rsldl_25"), {})[_s] = _RD
# Nonstop/Oni result digits (orsdl_25): EXTREME's are 32 px cells in one row with a ".%" row and
# a STAGE label; MAX2's 40 px cells in two rows, a second set in two rows and a grey set. No table
# yet: each engine keeps its own.
for _e, _s in (("extreme", "max2"), ("max2", "extreme")):
    KEEP_OWN.setdefault((_e, _s), set()).add("gpct/result/orsdl_25")

# --- Select Music atlas (gpct/select/mslob_25) among EXTREME, MAX2, MAX -------------------------
# Stage labels, the 1P/2P panel, Edit Data, the rating tiles, grade letters, the bar and the
# scroll arrows sit in the same places; the difficulty kanji column too, except the fourth tile
# (EXTREME's BEGINNER kanji, MAX2/MAX's empty circle). Copied whole, EXTREME's sort tabs (PLAYER'S
# BEST / SORT ABC / SORT SERIES / SORT BPM, y 176-208) showed MAX2's one-line BEST ABC BPM strip
# cut up, its 1/2-player mini icons and the crossed-out pad went blank and the BEGINNER tile became
# MAX2's circle. Those stay the engine's own (and, the other way, MAX2/MAX's strip and circle theirs).
_MS = [((0, 0, 296, 40), (0, 0, 296, 40)), ((296, 0, 320, 56), (296, 0, 320, 56)),
       ((296, 56, 320, 90), (296, 56, 320, 90)),
       ((0, 80, 32, 176), (0, 80, 32, 176)), ((0, 208, 32, 240), (0, 208, 32, 240)),
       ((32, 80, 252, 112), (32, 80, 252, 112)), ((32, 112, 320, 146), (32, 112, 320, 146)),
       ((32, 146, 208, 176), (32, 146, 208, 176)), ((296, 168, 320, 240), (296, 168, 320, 240))]
for _e, _s in (("extreme", "max2"), ("extreme", "max"), ("max2", "extreme"), ("max", "extreme")):
    _pan = (0, 40, 144, 88) if _e == "extreme" else (0, 40, 152, 88)
    _src = (0, 40, 144, 88) if _s == "extreme" else (0, 40, 152, 88)
    _ed = ((144, 40, 296, 80) if _e == "extreme" else (152, 40, 296, 80),   # Edit Data, right of the panel
           (144, 40, 296, 80) if _s == "extreme" else (152, 40, 296, 80), FIT)
    RECTS.setdefault((_e, "gpct/select/mslob_25"), {})[_s] = [(_pan, _src, STRETCH), _ed] + _MS   # tiles over its foot

# --- Select Option (EXTREME kslob_25 / kslwi_16) ------------------------------------------------
# EXTREME's label atlas: eight row labels (Speed Boost Appearance Turn / Other Scroll Freeze Step),
# "//" and the title strip (speed marks at y 64, 1P/2P tiles and the "Select Option" box at y 80).
# MAX2 and MAX keep the same eight labels at other spots and paint their title into the window
# texture kslwi_16 (MAX2: white "Select Option" on its grey; MAX: dark on teal with a subtitle).
_KO_X = [(0, 8, 56, 25), (73, 9, 124, 23), (145, 3, 213, 31), (217, 9, 261, 23),
         (1, 40, 54, 55), (73, 41, 125, 56), (145, 34, 206, 62), (217, 41, 259, 58)]
_KO = {"max2": [(11, 9, 68, 27), (86, 9, 139, 23), (151, 2, 211, 30), (236, 8, 282, 22),
                (13, 41, 66, 56), (93, 41, 138, 55), (149, 34, 213, 62), (240, 38, 282, 56)],
       "max": [(12, 9, 67, 26), (86, 9, 138, 23), (147, 3, 210, 29), (241, 8, 283, 22),
               (16, 40, 67, 54), (88, 40, 139, 54), (152, 34, 211, 61), (242, 40, 283, 57)]}
_KO_SLASH, _KO_TITLE = (294, 40, 320, 58), (64, 80, 320, 112)
_KO_TITLE_SRC = {"max2": (4, 2, 296, 36), "max": (0, 2, 210, 36)}
for _s in ("max2", "max"):
    RECTS.setdefault(("extreme", "gpct/select/kslob_25"), {})[_s] = (
        list(zip(_KO_X, _KO[_s])) + [(_KO_SLASH, None),
                                     (_KO_TITLE, ("gpct/select/kslwi_16", _KO_TITLE_SRC[_s]), PAD)])

# Engine textures recoloured to the theme's colours, for screens the source mix draws with other
# pieces (no counterpart to copy). PALETTE swaps exact colours; RECOLOR maps EXTREME's lime
# (hue 50-140 degrees, saturation > 0.3) inside a rectangle (None = whole texture) to one of the
# theme's colours (THEME_COLOURS), keeping each pixel's brightness relative to EXTREME's main lime.
#   kslwi_16: EXTREME's Select Option panel, one flat lime block (152,192,24) stretched behind the
#             rows, a lighter separator (176,216,56), and the teal/orange cursor bars (kept).
#   dstxt_25: the two slanted corner pieces the card and 2P-panel frames are built from, and the
#             return-arrow box beside the prompt. dslob_25 x >= 180: frame pieces and 1P/2P bars.
#   dslo2_25 / dslo3_25: the tab bar's difficulty names (the kanji tiles at x 0 and 128 are left).
#   grnbk_16: the 2P side's green grid; its "Dance Dance Revolution EXTREME" logo (rows 4-52) is
#             blanked first ("blank": the rectangle filled with its most common colour).
#   Names ("text") are white: one sprite serves the dark bar and the teal selected tab.
PALETTE = {
    ("extreme", "gpct/select/kslwi_16"): {
        "max2": {(152, 192, 24): (160, 152, 152), (176, 216, 56): (192, 184, 184)},
        "max": {(152, 192, 24): (8, 176, 184), (176, 216, 56): (8, 160, 160)},
    },
}
THEME_COLOURS = {
    "max2": {"panel": (56, 56, 60), "accent": (248, 160, 0), "text": (248, 248, 248)},
    "max": {"panel": (0, 48, 48), "accent": (8, 176, 184), "text": (248, 248, 248)},
}
_DIFF_RECOLOR = {
    "lang/japa/dstxt_25": [((256, 128, 320, 240), "accent"), ((200, 0, 236, 24), "accent")],
    "gpct/select/dslob_25": [((180, 0, 320, 170), "panel")],
    "gpct/select/dslo2_25": [((22, 0, 128, 72), "text"), ((150, 0, 256, 72), "text")],
    "gpct/select/dslo3_25": [((40, 0, 176, 48), "text")],
    "gpct/select/grnbk_16": [((0, 0, 240, 56), "blank"), (None, "panel")],
}
RECOLOR = {("extreme", n): {s: specs for s in THEME_COLOURS} for n, specs in _DIFF_RECOLOR.items()}
# EXTREME sprites the theme has no counterpart for, kept by the tables above but olive/lime: the
# Result level panel beside the rank letter (rsldl_25), Select Music's 1/2-player mini icons and
# crossed-out pad (mslob_25), the Nonstop/Oni result COMPLETE bars (orsob_25).
for _n, _sp in (("gpct/result/rsldl_25", [((120, 140, 272, 240), "panel")]),
                ("gpct/select/mslob_25", [((208, 146, 296, 176), "accent")]),
                ("gpct/result/orsob_25", [((96, 0, 250, 84), "accent")])):
    RECOLOR[("extreme", _n)] = {s: _sp for s in THEME_COLOURS}
_LIME_V = 192 / 255                                   # brightness of EXTREME's main lime


def palette_swap(png, table):
    from PIL import Image
    im = Image.open(png).convert("RGBA")
    px = im.load()
    for y in range(im.height):
        for x in range(im.width):
            r, g, b, a = px[x, y]
            if a and (r, g, b) in table:
                px[x, y] = table[(r, g, b)] + (a,)
    return im


def recolor(png, specs, colours):
    """EXTREME's lime pixels inside each (rect, colour key) of specs turned into that theme colour."""
    import colorsys
    from PIL import Image
    im = Image.open(png).convert("RGBA")
    px = im.load()
    for rect, key in specs:
        x0, y0, x1, y1 = rect or (0, 0, im.width, im.height)
        if key == "blank":
            from collections import Counter
            fill = Counter(im.crop((x0, y0, x1, y1)).getdata()).most_common(1)[0][0]
            im.paste(fill, (x0, y0, x1, y1))
            continue
        tr, tg, tb = colours[key]
        for y in range(y0, min(y1, im.height)):
            for x in range(x0, min(x1, im.width)):
                r, g, b, a = px[x, y]
                if not a:
                    continue
                h, s, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
                if not (50 / 360 <= h <= 140 / 360 and s > 0.3):
                    continue
                k = v / _LIME_V
                if key == "text":                     # names on a dark bar: kept bright
                    k = max(k, 1.0)
                px[x, y] = (min(255, int(tr * k)), min(255, int(tg * k)), min(255, int(tb * k)), a)
    return im


# Original art for the holes no theme fills (docs/art-wanted.md): one PNG per piece in
# art/themes/<theme>/<id>.png, drawn from tools/artpack.py's design packs. artpack's piece table says
# where each goes: (engine, texture, rectangle or the whole texture, the themes it is drawn for).
# Pasted last, over every pass above (KEEP_RECTS' EXTREME sprites included), transparency and all.
ART = os.environ.get("DDRSHINE_ART") or os.path.join(os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))), "art")


def art_pieces(engine, theme):
    """{texture: [(rect or None, png path), ...]} for theme's finished pieces on engine's screens."""
    import artpack
    out = {}
    for p in artpack.P:
        if p["engine"] != engine or theme not in p["themes"] or not p["texture"]:
            continue
        png = os.path.join(ART, "themes", theme, p["id"] + ".png")
        if os.path.isfile(png):
            out.setdefault(p["texture"], []).append((p["rect"], png))
    return out


def paste_art(png, pieces):
    """The picture at png with each piece pasted over its rectangle (None: the whole picture)."""
    from PIL import Image
    im = Image.open(png).convert("RGBA")
    for rect, path in pieces:
        art = Image.open(path).convert("RGBA")
        x0, y0 = rect[:2] if rect else (0, 0)
        want = (rect[2] - x0, rect[3] - y0) if rect else im.size
        if art.size != want:
            raise ValueError(f"{path}: {art.size[0]}x{art.size[1]}, the cell is {want[0]}x{want[1]}")
        im.paste(art, (x0, y0))
    return im


# A bootleg's textures that draw something the engine doesn't have: (engine, bootleg) -> names.
# EXTREME Plus redrew the Select Music how-to-play panels as its own speed-mod menu.
KEEP_OWN_BOOTLEG = {(e, "extremeplus"): {"gpct/select/selhw_25", "gpct/select/oniex_25", "gpct/select/nonhw_25"}
                    for e in ("extreme", "max2", "max")}


def keep_own(engine, name, source, layout=None):
    """Keep the engine's own texture: laid out differently in the source's layout (layout: the
    mix whose sprite layout source follows, for a bootleg), or bootleg-only content."""
    return (name in KEEP_OWN.get((engine, layout or source), ())
            or name in KEEP_OWN_BOOTLEG.get((engine, source), ()))


def lookup(engine, name, source):
    """Sprite pairs for engine texture `name` from source's layout. "*" in a RECTS entry stands for
    any theme from another mix (pairs that name a texture the theme lacks are skipped by compose)."""
    per = RECTS.get((engine, name), {})
    pairs = per.get(source, DIFFSEL.get((engine, name, source)))
    if pairs is None and source != engine:
        pairs = per.get("*")
    return pairs


def compose(base_png, src_dir, name, pairs):
    """The engine's picture (base_png) with the source sprites pasted into their cells."""
    import os
    from PIL import Image
    out = Image.open(base_png).convert("RGBA")
    cache = {}
    for dst, src, *mode in pairs:
        mode = mode[0] if mode else None
        dw, dh = dst[2] - dst[0], dst[3] - dst[1]
        tex, rect = (None, None) if src is None else src if isinstance(src[0], str) else (name, src)
        if tex and tex not in cache:
            p = os.path.join(src_dir, tex + ".png")
            cache[tex] = Image.open(p).convert("RGBA") if os.path.isfile(p) else None
        if tex and cache[tex] is None:               # the theme has no such texture: keep the engine's
            continue
        out.paste((0, 0, 0, 0), dst)
        if src is None:
            continue
        piece = cache[tex].crop(rect)
        if mode == KEY:                              # the piece's background colour keyed out, then FIT
            piece = key_out(piece)
            mode = FIT
        if mode in (FIT, BOTTOM_LEFT):               # trimmed to its drawn pixels, scaled to fit, centred
            box = piece.getchannel("A").getbbox()    # (BOTTOM_LEFT: on the cell's bottom-left corner)
            if not box:
                continue
            piece = piece.crop(box)
            sw, sh = piece.size
            k = min(dw / sw, dh / sh, 1.0)
            sw, sh = max(1, round(sw * k)), max(1, round(sh * k))
            if k < 1.0:
                rgb = piece.convert("RGB").resize((sw, sh), Image.LANCZOS)
                a = piece.getchannel("A").resize((sw, sh), Image.NEAREST)
                piece = Image.merge("RGBA", (*rgb.split(), a))
            if mode == BOTTOM_LEFT:
                out.paste(piece, (dst[0], dst[3] - sh))
            else:
                out.paste(piece, (dst[0] + (dw - sw) // 2, dst[1] + (dh - sh) // 2))
            continue
        sw, sh = piece.size
        if mode == STRETCH:                          # scaled to the whole cell
            if (sw, sh) != (dw, dh):
                rgb = piece.convert("RGB").resize((dw, dh), Image.LANCZOS)
                a = piece.getchannel("A").resize((dw, dh), Image.NEAREST)
                piece = Image.merge("RGBA", (*rgb.split(), a))
            out.paste(piece, dst[:2])
            continue
        if mode == PAD:                              # the cell filled with the sprite's corner colour
            out.paste(piece.getpixel((0, 0)), dst)
        if sw > dw or sh > dh or mode == PAD:        # scaled to fit, aspect kept
            k = min(dw / sw, dh / sh)
            sw, sh = max(1, round(sw * k)), max(1, round(sh * k))
            piece = piece.resize((sw, sh), Image.NEAREST if mode is None else Image.LANCZOS)
        out.paste(piece, (dst[0] + (dw - sw) // 2, dst[1] + (dh - sh) // 2), piece if mode == PAD else None)
    return out


def neutral(png):
    """A dark grey version of a picture: luminance inverted, transparency kept."""
    from PIL import Image, ImageOps
    im = Image.open(png).convert("RGBA")
    g = ImageOps.invert(im.convert("L"))
    g = g.point(lambda v: 24 + v * 200 // 255)
    out = Image.merge("RGBA", (g, g, g, im.getchannel("A")))
    return out


def key_out(piece, tol=40):
    """The piece with its most common colour (a title plate's background) and colours near it made
    transparent: EXTREME's green "Select Music" on its pale yellow plate becomes the bare title."""
    from collections import Counter
    piece = piece.copy()
    bg = Counter(c for c in piece.getdata() if c[3]).most_common(1)
    if not bg:
        return piece
    bg = bg[0][0]
    px = piece.load()
    for y in range(piece.height):
        for x in range(piece.width):
            c = px[x, y]
            if c[3] and sum(abs(c[k] - bg[k]) for k in range(3)) < tol:
                px[x, y] = (0, 0, 0, 0)
    return piece


# --- Older engines: 5thMIX and 4thMIX PLUS -------------------------------------------------------
# Their screens are drawn from textures EXTREME, MAX2 and MAX don't have (5th's cyan frames, 4th
# PLUS's red and orange bars), so a theme from those mixes reaches them in three ways:
#   OLDER_RECTS  sprites that exist in both under other names or places: the stage labels, judgment
#                words, Select Style's SINGLE/VERSUS/DOUBLE, the screen titles (the theme's title
#                plates from selob_25, plate and all: keyed out, EXTREME's green title was lost on a
#                green header), the title logo and WARNING screen of
#                5th's 512x320 attract cards.
#   TINT         frames and backgrounds with no counterpart: recoloured to the theme's own colours
#                (theme_tones: its main panel and accent colour) by brightness, so the engine's
#                layout stays and only its colours change. None tints the whole texture (only when
#                the theme didn't provide it); a list tints those rectangles, over whatever the
#                passes before made of the texture.
_SEL_ROW = {"style": 0, "difficulty": 1, "music": 2, "result": 3, "course": 5}


def _title(mix, what):
    """A screen title in the theme's selob_25 (32 px rows; title from x 64, MAX's from x 48)."""
    x0 = 48 if mix == "max" else 64
    r = _SEL_ROW[what]
    return ("gpct/select/selob_25", (x0, 32 * r, 320, 32 * r + 32))


# Stage labels: EXTREME/MAX2/MAX keep 1st 2nd 3rd / 4th Final Extra in 96x24 cells.
_STAGE_SRC = [(0, 0, 96, 24), (96, 0, 192, 24), (192, 0, 288, 24), (0, 24, 96, 48), (96, 24, 192, 48)]
# Judgment words PERFECT..MISS and "combo" in gmob_25: each mix spaces them its own way (5th 18 px
# apart, EXTREME 15, MAX2/MAX 16; "combo" after MISS in 5th, after O.K./N.G./FreeZe in the others).
# Rectangles are each sprite's drawn area (rows split at transparent lines); a word is scaled down
# into 5th's area for it, so the engine's UVs cover it whole. 5th's stage tags, BASIC/TRICK/MANIAC
# badges and option names (x >= 104) stay its own.
_GM = {"5th": [(0, 0, 86, 16), (0, 18, 62, 34), (0, 36, 45, 52), (0, 54, 37, 71), (0, 72, 56, 88), (0, 90, 45, 103)],
       "extreme": [(0, 1, 96, 14), (0, 16, 68, 29), (0, 31, 49, 44), (0, 46, 38, 59), (0, 61, 53, 74), (0, 121, 70, 133)],
       "max2": [(0, 0, 81, 14), (0, 16, 60, 30), (0, 32, 42, 46), (0, 48, 36, 62), (0, 64, 49, 78), (0, 128, 41, 138)]}
_GM["max"] = _GM["max2"]


def _gm_5th(mix):
    return [(d, r, FIT) for d, r in zip(_GM["5th"], _GM[mix])]


_SS_5TH = [(0, 134, 166, 166), (0, 166, 166, 199), (0, 199, 166, 232)]        # SINGLE VERSUS DOUBLE
_SS_SRC = {"extreme": [(0, 104, 176, 128), (0, 128, 176, 152), (0, 152, 176, 176)],
           "max2": [(0, 100, 186, 130), (0, 130, 186, 158), (0, 158, 186, 187)]}
# 4th PLUS screen titles: (texture, rectangle of its title, selob_25 row)
_TITLES_4P = [("gpct/select/mslit_25", (0, 0, 247, 28), "music"),
              ("gpct/select/sssit_25", (2, 0, 286, 26), "difficulty"),
              ("gpct/select/sslts_25", (3, 0, 244, 28), "style"),
              ("gpct/result/rslit_25", (60, 0, 232, 26), "result"),
              ("gpct/select/lslit_25", (0, 24, 290, 50), "course")]

# 4th PLUS keeps its gameplay words in one atlas, gamen_25: READY, HereWeGo, the CLEARED and FAILED
# plates, and the judgment column at x 228 (Boo's SAVED and the colour bars stay its own). The others
# keep READY..FAILED in gread_25 (CLEARED/FAILED share one black plate) and judgments in gmob_25.
_GA_4P = {"ready": (0, 0, 176, 34), "go": (0, 36, 240, 74), "cleared": (0, 76, 228, 140),
          "failed": (0, 177, 188, 251)}
_GA_SRC = {"extreme": {"ready": (0, 0, 256, 38), "go": (0, 38, 256, 74), "cleared": (0, 80, 256, 140),
                       "failed": (0, 140, 256, 198)},
           "max2": {"ready": (0, 0, 256, 36), "go": (0, 38, 256, 72), "cleared": (0, 76, 256, 138),
                    "failed": (0, 140, 256, 200)}}
_GA_SRC["max"] = _GA_SRC["max2"]
_GJ_4P = [(228, 76, 318, 93), (228, 94, 296, 111), (228, 112, 277, 129), (228, 130, 271, 147), (232, 149, 287, 164),
          (231, 166, 283, 178)]


def _gamen_4p(mix):
    g = _GA_SRC[mix]
    pairs = [(_GA_4P[k], ("gpct/dance/gread_25", g[k]), FIT if k in ("ready", "go") else PAD) for k in _GA_4P]
    return pairs + [(d, ("gpct/dance/gmob_25", r), FIT) for d, r in zip(_GJ_4P, _GM[mix])]


# gover_25: 5th and 4th PLUS (and MAX2/MAX) hold GAME OVER, DANGER, DANGER in its top 120 rows;
# EXTREME's is its "Try Extra Stage!!" texture, so copied by name the GAME OVER and DANGER words went
# black. From EXTREME: GAME OVER from its full-screen hgove_25, the DANGER words stay the engine's.
_GOVER_EXTREME = [((0, 0, 256, 40), ("gpct/dance/hgove_25", (56, 189, 576, 279)), PAD)]

OLDER_RECTS = {}
for _s in ("extreme", "max2", "max", "*"):
    _m = "extreme" if _s == "*" else _s
    OLDER_RECTS[("5th", "gpct/select/mslob_25", _s)] = [((64 * k, 0, 64 * k + 64, 16), _STAGE_SRC[k], FIT)
                                                         for k in range(5)]
    OLDER_RECTS[("5th", "gpct/dance/gmob_25", _s)] = _gm_5th(_m)
    if _m in _SS_SRC:                           # EXTREME's words come off their white plate; MAX2's keep theirs
        OLDER_RECTS[("5th", "gpct/select/sslob_25", _s)] = [(d, r, KEY if _m == "extreme" else FIT)
                                                             for d, r in zip(_SS_5TH, _SS_SRC[_m])]
    if _s in ("max2", "max"):                   # same gameplay-frame and rank-letter layout as EXTREME
        for _t in ("gpct/dance/mfrm_25", "gpct/result/rsldl_25"):
            OLDER_RECTS[("5th", _t, _s)] = RECTS[("5th", _t)]["extreme"]
    # 5th's attract cards are 512x320: the theme's 640x480 title cropped to 640x400 and scaled; its
    # WARNING screen fitted inside on its corner colour
    OLDER_RECTS[("5th", "lang/japa/otitl_25", _s)] = [((0, 0, 512, 320), ("lang/japa/title_25", (0, 40, 640, 440)),
                                                       STRETCH)]
    OLDER_RECTS[("5th", "lang/japa/owarn_16", _s)] = [((0, 0, 512, 320), ("lang/japa/warn_16", (0, 0, 640, 480)),
                                                       PAD)]
    OLDER_RECTS[("4thplus", "gpct/dance/gamen_25", _s)] = _gamen_4p(_m)
    if _s == "extreme":                         # bootlegs map with layout "extreme"; MAX2/MAX copy whole
        for _e in ("5th", "4thplus"):
            OLDER_RECTS[(_e, "gpct/dance/gover_25", _s)] = _GOVER_EXTREME
    for _t, _r, _w in _TITLES_4P:
        OLDER_RECTS[("4thplus", _t, _s)] = [(_r, _title(_m, _w), FIT)]
    # 4th PLUS's Select Style for 4-panel play: its title, then SINGLE / VERSUS / DOUBLE
    OLDER_RECTS[("4thplus", "gpct/select/sslty_25", _s)] = [((3, 0, 244, 25), _title(_m, "style"), FIT)] + (
        [(d, ("gpct/select/sslob_25", r), KEY if _m == "extreme" else FIT)
         for d, r in zip([(58, 25, 240, 50), (58, 51, 240, 76), (58, 77, 240, 102)], _SS_SRC[_m])]
        if _m in _SS_SRC else [])
for (_e, _t, _s), _pairs in OLDER_RECTS.items():
    RECTS.setdefault((_e, _t), {})[_s] = _pairs

TINT = {
    "5th": {"gpct/select/mslbk_16": None, "gpct/select/sslbk_16": None, "gpct/select/cslbk_16": None,
            "gpct/select/selup_16": None, "gpct/select/seldw_16": None, "gpct/select/seltr_16": None,
            "gpct/select/selcm_16": None, "gpct/result/rslbk_16": None, "gpct/demo/obk_16": None,
            "gpct/demo/oobj_25": None, "gpct/select/msltt_16": None, "gpct/select/cslob_25": None,
            "gpct/select/msbpm_16": None,
            "gpct/select/mslob_25": [(0, 200, 320, 240)]},      # the wheel's shading strips
    "4thplus": {"gpct/select/gslbk_16": None, "gpct/select/lslbk_16": None, "gpct/select/lnkbk_16": None,
                "gpct/select/mslbk_16": None, "gpct/select/lslmd_16": None, "gpct/select/lsltp_16": None,
                "gpct/result/rslup_16": None, "gpct/select/gslit_25": None, "gpct/select/lslty_25": None,
                "gpct/select/gsltt_25": None, "gpct/select/selbk_16": None,
                "gpct/select/mslit_25": [(0, 28, 320, 160)]},
}

# The textures theme_tones reads a theme's colours from (whichever the theme has).
_TONE_KEYS = ("gpct/select/selbk_16", "gpct/select/selob_25", "gpct/select/mslob_25", "gpct/select/sslwi_25",
              "gpct/select/mslb1_16", "gpct/select/seltu_25")


def theme_tones(src_dir):
    """(panel, accent) of a theme: accent its most used strong colour (saturation > 0.45, value
    > 0.55), panel its most used dark colour (value 0.08-0.45) near the accent's hue, else the
    accent darkened. EXTREME: dark olive and lime; MAX2: grey and orange."""
    import colorsys
    from collections import Counter
    from PIL import Image
    cnt = Counter()
    for k in _TONE_KEYS:
        p = os.path.join(src_dir, k + ".png")
        if os.path.isfile(p):
            for (r, g, b, a), c in Counter(Image.open(p).convert("RGBA").getdata()).items():
                if a:
                    cnt[(r >> 3 << 3, g >> 3 << 3, b >> 3 << 3)] += c
    hsv = {c: colorsys.rgb_to_hsv(*(v / 255 for v in c)) for c in cnt}
    strong = [c for c in cnt if hsv[c][1] > 0.45 and hsv[c][2] > 0.55]
    if not strong:
        return None
    acc = max(strong, key=lambda c: cnt[c])
    ah = hsv[acc][0]

    def near(h):
        d = abs(h - ah)
        return min(d, 1 - d) < 40 / 360
    dark = [c for c in cnt if 0.08 < hsv[c][2] < 0.45 and (hsv[c][1] < 0.15 or near(hsv[c][0]))]
    pan = max(dark, key=lambda c: cnt[c]) if dark else tuple(v * 2 // 5 for v in acc)
    return pan, acc


def tint(png, tones, rects=None):
    """The picture recoloured by brightness onto the theme's ramp black - panel - accent - pale
    accent - white. Greys (white text, black outlines) are kept."""
    import colorsys
    from PIL import Image
    pan, acc = tones
    pale = tuple(min(255, int(v * 0.4 + 255 * 0.6)) for v in acc)
    stops = [(0.0, (0, 0, 0)), (0.3, pan), (0.62, acc), (0.9, pale), (1.0, (255, 255, 255))]
    def one(c):
        r, g, b, a = c
        if not a or colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)[1] < 0.15:
            return c
        v = (0.299 * r + 0.587 * g + 0.114 * b) / 255
        for (l0, c0), (l1, c1) in zip(stops, stops[1:]):
            if v <= l1:
                f = (v - l0) / (l1 - l0)
                return tuple(int(c0[q] + (c1[q] - c0[q]) * f) for q in range(3)) + (a,)
        return c
    im = Image.open(png).convert("RGBA")
    px, done = im.load(), {}
    for x0, y0, x1, y1 in rects or [(0, 0, im.width, im.height)]:
        for y in range(y0, min(y1, im.height)):
            for x in range(x0, min(x1, im.width)):
                c = px[x, y]
                if c not in done:
                    done[c] = one(c)
                px[x, y] = done[c]
    return im
