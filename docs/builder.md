# The builder: engine × song list × theme

A build combines three choices:

| Choice | What it is | Where it's set |
|---|---|---|
| **Engine** | Which game program runs the disc: `extreme`, `max2`, `5th` or `4thplus` | The workspace, made by `extract --mix`; its `manifest.json` records the mix |
| **Song list** | Any mix's stock list as a starting point ("restore stock list" works as a version selector), then add or remove songs | `library restore --from MIX`, `library add-mix`, `library add/remove` |
| **Theme** | Any mix's UI textures, mapped onto the engine's own textures | `build --theme MIX` or `build --theme FOLDER` |

Konami data never goes into git. ISOs, exports, themes and builds all live under `Source/`.

## Song sources

Every mix's songs are exported in one shared format (see [mix-export.md](mix-export.md)).
`tools/mixes/songs.py` resolves them from these roots, in order:

1. `DDRSHINE_EXPORTS` (an `os.pathsep` list);
2. `Source/songs`;
3. `Source/agents/*/export`.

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

How mapping works:

- A texture is copied only when the source mix has the **same name at the same size**. Palettes are copied too when their counts match.
- Everything else keeps the engine's own texture.
- If a texture fails to encode, the engine's own texture is put back.
- The mapped folder is `<out>/theme-mapped/`. Its `coverage.json` lists each screen and what was skipped.

The engine's own art ships byte-for-byte as `.tim` files, so song banners and wheel art always come from the song, not the theme.

Bind tables: `data/tex/rembind.bin` for 4th Plus and later, `data/all/texbind.bin` for the 3rd-era discs.
DCT and Disney's Rave have no bind table, so they have no theme.

### Coverage on the Extreme engine (151 textures)

| Theme mix | Shared names | Mapped (same size) | Screens |
|---|---|---|---|
| max2 | 122 | 109 | dance 15/27, demo 21/23, result 5/6, select 27/53, lang/japa 21/22, arrows 2/2, nfont 11/11, wfont 7/7 |
| max | 109 | 98 | |
| euromix2 | 88 | 82 | |
| 5th | 60 | 58 | |
| 4thplus | 35 | 32 | |
| 3rdplus, 3rdkorea, euromix1, solo2000 | 0 | 0 | The 3rd era uses different texture names (`pctpanim/…`, `pct256/…`), so it maps nothing |

### Coverage on the MAX2 engine (130 textures) with `--theme extreme`

109 of 130 mapped: dance 15/15, demo 21/22, result 5/10, select 27/42, lang/japa 21/21, arrows 2/2, nfont 11/11, wfont 7/7.

A 3rd-era look on a newer engine would need hand-made mappings between texture names (a name table per screen). That isn't built.

## Build options

| Option | Engines | Meaning |
|---|---|---|
| `--songcap N` | extreme (248..505), max2 (120..179) | Patch the program for up to N songs |
| `--speed-menu` | extreme | Adds the TRICK course's speed (x0.25 in `tools/patch/speed.py`) to Select Option's speed row |
| `--unlocks all\|stock` | extreme | `all`: everything unlocked (Clarity's default); `stock`: Extreme's play-count unlocks ([unlocks.md](unlocks.md)) |
| `--theme MIX\|FOLDER` | all | See above |

## The app

`app/` (see [app/README.md](../app/README.md)) offers:

- an **engine** selector in the header, which offers to extract that engine's workspace if it's missing (`Source/workspace-<engine>`);
- **Restore stock list from…** next to Restore;
- a **theme** picker (edited theme, or any mix) and **songcap** and **speed menu** options in Build.

## Limits

| Engine | Song cap | Other limits |
|---|---|---|
| extreme | 248 by default; `--songcap` up to 505 | flash file table 3,071 entries ([file-table.md](file-table.md)); about 1,666 files with 5 per song; card space |
| max2 | 119 stock; `--songcap` up to 179 | ids 120..255 are taken by extras |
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
