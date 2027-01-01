# Testing: the stock check and the test battery

Two tools check the builder end to end. Both need your own disc images under `Source/` and a
MAME build with the 573 driver (see [workflow.md](workflow.md)).

## Stock check: `tools/stockcheck.py`

```
python tools/stockcheck.py               # every engine
python tools/stockcheck.py max2 5th      # some
```

For each engine it keeps a pristine workspace in `Source/refs/ws-<mix>` (extracted on first use
and never edited), builds it with no changes, and compares the result with the flash images on
the source disc. A stock build may differ only by its checksum block, so the onboard image must
differ by exactly that block's byte count and the PC card image must be identical. The checksum
block is `boot/checksum.dat` at `0xFE0000`, which the build recomputes, plus the spare bytes at
`0xFEF000` that balance block 0x7f. Only the test menu's FLASH ROM CHECK reads it
([disc-map.md](disc-map.md), "boot/checksum.dat"):

| Engine | Onboard image | Bytes a stock build changes | Card image |
|---|---|---|---|
| EXTREME | `8GP` | 6,491 | `8C` identical |
| MAX2 | `7G` | 3,625 | `7C` identical |
| MAX | `6G` | 3,888 | `6C` identical |
| 5thMIX | `5G` | 3,890 | `5C` identical |
| 4thMIX PLUS | `4PG` | 3,625 | `4PC` identical |

EXTREME's count is the checksum block (4,154 bytes) plus the patches every EXTREME build gets,
stock or not: the operator-menu fix (testmenu), fastlookup and wheelsort. `main` at `a487026` gives
6,491 too.

Run it after any change to the build path. Every merge since it was added has passed.

## Test battery: `tools/battery.py`

```
python tools/battery.py --list                      # the cases
python tools/battery.py                             # build and MAME-test every case
python tools/battery.py --only stock-max2 omni-max  # some
python tools/battery.py --no-mame                   # builds and byte checks only (about 1 hour)
python tools/battery.py --report                    # rewrite the table from saved results
```

Each case starts from a copy of the engine's pristine workspace (`Source/agents/battery/ws-<mix>`,
copied from `Source/refs`), resets its song list to stock, runs the case's `library` commands,
builds, and then installs and boots the build in MAME with the song-select harness
(`ddrshine.py test --song CODE`). Results land in `Source/agents/battery/<case>/result.json`
with a contact sheet (`sheet.png`), and the whole table in `results.md` and `results.json`.
A case that already has a result is skipped unless `--force`.

What each column means:

- **library**: the case's `library` commands ran without an error, including a song that
  `add-mix` reported it couldn't convert (`  ! ...`), which doesn't change its exit code.
- **build**: `ddrshine.py build` succeeded.
- **stock bytes**: stock cases only; the same comparison as the stock check.
- **install+boot**: the SuperDisc-style install and the power cycle in MAME finished.
- **select music**: the game's scene variable reached Select Music (or, on a mix without one,
  the highlighted-song address left 0xffff).
- **song reached**: the harness highlighted the case's target song and pressed START.
- **played**: the scene variable entered the stage with the target song selected.
- **stage end**: the stage ended (CLEARED or FAILED, scene 5). A hang never gets there.

**Result** is PASS when no step failed and, for a case with a target song, the harness saw it
highlighted, played and its stage end, all read from RAM by `navigate.lua`; contact sheets
are for looking, not for the verdict. "Scenes seen" says "(Result shown)" when the Result screen
followed; the harness mashes arrows, so a stage is often FAILED and, on a first stage, goes to GAME
OVER instead. `review.json` notes, if present, are only shown. `--report` re-reads each case's
`build/mame_play.log`.

### How the harness reads the game state

Every engine keeps its current screen in one u16, the *scene* variable. The values are the same on
all five engines (title 0x1e, caution 0x1c, Select Style 9, Select Difficulty 0xd, Select Music
0xc, how-to-play demo 3, stage intro 1, the stage 4, CLEARED/FAILED 5, Result 6; 5thMIX's Select
Character is 0xb). The addresses came from MAME RAM dumps (EXTREME, MAX, 5thMIX) and from the
program: it is the address with the most `sh` stores of those constants (MAX2, 4thMIX PLUS).

