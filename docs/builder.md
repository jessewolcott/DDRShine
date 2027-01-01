# The builder: engine × song list × theme

A build combines three choices:

| Choice | What it is | Where it's set |
|---|---|---|
| **Engine** | Which game program runs the disc: `extreme`, `max2`, `max`, `5th` or `4thplus` | The workspace, made by `extract --mix`; its `manifest.json` records the mix |
| **Song list** | Any mix's stock list as a starting point ("restore stock list" works as a version selector), then add or remove songs | `library restore --from MIX`, `library add-mix`, `library add/remove` |
| **Theme** | Any mix's UI textures, mapped onto the engine's own textures | `build --theme MIX` or `build --theme FOLDER` |

Konami data never goes into git. ISOs, exports, themes and builds all live under `Source/`.

## Song sources

Every mix's songs are exported in one shared format (see [mix-export.md](mix-export.md)).
`tools/mixes/songs.py` resolves them from these roots, in order:

1. `DDRSHINE_EXPORTS` (an `os.pathsep` list);
2. `Source/songs`;
3. `Source/exports` (the extractors' default output).

If two roots hold the same mix and code, the first root wins.

```
python tools/mixes/songs.py mixes                         # songs per mix
python tools/mixes/songs.py catalogue                     # writes catalogue.json
python tools/mixes/songs.py export-workspace WS OUTROOT   # export an engine's own stock songs
```

The MAX2 and older mixes are exported from the DVD by `superdisc.py`.
`export-workspace` adds an engine's own disc: Extreme gives 239 songs, and its `ddre` and `rand` system records are skipped.
`library add-mix` with no roots given uses every root above.

## Version selector

```
python tools/ddrshine.py library restore                       # back to the engine's stock list (unchanged)
python tools/ddrshine.py library restore --from max2           # MAX2's stock list on this engine
python tools/ddrshine.py library restore --from 3rdplus --from 4thplus   # lists combine
python tools/ddrshine.py library restore --from max2 --dry-run # writes the report only
```

`--from` works as follows:

- An engine stock song stays if the chosen lists include it: either it's the engine's own mix, or the same song (by code or title) is in a target export.
- Every other stock song is removed. Extra Stage and Encore songs (EXTRA_IDS) are never touched.
- The rest are imported with `add-mix`: mainline mixes newest first, then Solo, then spin-offs.
- The limits are respected: song cap (`--max-songs`, by default the engine's own), flash file count and card space. Files freed by removed songs count as room.
- Anything that didn't fit is listed as "left out by the limits" in `mix-import-report.txt`.

## Themes

```
python tools/mixes/themes.py export-all          # Source/themes/<mix>/ (PNG + palettes + theme.json)
python tools/mixes/themes.py coverage max2 --workspace WS
python tools/ddrshine.py build --theme max2      # map MAX2's textures onto this engine
python tools/ddrshine.py build --theme Source/theme   # an edited engine theme folder, as before
```

How mapping works (`tools/mixes/themes.py`):

- Each engine texture looks for a **counterpart** in the source mix: the same name, an entry in `HAND_MAP`, or the same name with the other depth suffix (`mslta_16` ↔ `mslta_25`).
- A counterpart a few pixels off (≤4 in each direction, e.g. `mslb1_16` 360×40 ↔ 360×38, `showt_25` 160×43 ↔ 160×42) is **cropped or padded** at the top-left, not scaled, so its sprites stay where the engine's UVs expect them.
- Otherwise a counterpart of another size is **scaled** only if its aspect ratio is within 10% of the engine's. A texture whose shape changed (`kslob_25` 320×240 ↔ 320×112, `rslw1_16` 160×128 ↔ 152×250, `pntob_16`, `oslwi_16`, `kslwi_16`, MAX's `dsl*_25` 192×168) is an atlas with another layout; squashing it misplaced every sprite, so it keeps the engine's own. Scaling keeps alpha binary (no half-transparent fringe turned into STP colour). Font and text atlases (`tim/…`, `lang/…` apart from the logo and `showt`) and multi-palette textures are never scaled. See `docs/theme.md` "Theme swaps: fit".
- **Atlases laid out differently** under the same name and size (EXTREME's result atlas `rslob_25` starts with MARVELOUS and spaces its digits 24 px apart; MAX2's starts with PERFECT, 20 px) are mapped **sprite by sprite** from the rectangle tables in `tools/mixes/theme_rects.py` (`RECTS`): the engine's own picture is the base and each source sprite is pasted into the cell where the engine samples it; sprites the source lacks stay the engine's. Tables exist for the EXTREME result atlas and groove panel (from MAX2, MAX, 5th), MAX's screen titles, the option mini-labels and radar captions (EXTREME ↔ MAX2/MAX), 5th's gameplay score digits, and Select Difficulty among EXTREME, MAX2 and MAX (`DIFFSEL`: cards, labels, OK sprites, captions by meaning; see docs/theme.md "Select Difficulty"). Atlases known to differ with no table yet keep the engine's own (`KEEP_OWN`: Select Style among EXTREME/MAX2/MAX, Best Ranking, the series logos). On the 5th and 4thplus engines, `OLDER_RECTS` maps shared sprites by meaning (stage labels, judgment words, READY..FAILED, SINGLE/VERSUS/DOUBLE, screen titles, GAME OVER, 5th's attract title and WARNING cards) and `TINT` recolours the engine's own frames to the theme's panel and accent colours (`theme_tones`); see docs/theme.md "Older engines". `NEUTRAL` textures with no counterpart that clash with every theme (EXTREME's white groove panel) are drawn dark grey, and `BLANK_RECTS` clears single engine sprites (the 1P tag on EXTREME's blanked lime stripe). `KEEP_RECTS` puts single engine sprites back over a mapped texture when the theme's mix has no such sprite (EXTREME's MARVELOUS!!, FAST and SLOW in the gameplay judgment atlas `gmob_25`), or where the screen relies on an opaque engine sprite to wipe what it drew the frame before (Select Music's foot-rating panel in `mslob_25`: without it the feet of earlier songs stayed on screen, GitHub issue #4).
- The groove radar (`mslgr_*`) is fitted by its drawn area: the source's ring is scaled onto the engine's ring, since the engine plots its polygon at its own radius.
- Colours are reduced to the engine texture's depth when needed. Palettes are copied when their counts match.
- Everything else keeps the engine's own texture. If a texture fails to encode, the engine's own texture is put back.
- The mapped folder is `<out>/theme-mapped/`. Its `coverage.json` lists each screen, plus what was resized, renamed or skipped.
- A themed texture can compress bigger than the stock one. When the onboard flash is full, `build` puts the file on the PC card (the file table names each file's device) and lists it under `to_card` in `build-report.json`.

The engine's own art ships byte-for-byte as `.tim` files, so song banners and wheel art always come from the song, not the theme.

Bind tables: `data/tex/rembind.bin` for 4th Plus and later, `data/all/texbind.bin` for the 3rd-era discs.
DCT and Disney's Rave have no bind table, so they have no theme.

### Coverage matrix (mapped / engine textures)

Each row is a theme and each column is the engine it was mapped onto:

| Theme ↓ / engine → | extreme | max2 | max | 5th | 4thplus |
|---|---|---|---|---|---|
| extreme | — | 112/130 | 98/112 | 72/146 | 50/241 |
| max2 | 114/151 | — | 106/112 | 72/146 | 50/241 |
| max | 100/151 | 106/130 | — | 74/146 | 51/241 |
| 5th | 60/151 | 59/130 | 61/112 | — | 38/241 |
| 4thplus | 35/151 | 34/130 | 35/112 | 38/146 | — |

Rerun 2026-12-20 with `themes.py coverage` against `Source/refs/ws-<engine>`. The fit rules (atlases with another shape keep the engine's own, a few pixels off is cropped, not scaled) lowered some figures slightly from the previous run; the textures dropped had been squashed and looked wrong. The greenbar change (EXTREME's `selb2_16` blanked) doesn't count as a mapped texture. The EXTREME row and the max2/max cells of the EXTREME column were recounted after the sprite-rectangle change (2026-12-20): atlases now kept as the engine's own (`KEEP_OWN`) no longer count as mapped.

Before scaling and counterpart names, the extreme column was 109 / 98 / 58 / 32. The low figures on the 5th and 4thplus engines reflect real differences: those engines have many screens (and 4th Plus a whole 3rd-era-style set of fonts) that newer mixes don't have under any name. Since 2026-12-30 their frames take the theme's colours (`TINT`) and shared sprites map by meaning (`OLDER_RECTS`), which raised the 5th and 4thplus columns for the extreme, max2 and max themes (rerun with `themes.py map`); the 5th and 4thplus rows weren't recounted.

A 3rd-era look on a newer engine would need hand-made mappings between texture names (a name table per screen). That isn't built.

## Build options

| Option | Engines | Meaning |
|---|---|---|
| `--songcap N` | extreme (248..505), max2 (120..179) | Patch the program for up to N songs |
| `--marvelous` | max2, max, 5th | Shows steps within EXTREME's MARVELOUS window (±2 ticks) as MARVELOUS!! (display only; scored as PERFECT). See [mods.md](mods.md#marvelous-on-older-engines-build---marvelous) |
| `--speed-menu` | extreme | Adds the TRICK course's speed (x0.25 in `tools/patch/speed.py`) to Select Option's speed row |
| `--unlocks all\|stock` | extreme | `all`: everything unlocked (Clarity's default); `stock`: Extreme's play-count unlocks ([unlocks.md](unlocks.md)) |
| `--theme MIX\|FOLDER` | all | See above |
| `--loading-name NAME` | extreme | The name under NOW LOADING at boot (1-11 capitals; `stock` keeps EXTREME PRO). Default: OMNI when the library differs from stock (`tools/patch/loadname.py`) |
| `--menu-music MIX[:CODE,...]` | any | Menu music (attract, Select Style to Select Music, course select, how to play, results, stage end, ranking, name entry) from `extreme`, `max2`, `max`, `5th` or `4thplus`, or `theme` for the `--theme` mix's. Matched by record code; tracks the mix lacks keep the engine's own. The new tracks get the bytes of the ones they replace plus the preload cache's free space, re-encoded at one common bitrate when they don't fit. `MIX:sele,staf` swaps only those tracks (`tools/menumusic.py`, [sound.md](sound.md)) |
| `--title-strips DIR\|theme` | EXTREME | Title strips (the song's row on the Select Music wheel) from `DIR/<code>.png`, 192x32, for every song in the build that has one, stock or imported; reduced to 16 colours without dithering. `theme` is `Source/wheelart/generated/<--theme>/title_strip/`, where strips made with Claude Design go (`tools/wheelart.py design` writes the style and song list for each theme; see [wheelart.md](wheelart.md)). Songs with no PNG keep their own strip. A stock strip also changed by the workspace, theme or remaster is an error |
| `--banners DIR\|generated` | EXTREME | Song banners (the big Select Music banner and the small one) from `DIR/banner/<code>.png` (256x80) and `DIR/banner_small/<code>.png` (128x40; the big one scaled if missing), for every song in the build that has one, stock or imported; 256 colours. `generated` is `Source/wheelart/generated/banners/`, written by `tools/banners.py`: the best art any of a song's mixes has, recomposed logos for 3rdMIX/EuroMIX/Solo, framed 5thMIX jackets, and drawn banners for songs with no art. Songs with no PNG keep their own banner |
| `--announcer MIX\|PACK.json` | EXTREME | Announcer voice from any mix with a voice source (`max2`, `max`, `euromix2`, `5th`, `4thplus`, `3rdplus`, `3rdkorea`, `euromix1`, `solo2000`, `dr`, `dct`, `tkd`; or `theme`), matched slot by slot by role (`tools/mixes/announcer_roles.json`; a missing role uses its parent role, else EXTREME's clip; flagged clips are never used), resampled to EXTREME's 16 kHz, or a voice pack from the app's Voice tab naming the clip for each slot. Effects stay; slots without a match keep EXTREME's clip. The SPU bank is rewritten on the PC card before the layout and checked against the program's boot validation (`tools/announcer.py`, [sound.md](sound.md)) |
| `--default-name NAME` | extreme, max, max2 | Score name for players who enter none (1-4 characters; `stock` keeps DDR). Default: OMNI for a changed library |
| `--default-sort auto\|new\|version\|abc\|bpm\|popular` | extreme | The sort Select Music opens in; auto: version for a changed library or with `--folders` |
| `--folders FILE` | extreme | Custom Select Music folders (CONSOLE, LICENSED, ...) in the version sort, next to the version folders, from a JSON or TSV list. See [Custom folders](#custom-folders---folders) |
| `--memcard auto\|off\|stock` | all | Memory cards and the edit-data card; auto: off for a changed library ([memcard.md](memcard.md)) |
| `--art-cd auto\|off\|added\|all` | extreme | Song backgrounds from the CD instead of flash |
| `--courses stock\|omni\|FILE` | extreme | MAX2/EuroMIX2 courses in verified-safe slots ([courses.md](courses.md)) |
| `--filetable` | extreme | Up to 3,071 flash files (automatic when needed) |
| `--library FILE`, `--remaster DIR`, `--open-on CODE` | all (open-on: extreme) | Another song list; another remaster folder; Select Music opens on one song (tests) |

## Custom folders (`--folders`)

EXTREME's version sort (the omnimix default) files every song under one folder. With
`--folders FILE` the build chooses that folder: songs matched by a custom folder go there, and
every other song stays in its version folder.

```sh
python tools/ddrshine.py build --songcap 505 --folders myfolders.json
python tools/folders.py check myfolders.json                      # parse only
python tools/folders.py preview labels.png "LICENSED" "KONAMI|ORIGINALS"
```

The list is JSON or TSV (one folder per line: name, a tab, then items):

```json
{"place": "first",
 "folders": [
  {"name": "LICENSED", "licensed": true},
  {"name": "CONSOLE", "mix": ["cs-*"]},
  {"name": "OTHER BEMANI", "version": ["beatmania", "beatmania IIDX", "beatmania III", "pop'n music",
     "GuitarFreaks/drummania", "Dance Maniax", "Keyboardmania", "ParaParaParadise", "MAMBO A GO GO"]}]}
```

```
@place	first
LICENSED	licensed
CONSOLE	mix:cs-*
KONAMI|ORIGINALS	abso maxx max3
```

| Rule (JSON / TSV) | Songs |
|---|---|
| `songs` / a bare code | those song codes |
| `mix` / `mix:GLOB` | imported from that mix (library.json `mix`: `max2`, `5th`, `cs-*` for the console discs) |
| `version` / `version:NAME` | in that version folder (names as in `mdb.SERIES_BITS`; `_` for a space in TSV) |
| `licensed` | licensed songs (record icon 26..29, the game's own licensed-song test) |
| `stock`, `added` | the engine's own songs; every imported song |

- A song is in **one** folder: the first custom folder that matches it, else its version folder. A
  custom folder takes its songs out of their version folders. Version folders left empty disappear.
- `place`: custom folders `first` or `last` (default) in the wheel; version folders keep their
  stock order. A folder with no songs in the build is left out. Songs with no series bit (stock:
  a garbled 21st label) get an `OTHER` folder.
- `|` breaks a name onto two lines; a long name wraps at a space. Labels are drawn by
  `tools/folders.py` (Arial Black, an orange ramp with a black outline like the stock labels),
  reduced to the label texture's own 16 colours, so they follow a `--theme` palette too. The build
  writes `folder-labels.png` (the whole label texture) next to the images.

**How it works.** In the stock version sort the wheel builder (`FUN_8007ebc4`) gives each song a
group key, 0x41 + the index of its lowest series bit from 0x200 up, and regroups the wheel by that
key. The label drawer (`FUN_8007fbac`) draws entry key − 0x41 of a 20-entry table at `0x800159b0`:
texture slot 71 (`gpct/select/msla2_16`, 576×224, 3×7 cells of 192×32) and the cell's u, v. The 21st
cell (u 384, v 192) is unused. `tools/patch/folderwheel.py` (9 words, checked against the stock
bytes) makes the key 0x40 + n, where n is the folder number the build writes above the title rank
in record `+0x1a` (`rank | n << 10`, see `wheelsort.py`), masks the rank back out for the ABC sort,
and points the drawer at a new table in the now-unused series-bit chain (`0x8007f2c8`). The build
fills that table: version folders keep their stock cells, custom folders get generated art in free
cells.

**Limits.**

- Label cells: 21 in `msla2_16`. Version folders that still hold songs keep theirs, so custom
  labels get the spare cell plus the cells of version folders the build empties. In a full
  omnimix all 20 version folders are used: one custom folder fits as is; more need a rule that
  empties version folders (the `OTHER BEMANI` example frees nine). The build stops with a message
  when the labels don't fit.
- At most 33 folders in all (the table's room).
- A song can't be in two folders (the wheel keys are per song id, not per wheel row).
- EXTREME only. MAX2's wheel builder has the same sort-key code (`0x8007b894`, [mdb.md](mdb.md)), but its version sort and label table haven't been examined.
- Builds without `--folders` don't run any of this; the program words stay stock.

**Verified in MAME (2026-12-30)**, with `tools/mame/lua/foldercheck.lua` (it logs each folder's key
and songs, opens every folder, then plays the first song of one) and the example list above. Runs
are under `Source/agents/folders/` (not in git):

| Build | Folders | Result |
|---|---|---|
| Stock list, `--songcap 505` | LICENSED (55), OTHER BEMANI (57), then the 11 version folders still used (CONSOLE has no songs and is left out) | 13 folders, keys 0x41..0x4d. Every folder's songs match the records exactly and in title order (240 songs). B4U from LICENSED played to its stage end |
| Omnimix, 194 imports (`add-mix Source/exports`), `--songcap 505` | LICENSED (152), CONSOLE (19), OTHER BEMANI (57) + 11 version folders | 14 folders. All match the records except the four long versions (HOT LIMIT, B4U glorious style, DYNAMITE RAVE Long, OOPS!), which the stock long-song rule hides on stage 1. A Stupid Barber (from the North American PS2 EXTREME disc) played from CONSOLE to the Result screen; the 3rdMIX folder etc. open as before |
| Stock list, `--default-sort abc` with the folder bits in `+0x1a` | 24 letter folders | Every letter in title order (the rank mask works) |

## Saved builds and discs

`build --save NAME` (or `builds save`) keeps a build under `Source/builds/NAME`. `disc` bundles
saved builds and SuperDisc mixes into one installer disc, each build with its own CD folders.
See docs/superdisc.md (how the installer works) and docs/workflow.md (the end-to-end steps).

## The app

`app/` (see [app/README.md](../app/README.md)) offers:

- an **engine** selector in the header, which offers to extract that engine's workspace if it's missing (`Source/workspace-<engine>`);
- **Restore stock list from…** next to Restore;
- a **theme** picker (edited theme, or any mix) and **songcap** and **speed menu** options in Build;
- the **loading screen name** in Build, and every other build option above under **More options**
  (each greyed out on engines it doesn't patch). The loading and score names suggest OMNI while the
  library differs from stock, until you type your own.

## Limits

| Engine | Song cap | Other limits |
|---|---|---|
| extreme | 248 by default; `--songcap` up to 505 | flash file table 3,071 entries and CD directories of 32 sectors with the big-library patch ([file-table.md](file-table.md)); card space |
| max2 | 119 stock; `--songcap` up to 179 | ids 120..255 are taken by extras |
| max | 119 (program bounds ids at 0x78, stock ships 42); mdb room 25,600 B, mp3_tab 320 entries | adds without a patch: [mix-max.md](mix-max.md) |
| 5th, 4thplus | stock counts | see [mix-5th.md](mix-5th.md), [mix-4thplus.md](mix-4thplus.md) |

## Verified (MAME, 2026-12-19)

Runs are under `Source/agents/integrate/` (not in git).

| Case | Build | Result |
|---|---|---|
| Stock invariance | `chk-extreme`, `chk-max2`, `chk-5th`, `chk-4thplus` | Extreme: 8GP differs from the base in 4,154 bytes (checksums, as before), 8C identical. MAX2 7G/7C, 5th 5G/5C and 4th Plus 4PG/4PC are byte-identical to their earlier stock builds |
| MAX2 engine + Extreme songs + Extreme theme | `b-c`: 10 Extreme imports, `--songcap 160 --theme extreme` | Extreme's green Select Music on MAX2. `test --song aaaa` found A (id 117), played it and reached the Result screen (`b-c/play_sheet.png`) |
| Extreme engine + stock list + 5 MAX2 songs + MAX2 theme | `b-a1` | MAX2's How To Play and Select Music look, wheel normal, a song played (`b-a1/play_sheet.png`). Navigation to the added song wasn't confirmed (see below) |
| Extreme engine + MAX2 stock list (`restore --from max2`) + MAX2 theme | `b-a`: 124 kept, 117 removed, 11 added | MAX2 look, but the wheel shows only ROULETTE. The same happens without the theme (`b-a0`). **Open bug**, below |
| Extreme engine + 2 3rdMIX PLUS songs + Extreme theme | `b-b`, `b-b2` (`--songcap 300`) | Builds and boots, wheel normal, imports check PASS. The test script couldn't reach the new songs on the wheel within the select timer, so they weren't played |

### Open problems

- **Large removals leave a ROULETTE-only wheel on Extreme.** This shows up with a full `restore --from` (100+ stock songs removed), and with 81+ added songs. Ruled out so far: mp3_tab relocation, version-folder bits, the streamed-preview count. One lead: removing songs compacts `mp3_tab.bin`, so the 8 system entries or the stock songs' mp3 indices may move. Until this is fixed, keep the stock list and add songs (`restore`, then `add-mix --limit N`), or remove only a few.
- **Testing on Extreme's wheel:** `test --song` scrolls right once a second, and the 99 s select timer runs out before it gets round a 240+ song wheel. On MAX2 it works.
- **32 kHz previews** (all of EuroMix 2, some others) stop MAME when the wheel scrolls onto them. OMNISCALE's branch resamples them to 44.1 kHz at import.
