# DDRShine docs: everything we worked out and built

DDRShine builds new DDR mixes for Konami System 573 arcade hardware. These pages record what
we learned about the games, and how each tool and patch uses it. Start with
[workflow.md](workflow.md) for the end-to-end path, or [builder.md](builder.md) for the model
(engine × song list × theme).

Facts marked *observed* were seen in MAME or in the data; *inferred* means read from the code but
not exercised. Addresses are for the EXTREME PRO + Clarity program unless a page says otherwise.

## Workflow and the app

| Doc | What it covers |
|---|---|
| [setup.md](setup.md) | From a fresh clone to a burnable disc: tools, your disc images, building MAME's `ddrshine` machine, exports, songs, build, test, disc; the repository layout. |
| [limitations.md](limitations.md) | What doesn't work or hasn't been checked: lights, song caps, courses, long versions, themes, songs, announcer swaps, memory cards, real hardware. |
| [projects.md](projects.md) | The project family: k573tools (the shared library: installer menu with BOOT INSTALLED and TEST MODE, ISO, checksums, disc builder), DDR5thMixFix, DDR3rdMixFix, the 700a01 DDR SHINE BIOS and DDRSN2Shine; Fix games on a DDRShine disc (`disc:PATH.iso#N`). |
| [workflow.md](workflow.md) | Song list → theme → build → save → disc → MAME or burn → cabinet install (DIP 4, hold TEST). |
| [mame-keys.md](mame-keys.md) | Keyboard map for playing in MAME: pad, menu buttons, coin, TEST, the installer, the `disc_play.lua` launcher (J/K), MAME's own keys. |
| [builder.md](builder.md) | The build model: pick an engine, a song list (any mix's stock list as a starting point) and a theme. `ddrshine.py build`, `library restore --from MIX`, `build --theme`. |
| [catalogue.md](catalogue.md) | The full song list up to EXTREME (arcade and console, with artists, from RemyWiki), hidden songs found in the mix data, what's missing, and `library select`: build exactly the songs you pick, within the song cap, file table and card. `tools/catalogue.py`, `tools/mixes/picks.py`. |
| [console-discs.md](console-discs.md) | Every PS1 and PS2 disc (NA, EU, JP) with songs no 573 mix has, how many each adds, which to rip, and how. |
| [console-ps2.md](console-ps2.md) | How the PS2 discs store songs (file table, song tables, packs, TCB art, SVAG audio) and how `tools/mixes/ps2.py` exports them; the eight discs done. |
| [../app/README.md](../app/README.md) | The local web app (`node app/server.mjs`): Library, Theme, Build, Play test, Saved builds, Disc. |

## Discs and formats

| Doc | What it covers |
|---|---|
| [disc-map.md](disc-map.md) | What's on the EXTREME and SuperDisc discs, which files the game reads, and how. `tools/disc/map_disc.py`. |
| [mdb.md](mdb.md) | The music database (`data/mdb/mdb.bin`): records, ratings, groove radar, flags. `tools/disc/mdb.py`. |
| [lights.md](lights.md) | Cabinet lamps: the chart's lamp timeline (chunk 4), how the five engines drive the lamps, 3rd-era `.lmp` files, lamps for imports. `tools/disc/lamps.py`, `tools/mame/lua/lamplog.lua`. |
| [movies.md](movies.md) | Background movies (`MOV/*.SBS`): format, how songs pick them, encoding new ones. `tools/disc/sbs.py`, `songmovie.py`. |
| [file-table.md](file-table.md) | The flash file table and CD directory limits, and the patch that raises them to 3,071 files. `tools/patch/filetable.py`, `build --filetable`. |
| [sound.md](sound.md) | Menu music (CD `E*.DAT`, the non-song mdb records), the announcer and sound effects (one SPU bank per engine on the PC card), how each engine compares, the announcer source, rate and line coverage of all 13 mixes with a voice, shared recordings, and the built `--menu-music` and `--announcer`. `tools/disc/spubank.py`, `voice_newer.py`, `voice_older.py`, `voice_early.py`. |
| [superdisc.md](superdisc.md) | The SuperDisc installer (`PSX.EXE`): its menu table, limits, install path, how we write discs of our own, and the graphical menu with its DDR SHINE look, BOOT INSTALLED and TEST MODE (`lib/k573tools/k573/fancymenu.py`, `mdecvid.py`, Press Start 2P font). `lib/k573tools/k573/installer.py`, `isowrite.py`, `ddrshine.py disc`; the installer's flash stamp and Battle Mode as an entry (`tools/disc/battleimages.py`). |

## Engines and mixes

| Doc | What it covers |
|---|---|
| [mix-max2.md](mix-max2.md) | DDRMAX2 7thMIX as a build target, its song cap (raised to 179 with `--songcap`), Marvelous and modifiers. |
| [mix-max.md](mix-max.md) | DDRMAX 6thMIX as a build target (`--mix max`); up to 119 songs (stock 42), no patch needed. |
| [mix-5th.md](mix-5th.md) | DDR 5thMIX builder; swap only. |
| [mix-4thplus.md](mix-4thplus.md) | DDR 4thMIX PLUS builder; uncategorised songs go in ALL MUSIC. |
| [mixes-newer.md](mixes-newer.md) | How 4thMIX PLUS to EuroMIX 2 store songs, and exporting them. `tools/mixes/newer.py`. |
| [mixes-older.md](mixes-older.md) | The 3rd-era mixes: keys, chart format, sync. `tools/mixes/older.py`. |
| [mixes-early.md](mixes-early.md) | The early spin-offs (Disney's Rave, Dreams Come True) and the disc's loose files. `tools/mixes/early.py`. |
| [mix-export.md](mix-export.md) | The common export format every extractor writes and `library add-mix` imports. |

## Patches and game behaviour

| Doc | What it covers |
|---|---|
| [song-cap.md](song-cap.md) | What limits EXTREME's song count, and the patch that raises it from 248 to 505. `tools/patch/idcap.py`, `build --songcap`. |
| [art-from-cd.md](art-from-cd.md) | Loading song backgrounds from the CD so all 203 extra songs fit. `tools/patch/artcd.py`, `--art-cd auto`. |
| [mods.md](mods.md) | Modifiers and judgments in EXTREME and MAX2, the hidden course-only mods, x0.25 speed (`--speed-menu`), Select Music's default sort (`--default-sort`), how the Random Nonstop courses pick songs, MARVELOUS on MAX2/MAX/5th (`--marvelous`, `tools/patch/marvelous.py`), and the restored LAMP CHECK / DIP SWITCH CHECK (`tools/patch/testmenu.py`). |
| [memcard.md](memcard.md) | The MEMORY CARD OPTIONS setting on every engine, what reads it, and forcing memory cards and the edit flash card off when the song list changes. `tools/patch/nocard.py`, `build --memcard`. |
| [courses.md](courses.md) | Nonstop and Oni courses: the course file, EXTREME's limits (31 per mode), and porting MAX2 and EuroMIX2 courses (`--courses`). |
| [unlocks.md](unlocks.md) | EXTREME's unlock system under Clarity. |

## Songs and import

| Doc | What it covers |
|---|---|
| [sm-import.md](sm-import.md) | Converting StepMania songs into DDR charts, audio and art. `tools/disc/smimport.py`. |
| [remaster.md](remaster.md) | Better audio, art and movies for stock songs, same charts and timing. `tools/remaster.py`. |

## Art and themes

| Doc | What it covers |
|---|---|
| [theme.md](theme.md) | The game's 151 UI textures: export, edit, rebuild (`tools/theme.py`); theme swap fixes and a screen-by-screen gallery of every swap. |
| [builder.md](builder.md) | Theme mapping between engines, and how much of each theme carries over. `tools/mixes/themes.py`. |
| [wheelart.md](wheelart.md) | Song wheel title strips: dumping every mix's wheel art, Claude Design packs per theme (EXTREME, MAX2, MAX, 5th), the redo list, and `build --title-strips`. `tools/wheelart.py`. |

## MAME testing

| Doc | What it covers |
|---|---|
| [../tools/mame/README.md](../tools/mame/README.md) | Building MAME with the dev-target patch and the Lua scripts that install, boot, navigate and screenshot a build. |
| [workflow.md](workflow.md) | `ddrshine.py test` options, including `--chd` and `--entry` for installer discs. |
| [testing.md](testing.md) | The stock check (`tools/stockcheck.py`) and the test battery (`tools/battery.py`): 22 build-and-play cases across every engine, theme swaps, omnimixes, cross-mix song lists and swaps, with the latest results and the bugs they found. |
| [qa-checklist.md](qa-checklist.md) | What to check on a real cabinet: installer menu, BOOT INSTALLED, TEST MODE, the omnimix, other engines and the Fix games, with a results table. |
| [songlists/](songlists/) | Full song lists of the EXTREME omnimix (444), MAX2 omnimix (155) and MAX at 119, from `tools/songlist.py`. |

## Tools

### Patches (`tools/patch/`)

Every patch checks the words it changes and has a `check` command. Stock builds stay byte-identical.

| Module | What it does |
|---|---|
| `artcd.py` | Loads a song texture from `/MOV/` on the CD when it isn't in flash. |
| `cdfolders.py` | Renames the CD folders a program reads, so several builds of one engine share a disc. |
| `defname.py` | Changes the default ranking name ("DDR") for new entries and the preset rankings, e.g. to OMNI. |
| `filetable.py` | Raises EXTREME's flash file table and CD directory limits. |
| `idcap.py` | EXTREME song-id capacity past 248 (up to 505). |
| `max2_idcap.py` | MAX2 song-id capacity past 119 (up to 179). |
| `max2_idscan.py` | Inventory of MAX2's song-id uses, behind `max2_idcap.py`. |
| `songcap.py` | EXTREME song-capacity patches (the tables `idcap.py` moves). |
| `sortdefault.py` | Which sort EXTREME's Select Music opens in. |
| `speed.py` | Adds x0.25 to EXTREME's speed menu. |

### Mixes (`tools/mixes/`)

| Module | What it does |
|---|---|
| `superdisc.py` | The SuperDisc DVD: one disc, many mixes; keys, record sizes, reading files. |
| `mixprofile.py` | Engine profiles (EXTREME, MAX2, MAX, 5th, 4th Plus): layouts, addresses, limits. |
| `newer.py` | Exports the newer mixes' songs (4thMIX PLUS to EuroMIX 2). |
| `newer_audiocheck.py` | Finds a song's preview and full track in a MAME recording. |
| `newer_disc.py` | Read-only SuperDisc access for the newer-mix tools. |
| `older.py` | Exports the 3rd-era mixes' songs. |
| `older_check.py` | Checks an export: audio decodes, the chart fits, steps sit on beats. |
| `older_keys.py` | Recovers 573 digital-audio keys by known plaintext. |
| `older_sync.py` | Measures the 3rd-era exports' sync against Extreme's versions. |
| `early.py`, `early_iffs.py` | The early spin-offs' songs and their flash filesystem. |
| `mix_import.py` | Imports mix exports into a workspace library (`library add-mix`). |
| `songs.py` | Every mix's songs in one catalogue. |
| `picks.py` | `library select`: a library of exactly the catalogue's picked songs, checked against the limits first. |
| `version.py` | Version selector: a library made of one or more mixes' stock lists. |
| `themes.py` | Theme catalogue and mapping one mix's theme onto another engine. |
| `courses.py` | Nonstop/Oni course files. |
| `coursemerge.py` | Ports MAX2 and EuroMIX2 courses into EXTREME's course file (`build --courses`). |

### Disc and formats (`tools/disc/`)

`ddrfs.py` (flash filesystem), `mdb.py` (music database), `csq.py`/`csq2sm.py` (charts),
`k573mp3.py` (audio encryption), `konami_lz.py` (compression), `tim.py` (textures),
`sbs.py`/`songmovie.py` (movies), `checksum.py` (flash checksums), `iso9660.py`/`isowrite.py`
(ISO read and write), `installer.py` (SuperDisc menu), `battleimages.py` (Battle Mode as a SuperDisc entry), `smimport.py`/`smcheck.py` (StepMania
import), `onsets.py`/`radar.py` (chart alignment and groove radar), `map_disc.py`.

### Top level (`tools/`)

`ddrshine.py` is the command line (`extract`, `library`, `build`, `builds`, `disc`, `test`).
`library.py`, `builds.py`, `theme.py`, `remaster.py`, `synctest.py`, `appdata.py` and `songpool.py` (the app's
data; `songpool.py` is the All songs tab: every song from your discs and its wheel art) sit behind it. `catalogue.py` writes the full song list (Source/catalogue.csv) and
`wheelart.py` dumps every mix's song-wheel art and writes the Claude Design packs for new title strips ([wheelart.md](wheelart.md)). `marquee.py` writes print-ready marquee or translite art (27" x 26" with bleed, vector PDF and TIFF), with a Battle Mode version. `menumusic.py` is
`build --menu-music`: another mix's menu music, fitted to the preload cache. `announcer.py`:
`build --announcer`: another mix's announcer by role, or a voice pack from the app's Voice tab; its
role table (labels, approvals, flags, shared recordings) is `tools/mixes/announcer_roles.json`, and the
sources are `tools/disc/spubank.py` (EXTREME, MAX2, MAX) and `voice_newer.py` (5th, 4th PLUS,
EuroMIX 2), `voice_older.py` (3rd PLUS, 3rd KOREA, EuroMIX, Solo 2000) and `voice_early.py`
(Disney's Rave, DCT, TKD). `voicesurvey.py` writes the voice survey, a self-contained page for
friends to label and check the clips, and a hosted version (passphrase, "Send my review", an admin
page with the votes; served by `voicesurvey-server.mjs`) whose reviews `announcer.py merge-review`
records by reviewer.

## Timeline

- **2026-12-18:** MAME built with a dev target; the cabinet's BIOS and the EXTREME install booted.
- **2026-12-19:**
  - extract/build/test pipeline;
  - the music database, movies and charts decoded;
  - StepMania import;
  - the SuperDisc DVD mapped and every mix's songs exported;
  - song-cap and file-table patches;
  - MAX2, MAX, 5th and 4th Plus engines;
  - theme mapping;
  - x0.25 speed, OMNI default name, default sort, random courses;
  - backgrounds from the CD (all 203 extra songs fit);
  - saved builds and multi-build installer discs.
- **2026-12-20:**
  - theme swap fit fixes (atlas shapes, cropping, groove radar, binary alpha) and EXTREME's lime Select Music stripe blanked on themed builds;
  - theme swap gallery and refreshed screenshots ([theme.md](theme.md#theme-swap-gallery)).
  - memory cards forced off on changed-library builds ([memcard.md](memcard.md));
  - cabinet light patterns kept for every song, converted from 3rd-era `.lmp` files and generated for spin-offs and StepMania imports ([lights.md](lights.md));
  - stock courses never replaced by ports ([courses.md](courses.md)); README Limitations section;
  - test SuperDisc rebuilt with both fixes; old MAME run folders under `Source/agents` cleaned up.
- **2026-12-26:**
  - new title strips for all 446 songs in each of the EXTREME, MAX2, MAX and 5th styles, made with Claude Design, and `build --title-strips` ([wheelart.md](wheelart.md));
  - old-mix movies: the clip name table moved so it can grow, and 3rd-era and spin-off songs get their own clips ([movies.md](movies.md));
  - version folders: 1st and 2nd mix songs in the right folders, and spin-offs in 家庭用 DDR ([mixes-newer.md](mixes-newer.md));
  - the "new" sort order (`unk_0a`) and the checksum file (only the test menu checks it) found ([mdb.md](mdb.md), [disc-map.md](disc-map.md));
  - the boot hang with many added songs traced to the CD directory size, which the file table patch already fixes ([file-table.md](file-table.md));
  - the 3rd-era sync drift was a rounding error in the test tool, not the charts ([mixes-older.md](mixes-older.md)).
- **2027-01-01, 1.1:**
  - MAX2 theme fixes: judgments, combo and the foot rating drawn from the right sprites (issues #1, #3, #4; [theme.md](theme.md));
  - BOOT INSTALLED with DIP switch 4 on the CD starts the game after a full hardware reset (issue #2; [superdisc.md](superdisc.md));
  - MAX, 5thMIX and 4thMIX PLUS builds over 1,024 files are refused instead of hanging ([file-table.md](file-table.md)).
- **2027-01-01, 1.2:**
  - DDR SHINE Battle Mode as a SuperDisc entry, and the installer's flash stamp found ([superdisc.md](superdisc.md#ddr-shine-battle-mode-on-a-disc-toolsdiscbattleimagespy));
  - the tester SuperDisc (omnimix, 5thMIX Fix, 3rdMIX Korea2 and PLUS Fix, Battle Mode, EXTREME PRO) passed 30 MAME runs: every install, both boot paths, VERIFY, TEST MODE, overwrites;
  - `tools/marquee.py`: print-ready marquee art.