| Mix | Scene (u16) | Highlighted song |
|---|---|---|
| EXTREME | `0x800f0028` | `0x800ebf44` (u32) |
| MAX2 | `0x800e68d8` | `0x800e68f6` |
| MAX | `0x800d9758` | `0x800d4754` |
| 5thMIX | `0x800d8c88` | `0x800d8ca0` |
| 4thMIX PLUS | `0x800e8640` | `0x800e8656` |

`tools/mixes/mixprofile.py` passes them as `DDRS_STATE_ADDR` / `DDRS_STATES`; `navigate.lua` logs
`ddrshine: state <name> at <t> s`, `ddrshine: scene 0x<v> at <t> s` for unnamed screens, and
`ddrshine: playing song <id>`. It starts scrolling only once the scene is Select Music, presses no
Start there until the target is highlighted (a big wheel can show no highlighted id for a while),
allows `DDRS_SCROLL_FOR` seconds (240) of scrolling from whenever Select Music opens, scrolls
every 0.3 s (a 444-song wheel fits in the select timer), and stops with
`ddrshine: song <id> not on the wheel` after a full lap without the target (a locked song: stock
MAX's CANDY, so the MAX cases play `fire`; 5thMIX's ABSOLUTE, so its cases play `bril`); the log
then lists the wheel's ids (`ddrshine: wheel ids ...`).

EXTREME needs two more things. Its Select Difficulty ignores the emulated pad, and BEGINNER plays a
how-to-play demo, so the profile writes LIGHT (`0x800f00b0` = 1) while that scene is up
(`DDRS_SCENE_POKE="d:800f00b0=1"`, `SCENE:ADDR=BYTE`). And Select Music opens in its "new" sort, whose
wheel is only the 84 songs flagged new in EXTREME (0x100); every other sort is folders (highlighted
id 0xffffffff on a folder) that the harness doesn't open. EXTREME cases therefore target a new song
(`tayy`, STAY) or build with `--default-sort new --open-on CODE`; `opt-extreme-speed-sort` (abc
folders) has no target and is judged on build and boot. `DDRS_MAME_TIMEOUT` (seconds, default 3600) bounds each
MAME run; set `BATTERY_WS` to give a battery run its own workspaces when another runs at once.

### Cases

| Group | Cases |
|---|---|
| Every engine, stock | `stock-extreme`, `stock-max2`, `stock-max`, `stock-5th`, `stock-4thplus` |
| Themes across engines | `theme-extreme+max2`, `theme-extreme+max`, `theme-extreme+5th`, `theme-max2+extreme`, `theme-max+extreme`, `theme-5th+extreme`, `theme-max2+max`, `theme-max+max2` (Select Difficulty pairs, added 2026-12-21; first full run 2026-12-25, all pass), `theme-4thplus+extreme` |
| Song lists | `omni-extreme` (every exported song, `--songcap 505`), `omni-max2` (toward 179), `omni-max2-155`, `omni-max` (119), `restore-extreme-from-max2`, `restore-max2-from-extreme`, `restore-extreme-from-5th`, `swap-5th`, `swap-4thplus` |
| Options | `opt-extreme-speed-sort` (`--speed-menu`, `--default-sort abc`) |

### Latest results

Themes across engines (2026-12-25, `Source/agents/battery`, `--force`): the eight theme pairs,
including the Select Difficulty pairs `theme-max2+max` and `theme-max+max2` on their first full run,
built with the sprite-by-sprite Select Difficulty mapping (`theme_rects.DIFFSEL`). 8 cases, 8 pass,
read from RAM; nothing needed fixing. The sheets agree: MAX2, MAX and EXTREME cards on the MAX2/MAX
engines' Select Difficulty, the theme's Select Music and Result, the target played. Runs took 5 to
23 minutes each with other MAME runs going at the same time. `stockcheck.py` afterwards: MAX2, MAX,
5thMIX and 4thMIX PLUS pass; EXTREME's 8GP differs by 4215 bytes, not 4154. The extra 61 are the
wheelsort words and fastlookup code that every EXTREME build now gets, so the expected count is
out of date. This is not a theme regression.

