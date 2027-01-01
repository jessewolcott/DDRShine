# Theme: menus, title, fonts, frames

All the game's UI graphics are 151 textures named in one table. `tools/theme.py` exports them
to PNG and turns edited PNGs back into the game's format. `ddrshine.py build --theme DIR`
puts them in the image.

## Themes across engines

A theme is a mix's UI art: title, warning, How to Play, Select Music, gameplay frame, result and
rankings. These are the 151 textures EXTREME binds through one table. `--theme MIX` puts another
mix's art on whatever engine you build. Each engine texture takes its counterpart from the theme
when there is one: the same name, a renamed equivalent, or an atlas mapped sprite by sprite.
Anything without a counterpart stays the engine's own. The theme's colours are reduced to the
texture's palette, and small size differences are cropped or scaled. In the app, it's the Theme
choice on the Build tab.

```sh
python tools/ddrshine.py build --out Source/build/mine --theme max2
python tools/mixes/themes.py coverage megamix --workspace Source/workspace   # what maps, screen by screen
```

How much of each theme reaches the EXTREME engine (textures mapped out of 151):

| Theme | `--theme` | Mapped | Where it comes from |
|---|---|---|---|
| DDR EXTREME Plus | `extremeplus` | 148 | EXTREME bootleg (own disc pair, see below) |
| DDR MegaMIX | `megamix` | 151 | EXTREME bootleg (own disc pair, see below) |
| DDRMAX2 7thMIX | `max2` | 122 | SuperDisc |
| DDRMAX 6thMIX | `max` | 109 | SuperDisc |
| Dancing Stage EuroMIX 2 | `euromix2` | 87 | SuperDisc |
| DDR 5thMIX | `5th` | 60 | SuperDisc |
| DDR 4thMIX PLUS | `4thplus` | 37 | SuperDisc |

On the 5thMIX and 4thMIX PLUS engines, whose screens use textures the newer mixes don't have, the engine's frames are recoloured to the theme's colours and shared sprites are mapped by meaning ([Older engines](#older-engines-5thmix-and-4thmix-plus)).

