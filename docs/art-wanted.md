# Art wanted: pieces no theme has

These are the screen pieces that still fall back to the engine's own art under a theme swap,
because the theme's mix never had them. Each can be drawn new (for example with Claude design)
and dropped into the build. Every piece must be **original art** in the theme's colours and
layout: no copies of Konami graphics, logos or text.

4thMIX PLUS theming is out of scope, so nothing here is for 4th PLUS.

## How to deliver a piece

- PNG at **exactly** the size listed, transparent where the engine should show through.
- Colour: files ending `_16` hold at most **16 colours**; files ending `_25` hold up to
  **256**. Fewer colours and hard alpha edges (fully clear or fully solid) survive conversion
  best. The build quantises anything else, which can band gradients.
- Text: draw it as art, upper-case, readable at 320×240 (the game's own resolution; screenshots
  in the docs are doubled).
- Name it `<theme>/<file>` from the tables (for example `max2/dslbe_25.png`). Hooking a delivered
  piece into `tools/mixes/theme_rects.py` is a small change per piece.

Reference shots, showing where each piece sits and the art around it:
[Select Difficulty before/after](theme.md#select-difficulty),
[gallery](theme.md#theme-swap-gallery), [Result fixes](theme.md#theme-swaps-fit).

## Design packs

`python tools/artpack.py` writes one Claude Design pack per theme (`Source/artpack/<theme>/` and
`artpack-<theme>.zip`): every piece below for that theme, plus the gameplay and Result MARVELOUS,
FAST, SLOW and green combo sprites. Each pack holds `prompt.md`, `pieces.csv` (each piece's size,
colour limit, text, texture and rectangle), the stand-in each piece replaces today (`current/`), the
theme's own textures (`style/`) and screens (`screens/`). Finished PNGs go in
`Source/artpack/out/<theme>/<id>.png`. Pieces drawn once at EXTREME's size are reused, scaled, on the
MAX2 and MAX engines (the CHALLENGE card stands in for MAX2's ONI card, as it does today).

## Select Difficulty, EXTREME engine

Needed once per theme: **MAX2**, **MAX**, **5thMIX**. 5thMIX has no Select Difficulty screen at
all, so a 5thMIX-themed set needs every row, including LIGHT, STANDARD and HEAVY.

| Piece | File | Size | Needed for themes |
|---|---|---|---|
| BEGINNER card | `dslbe_25` | 232×176 | MAX2, MAX, 5th |
| NONSTOP card | `dslno_25` | 232×176 | MAX2, MAX, 5th |
| CHALLENGE card | `dslch_25` | 232×176 | MAX, 5th (MAX2's oni is used for MAX2) |
| LIGHT / STANDARD / HEAVY cards | `dslli_25`, `dslst_25`, `dslhe_25` | 232×176 each | 5th |
| Level labels (kanji tile + name), one row each | rows in `dslob_25` | 176×46 per row | BEGINNER, NONSTOP: MAX2, MAX, 5th; CHALLENGE: MAX, 5th; L/S/H: 5th |
| Level captions, one per level | rows in `dstxt_25` / `dstx2_25` | 224×40 per row | as the labels |
| Tab bar | `dslo2_25` | 256×72 | MAX2, MAX, 5th |
| Tab bar end | `dslo3_25` | 176×48 | MAX2, MAX, 5th |
| 2P placeholder panel ("insert coin" side) | `grnbk_16` | 240×224 | MAX2, MAX, 5th |
| NEXT / BACK DIFFICULTY | `dsnxt_16` | 128×64 | MAX, 5th |

## Select Difficulty, MAX2 engine

| Piece | File | Size | Needed for themes |
|---|---|---|---|
| ONI card | `dslch_25` | 180×136 | MAX, 5th |
| ONI label | row in `dslob_25` | 181×46 | MAX, 5th |
| ONI caption | row in `dstxt_25` | 176×32 | MAX, 5th |
| DIFFICULTY LEVEL bars, EXPLANATION tag | in `dslob_25` | measure from the reference shot | EXTREME, MAX, 5th |

## Select Difficulty, MAX engine

| Piece | File | Size | Needed for themes |
|---|---|---|---|
| Panel frame, white O.K. | in `dslob_25` | measure from the reference shot | EXTREME, MAX2, 5th |

## Result screen, EXTREME engine

| Piece | File | Size | Needed for themes |
|---|---|---|---|
| Groove panel (now drawn dark grey) | `rslw1_16` | 152×250 | MAX, 5th |
| MARVELOUS, FAST, SLOW, "No Data", DATA/1P labels | cells in `rslob_25` | match EXTREME's cells | MAX2, MAX, 5th |

## Songs

| Piece | Size | Note |
|---|---|---|
| Banners for 5thMIX's `iwas` and `seve` | the 5thMIX banner size (see [mix-5th.md](mix-5th.md)) | their own banner files can't be decoded, so they show text banners; new art should be original, not a copy of the song's original banner |

## Not art

- The small "?" box beside the title on EXTREME + MAX: its source texture hasn't been found,
  so there's nothing to draw yet.