| Case | What | Songs | library | build | stock bytes | install+boot | select music | song reached | played | stage end | Result | Scenes seen | Notes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `theme-extreme+max2` | EXTREME engine, MAX2 theme | 241 | yes | yes | - | yes | yes | yes | yes | yes | PASS | select > play > stageend > result (Result shown) | 2026-12-25: MAX2-styled Select Music, Result and rankings; STAY played to the Result screen |
| `theme-extreme+max` | EXTREME engine, MAX theme | 241 | yes | yes | - | yes | yes | yes | yes | yes | PASS | select > play > stageend > result (Result shown) | 2026-12-25: MAX-styled How To Play, Select Music, Result; STAY played to the Result screen |
| `theme-extreme+5th` | EXTREME engine, 5thMIX theme | 241 | yes | yes | - | yes | yes | yes | yes | yes | PASS | select > play > stageend > result (Result shown) | 2026-12-25: 5thMIX-styled Select Music; STAY played to the Result screen |
| `theme-max2+extreme` | MAX2 engine, EXTREME theme | 116 | yes | yes | - | yes | yes | yes | yes | yes | PASS | select > play > stageend > result (Result shown) | 2026-12-25: EXTREME cards on Select Difficulty, EXTREME-styled Select Music; ABSOLUTE played, Result shown |
| `theme-max+extreme` | MAX engine, EXTREME theme | 42 | yes | yes | - | yes | yes | yes | yes | yes | PASS | select > play > stageend | 2026-12-25: EXTREME cards on Select Difficulty, EXTREME-styled Select Music and rankings; Firefly played |
| `theme-5th+extreme` | 5thMIX engine, EXTREME theme | 122 | yes | yes | - | yes | yes | yes | yes | yes | PASS | select > play > stageend | 2026-12-25: EXTREME title and How To Play; Select Character and Select Music keep the 5thMIX look (few textures map); bril played (id 14) |
| `theme-max2+max` | MAX2 engine, MAX theme | 116 | yes | yes | - | yes | yes | yes | yes | yes | PASS | select > play > stageend > result (Result shown) | 2026-12-25: MAX cards on Select Difficulty, MAX-styled Select Music and Result; ABSOLUTE played, Result shown |
| `theme-max+max2` | MAX engine, MAX2 theme | 42 | yes | yes | - | yes | yes | yes | yes | yes | PASS | select > play > stageend | 2026-12-25: MAX2 cards on Select Difficulty, MAX2-styled Select Music, warning, rankings; Firefly played |

Verdicts read from RAM, no review (2026-12-20, `--root Source/agents/harness/battery`): the cases
that earlier needed a person to read their contact sheet, plus every stock case. 14 cases, 14 pass;
the sheets were checked and agree (the target song highlighted, played, its Result where shown).
The other cases (`omni-max2` and its 155-song twin, `restore-extreme-from-max2`,
`restore-max2-from-extreme`, the swaps) keep their earlier results, below the table.