The other way works too: EXTREME's theme maps 114 of 130 textures on MAX2. Older mixes share less
with EXTREME's texture set, so their themes cover less. The 3rd-era mixes use their own texture
names and share none. Your own art works as well: `tools/theme.py export` writes the engine's
textures as PNGs, and `--theme <folder>` builds with your edits ([docs/theme.md](#the-tool)).

`--menu-music theme` and `--announcer theme` take the music and announcer from the same mix as the
theme ([docs/sound.md](sound.md)).

### Bootleg themes: MegaMIX and EXTREME Plus

Two bootlegs of EXTREME redrew its art, and both are theme choices. Their songs, program and card
data are EXTREME's; only the art differs. They map with EXTREME's layout rules, so on any engine
they reach about as much as EXTREME's own theme does. On MAX2: MegaMIX 114 and EXTREME Plus 112 of
130, against EXTREME's 114.

- **DDR MegaMIX** (`megamix`): a new title screen, a MegaMIX warning screen, a "DON'T FALL OFF!!"
  caution screen, a blue Select Music, a red groove radar, and English help text.
- **DDR EXTREME Plus** (`extremeplus`): a full bronze reskin with dancer silhouettes. It covers
  the title, demo, Hi Scores, Select Style, Difficulty and Music, the Result screen, and the arrows.
  Its Select Music how-to-play panels advertise a speed menu our builds don't have, so those
  three stay EXTREME's.

<img src="images/theme-megamix-title-art.png" width="32%"> <img src="images/theme-extreme-megamix-select.png" width="32%"> <img src="images/theme-extreme-megamix-result.png" width="32%">
<img src="images/theme-extremeplus-title-art.png" width="32%"> <img src="images/theme-extreme-extremeplus-select.png" width="32%"> <img src="images/theme-max2-extremeplus-difficulty.png" width="32%">

*Top: MegaMIX title art, then MegaMIX on the EXTREME engine. Bottom: EXTREME Plus title art,
EXTREME Plus on EXTREME, and EXTREME Plus on MAX2's Select Difficulty.*

Their discs aren't on the SuperDisc. Put your own copies here:

| Disc | Where it goes |
|---|---|
| DDR MegaMIX install disc | `Source/DDR MegaMIx/DDR_MEGAMIX_IN.ISO` |
| DDR EXTREME Plus install disc | `Source/DDR Extreme Plus/DDR Extreme Plus - Install Disk.iso` |

The extractor repairs three defects in the bootleg art. Their tool cleared the semi-transparency
bit, which made the arrows draw as solid boxes. Some images were left one pixel row too tall. And
some compressed images stop without the usual end marker. Details:
[docs/theme.md](#bootleg-themes-megamix-and-extreme-plus).

Every swap, screen by screen: [the theme gallery](#theme-swap-gallery).

## Where the textures are

`data/tex/rembind.bin` (7,296 bytes) is the texture bind table: 151 records of 48 bytes, then
an empty one.

| Offset | Type | Field |
|---|---|---|
| 0 | u16 | id |
| 2 | u16 | flag (`0xffff` or `0xff`) |
| 4 | u16 ×2 | VRAM x, y where the texture is loaded |
| 8 | u16 ×2 | width, height in VRAM units |
| 12 | u32 | depth: 0 = 4-bit, 1 = 8-bit |
| 16 | char[24] | name, e.g. `gpct/select/selob_25` |
| 40 | u32 ×2 | 15 or 0, then a second value (not decoded) |

Each name `N` is the flash file `data/N.cmt`: a PlayStation TIM, Konami-LZ compressed (flags
1), mostly on the 16 MB onboard flash (device 0). All 151 were among the `_unnamed` files in
the manifest; they are found by hashing `data/<name>.cmt`. `data/tex/subbind.bin` is an empty
table of the same format.

The textures stay in VRAM at fixed places: a replacement must keep its width, height and
depth, and the colour count its palette allows. The tool refuses anything else.

| Group | Count | What |
|---|---|---|
| `gpct/select` | 53 | Select Style / Difficulty / Music / Option, menu backgrounds, stage cards |
| `gpct/dance` | 27 | gameplay frame, judgments, READY/CLEARED/FAILED, DANGER, step rings |
| `gpct/demo` | 23 | attract: logos, ads, ranking, unlock board, ending |
| `lang/japa` | 22 | text-heavy screens (Japanese): title, WARNING, CAUTION, instructions |
| `gpct/result` | 6 | result screens |
| `tim/nfont` | 11 | number fonts (16 palettes each) |
| `tim/wfont` | 7 | text fonts (16 palettes each) |
| `tim/arrow` | 2 | step arrows and freeze arrows (the note skin) |

Depth and palettes: 70 are 8-bit with one 256-colour palette, 62 are 4-bit with one 16-colour
palette, and 19 are 4-bit with 16 palettes that share the pixels (the fonts and `hold_16`). The
game picks a palette row for colour, e.g. a coloured score or a freeze arrow's state. The suffix
`_16` / `_25` doesn't mean bpp: both kinds hold 4- and 8-bit textures.

### Other theme-like files (not handled by the tool yet)

- `data/course/nonNN_{in,nm,ta,th}.tim`, NN = 01..25: 100 TIMs on the PC card, the Nonstop
  course banners and title art. Named by hashing that pattern (`docs/disc-map.md` said
  `cosNN`, which doesn't exist). Like the song art they can be edited as PNGs in the
  workspace.
- `data/tim/wfont/wfont_w.bin` (5,376 bytes): text font metrics (glyph widths), not an image.
- 38 raw 122,880-byte blocks on device 0: probably dancer or character data (`data/chara`,
  `data/anime/%s/%s.anm`/`.can` in the program). Not mapped.
- Song banners, wheel art and movies belong to the library (`docs/sm-import.md`,
  `docs/movies.md`), not the theme.
- The boot screens ("NOW LOADING... EXTREME PRO", BOOT CHECK) are drawn by program text, not
  textures.

## Colours and transparency

Colours are 15-bit (5 bits per channel; the low 3 bits of each 8-bit channel are dropped).
Colour 0 is transparent. The top bit (STP) marks a colour as semi-transparent: the game blends
it only when it draws that sprite in a translucent mode. In the PNG:

- alpha 0 is transparent;
- alpha 255 is opaque;
- alpha 254 (or anything from 1 to 253) sets the STP bit. The export writes 254, so such
  pixels look opaque in an editor; most of the stock 8-bit textures use STP throughout.

Opaque black is stored as `0x8000`, because `0` would be transparent.

When a palette has to be rebuilt and most of the stock colours had STP, new opaque colours
get it too.

## The tool

```
python tools/theme.py export THEME_DIR          # 151 PNGs in a folder tree + theme.json
python tools/theme.py check THEME_DIR           # validate edits, list what would change
python tools/theme.py fit PNG --like NAME       # quantize a PNG to NAME's colour budget, in place
python tools/ddrshine.py build --theme THEME_DIR --out OUT
```

`--workspace` works as in the other tools.

- **Export** writes `THEME_DIR/<group>/<name>.png`, e.g. `gpct/select/selob_25.png`.
  - Each PNG uses palette 0.
  - Textures with 16 palettes also get `<name>.palettes.png`, a swatch with one row per palette
    and one pixel per colour.
  - `theme.json` records each texture's flash file, size, depth and the SHA-1 of the exported
    PNG.
- **Editing:**
  - Only files whose SHA-1 differs from `theme.json` are rebuilt, so an untouched export
    builds the stock image.
  - Keep the size.
  - Single-palette textures: any picture works within the colour budget (16 or 256 including
    transparency). If every colour is already in the stock palette, the palette is kept.
    Otherwise a new palette is made from the PNG. Too many colours is an error; run `fit` (or
    quantize yourself) first.
  - Multi-palette textures (fonts, freeze arrows):
    - change colours in the swatch (any row);
    - the glyph shapes in the PNG may only use palette-0 colours (from the stock or the edited
      swatch), because all 16 palettes share the pixel indices.
- **Build:**
  - `build --theme DIR` replaces the changed textures' flash files (LZ-compressed with the
    stock flags), relocating them if they grew.
  - The workspace and theme folder can't both change the same file.
  - The check prints all problems at once and the build stops on any.
- **Round trip:** all 151 stock textures export and re-encode byte-identically. A build without
  `--theme` differs from the stock flash only in the checksum and padding bytes (4,154 bytes in
  8GP; 8C identical).

`tools/theme_testart.py STOCK_EXPORT OUT_DIR tools/theme.py` makes the generated test theme used
below.

## Verified in MAME

A test theme (built 2026-12-19 into `Source/agents/reskin/build_theme`) changed six
textures:

| Texture | Change | Seen on |
|---|---|---|
| `lang/japa/title_25` | generated "DDR SHINE / RESKIN TEST" card, fitted to 256 colours | attract title screen |
| `gpct/select/selob_25` | colours inverted | "Select Music" / "Result" header bar and its corner icon |
| `gpct/select/mslwi_16` | hue rotated | Select Music STAGE/SPEED window (purple) |
| `gpct/dance/gread_25` | hue rotated | READY (magenta) |
| `gpct/result/rslob_25` | colours inverted | result judgment labels, MAX COMBO, SCORE, No Data |
| `tim/wfont/rexx16` | swatch: all palettes magenta | font; not seen in the run (not on the screens reached) |

Screenshots are in `Source/agents/reskin/build_theme/`: `key.png` (title, Select Music,
READY), `result_cmp.png` (themed result next to stock) and `states.png` (one shot per state
change, below).

## Theme swaps: fit

`build --theme MIX` maps another mix's textures onto the engine (`tools/mixes/themes.py`,
`docs/builder.md` "Themes"). Checked in MAME (2026-12-20, `tools/battery.py --root
Source/agents/themefit`, cases theme-extreme+max2, theme-extreme+max, theme-extreme+5th,
theme-max2+extreme) against the earlier battery shots and the source mixes' stock screens.

Fixed:

| Problem | Cause | Fix |
|---|---|---|
| Result groove bars garbled (EXTREME engine + MAX2 theme) | `rslw1_16` 160×128 squashed into 152×250: an atlas with another layout | textures whose aspect ratio changes by more than 10% keep the engine's own (was 2.5×). Also `kslob_25` 320×240↔320×112, `pntob_16`, `oslwi_16`, `kslwi_16`, MAX's `dsl*_25` |
| Wheel bars and `showt` slightly stretched / edge bleed | 360×40↔360×38, 160×43↔160×42 scaled | ≤4 px differences are cropped/padded at the top-left |
| Groove radar ring too small / too big (MAX's 240×240 radar on 128×128) | whole texture scaled, padding included | `mslgr_*` fitted by drawn area: source ring bbox scaled onto the engine ring bbox |
| Half-transparent fringe around scaled sprites turned into STP (blended) colour | LANCZOS on alpha | alpha scaled nearest-neighbour, kept 0/STP/opaque |
| `pntob_16`, `oslwi_16`, `mslgr_16`, `mslb2_16`, `kslwi_16`, `mslta_16`, `sslop_16`, `dslch_25` skipped for "too many colours" (engine's own shown, mixed look) | `theme.fit` kept both STP and opaque variants of one quantized colour, doubling the count | `fit` gives each palette entry one STP state (the majority) |

Before and after (MAX2's radar and RANDOM/ROULETTE bars are now themed; the result groove panel
is still EXTREME's, see Remaining):

![EXTREME engine, MAX2 theme: Result before and after](images/themefit-extreme-max2-result.png)
![EXTREME engine, MAX2 theme: Select Music before and after](images/themefit-extreme-max2-select.png)
![EXTREME engine, MAX theme: Select Music before and after](images/themefit-extreme-max-select.png)
![EXTREME engine, 5thMIX theme: Select Music before and after](images/themefit-extreme-5th-select.png)
![MAX2 engine, EXTREME theme: Select Music before and after](images/themefit-max2-extreme-select.png)

Lime header stripe (2026-12-20, `Source/agents/greenbar`): EXTREME draws `gpct/select/selb2_16`
(640×16, lime with white slashes) under the Select Music title bar. MAX2, MAX and 5th have no such
texture, so themed builds kept it. `themes.BLANK_UNMAPPED` now writes engine-only decorations like
this one fully transparent when a theme is mapped (the themed background shows through); unthemed
EXTREME builds are untouched. The small tag at its left edge (EXTREME's 1P cell of `mslic_25`, MAX/MAX2's "2P" there) is now cleared too.
Checked on the battery sheets for theme-extreme+max2/max/5th: no other screen draws it.

![EXTREME engine, MAX2 theme: lime stripe before and after](images/greenbar-extreme-max2-select.png)
![EXTREME engine, MAX theme: lime stripe before and after](images/greenbar-extreme-max-select.png)
![EXTREME engine, 5thMIX theme: lime stripe before and after](images/greenbar-extreme-5th-select.png)

Remaining:

- Atlases with another layout (`rslw1_16`, `oslwi_16`, `pntob_16`,
  `mslwi_16`) keep the engine's look (MAX's `dsl*_25` are mapped since 2026-12-21, see Select Difficulty below; `kslob_25` and `kslwi_16` since 2026-12-23, see Select Option): the result groove panel on EXTREME+MAX2
  is EXTREME's white panel. Mapping them needs per-sprite rectangles (UV tables from the program).
- Radar captions (STREAM/VOLTAGE/AIR/FREEZE/CHAOS) and the option labels (DARK…) on MAX2+EXTREME
  sit where the engine places them, which doesn't match the source mix's label art order.
- Fonts with another cell size (`re2424` 24 vs 48 wide, `nm2020`, `mstxt_25`) keep the engine's.
- The 5th theme maps only 59 of 151 on EXTREME; most screens keep EXTREME's look.
- The EXTREME-engine cases still need a person's review to PASS (the harness doesn't see Select
  Music on EXTREME); the shots show the same flow as before (STAY to the Result screen).

## Bootleg themes: MegaMIX and EXTREME Plus

Two EXTREME bootlegs under `Source/` are theme choices like any mix: `build --theme megamix` and
`build --theme extremeplus` (`tools/mixes/superdisc.py` BOOTLEGS). They are not on the SuperDisc:
each entry names its own ISO and the flash images on it.

| Mix id | Disc | Onboard / card image | Changed vs EXTREME |
|---|---|---|---|
| `megamix` | `DDR MegaMIx/DDR_MEGAMIX_IN.ISO` | `GAME.DAT` / `CARD.DAT` | 12 textures: title, warning, caution, blue Select Music background, red radar and bars, English help strip, Select Difficulty panels |
| `extremeplus` | `DDR Extreme Plus/… - Install Disk.iso` | `0X01.RAR` (what its installer flashes; `0X00.RAR` is identical) / `CARD.DAT` | 28: a bronze reskin with dancer silhouettes (title, demo, ranking, Select Style/Difficulty/Music, result, arrows) |

Facts (2026-12-26): both have EXTREME's file table (1641 files), key (153), 249 songs, `rembind.bin`
and a byte-identical card image; only onboard UI art differs. The game disc of EXTREME Plus has a
second installer with its own `GAME.DAT`: an earlier pass (22 textures changed) with two
undecodable textures (`dangg_25`, `endgs_25`), so it isn't used.

Quirks handled:

- **Missing LZ end marker.** Some recompressed textures (`title_25`, `caut_25`, `dsl*_25`, …) run out
  before the 0xFF marker. The stream is complete (it decodes past the TIM's size), so these mixes
  decode with `konami_lz.decompress(lenient=True)`.
- **One row too tall.** EXTREME Plus's `arrow_16` is 128×65 and its `dsl*_25` panels 232×177, where
  the bind slot is 128×64 / 232×176. The game samples only the slot, so export crops the extra
  row instead of the mapper rescaling the picture.
- **STP bits stripped.** The bootleg tool cleared the STP (semi-transparency) bit on every texture it
  redrew; EXTREME's own have it on nearly all colours. Where the game draws a sprite translucent, that
  matters: EXTREME Plus's notes showed as solid boxes. Export sets STP again on a redrawn texture's
  opaque colours when EXTREME's original mostly has it (`themes._restore_stp`; 10 textures on
  MegaMIX, 26 on EXTREME Plus).
- **Layout alias.** Their `theme.json` carries `"layout": "extreme"`, and `map_theme` keys every
  `theme_rects` rule (KEEP_OWN, RECTS, KEEP_RECTS, RECOLOR) and `opttint` on it. On the EXTREME
  engine they map like EXTREME's own textures; on other engines they get exactly the stock
  EXTREME theme's coverage (MAX2 114/130, MAX 103/112, 5th 54/146).
  `--menu-music theme` / `--announcer theme` fall back to EXTREME's.
- **Bootleg-only panels.** EXTREME Plus redrew `selhw_25`, `oniex_25` and `nonhw_25` (the Select
  Music how-to-play panels) as a "CHOOSE YOUR SPEED (new feature)" menu for its own speed mod.
  The engine's own are kept (`theme_rects.KEEP_OWN_BOOTLEG`).

Coverage on the EXTREME engine: megamix 151/151, extremeplus 148/151.

Their title art (the `title_25` texture as exported, not a MAME shot; screens are in the gallery below):

<a href="images/theme-megamix-title-art.png"><img src="images/theme-megamix-title-art.png" width="320"></a> <a href="images/theme-extremeplus-title-art.png"><img src="images/theme-extremeplus-title-art.png" width="320"></a>

## Theme swap gallery

Every theme swap checked in MAME, one screen per column, from current-code battery runs
(`Source/agents/themefix/a2` for the shots refreshed after the sprite-rectangle fixes; older ones from `greenbar`, `themefit`, `uicheck`). All shots are 640×480: 320×240 frames are
doubled nearest-neighbour. A dash means the battery's path doesn't reach that screen on that engine.

| Engine | Theme | Title | Select Difficulty / Character / Genre | Select Music | Gameplay | Result / Ranking |
|---|---|---|---|---|---|---|
| EXTREME | MAX2 | <a href="images/theme-extreme-max2-title.png"><img src="images/theme-extreme-max2-title.png" width="160"></a> | <a href="images/theme-extreme-max2-difficulty.png"><img src="images/theme-extreme-max2-difficulty.png" width="160"></a> | <a href="images/theme-extreme-max2-select.png"><img src="images/theme-extreme-max2-select.png" width="160"></a> | <a href="images/theme-extreme-max2-gameplay.png"><img src="images/theme-extreme-max2-gameplay.png" width="160"></a> | <a href="images/theme-extreme-max2-result.png"><img src="images/theme-extreme-max2-result.png" width="160"></a> |
| EXTREME | MAX | <a href="images/theme-extreme-max-title.png"><img src="images/theme-extreme-max-title.png" width="160"></a> | <a href="images/theme-extreme-max-difficulty.png"><img src="images/theme-extreme-max-difficulty.png" width="160"></a> | <a href="images/theme-extreme-max-select.png"><img src="images/theme-extreme-max-select.png" width="160"></a> | <a href="images/theme-extreme-max-gameplay.png"><img src="images/theme-extreme-max-gameplay.png" width="160"></a> | <a href="images/theme-extreme-max-result.png"><img src="images/theme-extreme-max-result.png" width="160"></a> |
| EXTREME | 5thMIX | <a href="images/theme-extreme-5th-title.png"><img src="images/theme-extreme-5th-title.png" width="160"></a> | — | <a href="images/theme-extreme-5th-select.png"><img src="images/theme-extreme-5th-select.png" width="160"></a> | <a href="images/theme-extreme-5th-gameplay.png"><img src="images/theme-extreme-5th-gameplay.png" width="160"></a> | <a href="images/theme-extreme-5th-result.png"><img src="images/theme-extreme-5th-result.png" width="160"></a> |
| MAX2 | EXTREME | — | <a href="images/theme-max2-extreme-difficulty.png"><img src="images/theme-max2-extreme-difficulty.png" width="160"></a> | <a href="images/theme-max2-extreme-select.png"><img src="images/theme-max2-extreme-select.png" width="160"></a> | <a href="images/theme-max2-extreme-gameplay.png"><img src="images/theme-max2-extreme-gameplay.png" width="160"></a> | — |
| MAX | EXTREME | <a href="images/theme-max-extreme-title.png"><img src="images/theme-max-extreme-title.png" width="160"></a> | <a href="images/theme-max-extreme-difficulty.png"><img src="images/theme-max-extreme-difficulty.png" width="160"></a> | <a href="images/theme-max-extreme-select.png"><img src="images/theme-max-extreme-select.png" width="160"></a> | <a href="images/theme-max-extreme-gameplay.png"><img src="images/theme-max-extreme-gameplay.png" width="160"></a> | <a href="images/theme-max-extreme-ranking.png"><img src="images/theme-max-extreme-ranking.png" width="160"></a> |
| 5thMIX | EXTREME | <a href="images/theme-5th-extreme-title.png"><img src="images/theme-5th-extreme-title.png" width="160"></a> | <a href="images/theme-5th-extreme-character.png"><img src="images/theme-5th-extreme-character.png" width="160"></a> | <a href="images/theme-5th-extreme-select.png"><img src="images/theme-5th-extreme-select.png" width="160"></a> | <a href="images/theme-5th-extreme-gameplay.png"><img src="images/theme-5th-extreme-gameplay.png" width="160"></a> | <a href="images/theme-5th-extreme-ranking.png"><img src="images/theme-5th-extreme-ranking.png" width="160"></a> |
| MAX2 | MAX | — | <a href="images/theme-max2-max-difficulty.png"><img src="images/theme-max2-max-difficulty.png" width="160"></a> | — | — | — |
| MAX | MAX2 | — | <a href="images/theme-max-max2-difficulty.png"><img src="images/theme-max-max2-difficulty.png" width="160"></a> | — | — | — |
| 4thMIX PLUS | EXTREME | <a href="images/theme-4thplus-extreme-title.png"><img src="images/theme-4thplus-extreme-title.png" width="160"></a> | <a href="images/theme-4thplus-extreme-genre.png"><img src="images/theme-4thplus-extreme-genre.png" width="160"></a> | <a href="images/theme-4thplus-extreme-select.png"><img src="images/theme-4thplus-extreme-select.png" width="160"></a> | <a href="images/theme-4thplus-extreme-gameplay.png"><img src="images/theme-4thplus-extreme-gameplay.png" width="160"></a> | — |
| EXTREME | MegaMIX (bootleg) | — | — | <a href="images/theme-extreme-megamix-select.png"><img src="images/theme-extreme-megamix-select.png" width="160"></a> | <a href="images/theme-extreme-megamix-gameplay.png"><img src="images/theme-extreme-megamix-gameplay.png" width="160"></a> | <a href="images/theme-extreme-megamix-result.png"><img src="images/theme-extreme-megamix-result.png" width="160"></a> |
| EXTREME | EXTREME Plus (bootleg) | — | — | <a href="images/theme-extreme-extremeplus-select.png"><img src="images/theme-extreme-extremeplus-select.png" width="160"></a> | <a href="images/theme-extreme-extremeplus-gameplay.png"><img src="images/theme-extreme-extremeplus-gameplay.png" width="160"></a> | <a href="images/theme-extreme-extremeplus-result.png"><img src="images/theme-extreme-extremeplus-result.png" width="160"></a> |
| MAX2 | EXTREME Plus (bootleg) | — | <a href="images/theme-max2-extremeplus-difficulty.png"><img src="images/theme-max2-extremeplus-difficulty.png" width="160"></a> | <a href="images/theme-max2-extremeplus-select.png"><img src="images/theme-max2-extremeplus-select.png" width="160"></a> | <a href="images/theme-max2-extremeplus-gameplay.png"><img src="images/theme-max2-extremeplus-gameplay.png" width="160"></a> | <a href="images/theme-max2-extremeplus-result.png"><img src="images/theme-max2-extremeplus-result.png" width="160"></a> |

Select Difficulty shots are from `Source/agents/diffsel/final` (2026-12-21; EXTREME sits on BEGINNER, which stays its own: see "Select Difficulty" for the themed LIGHT check). MAX2 + MAX and MAX + MAX2 were added to the battery for that screen; their other screens weren't reviewed. 5thMIX and 4thMIX PLUS: see [Older engines](#older-engines-5thmix-and-4thmix-plus).

More screens: MAX + EXTREME [Select Style](images/theme-max-extreme-style.png); 5thMIX + EXTREME [How to Play](images/theme-5th-extreme-howto.png), [Select Style](images/theme-5th-extreme-style.png); EXTREME + MegaMIX [How to Play](images/theme-extreme-megamix-howto.png), [Best Ranking](images/theme-extreme-megamix-ranking.png); EXTREME + EXTREME Plus [How to Play](images/theme-extreme-extremeplus-howto.png), [Hi Scores](images/theme-extreme-extremeplus-ranking.png); MAX2 + EXTREME Plus [Oni Hi Scores](images/theme-max2-extremeplus-ranking.png).

The bootleg rows are from `Source/agents/battery` (2026-12-26, after the STP fix). The battery never captures the title screen; the bootlegs' title art is under "Bootleg themes" above. MegaMIX on EXTREME keeps EXTREME's blue Best Ranking, which it doesn't redraw.

Sprite-rectangle fixes (2026-12-20, `tools/mixes/theme_rects.py`, `tools/battery.py --root
Source/agents/themefix/a2`, all seven theme cases). Atlases that keep their name and size but
move their sprites are now mapped sprite by sprite (`RECTS`), kept as the engine's own when no
table exists (`KEEP_OWN`), drawn dark grey when the theme has no counterpart and EXTREME's white
clashes (`NEUTRAL`), or have single sprites cleared (`BLANK_RECTS`). See `docs/builder.md` "Themes".

| Was | Fix |
|---|---|
| EXTREME + MAX2/MAX/5th Result: wrong judgment labels, stray sprites, "No" row of empty boxes, INTERNET RANKING panel cut off, SINGLE/BONUS where EXTREME has MAX COMBO | `rslob_25` mapped sprite by sprite (PERFECT..O.K., SCORE, MAX COMBO, DOUBLE, No Data, gauge bars, the three digit sets cell by cell); MARVELOUS, FAST, SLOW stay EXTREME's |
| EXTREME + MAX2 white groove panel, rank label overlapping | MAX2's 1P and 2P panels (`rslw1_16`, `rslw2_16`) put into the two halves of EXTREME's stacked panel |
| EXTREME + MAX/5th white groove panel | no counterpart: drawn dark grey (`NEUTRAL`) |
| EXTREME + MAX header fragment before "Select Music" | `selob_25` title rows moved from MAX's x 48 to EXTREME's x 64 |
| "2P" tag on the blanked lime Select Music strip | the 1P-tag cell of `mslic_25` cleared on themed EXTREME builds |
| 5th + EXTREME green/yellow stripes over the wheel, garbled difficulty box | `mslob_25` keeps 5th's own |
| 5th + EXTREME Best Ranking garbled left column | `scrob_25` keeps 5th's own |
| 5th + EXTREME gameplay: "FreeZe" in the stage-tag spot, score read "0 10 10 10" | `gmob_25` keeps 5th's own; `mfrm_25` score digits mapped cell by cell (16 px cells from EXTREME's 10 px) |
| MAX + EXTREME Select Difficulty cards over their captions | `dslob_25`, `dstxt_25` keep MAX's own (also MAX2, and EXTREME from either); superseded 2026-12-21: mapped sprite by sprite (Select Difficulty below) |
| MAX + EXTREME Best Ranking header clipped, DDR name | `scrob_25` keeps MAX's own |
| MAX2 + EXTREME option row "DARK DARK DARK…", radar captions overlapping | `mslic_25` mini option labels mapped cell by cell (MAX2's empty slot stays), `mstxt_25` captions re-pitched 28 → 24 px |

![EXTREME engine, MAX2 theme: Result](images/themefix-extreme-max2-result.png)
![EXTREME engine, MAX theme: Result](images/themefix-extreme-max-result.png)
![EXTREME engine, 5thMIX theme: Result](images/themefix-extreme-5th-result.png)
![EXTREME engine, MAX theme: Select Music](images/themefix-extreme-max-select.png)
![MAX2 engine, EXTREME theme: Select Music](images/themefix-max2-extreme-select.png)
![MAX engine, EXTREME theme: Select Difficulty](images/themefix-max-extreme-difficulty.png)
![MAX engine, EXTREME theme: Best Ranking](images/themefix-max-extreme-ranking.png)
![5thMIX engine, EXTREME theme: Select Music](images/themefix-5th-extreme-select.png)
![5thMIX engine, EXTREME theme: Best Ranking](images/themefix-5th-extreme-ranking.png)
![5thMIX engine, EXTREME theme: gameplay](images/themefix-5th-extreme-gameplay.png)

Checked and not theme bugs:

- MAX + EXTREME Select Style "noise streak": stock MAX shows the same wave-sliced dancer mid-animation (`Source/agents/battery/stock-max`).
- 4thMIX PLUS + EXTREME score `0000000888`: stock 4th PLUS shows the same in the same run (`stock-4thplus`).
- 5thMIX + EXTREME "title still 5th's": the frame is 5th's Dancemania/intercord credit card, not the title; `title_25` is mapped. The battery never captures 5th's title logo itself.

Still open:

- EXTREME + MAX Result/Select header: a small "?" box left of the title remains (not from `selob_25`'s icon cells; source texture not found yet).
- MARVELOUS, FAST, SLOW, "No Data" and DATA/1P on EXTREME's Result stay EXTREME-styled (the other mixes have no such sprites).
- EXTREME + MAX2/MAX/5th gameplay: the judgment atlas `gmob_25` takes the theme's words, but EXTREME's MARVELOUS!! (0,143)-(96,158) and FAST, SLOW and the green combo under each (0,158)-(64,213) are put back over it (`theme_rects.KEEP_RECTS`); before, they showed blank (MAX2), MAX's LIGHT/STANDARD/HEAVY badges or 5th stage tags.
- EXTREME + MAX2/MAX/5th Select Music: the foot-rating panel under the radar ("/1 PLAYER  2 PLAYER/" over a black box, `mslob_25` (32,208)-(272,237)) stays EXTREME's (`theme_rects.KEEP_RECTS`). The screen doesn't clear that area each frame: the opaque panel is what wipes the previous song's feet and rating digit. MAX2's atlas is transparent there, so under the MAX2 theme the feet piled up as the wheel moved (the most feet of any song passed, digits drawn over each other) until a folder change redrew the screen (GitHub issue #4). MAX showed its STAGE/SPEED bar there and 5th a gradient.
- MAX + EXTREME Best Ranking: MAX's own "BEST RANKING" header sprite sits over the title painted into EXTREME's background (`scrbk_16`).
- MAX2/MAX + EXTREME: radar captions sit where MAX2/MAX place them (engine layout), now with the right text in each.
- 5thMIX and 4thMIX PLUS engines: frames tinted and sprites mapped by meaning since 2026-12-30; what stays their own is listed under [Older engines](#older-engines-5thmix-and-4thmix-plus).
- Atlases still without tables keep the engine's own, so those screens look like the engine's mix: Select Style, Best Ranking and 5th's select atlas. (Select Difficulty is mapped: next section.)

### Sprite audit: EXTREME engine + MAX2 theme (2027-01-01, GitHub issues #1 and #3)

Every atlas copied whole from MAX2 onto EXTREME was compared cell by cell (the stock exports, then
MAME footage of stock EXTREME, stock MAX2 and the themed build: `Source/agents/max2theme`). The
cells come from the drawers in each program, so the rectangles are the ones the engine samples.

| Screen | Was | Cause | Fix (`tools/mixes/theme_rects.py`) |
|---|---|---|---|
| Gameplay | MISS drawn with BOO's last rows over its cut-off top (#1); every judgment 1-4 rows off | `gmob_25`: EXTREME's words are 15 px apart from y 0, 14 rows (V = 15 × (type − 2)); MAX2/MAX's 16 px, 15 rows | `RECTS` gmob tables: each word centred in the engine's cell |
| Gameplay | "combo" squashed: FreeZe!'s bottom over half the word (#3) | EXTREME samples (0,120) 50×13, MAX2 keeps it at (0,128) 42×10 | pasted on the cell's bottom-left, next to the digits (`BOTTOM_LEFT`) |
| Gameplay | Stage tag read "2nd" with part of "3rd" on the first stage | EXTREME's tags are 52×11 at (76, 78 + 11n), MAX2's 44×8 at (84, 72 + 8n), MAX's 64×12 at (64, 72 + 12n) | tag by tag |
| Gameplay | Option marks two rows off (x1.5 showed where x0.25 is) | EXTREME has x0.25 and x0.5 first; MAX2/MAX start at x1.5 | row by row; x0.25/x0.5 stay EXTREME's |
| Gameplay | A dark line through the bottom frame and the CREDIT row | a 2×10 mark in MAX2's `mfrm_25` (111,53) that MAX2 never samples | covered with the black beside it |
| Nonstop/Oni gameplay | GAME OVER plates, TIME and battery cells sampled from other sprites | `mfrmo_25` laid out otherwise | frame, digits, TIME and both plates mapped; battery cells, small digits and progress bars stay EXTREME's |
| Nonstop/Oni result | judgment rows one off, wrong labels | `orsob_25` laid out like `rslob_25` | the Result table (judgments, digits, password); `orsdl_25` big digits keep EXTREME's (`KEEP_OWN`) |
| Result | the level panel beside the rank letter showed MAX2's plate, the POINT rows blank | `rsldl_25`: EXTREME stacks LEVEL and POINT bars, MAX2 two LEVEL bars | letters and kanji tiles mapped; the panel is EXTREME's, recoloured to MAX2's grey |
| Select Music | sort tabs cut from MAX2's one-line BEST ABC BPM strip, BEGINNER tile became MAX2's circle, 1P/2P mini icons blank | `mslob_25` | the matching sprites mapped; sort tabs, BEGINNER tile and mini icons stay EXTREME's (icons recoloured) |

The same tables map the other way and between MAX2 and MAX: MAX2/MAX engine + EXTREME theme
(`gmob_25`, the Result atlas `rslob_25`, `mslob_25`, `rsldl_25`; MAX2 also `mfrmo_25`, `orsob_25`),
EXTREME + MAX (`gmob_25`, `mslob_25`, `rsldl_25`) and EXTREME + 5thMIX (`gmob_25` words and combo).
Checked and left as they are: `botan_25` rows sit a few pixels off EXTREME's (MAX2's own layout,
drawn the same way), the STAGE/SPEED window (`mslwi_16`, another shape) stays EXTREME's cream box,
and on EXTREME + MAX the stage tag covers part of MAX's STAGE plate (MAX's plate sits lower).

## Older engines: 5thMIX and 4thMIX PLUS

EXTREME, MAX2 and MAX share most texture names, so a theme from one swaps almost completely on
the others. 5thMIX and 4thMIX PLUS draw most screens from textures the newer mixes don't have
under any name: 5th's cyan frames (`mslbk_16`, `sslbk_16`, `cslbk_16`, the `selup_16` title bars),
4th PLUS's red and orange bars (`gslbk_16`, `mslbk_16`, `lslbk_16`), and their own atlases.
Before 2026-12-30 those screens kept the engine's look, and some same-named atlases were copied
whole from a theme with another layout. `tools/mixes/theme_rects.py` now reaches them in three ways:

- **Sprites by meaning** (`OLDER_RECTS`, merged into `RECTS`): stage labels (1st..Final) on 5th's
  Select Music, judgment words and "combo" in 5th's `gmob_25` and 4th PLUS's `gamen_25`, READY /
  HERE WE GO / CLEARED / FAILED on 4th PLUS, SINGLE / VERSUS / DOUBLE on both Select Style screens,
  4th PLUS's screen titles (Select Music, Select Step, Select Style, Result, Select Course: the
  theme's title plates from `selob_25`, plate and all), GAME OVER from EXTREME's `hgove_25`, and
  5th's 512×320 attract cards: the theme's title logo (`otitl_25`, cropped from its 640×480
  title) and WARNING screen (`owarn_16`). 5th's gameplay score digits and rank letters
  now also map from MAX2 and MAX. A sprite is trimmed to its drawn pixels and scaled down into the
  engine's area for it (`FIT`; `KEY` removes the plate colour first, used for EXTREME's
  SINGLE / VERSUS / DOUBLE on its white plate).
- **Tint** (`TINT`): frames and backgrounds with no counterpart keep their layout and take the
  theme's colours. `theme_tones` reads the theme's main panel and accent colours from its own
  textures (EXTREME: dark olive and lime; MAX2: grey and orange; MAX: teal), and `tint` maps each
  colour by brightness onto black, panel, accent, pale accent, white. Greys (white text, black
  outlines) are kept. 5th: the Select Style, Select Character, Select Music and Result frames, the
  title bars, the bottom strip, the wheel bars (`msltt_16`) and BPM dancers, the attract card frame
  (`obk_16`, `oobj_25`). 4th PLUS: Select Genre and its list, Select Music's header, the mode and
  link screens, the Result header.
- **Fixes to name matches** that were wrong: EXTREME's `gover_25` is its "Try Extra Stage!!"
  texture, but 5th's and 4th PLUS's hold GAME OVER and DANGER, which went black; 5th's `mslob_25`,
  `sslob_25` and `gmob_25` were copied whole from MAX2 and MAX (garbled Select Style SINGLE, stage
  label and wheel, "FreeZe!" over the gameplay stage tag, score `0101010101`).

Coverage (mapped / engine textures, `themes.py coverage`):

| Theme | 5thMIX before | 5thMIX now | 4thMIX PLUS before | 4thMIX PLUS now |
|---|---|---|---|---|
| EXTREME | 54/146 | 72/146 | 33/241 | 50/241 |
| MAX2 | 59/146 | 72/146 | 34/241 | 50/241 |
| MAX | 61/146 | 74/146 | 35/241 | 51/241 |

("Before" counted the wrong whole copies above as mapped.) Stock builds are untouched: all of
this runs only with `--theme` (stock 5th and 4th PLUS rebuilds still differ from the originals only
in the checksum block). Themes on EXTREME, MAX2 and MAX map byte for byte as before.

Checked in MAME (2026-12-30, `Source/agents/themes/`: `before/` with the old code, `after1/`,
`after2/` and `after3/` with the new; battery cases `theme-5th+extreme`, `theme-5th+max2`,
`theme-4thplus+extreme`, `theme-4thplus+max2`): each themed build installs, boots, reaches Select Music, plays its song
and ends the stage.

Before (left, the old code) and after (right), from those runs:

| 5thMIX + EXTREME | 5thMIX + MAX2 | 4thMIX PLUS + EXTREME | 4thMIX PLUS + MAX2 |
|---|---|---|---|
| <a href="images/theme-older-5th-extreme.png"><img src="images/theme-older-5th-extreme.png" width="200"></a> | <a href="images/theme-older-5th-max2.png"><img src="images/theme-older-5th-max2.png" width="200"></a> | <a href="images/theme-older-4thplus-extreme.png"><img src="images/theme-older-4thplus-extreme.png" width="200"></a> | <a href="images/theme-older-4thplus-max2.png"><img src="images/theme-older-4thplus-max2.png" width="200"></a> |

5thMIX + EXTREME: Select Style, Select Music, gameplay (EXTREME's GOOD), DANGER (black before:
the `gover_25` name match) and the attract WARNING card. 5thMIX + MAX2: before, Select Style's
SINGLE and the stage label were garbled, the difficulty feet were missing, the gameplay stage tag
read "FreeZe!" and the score `0101010101`. 4thMIX PLUS + EXTREME: Select Genre, Select Music and
gameplay against the gallery's earlier shots, then Select Style, Select Step and FAILED (no
earlier shot). 4thMIX PLUS + MAX2: after only.

5th's attract cards with the EXTREME theme, from an attract-only run (`Source/agents/themes/attract`):
the WARNING card and the title card (`owarn_16`, `otitl_25`) inside the tinted frame.

<img src="images/theme-older-5th-extreme-cards.png" width="480">

What stays the engine's own, and why:

| Screen | What | Why |
|---|---|---|
| 5th Select Character | the 15 character portraits (`chr*_25`, `cslic_25`), names | no theme has characters; the frame is tinted |
| 5th Select Style | the pads (`sslop_25`), speech bubbles, stage counts | other layouts; tinting would recolour the pink/blue arrows |
| 5th Select Music | the blue circles behind the wheel and the selection highlight | not found in any texture (likely drawn by the program) |
| 5th Select Music | difficulty badges, sort tabs, EDIT DATA, rank letters in `mslob_25` | EXTREME/MAX2 have no such sprites or another set; rank letters only show with saved scores |
| 5th attract | the Dancemania credit cards (`ocd_25`, `otosh_25`) | licensing cards, 5th's content |
| 5th / 4th PLUS gameplay | DANGER word, stage tags, BASIC/TRICK/MANIAC badges, option names | no counterpart sprite (EXTREME's DANGER is a full picture with flames) |
| 4th PLUS | Select Genre title "SELECT GENRE", the genre names | no theme has genres; tinted |
| 4th PLUS | Select Step badges (BASIC/TRICK/MANIAC/BATTLE) | no counterpart |
| both | fonts with another cell size (`nm2020`, 4th PLUS's `aa0808`, `nm1821`, `acxx20`) | glyph cells and metrics differ |
| both | song wheel art, banners, title strips | library art, not theme |
| both | boot screens | drawn by program text |

## Select Difficulty

Mapped sprite by sprite since 2026-12-21 (`tools/mixes/theme_rects.py`, `DIFFSEL`; before, the
atlases `dslob_25` and `dstxt_25` were `KEEP_OWN`). Each mix's art is used by meaning: every mix
has LIGHT, STANDARD and HEAVY; MAX2's oni (NONSTOP CHALLENGE, the 鬼 kanji) and EXTREME's
CHALLENGE (the same kanji) stand for each other; EXTREME's BEGINNER and NONSTOP have no counterpart
in MAX2 or MAX, and MAX has no oni. A difficulty the theme lacks keeps the engine's own card,
label and caption. 5thMIX has no Select Difficulty screen (no `dsl*` textures), so pairs with
5thMIX have nothing to map here.

| Piece | EXTREME | MAX2 | MAX | How it is placed |
|---|---|---|---|---|
| Card art (`dslli/dslst/dslhe/dslch_25`) | 232×176 | 180×136 | 192×168 | EXTREME ↔ MAX2 scaled whole (same aspect, as before); to or from MAX stretched to the engine's card (`STRETCH`) |
| Labels (kanji tile + name, `dslob_25`) | 176×46 rows from y 0: L S H CHALLENGE BEGINNER | 181×46 from y 16: L S H NONSTOP CHALLENGE | 156×40 from y 96: L S H | stretched into the engine's cell |
| OK sprites, 1P / 2P (`dslob_25`) | OK PLAYER tiles at 184,172 / 252,172 | O.K. tiles at 252,104 / 252,172 | slanted O.K. at 227,90 / 227,138 | fitted, centred |
| Player badges (`dslob_25`) | none | arrow tiles at 184,104 / 184,172 | arrow buttons at 156,96 / 156,164 | MAX2 ↔ MAX only, stretched |
| Prompt "難易度を選択してください" (`dstxt_25`) | 204×24 at 0,0 | 192×24 at 96,0 | 240×20 at 0,0 | fitted on the sprite's own bar colour (`PAD`) |
| Captions per level (`dstxt_25`) | 224×40 from y 62 (BEGINNER above) | 176×32 from y 72 | 176×32 from y 20 | stretched |
| NEXT / BACK DIFFICULTY | `dsnxt_16` | two bars in `dstxt_25` at 0,24 / 0,48 | none | EXTREME ↔ MAX2, fitted (`PAD`) |

What stays the engine's own, per pair:

| Engine | Theme | Themed | Engine's own |
|---|---|---|---|
| EXTREME | MAX2 | LIGHT/STANDARD/HEAVY and CHALLENGE (from MAX2's oni) cards, labels, captions; prompt; OK tiles; NEXT/BACK; since 2026-12-23 the frame pieces, 1P/2P bars, tab names and 2P panel are recoloured (Select Option section) | BEGINNER and NONSTOP (cards `dslbe/dslno`, labels, captions, `dstx2_25`); the tab bar's shapes (`dslo2_25`, `dslo3_25`) |
| EXTREME | MAX | LIGHT/STANDARD/HEAVY cards, labels, captions; prompt; OK; recoloured frame, bars, tab names, 2P panel (2026-12-23) | CHALLENGE (MAX has no oni), BEGINNER, NONSTOP; NEXT/BACK; the tab bar's shapes |
| MAX2 | EXTREME | LIGHT/STANDARD/HEAVY and oni (from EXTREME's CHALLENGE) cards, labels, captions; prompt; OK; NEXT/BACK | the orange DIFFICULTY LEVEL bars, EXPLANATION tag, player badges |
| MAX2 | MAX | LIGHT/STANDARD/HEAVY cards, labels, captions; prompt; OK; player badges | oni (card, label, caption); DIFFICULTY LEVEL bars, EXPLANATION tag; NEXT/BACK |
| MAX | EXTREME | LIGHT/STANDARD/HEAVY cards, labels, captions; prompt; OK | the panel frame, player badges, the white O.K. |
| MAX | MAX2 | LIGHT/STANDARD/HEAVY cards, labels, captions; prompt; OK; player badges | the panel frame, the white O.K. |

Checked in MAME (`Source/agents/diffsel`: `before` from `main`, `final` from this change; a 200 s
boot with a Lua hook that holds Start for 11 s on Select Difficulty and saves a shot every 1.8 s).
MAX2 and MAX show all three cards at once. EXTREME shows one card, and its cursor can't be moved in
MAME (neither the pad nor the menu buttons register there; `docs/testing.md`), so the harness
always sits on BEGINNER, which stays EXTREME's own: the EXTREME rows below add a third frame,
a check build that puts the themed LIGHT card, label and caption into BEGINNER's slots, to show
them where the engine draws them.

![EXTREME engine, MAX2 theme: Select Difficulty before, after, LIGHT check](images/diffsel-extreme-max2.png)
![EXTREME engine, MAX theme: Select Difficulty before, after, LIGHT check](images/diffsel-extreme-max.png)
![MAX2 engine, EXTREME theme: Select Difficulty before and after](images/diffsel-max2-extreme.png)
![MAX2 engine, MAX theme: Select Difficulty before and after](images/diffsel-max2-max.png)
![MAX engine, EXTREME theme: Select Difficulty before and after](images/diffsel-max-extreme.png)
![MAX engine, MAX2 theme: Select Difficulty before and after](images/diffsel-max-max2.png)

The full battery ran all six pairs (and both 5thMIX pairs) on 2026-12-25: 8 of 8 pass, each through
Select Difficulty and Select Music to the target song's stage end, with the themed cards on the
MAX2/MAX engines' Select Difficulty ([testing.md](testing.md), "Latest results").

Open on this screen:

- EXTREME's tab bar (`dslo2_25`: small kanji + name per difficulty) keeps EXTREME's shapes; under
  MAX2/MAX its names are white and the lime pieces recoloured (next section).
- MAX2's orange DIFFICULTY LEVEL bars and EXPLANATION tag stay MAX2-styled under EXTREME/MAX.
- EXTREME's CHALLENGE, NONSTOP and BEGINNER cards are only reachable by moving the cursor, which
  the harness can't do on EXTREME; they are checked through the mapped atlases and the LIGHT check frame.

## Select Option and the EXTREME-only lime pieces

Added 2026-12-23; recheck with `tools/mame/lua/themeshots.lua` ([testing.md](testing.md#screen-checks-scripts-for-test---script)). Select Option opens when Start is held for about
3.5 s on a song. Before, every themed EXTREME build drew it in EXTREME's lime: `kslwi_16` (window,
464×94 vs MAX2's 520×94) and `kslob_25` (labels, 320×112 vs 320×240) were skipped by the aspect
check, and the Select Difficulty frame pieces had no counterpart at all.

| Piece | Fix |
|---|---|
| Option row labels and the "Select Option" title (`kslob_25`) | mapped sprite by sprite from MAX2's / MAX's atlas (`theme_rects.RECTS`); the title from the header of their `kslwi_16`; EXTREME's "//" cleared |
| Window rows and separator lines (`kslwi_16`) | exact colour swap (`theme_rects.PALETTE`): MAX2 grey (160,152,152)/(192,184,184), MAX teal (8,176,184)/(8,160,160) |
| Unselected label tint (olive 0x44,0x53,0x0a in the program at 0x800167b4) | `tools/patch/opttint.py` sets it to grey 0x2e under the MAX2 and MAX themes, as their stock screens draw it; the build applies it when the theme's `coverage.json` names one of them |
| Garbled option values under the MAX theme | MAX's `tim/wfont/acxx18` places its glyphs differently from EXTREME's and the game lays them out with EXTREME's metrics: kept as EXTREME's (`KEEP_OWN`) |
| Select Difficulty frame pieces, ↵ icon (`dstxt_25`), 1P/2P bars (`dslob_25`) | lime recoloured to the theme's accent / panel colour, shading kept (`theme_rects.RECOLOR`, `THEME_COLOURS`) |
| Tab names (`dslo2_25`, `dslo3_25`) | white; the kanji tiles left as they are |
| 2P panel "Dance Dance Revolution EXTREME" (`grnbk_16`) | logo rows blanked, the grid recoloured to the theme's panel colour |

Each image: before, after, the stock mix for reference (options screen top, Select Difficulty bottom).

![EXTREME engine, MAX2 theme: Select Option and Select Difficulty before, after, stock MAX2](images/optsel-extreme-max2.png)
![EXTREME engine, MAX theme: Select Option and Select Difficulty before, after, stock MAX](images/optsel-extreme-max.png)

Open: under the MAX theme the option values are EXTREME's yellow/orange, where stock MAX draws them
white.

## Texture inventory

Roles were identified from the images and checked in MAME where marked "verified".

| Texture | Role | Size | Depth | Palettes | VRAM x,y | Flash file |
|---|---|---|---|---|---|---|
| `gpct/dance/arroe_16` | step-zone flash (white burst) | 32×32 | 4-bit | 1 | 928,688 | `_unnamed/ca136fcd.bin` |
| `gpct/dance/begin_25` | Beginner: pad diagram | 320×240 | 8-bit | 1 | 800,768 | `_unnamed/3a2b52ec.bin` |
| `gpct/dance/begw1_25` | Beginner: speaker (left) | 68×74 | 8-bit | 1 | 896,512 | `_unnamed/54c74f05.bin` |
| `gpct/dance/begw2_25` | Beginner: speaker (right) | 68×74 | 8-bit | 1 | 896,592 | `_unnamed/970dfbd1.bin` |
| `gpct/dance/dange_25` | DANGER overlay frame 1 | 304×176 | 8-bit | 1 | 624,512 | `_unnamed/7b535e2e.bin` |
| `gpct/dance/dangf_25` | DANGER overlay frame 2 | 304×176 | 8-bit | 1 | 776,512 | `_unnamed/b899eafa.bin` |
| `gpct/dance/dangg_25` | DANGER overlay frame 3 | 304×176 | 8-bit | 1 | 320,512 | `_unnamed/3a153262.bin` |
| `gpct/dance/dangh_25` | DANGER overlay frame 4 | 304×176 | 8-bit | 1 | 472,512 | `_unnamed/c92d2b83.bin` |
| `gpct/dance/endgs_25` | name entry / congratulations | 640×480 | 8-bit | 1 | 576,512 | `_unnamed/911092c7.bin` |
| `gpct/dance/gauge_25` | life gauge colours | 256×8 | 8-bit | 1 | 640,496 | `_unnamed/c52956f4.bin` |
| `gpct/dance/gaugw_25` | life gauge tip | 16×8 | 8-bit | 1 | 768,496 | `_unnamed/0e2779ea.bin` |
| `gpct/dance/gmdi2_25` | difficulty badge (Beginner) | 128×128 | 8-bit | 1 | 832,512 | `_unnamed/da6cffc2.bin` |
| `gpct/dance/gmdif_25` | difficulty badges (Light..Challenge) | 128×256 | 8-bit | 1 | 832,256 | `_unnamed/70878ab6.bin` |
| `gpct/dance/gmob_25` | judgments (PERFECT..MARVELOUS), combo, FAST/SLOW, stage tags | 128×240 | 8-bit | 1 | 960,768 | `_unnamed/dc926a38.bin` |
| `gpct/dance/gover_25` | Try Extra Stage / One More Extra Stage | 256×240 | 8-bit | 1 | 640,0 | `_unnamed/0a6541ee.bin` |
| `gpct/dance/gread_25` | READY / HERE WE GO / CLEARED / FAILED (verified) | 256×240 | 8-bit | 1 | 768,0 | `_unnamed/89428fc2.bin` |
| `gpct/dance/hgove_25` | GAME OVER | 640×480 | 8-bit | 1 | 576,512 | `_unnamed/d5415af9.bin` |
| `gpct/dance/mfrm_25` | gameplay frame: stage bar, score digits, life frame | 320×240 | 8-bit | 1 | 640,256 | `_unnamed/dfc5d573.bin` |
| `gpct/dance/mfrmo_25` | gameplay frame (Oni/Nonstop): time, GAME OVER tags | 320×240 | 8-bit | 1 | 320,768 | `_unnamed/4f3abfc9.bin` |
| `gpct/dance/teppn_25` | EXTREME logo plate (gameplay background) | 304×176 | 8-bit | 1 | 480,768 | `_unnamed/94f893bf.bin` |
| `gpct/dance/wak01_16` | step judgment ring animation 1/7 | 256×240 | 4-bit | 1 | 64,512 | `_unnamed/f01867af.bin` |
| `gpct/dance/wak02_16` | step judgment ring animation 2/7 | 256×240 | 4-bit | 1 | 128,512 | `_unnamed/33d2d37b.bin` |
| `gpct/dance/wak03_16` | step judgment ring animation 3/7 | 256×240 | 4-bit | 1 | 192,512 | `_unnamed/b15e0be3.bin` |
| `gpct/dance/wak04_16` | step judgment ring animation 4/7 | 256×240 | 4-bit | 1 | 256,512 | `_unnamed/52378911.bin` |
| `gpct/dance/wak05_16` | step judgment ring animation 5/7 | 256×240 | 4-bit | 1 | 320,512 | `_unnamed/d0bb5189.bin` |
| `gpct/dance/wak06_16` | step judgment ring animation 6/7 | 256×240 | 4-bit | 1 | 384,512 | `_unnamed/1371e55d.bin` |
| `gpct/dance/wak07_16` | step judgment ring animation 7/7 | 256×240 | 4-bit | 1 | 448,512 | `_unnamed/91fd3dc5.bin` |
| `gpct/demo/begmg_25` | attract: pad diagram | 320×240 | 8-bit | 1 | 800,768 | `_unnamed/bf0b844d.bin` |
| `gpct/demo/btile_25` | EXTREME logo tile (background pattern) | 64×64 | 8-bit | 1 | 912,160 | `_unnamed/a1290f61.bin` |
| `gpct/demo/cgch2_25` | character face (cowboy) | 64×66 | 8-bit | 1 | 768,832 | `_unnamed/5a3f9491.bin` |
| `gpct/demo/cgchk_25` | character face (blond) | 64×64 | 8-bit | 1 | 768,768 | `_unnamed/42aa9448.bin` |
| `gpct/demo/endin_25` | ending: thank you screen | 640×480 | 8-bit | 1 | 512,536 | `_unnamed/a4334b7e.bin` |
| `gpct/demo/endob_25` | ending: credits logos (intercord, KONAMI) | 320×240 | 8-bit | 1 | 640,0 | `_unnamed/878e4a03.bin` |
| `gpct/demo/insb1_16` | how-to-play panel 1 | 160×46 | 4-bit | 1 | 512,858 | `_unnamed/ac56d0d0.bin` |
| `gpct/demo/insb2_16` | how-to-play panel 2 | 160×51 | 4-bit | 1 | 512,858 | `_unnamed/6f9c6404.bin` |
| `gpct/demo/insb3_16` | how-to-play panel 3 | 160×72 | 4-bit | 1 | 512,910 | `_unnamed/ed10bc9c.bin` |
| `gpct/demo/inst4_16` | how-to-play hands | 64×64 | 4-bit | 1 | 512,942 | `_unnamed/1e87cb28.bin` |
| `gpct/demo/inst5_16` | how-to-play finger | 32×48 | 4-bit | 1 | 544,942 | `_unnamed/9c0b13b0.bin` |
| `gpct/demo/klogo_16` | KONAMI logo screen | 640×480 | 4-bit | 1 | 480,512 | `_unnamed/a19c331e.bin` |
| `gpct/demo/padv_16` | parental advisory screen | 320×240 | 4-bit | 1 | 128,768 | `_unnamed/3f897b98.bin` |
| `gpct/demo/pntbk_25` | hidden-items (unlock) status board | 640×480 | 8-bit | 1 | 512,536 | `_unnamed/84af0cd9.bin` |
| `gpct/demo/pntex_16` | unlock board numbers 01-30 | 108×360 | 4-bit | 1 | 868,4 | `_unnamed/e07b5c93.bin` |
| `gpct/demo/pntob_16` | unlock board icons | 320×240 | 4-bit | 1 | 0,768 | `_unnamed/21cc92f2.bin` |
| `gpct/demo/scrbk_16` | BEST RANKING background | 640×480 | 4-bit | 1 | 640,512 | `_unnamed/affd94d1.bin` |
| `gpct/demo/scrob_25` | ranking labels (NONSTOP/ONI single/double...) | 320×240 | 8-bit | 1 | 0,512 | `_unnamed/0a9e0afa.bin` |
| `gpct/demo/toscm_25` | attract: licensed CD ads | 640×480 | 8-bit | 1 | 480,512 | `_unnamed/7625f430.bin` |
| `gpct/demo/treaw_16` | attract: arrow | 160×240 | 4-bit | 1 | 896,768 | `_unnamed/964310d6.bin` |
| `gpct/demo/trend_25` | attract: monitors | 640×480 | 8-bit | 1 | 512,536 | `_unnamed/f5f5f280.bin` |
| `gpct/demo/trklg_25` | KONAMI logo (black) | 320×240 | 8-bit | 1 | 320,512 | `_unnamed/3737704f.bin` |
| `gpct/demo/trtnk_25` | THANK YOU FOR PLAYING | 320×240 | 8-bit | 1 | 320,768 | `_unnamed/137130eb.bin` |
| `gpct/result/orsdl_25` | Oni/Nonstop result: digits | 320×240 | 8-bit | 1 | 544,768 | `_unnamed/221bb3f3.bin` |
| `gpct/result/orsob_25` | Oni/Nonstop result: labels | 320×240 | 8-bit | 1 | 704,768 | `_unnamed/72529806.bin` |
| `gpct/result/rsldl_25` | result: grades AAA..E, player level | 320×240 | 8-bit | 1 | 544,512 | `_unnamed/75f55711.bin` |
| `gpct/result/rslms_25` | result: Try Extra Stage message | 320×96 | 8-bit | 1 | 640,136 | `_unnamed/30f22f5e.bin` |
| `gpct/result/rslob_25` | result: judgment labels, No Data, max combo, SCORE (verified) | 320×240 | 8-bit | 1 | 704,768 | `_unnamed/25bc7ce4.bin` |
| `gpct/result/rslw1_16` | result: groove radar panel | 152×250 | 4-bit | 1 | 832,256 | `_unnamed/6de1fb14.bin` |
| `gpct/select/albm0_25` | licensed-album logos | 320×240 | 8-bit | 1 | 176,512 | `_unnamed/16a470c4.bin` |
| `gpct/select/dslbe_25` | Select Difficulty: Beginner card | 232×176 | 8-bit | 1 | 768,256 | `_unnamed/4583e9ca.bin` |
| `gpct/select/dslch_25` | Select Difficulty: Challenge card | 232×176 | 8-bit | 1 | 512,512 | `_unnamed/cce80c87.bin` |
| `gpct/select/dslhe_25` | Select Difficulty: Heavy card | 232×176 | 8-bit | 1 | 640,256 | `_unnamed/5f6b93a6.bin` |
| `gpct/select/dslli_25` | Select Difficulty: Light card | 232×176 | 8-bit | 1 | 640,0 | `_unnamed/615c5aab.bin` |
| `gpct/select/dslno_25` | Select Difficulty: Nonstop card | 232×176 | 8-bit | 1 | 384,512 | `_unnamed/1d33c8b1.bin` |
| `gpct/select/dslo2_25` | Select Difficulty: tab labels | 256×72 | 8-bit | 1 | 512,688 | `_unnamed/1e106eae.bin` |
| `gpct/select/dslo3_25` | Select Difficulty: NONSTOP tab | 176×48 | 8-bit | 1 | 768,432 | `_unnamed/9c9cb636.bin` |
| `gpct/select/dslob_25` | Select Difficulty: labels, OK | 320×240 | 8-bit | 1 | 0,512 | `_unnamed/94582dfc.bin` |
| `gpct/select/dslst_25` | Select Difficulty: Standard card | 232×176 | 8-bit | 1 | 768,0 | `_unnamed/75e3bbee.bin` |
| `gpct/select/dsnxt_16` | BACK / NEXT DIFFICULTY | 128×64 | 4-bit | 1 | 704,432 | `_unnamed/2de78603.bin` |
| `gpct/select/grnbk_16` | menu background (green grid, EXTREME) | 240×224 | 4-bit | 1 | 320,512 | `_unnamed/d48a352a.bin` |
| `gpct/select/kslob_25` | Select Option labels | 320×112 | 8-bit | 1 | 640,0 | `_unnamed/1fb127bd.bin` |
| `gpct/select/kslwi_16` | Select Option window | 464×94 | 4-bit | 1 | 336,512 | `_unnamed/cdf5780c.bin` |
| `gpct/select/msla2_16` | Select Music: series/genre names | 576×224 | 4-bit | 1 | 384,768 | `_unnamed/8177e32e.bin` |
| `gpct/select/mslal_16` | Select Music: A-Z sort letters | 320×192 | 4-bit | 1 | 464,512 | `_unnamed/7a8b6105.bin` |
| `gpct/select/mslb1_16` | Select Music: wheel bar | 360×38 | 4-bit | 1 | 336,672 | `_unnamed/64220f6a.bin` |
| `gpct/select/mslb2_16` | Select Music: wheel bar (lit) | 360×38 | 4-bit | 1 | 336,712 | `_unnamed/a7e8bbbe.bin` |
| `gpct/select/mslgr_16` | Select Music: groove radar | 128×128 | 4-bit | 1 | 800,384 | `_unnamed/92384f66.bin` |
| `gpct/select/mslic_25` | Select Music: option icons | 320×80 | 8-bit | 1 | 0,848 | `_unnamed/8bdd519c.bin` |
| `gpct/select/mslna_16` | Select Music: RANDOM | 144×64 | 4-bit | 1 | 336,608 | `_unnamed/e7cd9a1c.bin` |
| `gpct/select/mslnb_16` | Select Music: RANDOM (alt) | 144×64 | 4-bit | 1 | 384,608 | `_unnamed/24072ec8.bin` |
| `gpct/select/mslnr_16` | Select Music: ROULETTE | 192×128 | 4-bit | 1 | 640,848 | `_unnamed/ae4f6d9a.bin` |
| `gpct/select/mslob_25` | Select Music: stage, sort, Edit Data labels | 320×240 | 8-bit | 1 | 640,256 | `_unnamed/1a1e254c.bin` |
| `gpct/select/mslta_16` | Select Music: ABC sort banner | 256×80 | 4-bit | 1 | 576,848 | `_unnamed/fe94b97e.bin` |
| `gpct/select/msltg_16` | Select Music: genre sort banner | 256×80 | 4-bit | 1 | 640,768 | `_unnamed/9f71e314.bin` |
| `gpct/select/msltr_16` | Select Music: roulette banner | 256×80 | 4-bit | 1 | 576,768 | `_unnamed/b7164ef8.bin` |
| `gpct/select/mslwi_16` | Select Music: STAGE/SPEED + explanation windows (verified) | 128×128 | 4-bit | 1 | 800,256 | `_unnamed/c85a7afd.bin` |
| `gpct/select/nonhw_25` | Nonstop explanation | 512×360 | 8-bit | 1 | 448,512 | `_unnamed/f0941656.bin` |
| `gpct/select/oniex_25` | Challenge explanation | 512×360 | 8-bit | 1 | 448,512 | `_unnamed/97957c03.bin` |
| `gpct/select/oslwi_16` | course select window | 280×96 | 4-bit | 1 | 448,656 | `_unnamed/ce9079a3.bin` |
| `gpct/select/selb2_16` | menu header stripe | 640×16 | 4-bit | 1 | 640,112 | `_unnamed/657eac24.bin` |
| `gpct/select/selbk_16` | menu background | 640×480 | 4-bit | 1 | 864,512 | `_unnamed/7debacfd.bin` |
| `gpct/select/selhw_25` | how to play (freeze arrow) | 512×360 | 8-bit | 1 | 448,512 | `_unnamed/d8b5a392.bin` |
| `gpct/select/selob_25` | screen titles (Select Style/Difficulty/Music, Result...) and corner icon (verified) | 320×240 | 8-bit | 1 | 160,768 | `_unnamed/d88832d6.bin` |
| `gpct/select/seltu_25` | Let's move on panel | 320×256 | 8-bit | 1 | 704,512 | `_unnamed/93e540f4.bin` |
| `gpct/select/ssld1_16` | Select Style: dancer 1 | 160×256 | 4-bit | 1 | 768,0 | `_unnamed/b0f9a8d9.bin` |
| `gpct/select/ssld2_16` | Select Style: dancer 2 | 160×256 | 4-bit | 1 | 768,256 | `_unnamed/73331c0d.bin` |
| `gpct/select/sslob_25` | Select Style: SINGLE/VERSUS/DOUBLE labels | 320×240 | 8-bit | 1 | 160,512 | `_unnamed/dd8a2eb7.bin` |
| `gpct/select/sslop_16` | Select Style: pads | 640×240 | 4-bit | 1 | 320,512 | `_unnamed/13889acd.bin` |
| `gpct/select/ssls1_16` | Select Style: dancer 1 (selected) | 160×256 | 4-bit | 1 | 640,0 | `_unnamed/9b12cd7f.bin` |
| `gpct/select/ssls2_16` | Select Style: dancer 2 (selected) | 160×256 | 4-bit | 1 | 640,256 | `_unnamed/58d879ab.bin` |
| `gpct/select/sslv1_16` | Select Style: versus dancer 1 | 160×256 | 4-bit | 1 | 704,0 | `_unnamed/aec239a7.bin` |
| `gpct/select/sslv2_16` | Select Style: versus dancer 2 | 160×256 | 4-bit | 1 | 704,256 | `_unnamed/6d088d73.bin` |
| `gpct/select/sslwi_25` | Select Style: window | 320×240 | 8-bit | 1 | 0,512 | `_unnamed/0ac2ea62.bin` |
| `gpct/select/stg1_16` | stage title card | 640×120 | 4-bit | 1 | 640,0 | `_unnamed/0d89d7ee.bin` |
| `gpct/select/stg2_16` | stage title card | 640×120 | 4-bit | 1 | 640,0 | `_unnamed/ce43633a.bin` |
| `gpct/select/stg3_16` | stage title card | 640×120 | 4-bit | 1 | 640,0 | `_unnamed/4ccfbba2.bin` |
| `gpct/select/stg4_16` | stage title card | 640×120 | 4-bit | 1 | 640,0 | `_unnamed/afa63950.bin` |
| `gpct/select/stg5_16` | stage title card | 640×120 | 4-bit | 1 | 640,0 | `_unnamed/2d2ae1c8.bin` |
| `gpct/select/stg6_16` | stage title card | 640×120 | 4-bit | 1 | 640,0 | `_unnamed/eee0551c.bin` |
| `gpct/select/stg7_16` | stage title card | 640×120 | 4-bit | 1 | 640,0 | `_unnamed/6c6c8d84.bin` |
| `gpct/select/stge_16` | Extra Stage title card | 640×120 | 4-bit | 1 | 640,0 | `_unnamed/a762a29a.bin` |
| `lang/japa/blogo_16` | BEMANI logo screen | 640×480 | 4-bit | 1 | 320,512 | `_unnamed/5017a23e.bin` |
| `lang/japa/botan_25` | button prompts | 192×48 | 8-bit | 1 | 896,456 | `_unnamed/aaebe825.bin` |
| `lang/japa/caut_25` | CAUTION screen | 640×480 | 8-bit | 1 | 512,536 | `_unnamed/b03654e8.bin` |
| `lang/japa/dstx2_25` | Nonstop text | 224×40 | 8-bit | 1 | 384,688 | `_unnamed/b72494f8.bin` |
| `lang/japa/dstxt_25` | Select Difficulty explanations | 320×240 | 8-bit | 1 | 160,512 | `_unnamed/d6c1ce92.bin` |
| `lang/japa/hbota_25` | button prompts (select) | 320×80 | 8-bit | 1 | 0,928 | `_unnamed/ba613e2a.bin` |
| `lang/japa/hjoin_25` | 2-player join message | 256×256 | 8-bit | 1 | 768,0 | `_unnamed/a949a854.bin` |
| `lang/japa/hlink_25` | memory card link screen | 640×480 | 8-bit | 1 | 512,536 | `_unnamed/0c38440e.bin` |
| `lang/japa/hmcme_16` | memory card messages | 320×240 | 4-bit | 1 | 816,256 | `_unnamed/6c9d5f2b.bin` |
| `lang/japa/inst0_16` | instructions 0 | 240×32 | 4-bit | 1 | 512,910 | `_unnamed/41e9649e.bin` |
| `lang/japa/inst1_16` | instructions 1 | 160×60 | 4-bit | 1 | 512,640 | `_unnamed/c365bc06.bin` |
| `lang/japa/inst2_16` | instructions 2 | 160×120 | 4-bit | 1 | 512,640 | `_unnamed/00af08d2.bin` |
| `lang/japa/inst3_16` | instructions 3 | 160×63 | 4-bit | 1 | 512,700 | `_unnamed/8223d04a.bin` |
| `lang/japa/inst_25` | instructions sheet | 320×240 | 8-bit | 1 | 640,768 | `_unnamed/de0f6919.bin` |
| `lang/japa/lhowt_25` | HOW TO PLAY (large) | 240×48 | 8-bit | 1 | 512,810 | `_unnamed/2fe23d21.bin` |
| `lang/japa/ljoin_25` | 2-player join message | 256×256 | 8-bit | 1 | 640,0 | `_unnamed/aa2ca9fb.bin` |
| `lang/japa/mcmes_16` | memory card messages | 160×160 | 4-bit | 1 | 912,0 | `_unnamed/acd9c7b2.bin` |
| `lang/japa/mstxt_25` | groove radar labels, information box | 120×240 | 8-bit | 1 | 320,768 | `_unnamed/5887c622.bin` |
| `lang/japa/showt_25` | HOW TO PLAY (small) | 160×42 | 8-bit | 1 | 512,768 | `_unnamed/e5e23066.bin` |
| `lang/japa/sstxt_25` | Select Style explanations | 320×240 | 8-bit | 1 | 320,768 | `_unnamed/9f13cdd9.bin` |
| `lang/japa/title_25` | title logo (verified) | 640×480 | 8-bit | 1 | 512,536 | `_unnamed/e06fde41.bin` |
| `lang/japa/warn_16` | WARNING screen | 640×480 | 4-bit | 1 | 320,512 | `_unnamed/0a303cc5.bin` |
| `tim/arrow/arrow_16` | step arrows (note skin) | 128×64 | 4-bit | 1 | 896,688 | `_unnamed/7df2c54a.bin` |
| `tim/arrow/hold_16` | freeze arrows (16 colour variants) | 256×256 | 4-bit | 16 | 960,512 | `_unnamed/433508f1.bin` |
| `tim/nfont/ac0808` | font: ac0808 | 48×128 | 4-bit | 16 | 896,256 | `_unnamed/c303a23e.bin` |
| `tim/nfont/ac1112` | font: ac1112 | 72×192 | 4-bit | 16 | 976,256 | `_unnamed/e7f37966.bin` |
| `tim/nfont/ac1616` | font: ac1616 | 96×256 | 4-bit | 16 | 996,256 | `_unnamed/f414c65b.bin` |
| `tim/nfont/nm1220` | font: nm1220 | 12×200 | 4-bit | 16 | 896,0 | `_unnamed/4151c5e4.bin` |
| `tim/nfont/nm2020` | font: nm2020 | 20×256 | 4-bit | 16 | 952,0 | `_unnamed/5082b0ec.bin` |
| `tim/nfont/nm2422` | font: nm2422 | 24×256 | 4-bit | 16 | 904,0 | `_unnamed/298e5002.bin` |
| `tim/nfont/re1624` | font: re1624 | 16×240 | 4-bit | 16 | 848,0 | `_unnamed/ab1e66f8.bin` |
| `tim/nfont/re2424` | font: re2424 | 48×240 | 4-bit | 16 | 856,0 | `_unnamed/bacd13f0.bin` |
| `tim/nfont/sc1216` | font: sc1216 | 12×192 | 4-bit | 16 | 900,0 | `_unnamed/0dbb2930.bin` |
| `tim/nfont/sc1616` | font: sc1616 | 16×240 | 4-bit | 16 | 840,0 | `_unnamed/64b7c9de.bin` |
| `tim/nfont/sc2020` | font: sc2020 | 20×220 | 4-bit | 16 | 880,8 | `_unnamed/3164c75c.bin` |
| `tim/wfont/acxx12` | font: acxx12 | 128×128 | 4-bit | 16 | 992,0 | `_unnamed/e10efb53.bin` |
| `tim/wfont/acxx16` | font: acxx16 | 128×128 | 4-bit | 16 | 960,0 | `_unnamed/e90efb53.bin` |
| `tim/wfont/acxx18` | font: acxx18 | 160×176 | 4-bit | 16 | 800,0 | `_unnamed/f50efb53.bin` |
| `tim/wfont/acxx20` | font: acxx20 | 192×192 | 4-bit | 16 | 908,256 | `_unnamed/c4026037.bin` |
| `tim/wfont/acxx28` | font: acxx28 | 256×256 | 4-bit | 16 | 768,0 | `_unnamed/c0026037.bin` |
| `tim/wfont/nmxx32` | font: nmxx32 | 64×192 | 4-bit | 16 | 960,256 | `_unnamed/034ff5ba.bin` |
| `tim/wfont/rexx16` | font: rexx16 | 256×128 | 4-bit | 16 | 960,128 | `_unnamed/9308c094.bin` |

## Menu flow

The game loop's state lives in four words at `0x8011a2a0`. Each level is an enter/update/exit
table of function pointers, indexed by the state:

- **update** returns the next state;
- when the state changes, the old state's **exit** runs, then the new one's **enter**;
- the top level is dispatched by `FUN_8001c830` once per frame.

| Variable | Dispatcher | Tables (enter / update / exit) | States |
|---|---|---|---|
| `0x8011a2a0` top | `FUN_8001c830` | `0x800d887c` / `0x800d888c` / `0x800d889c` | 4 |
| `0x8011a2a4` mode | `FUN_8001fdb4` | `0x800d88d0` / `0x800d88dc` / `0x800d88e8` | 3 |
| `0x8011a2a8` sequence, in attract | `FUN_80022780` / `FUN_800226ac` | `0x800d8ad0` / `0x800d8afc` / `0x800d8b28` | 11 |
| `0x8011a2a8` sequence, in a game | `FUN_80025f70` / `FUN_80025df8` | `0x800d8b54` / `0x800d8b90` / `0x800d8bcc` | 15 |
| `0x8011a2ac` sub-screen | `FUN_80027350` | `0x800d8c9c` / `0x800d8cc0` / `0x800d8ce4` | 9 |

The values below were logged in MAME with `DDRS_WATCH=8011a2a0,8011a2a4,8011a2a8,8011a2ac`
(new in `navigate.lua`), against screenshots:

- a 14-minute session: boot, attract, coin, mashed Start and arrows;
- 3 stages, game over, then back to attract.

**Top `0x8011a2a0`:**

| Value | Phase |
|---|---|
| 0 | boot/self-check |
| 1 | NOW LOADING (flash/CD load; starts about 90 s after power-on) |
| 2 | loading, part 2 |
| 3 | running |

**Mode `0x8011a2a4`:**

| Value | Phase |
|---|---|
| 0 | attract |
| 1 | CAUTION screen after a credit and Start |
| 2 | game session (menus, stages, results) |

When the session ends it goes 2 → 0.

**Attract (`a4` = 0): `a8` runs the demo loop.** The order is 0 → 1 → 2 → 3 → 7 → 9 → 8 →
10 → 6 → 0.

| `a8` | Screen | Approx. time |
|---|---|---|
| 0 | WARNING (`lang/japa/warn_16`) | 10 s |
| 1 | KONAMI logo (`gpct/demo/klogo_16`) | 6 s |
| 2 | BEMANI logo (`lang/japa/blogo_16`) | 6 s |
| 3 | licensed-CD ads (`gpct/demo/toscm_25`) | 6 s |
| 7 | title (`lang/japa/title_25`) | 8 s |
| 9 | how-to-play demo ("このゲームは足を使います") | 26 s |
| 8 | demo play, with a song and its video | 30–50 s |
| 10 | BEST RANKING (`gpct/demo/scrbk_16`, `scrob_25`) | 30–50 s |
| 6 | hidden-items status board (`gpct/demo/pntbk_25`) | 17 s |
| 4, 5 | not seen | |

`a8` = 10 alternates with the demo play.

`0x8011a2ac` counts attract loops (1, 2, 3 …); it probably picks which demo and ranking are
shown.

**In a game (`a4` = 2):**

- `ac` steps through the menus:
  - observed 0 → 7 → 1 → 2 → 4 → 3 → 6 → 8 for the first stage;
  - then 4 → 6 → 8 for each later stage.
  - With Start mashed every 3 s, Select Style, Difficulty and Music each passed in 1–4 s.
  - Start-mashing makes the exact screen per value uncertain:
    - 7 / 1 are the style and difficulty menus (green background);
    - 2 / 4 / 3 are Select Music and the stage card ("1st Stage", `gpct/select/stg1_16`);
    - 6 / 8 are gameplay.
- `a8` is the stage phase:
  - 0 / 1: menus;
  - 2 → 4 → 5: loading, READY, playing;
  - 5 → 6 → 7: song end, result;
  - after the last stage: 6 → 11 → 12 → 8 → 14 → 10 (game over, name entry, ranking).
  - Then `a4` goes to 0 and `a8` = 10 → 6: the ranking and the unlock board, back in
    attract.

**Cheap knobs (documented, not changed):**

- Attract screen lengths are timers inside each attract state's update function (table
  `0x800d8afc`).
  - Skipping a screen: make the update of the state before it return the state after it.
    For example, make WARNING (0) return 2 instead of 1 to drop the KONAMI logo.
  - Or patch the corresponding pointer in the enter/update/exit tables so a state does
    nothing.
- The order of the attract loop is in those update functions (`0x800228d0`, `0x800229f0` …),
  each one returning the next state number.
- Menu timers (the Select Music countdown, "99") belong to the game-session states (tables at
  `0x800d8b54` / `0x800d8c9c`).
- None of this is patched yet. A change would go in `tools/patch/`, like the unlock and
  song-cap patches, with an option on `build`.

## Gaps

- The second u32 of each bind record, and `subbind.bin`.
- The exact menu screen for each `0x8011a2ac` value (needs a run that waits on each screen
  instead of mashing Start), and the timer variables and constants.
- `wfont_w.bin` glyph metrics: if a font is redrawn with different glyph widths, the metrics
  must change too.
- Dancer/character data (38 raw blocks, `data/anime`, `data/chara`).
- Textures not seen in the test run: fonts, and the Oni/Nonstop screens.