| Case | What | Songs | library | build | stock bytes | install+boot | select music | song reached | played | stage end | Result | Scenes seen | Notes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `stock-extreme` | EXTREME, stock | 241 | yes | yes | yes | yes | yes | yes | yes | yes | PASS | select > play > stageend > result (Result shown) | 8GP 4154 bytes (checksum block 4154), 8C same |
| `stock-max2` | MAX2, stock | 116 | yes | yes | yes | yes | yes | yes | yes | yes | PASS | select > play > stageend > result (Result shown) | 7G 3625 bytes (checksum block 3625), 7C same |
| `stock-max` | MAX, stock | 42 | yes | yes | yes | yes | yes | yes | yes | yes | PASS | select > play > stageend | 6G 3888 bytes (checksum block 3888), 6C same |
| `stock-5th` | 5thMIX, stock | 122 | yes | yes | yes | yes | yes | yes | yes | yes | PASS | select > play > stageend | 5G 3890 bytes (checksum block 3890), 5C same |
| `stock-4thplus` | 4thMIX PLUS, stock | 150 | yes | yes | yes | yes | yes | yes | yes | yes | PASS | select > play > stageend | 4PG 3625 bytes (checksum block 3625), 4PC same |
| `theme-extreme+max2` | EXTREME engine, MAX2 theme | 241 | yes | yes | - | yes | yes | yes | yes | yes | PASS | select > play > stageend > result (Result shown) |  |
| `theme-extreme+max` | EXTREME engine, MAX theme | 241 | yes | yes | - | yes | yes | yes | yes | yes | PASS | select > play > stageend > result (Result shown) |  |
| `theme-extreme+5th` | EXTREME engine, 5thMIX theme | 241 | yes | yes | - | yes | yes | yes | yes | yes | PASS | select > play > stageend > result (Result shown) |  |
| `theme-max+extreme` | MAX engine, EXTREME theme | 42 | yes | yes | - | yes | yes | yes | yes | yes | PASS | select > play > stageend |  |
| `theme-5th+extreme` | 5thMIX engine, EXTREME theme | 122 | yes | yes | - | yes | yes | yes | yes | yes | PASS | select > play > stageend |  |
| `omni-extreme` | EXTREME omnimix: stock + every exported song, songcap 505 | 444 | yes | yes | - | yes | yes | yes | yes | yes | PASS | select > play > stageend > result (Result shown) |  |
| `omni-max` | MAX filled to 119 songs | 119 | yes | yes | - | yes | yes | yes | yes | yes | PASS | select > play > stageend |  |
| `restore-extreme-from-5th` | EXTREME engine with 5thMIX's stock song list | 122 | yes | yes | - | yes | yes | yes | yes | yes | PASS | select > play > stageend > result (Result shown) |  |
| `opt-extreme-speed-sort` | EXTREME, x0.25 speed menu + abc default sort | 241 | yes | yes | - | yes | - | - | - | - | PASS |  |  |

Earlier (2026-12-20, contact-sheet review): Run on 2026-12-20 against `main` plus this branch's fixes; 22 cases, 21 pass.

| Case | What | Songs | library | build | stock bytes | install+boot | select music | song reached | Result | Seen on the contact sheet | Notes |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `stock-extreme` | EXTREME, stock | 241 | yes | yes | yes | yes | **NO** | **NO** | PASS | Select Music; STAY played to the Result screen | 8GP 4154 bytes (checksum block 4154), 8C same |
| `stock-max2` | MAX2, stock | 116 | yes | yes | yes | yes | yes | yes | PASS | ABSOLUTE played, CLEARED, then a 2nd stage | 7G 3625 bytes (checksum block 3625), 7C same |
| `stock-max` | MAX, stock | 42 | yes | yes | yes | yes | yes | **NO** | PASS | Select Music; a stage starts (READY) | 6G 3888 bytes (checksum block 3888), 6C same |
| `stock-5th` | 5thMIX, stock | 122 | yes | yes | yes | yes | yes | **NO** | PASS | Select Music; RHYTHM AND POLICE played (FAILED by the harness) | 5G 3890 bytes (checksum block 3890), 5C same |
| `stock-4thplus` | 4thMIX PLUS, stock | 150 | yes | yes | yes | yes | yes | yes | PASS | Genre, Select Music; a stage played | 4PG 3625 bytes (checksum block 3625), 4PC same |
| `theme-extreme+max2` | EXTREME engine, MAX2 theme | 241 | yes | yes | - | yes | **NO** | **NO** | PASS | MAX2-styled Select Music; STAY played to the Result screen |  |
| `theme-extreme+max` | EXTREME engine, MAX theme | 241 | yes | yes | - | yes | **NO** | **NO** | PASS | MAX-styled Select Music; STAY played to the Result screen |  |
| `theme-extreme+5th` | EXTREME engine, 5thMIX theme | 241 | yes | yes | - | yes | **NO** | **NO** | PASS | 5thMIX-styled Select Music; STAY played to the Result screen |  |
| `theme-max2+extreme` | MAX2 engine, EXTREME theme | 116 | yes | yes | - | yes | yes | yes | PASS | EXTREME-styled Select Difficulty and Music; ABSOLUTE played, CLEARED |  |
| `theme-max+extreme` | MAX engine, EXTREME theme | 42 | yes | yes | - | yes | yes | **NO** | PASS | EXTREME-styled screens; a stage starts (READY) |  |
| `theme-5th+extreme` | 5thMIX engine, EXTREME theme | 122 | yes | yes | - | yes | yes | **NO** | PASS | mostly 5thMIX look (few textures map); a stage played |  |
| `theme-4thplus+extreme` | 4thMIX PLUS engine, EXTREME theme | 150 | yes | yes | - | yes | yes | yes | PASS | mostly 4thMIX look, EXTREME title; a stage played |  |
| `omni-extreme` | EXTREME omnimix: stock + every exported song, songcap 505 | 444 | yes | yes | - | yes | yes | yes | PASS | opens on Zip-A-Dee-Doo-Dah (id 476), played to the Result screen; OMNI rankings |  |
| `omni-max2` | MAX2 omnimix: filled to the 179-song cap | 160 | yes | yes | - | yes | **NO** | **NO** | **FAIL** | HANG: after Select Difficulty the 'Go for it!' loading screen never ends (160 songs; 155 works) |  |
| `omni-max2-155` | MAX2 omnimix: 155 songs (the most verified) | 155 | yes | yes | - | yes | yes | yes | PASS | EuroMIX 2 songs (BE TOGETHER, BUMBLE BEE, butterfly) on MAX2's wheel; ABSOLUTE CLEARED, 2nd stage played; OMNI rankings |  |
| `omni-max` | MAX filled to 119 songs | 119 | yes | yes | - | yes | yes | **NO** | PASS | MAX2 and 5thMIX songs on MAX's wheel; LOVIN' YOU played |  |
| `restore-extreme-from-max2` | EXTREME engine with MAX2's stock song list | 135 | yes | yes | - | yes | yes | **NO** | PASS | version folders (DDR 1st..MAX2); a stage played |  |
| `restore-max2-from-extreme` | MAX2 engine with EXTREME's stock song list (to its cap) | 105 | yes | yes | - | yes | yes | yes | PASS | rerun 2026-12-21 after the attract-demo fix (below): ABSOLUTE played, stage ended; 3 runs in a row |  |
| `restore-extreme-from-5th` | EXTREME engine with 5thMIX's stock song list | 122 | yes | yes | - | yes | yes | **NO** | PASS | a stage played |  |
| `swap-5th` | 5thMIX song swap: one stock song out, one MAX song in | 122 | yes | yes | - | yes | yes | yes | PASS | MAX 300 on 5thMIX's wheel and played | youn out, maxx in |
| `swap-4thplus` | 4thMIX PLUS song swap: one stock song out, one MAX song in | 150 | yes | yes | - | yes | yes | yes | PASS | a stage played | youn out, cand in |
| `opt-extreme-speed-sort` | EXTREME, x0.25 speed menu + abc default sort | 241 | yes | yes | - | yes | **NO** | **NO** | PASS | Select Music opens in ABC sort; a song played to the Result screen |  |

### Bugs the battery found (fixed)

- **MAX2 hung in the attract demo when the library dropped a demo song.** MAX2's attract plays one
  of five songs from a table at `0x80010b00` (tran, long, secr, waka, thew). The library patch only
  replaced removed demo songs on EXTREME (its table is at `0x80010b04`), so a MAX2 build without
  `tran` or `thew` (`restore-max2-from-extreme` drops both) loaded a NULL song: the scene variable
  stuck at `0x25` and the screen stayed black with FREE PLAY for the rest of the run, before any
  coin. Whether a run hit it depended on boot timing (a faster boot reaches the demo before the
  title loop), which is why it looked intermittent. `library.DEMO_TABLES` now holds both engines'
  tables and the build writes a kept song over each removed one (`tran -> teng, thew -> abso` here).
  MAX has the same thing with seven songs at `0x80010b58` (roov, nori, then, wwwb, twil, byeb, witc):
  `FUN_800258ac` copies the seven pointers to the stack, picks `rand() % 7` (multiply by `0x24924925`)
  and sets the scene to `0x25`. It is in `DEMO_TABLES` too. 5thMIX and 4thMIX PLUS have no such table
  (no run of pointers to song codes in their programs). When a build keeps fewer songs than the
  removed demo slots, the slots repeat the kept songs (`ddrmax300`, MAX 300 only: all seven -> `maxx`).
  Verified 2026-12-21: rebuilt `ddrmax300` booted 500 s with no input
  (`Source/agents/maxdemo/b-max300/boot_sheet.png`); the scene went title loop -> demo `0x25` -> `0x27`
  -> rankings three times, each demo playing MAX 300. `stock-max` and `omni-max` rerun: PASS.

- **Filling MAX or MAX2 overflowed the I/O board's preload cache.** An added song's preview is
  meant to stream (mp3_tab priority `0xFF`), but on engines other than EXTREME the importer
  copied bytes 13–23 of a stock entry over it, priority byte included, so every added preview
  was preloaded. `omni-max` and `omni-max2` failed the preload check. The priority is now kept.
- **`restore --from` and `add-mix` read deleted exports.** `songs.roots()` also searched
  `Source/agents/*/export`, which after a cleanup held only `meta.json` files. Restores failed
  with a missing `all.csq` for every song. The roots are now `DDRSHINE_EXPORTS`,
  `Source/songs` (Extreme's own songs, from `songs.py export-workspace`) and `Source/exports`.
- **`add-mix` into 5thMIX or 4thMIX PLUS wrote EXTREME's art.** The importer always made
  EXTREME's four `.tim` files, so the build stopped on a missing `_ta.cmt`. It now writes each
  engine's own files and sizes (`mixprofile.song_files`), including 4thMIX's 192×55 wheel banner.
- **`add-mix` into 5thMIX crashed in the movie repair** (`ZeroDivisionError`): 5thMIX has no
  movie clips to stand in. The repair is skipped on such engines.

### Limits the battery hit (not bugs)

- MAX 300's chart is 23,588 bytes once 4thMIX PLUS's couple and battle charts are added, over
  the largest stock 4thMIX PLUS chart (22,884), so the build refuses it. `swap-4thplus` uses CANDY.
- `omni-max2` stopped at 160 songs, not 179, because `add-mix --max-songs` counted MAX2's 19
  Nonstop/Oni-only records as songs (179 − 135 = 44 added). Fixed 2026-12-30: they no longer count,
  so the case now fills to 179.
- The flash file table: MAX, 5thMIX and 4thMIX PLUS keep 1,024 entries in RAM, like MAX2's stock
  program. No battery case reaches it (their song caps bind first), so it was checked with alias
  entries on stock builds (2027-01-01): at 1,024 entries each engine played a song to the stage end;
  at 1,100, MAX stopped on "NOW LOADING...(48)", 5thMIX on a white screen, and 4thMIX PLUS froze
  after choosing DEAD END, whose files had fallen out. `build` now refuses over 1,024 files on all
  four older engines ([file-table.md](file-table.md#the-older-engines-1024-entries-max2-max-5thmix-4thmix-plus)).

### Fixed: MAX2 hung with 160 songs

The 160-song MAX2 build installs and boots, but after Select Difficulty the "Go for it!" loading
screen never ends, so Select Music never opens. Bisecting with the same fill order: 140, 150 and
155 songs open Select Music and play; 160 hangs. Dropping the first five added songs instead of the
last five (155 songs, including the five that pushed it to 160) also works, so it's the count, not
a particular song.

Cause (2026-12-30): MAX2's program keeps only 1,024 flash file table entries in RAM, and 155 songs
make exactly 1,024. Past that, a Select Music texture that sorts near the end of the table isn't
found, and the failed lookup overwrites RAM and crashes into the BIOS. `--songcap` (max2_idcap)
now moves the table and reads 2,048 entries. A 179-song build plays song id 179 to the Result screen
([mix-max2.md](mix-max2.md#going-past-119-songs-build---mix-max2---songcap-n)).

## Screen checks: scripts for `test --script`

Four MAME scripts in `tools/mame/lua/` drive an EXTREME-engine build to one screen and record
what is there. Each is run on a build that already has a disc image (`build` without `--nochd`):

```
python tools/ddrshine.py test --out BUILD --seconds 330 --script tools/mame/lua/themeshots.lua
python tools/ddrshine.py test --out BUILD --seconds 420 --script tools/mame/lua/roulette.lua
python tools/ddrshine.py test --out BUILD --seconds 400 --script tools/mame/lua/versionwheel.lua
```

| Script | What it checks | Output |
|---|---|---|
| `themeshots.lua` | A theme's Select Difficulty and Select Option screens: screenshots as the cursor moves on each ([theme.md](theme.md)) | Screenshots |
| `roulette.lua` | RANDOM and ROULETTE on Select Music: spins ROULETTE, stops it, plays the song. They are only on the wheel in the new sort, so build with `--default-sort new`; the wheel opens just below ROULETTE | Screenshots; the log lists each highlighted song id |
| `versionwheel.lua` | The version sort's order: opens each version folder and logs its songs, for checking title order (`wheelsort.py`, [mods.md](mods.md)). The build must open in the version sort (the omnimix default) | `T id rank title` per song and `F folder ids` per folder |
| `foldercheck.lua` | Custom folders (`build --folders`, [builder.md](builder.md#custom-folders---folders)): logs every folder's group key and songs, opens each folder, then plays the first song of folder `DDRS_PLAY_FOLDER` (0-based) through to its stage end. Works for any folder sort (version, abc) | `G n key start count`, `F header ids`, `P folder song`, scene changes |

Screenshots go to `BUILD/snap/` and a contact sheet to `BUILD/boot_sheet.png`; the log is
`BUILD/script_out.txt` (`DDRS_OUT`). Each script coins in at 110 s (`DDRS_COIN_AT`).

## Song lists

`tools/songlist.py BUILD_DIR --md FILE --csv FILE` lists every song on a build's wheel, read
from the build's own flash images: id, code, title, origin (the mix it was imported from, or the
engine's stock list) and, on EXTREME, its version folder. The disc data has no artist names for
most mixes, so there is no artist column.

| List | Songs |
|---|---|
| [EXTREME omnimix](songlists/extreme-omnimix.md) ([CSV](songlists/extreme-omnimix.csv)) | 444 |
| [MAX2 omnimix](songlists/max2-omnimix.md) ([CSV](songlists/max2-omnimix.csv)) | 155 |
| [MAX at 119](songlists/max-119.md) ([CSV](songlists/max-119.csv)) | 119 |

## Screenshots from the battery

Theme swaps, every screen: [theme.md](theme.md#theme-swap-gallery).

| | |
|---|---|
| ![EXTREME engine, MAX2 theme](images/theme-extreme-max2-select.png) | ![MAX2 engine, EXTREME theme](images/theme-max2-extreme-select.png) |
| EXTREME's engine wearing MAX2's theme | MAX2's engine wearing EXTREME's theme |
| ![EXTREME engine, 5thMIX theme](images/theme-extreme-5th-select.png) | ![EXTREME engine, MAX theme](images/theme-extreme-max-select.png) |
| EXTREME with 5thMIX's theme | EXTREME with MAX's theme |
| ![MAX at 119](images/battery-max-119-select-b.png) | ![MAX2 omnimix](images/battery-max2-omni-select.png) |
| MAX filled to 119 songs: 5thMIX's La Señorita on MAX's wheel | MAX2 omnimix: EuroMIX 2 songs on MAX2's wheel |
| ![MAX 300 on 5thMIX](images/battery-5th-swap-max300-play.png) | ![Zip-A-Dee-Doo-Dah](images/battery-extreme-omni-zipa-result.png) |
| MAX 300 swapped into 5thMIX and played | EXTREME omnimix: song id 476 played to the Result screen |
| ![version folders](images/battery-extreme-max2-list-version-folders.png) | ![ABC sort](images/battery-extreme-abc-sort.png) |
| EXTREME with MAX2's song list, version folders | `--default-sort abc` |
