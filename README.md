# ⚠️ This is FAN MADE SOFTWARE for a 30 YEAR OLD COMPUTER. USE AT YOUR OWN RISK. 
# ⚠️ DON'T MESSAGE ME. NO WARRANTY EXPRESSED, IMPLIED, HINTED AT, OR DREAMED ABOUT. 
# ⚠️ YOU'RE ON YOUR OWN.

## Disclaimer: Yes, I used AI, with loads of other stuff, to make this happen. I acknowledge it openly. If you don't like that, that's ok!

---

# DDRShine

DDRShine is a build engine for Dance Dance Revolution on Konami's System 573 arcade
hardware. Starting from your own copies of the DDR Extreme and SuperDisc discs, it builds new
mixes that install and run on the original cabinet, and it tests them headless in MAME before
anything gets near a real machine.

You pick an **engine** (the game program), a **song list** and a **theme**, and DDRShine builds
it. You can put up to 16 builds on one installer disc and flash any of them from the
cabinet's menu.

| | |
|---|---|
| ![Select Music opening in the version sort on an omnimix build](docs/images/game-select-version-sort.png) | ![The graphical installer menu on a DDRShine disc, with two saved builds and two stock mixes](docs/images/installer-menu.png) |
| *An omnimix build: Select Music opens in the version sort, and every mix has its folder.* | *A multi-build installer disc: banners from each mix's title screen over a looping video.* |
| ![DDRMAX 6thMIX's engine wearing EXTREME's title screen](docs/images/theme-max-extreme-title.png) | ![Rankings showing the OMNI default name](docs/images/game-omni-ranking.png) |
| *DDRMAX's engine wearing EXTREME's theme.* | *Default rankings read OMNI on omnimix builds.* |

## Features

- **Omnimix:**
  - adds every song EXTREME lacks from the other mixes on the SuperDisc, with its charts, audio and art: 203 songs on top of EXTREME's 241, for 444 in all. By origin: 5thMIX 63, 4thMIX PLUS 38, Disney's Rave 20, EuroMIX 2 18, Solo 2000 18, Dreams Come True 12, MAX2 11, 3rdMIX Ver.KOREA2 11, EuroMIX 8, MAX 4 ([docs/songlists/](docs/songlists/));
  - imported licensed songs land in RANDOM DANCEMANIA, and the Random Nonstop courses pick from the whole library.
- **Cabinet lights:** every song keeps its own lamp track (chart chunk 4) on every engine; 3rd-era songs get theirs from the mix's `.lmp` files, and StepMania imports and the spin-off songs get one made from the chart, the way EXTREME's are ([docs/lights.md](docs/lights.md)).
- **Five engines:** EXTREME, DDRMAX2, DDRMAX, 5thMIX and 4thMIX PLUS can each be built with any song list. "Restore stock list from…" starts from any mix's songs.
- **Themes across engines:** put one mix's menus and title on another engine. EXTREME, MAX2 and MAX swap almost completely; 5th and 4th Plus partly. Two EXTREME bootlegs, DDR MegaMIX and DDR EXTREME Plus, are themes too ([Themes](#themes)).
- **Menu music and announcer from another mix (EXTREME engine):** `--menu-music` takes MAX2's, MAX's, 5th's or 4th Plus's title, Select Music and results music; `--announcer` takes the announcer from any of 13 mixes (EXTREME to the 3rd-era mixes and the spin-offs), line by line by what each line is for, resampled to EXTREME's rate. Or build your own voice pack clip by clip in the app ([docs/sound.md](docs/sound.md)).
- **StepMania import:** convert `.sm` song folders into DDR charts, audio, banners and backgrounds ([docs/sm-import.md](docs/sm-import.md)).
- **Program patches.** Each one is checked, and stock builds stay byte-identical:
  - EXTREME's song cap goes from 248 to 505, and MAX2's from 119 to 179 (155 songs verified in MAME; 160 hangs on loading, see [docs/testing.md](docs/testing.md));
  - the flash file table grows to 3,071 entries;
  - song backgrounds can load from the CD, so big libraries fit on the PC card;
  - the default name for new scores and the preset rankings becomes OMNI;
  - Select Music opens in the version sort;
  - memory cards and the edit-data flash card are forced off, on every engine, so cards never load or save scores and edits for the wrong song ids ([docs/memcard.md](docs/memcard.md));
  - x0.25 is added to the speed menu, and the mods hidden in courses are exposed ([docs/mods.md](docs/mods.md)).
- **MARVELOUS timing on MAX2, MAX and 5thMIX:** the tightest timing window gets its own MARVELOUS judgment sprite. It's display only; scoring is unchanged.
- **Course ports (groundwork):** tools to port MAX2 and EuroMIX2 Nonstop and Oni courses into EXTREME. Stock courses are never replaced, and no slot past the stock count is verified safe yet, so no course can be added today ([docs/courses.md](docs/courses.md)).
- **Remaster:** better audio, art and movies for stock songs, with charts and timing unchanged.
- **Saved builds and installer discs:**
  - save a build by name;
  - bundle saved builds and stock mixes into a SuperDisc-style DVD with up to 16 menu entries;
  - a graphical installer menu: a banner per entry, an info panel, a confirm screen and a looping background video (your own video or picture if you like);
  - test a disc in MAME by installing any menu entry ([docs/superdisc.md](docs/superdisc.md)).
- **A local web app** for all of it.

## Cool stuff we can do

All of these screenshots are from MAME runs of real builds. The test battery is in [docs/testing.md](docs/testing.md).

**A 444-song EXTREME omnimix.** EXTREME's 241 songs plus the 203 it lacks from the other mixes on the discs; the last one, Zip-A-Dee-Doo-Dah, sits at song id 476. New scores are saved under OMNI. Full lists: [docs/songlists/](docs/songlists/).

<img src="docs/images/battery-extreme-omni-zipa-result.png" width="32%"> <img src="docs/images/battery-extreme-omni-omni-ranking.png" width="32%"> <img src="docs/images/battery-extreme-max2-list-version-folders.png" width="32%">

**Swap themes between engines.** EXTREME wearing MAX2's, MAX's and 5th's theme; MAX2 and MAX wearing EXTREME's. Every screen of every swap: [docs/theme.md](docs/theme.md#theme-swap-gallery).

<img src="docs/images/theme-extreme-max2-select.png" width="32%"> <img src="docs/images/theme-extreme-max-select.png" width="32%"> <img src="docs/images/theme-extreme-5th-select.png" width="32%">
<img src="docs/images/theme-max2-extreme-select.png" width="32%"> <img src="docs/images/theme-max-extreme-select.png" width="32%"> <img src="docs/images/theme-extreme-max2-result.png" width="32%">

**Put new songs on old engines.** EuroMIX2 songs on MAX2, 5thMIX's La Señorita on MAX, and MAX 300 on 5thMIX.

<img src="docs/images/battery-max2-omni-select.png" width="32%"> <img src="docs/images/battery-max-119-select-b.png" width="32%"> <img src="docs/images/battery-5th-swap-max300-play.png" width="32%">

**MARVELOUS timing on MAX2, MAX and 5thMIX.**

<img src="docs/images/marvelous-max2-1.png" width="32%"> <img src="docs/images/marvelous-max-1.png" width="32%"> <img src="docs/images/marvelous-5th-1.png" width="32%">

**Your own SuperDisc.** This test disc has an EXTREME omnimix in MAX2's theme, stock EXTREME PRO, and DDRMAX300: DDRMAX with only MAX 300 on it. Both custom entries have memory cards forced off ([docs/memcard.md](docs/memcard.md)), and every song carries a cabinet light pattern ([docs/lights.md](docs/lights.md)).

<img src="docs/images/superdisc-menu-omni.png" width="32%"> <img src="docs/images/superdisc-menu-max300.png" width="32%"> <img src="docs/images/superdisc-confirm.png" width="32%">
<img src="docs/images/superdisc-installing.png" width="32%"> <img src="docs/images/superdisc-complete.png" width="32%"> <img src="docs/images/superdisc-max300-play.png" width="32%">

## Themes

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

The other way works too: EXTREME's theme maps 114 of 130 textures on MAX2. Older mixes share less
with EXTREME's texture set, so their themes cover less. The 3rd-era mixes use their own texture
names and share none. Your own art works as well: `tools/theme.py export` writes the engine's
textures as PNGs, and `--theme <folder>` builds with your edits ([docs/theme.md](docs/theme.md#the-tool)).

`--menu-music theme` and `--announcer theme` take the music and announcer from the same mix as the
theme ([docs/sound.md](docs/sound.md)).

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

<img src="docs/images/theme-megamix-title-art.png" width="32%"> <img src="docs/images/theme-extreme-megamix-select.png" width="32%"> <img src="docs/images/theme-extreme-megamix-result.png" width="32%">
<img src="docs/images/theme-extremeplus-title-art.png" width="32%"> <img src="docs/images/theme-extreme-extremeplus-select.png" width="32%"> <img src="docs/images/theme-max2-extremeplus-difficulty.png" width="32%">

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
[docs/theme.md](docs/theme.md#bootleg-themes-megamix-and-extreme-plus).

Every swap, screen by screen: [the theme gallery](docs/theme.md#theme-swap-gallery).

## Limitations

What doesn't work, or hasn't been checked. Details in the linked docs.

- **Lights:** checked in MAME on the four cabinet lamps (EXTREME, MAX2, 5thMIX engines); the neon (lamp bit 0) isn't exposed by MAME, and a 5thMIX stock song wasn't followed to the end (the harness fails it early). [docs/lights.md](docs/lights.md)
- **Song caps:**
  - EXTREME's patched cap is 505 songs; the 444-song omnimix is the largest build tested.
  - MAX2's patched cap is 179, but only 155 songs are verified in MAME. At 160 songs it hangs on the loading screen after Select Difficulty ([docs/testing.md](docs/testing.md)). Keep MAX2 builds at 155 or fewer.
- **Courses (EXTREME only):**
  - EXTREME allows 31 courses per mode. Stock uses 30 Oni and 25 Nonstop.
  - Stock courses are never dropped or replaced.
  - A 31st Oni course blanked the Challenge course screen in MAME, and Nonstop slots 26–31 are untested. Adding past the stock count is a hard limit for now: the builder refuses every port, with a reason, until a slot is verified safe ([docs/courses.md](docs/courses.md)).
  - Ported course names and banners aren't done: EXTREME draws them from textures tied to the course number.
  - MAX, 5th and 4th Plus have no course file the builder can read.
- **Long versions** (5thMIX's HOT LIMIT, B4U glorious style, DYNAMITE RAVE Long ver., OOPS!... Fired Up Mix) cost two stages on EXTREME, MAX2, MAX and 5thMIX (checked in MAME), except in event mode (read from the code, not tested). Known limits, not planned to change ([docs/mdb.md](docs/mdb.md#long-versions-costs-two-stages-per-engine)):
  - **4thMIX PLUS** has no long-version flag, so there they cost one stage.
  - **EXTREME and MAX2** list long songs on every stage. Picked on the final stage, a long song costs only the one stage left. 5thMIX and MAX list them only when exactly two stages remain.
  - **MAX** can't take the four long versions: their charts are larger than MAX's chart limit (DYNAMITE RAVE Long ver. is 19,148 bytes against 15,532), so the library refuses them.
- **MARVELOUS on MAX2, MAX and 5thMIX** is display only: a sprite for the tightest window. Scoring, the result screen and rankings are unchanged ([docs/mods.md](docs/mods.md)).
- **Themes:**
  - On 5th and 4th Plus engines a theme only partly applies ([docs/builder.md](docs/builder.md)).
  - Some screens keep the engine's own art inside a swapped theme (atlases with another layout, fonts, the result groove panel); see [docs/theme.md](docs/theme.md#theme-swaps-fit).
- **Songs:**
  - MAX 300 is too big for 4th Plus: its chart with 4th Plus's couple and battle charts (23,588 bytes) is over the largest stock chart there, so the build refuses it ([docs/testing.md](docs/testing.md)).
  - HYSTERIA, COW GIRL and MEMORIES have charts that run past the end of their audio.
  - Two 5thMIX banner files (iwas, seve) fail to decode; those songs get a text banner ([docs/mix-5th.md](docs/mix-5th.md)).
- **Announcer swaps:**
  - EXTREME engine only.
  - Each mix's lines were matched to EXTREME's from the game code and are being checked by ear in the app's Voice tab; a line may still play in the wrong place.
  - Three sources (MAX2, 3rdMIX PLUS, DREAMS COME TRUE) were heard at the right speed in MAME builds; the others haven't been run.
  - The early spin-offs have no gameplay comments, so a swap from them keeps EXTREME's for those ([docs/sound.md](docs/sound.md)).
- **Memory cards are off in any changed-library build** (`--memcard auto`; `--memcard stock` keeps the operator setting). There is no card save for omnimix scores; rankings stay on the cabinet. MAME has no card reader, so the card prompt itself was never seen there ([docs/memcard.md](docs/memcard.md)).
- **Untested on real hardware:** everything is tested in MAME. The installer disc, its MDEC menu video, and load times for song backgrounds read from the CD haven't been tried on a cabinet.
- **Screenshots** in this README and the docs show Konami's art from games running in MAME.

## The app

`node app/server.mjs`, then open http://127.0.0.1:5730. It only listens on your own machine.

![Library: every song as its banner](docs/images/app-library.png)

| | |
|---|---|
| ![A song's preview, charts and groove radar](docs/images/app-song.png) | ![Build tab](docs/images/app-build.png) |
| *Open a song for its preview, charts, groove radar and movie timeline.* | *Build with a theme, the song cap, speed menu, and save it for discs.* |
| ![Saved builds](docs/images/app-saved.png) | ![Disc tab: order the installer menu](docs/images/app-disc.png) |
| *Saved builds: their recipe, size and menu title.* | *Pick saved builds and stock mixes, order the menu, and build the disc.* |

The Voice tab labels announcer clips by ear, lines up every mix's clips by what they're for in a
Matrix (play, approve, flag), and builds voice packs. More in [app/README.md](app/README.md).

## Setup

Tested on Windows 11 with Python 3.10, Node 24 and MAME 0.289. The commands below are for
Git Bash or MSYS2; in PowerShell set variables with `$env:NAME = "..."` instead of `export`.

### 1. Install the tools

| Tool | Version | Used for |
|---|---|---|
| [Python](https://www.python.org/) | 3.10 or newer | every tool in `tools/` |
| Pillow and numpy | `pip install pillow numpy` | textures, banners, themes, the installer menu and its video |
| [ffmpeg](https://ffmpeg.org/) | on `PATH` | audio and movie conversion |
| [Node](https://nodejs.org/) | 18 or newer | the web app (no `npm install` needed) |
| [MSYS2](https://www.msys2.org/) | MINGW64 shell | building MAME (step 3) |

### 2. Clone this repo and add your files

```sh
git clone --recurse-submodules https://github.com/<you>/DDRShine.git
cd DDRShine
mkdir Source
```

The disc tools (ISO reader/writer, installer menu, flash checksums) are the shared k573tools
library in `lib/k573tools`, a git submodule; in a clone made without `--recurse-submodules`,
run `git submodule update --init`.

`Source/` is git-ignored: everything from a Konami disc lives there and never goes in git.
**None of these files are included, linked or provided here, and they never will be.** Use
your own, legally obtained copies:

| File | Where it goes | Needed for |
|---|---|---|
| The EXTREME PRO with Clarity CD image | `Source/clarity-with-stage2-cd.iso` | the EXTREME engine and every EXTREME build |
| The SuperDisc DVD image | `Source/clarity-with-stage2-dvd.iso` | the other engines, other mixes' songs and themes, stock entries on your discs |
| Optional: the DDR MegaMIX / DDR EXTREME Plus install discs | see [Bootleg themes](#bootleg-themes-megamix-and-extreme-plus) | `--theme megamix` / `--theme extremeplus` |
| System 573 BIOS (`700a01.22g`, `h8a01.bin`) | `<MAME folder>/roms/sys573/` | MAME tests |

To keep the data somewhere else, set `DDRSHINE_SOURCE` to that folder (or `DDRSHINE_DVD` for
just the DVD image).

### 3. Build MAME with the `ddrshine` machine

Tests run on a MAME machine this repo adds: a System 573 with DDR's I/O board, a flash card and
a CD drive, the way a SuperDisc boots on a cabinet. In the MSYS2 MINGW64 shell:

```sh
pacman -S make git mingw-w64-x86_64-gcc mingw-w64-x86_64-python mingw-w64-x86_64-libc++ \
          mingw-w64-x86_64-lld mingw-w64-x86_64-llvm
git clone --filter=blob:none https://github.com/mamedev/mame.git /c/mame
cd /c/mame
git checkout a3d8e865c1          # 0.289, the commit the patch is made against
git apply <path to DDRShine>/tools/mame/ddrshine-dev-target.patch
make -j8 SUBTARGET=ksys573 SOURCES=src/mame/konami/ksys573.cpp TOOLS=1 REGENIE=1
python <path to DDRShine>/tools/mame/make_digital_id.py C:/mame   # the I/O board's serial ID
```

This builds `ksys573.exe` and `chdman.exe`, which run outside MSYS2. Then tell DDRShine where
they are (the default is `H:\Github\mame`):

```sh
export DDRSHINE_MAME=C:/mame
```

MAME's "WRONG CHECKSUMS" warning for `digital-id.bin` is expected. Details and the Lua
scripts: [tools/mame/README.md](tools/mame/README.md).

### 4. Unpack a workspace

```sh
python tools/ddrshine.py extract                 # EXTREME, from the CD image -> Source/workspace
python tools/ddrshine.py extract --mix max2      # another engine, from the DVD -> Source/workspace-max2
```

A workspace is the unpacked game the builder works from: its song list (`library.json`), songs
and remaster folder.

### 5. Export other mixes' songs and themes (for omnimixes and theme swaps)

Once, from the DVD (this takes a while; everything lands in `Source/exports` and `Source/themes`):

```sh
python tools/mixes/newer.py export      # 4thMIX PLUS, 5thMIX, MAX, MAX2, EuroMIX 2, Solo ...
python tools/mixes/older.py export      # the 3rdMIX-era mixes
python tools/mixes/early.py export dr  --out Source/exports   # the earliest discs
python tools/mixes/early.py export dct --out Source/exports
python tools/mixes/themes.py export-all # every mix's UI textures, for --theme (bootlegs too, if their discs are there)
```

Format and per-mix notes: [docs/mix-export.md](docs/mix-export.md).

### 6. Pick the songs

```sh
python tools/ddrshine.py library add-mix Source/exports        # every exported song that fits
python tools/ddrshine.py library select --dry-run              # or: exactly the songs picked in Source/catalogue.csv (docs/catalogue.md)
python tools/ddrshine.py library add path/to/stepmania/song     # a StepMania folder
python tools/ddrshine.py library list                           # what the build will hold
```

`library remove CODE`, `keep CODE` and `restore [--from MIX]` take songs out, put them back, or
start again from a mix's stock list ([docs/builder.md](docs/builder.md)).

### 7. Build and test in MAME

```sh
python tools/ddrshine.py build --out Source/build/omni --theme max2 --songcap 505 \
    --save omni --title "MY OMNIMIX"
python tools/ddrshine.py test --out Source/build/omni --song radu    # headless: boots, plays, screenshots
```

A changed song list gets the omnimix defaults on its own: OMNI on the loading screen and as
the default score name, the version sort, memory cards off. Every option is in
`python tools/ddrshine.py build --help` and [docs/builder.md](docs/builder.md#build-options).

### 8. Make an installer disc and play it

```sh
python tools/ddrshine.py disc --out Source/discs/mine/mine.iso --order build:omni stock:extreme
```

That writes `mine.iso` (burn it to a DVD-R for the cabinet) and `mine.chd` (for MAME). To play
it yourself, from the MAME folder:

```sh
./ksys573.exe ddrshine -cdrom <DDRShine>/Source/discs/mine/mine.chd \
    -nvram_directory <DDRShine>/Source/play/mine/nvram -cfg_directory <DDRShine>/Source/play/mine/cfg \
    -window -autoboot_script <DDRShine>/tools/mame/lua/disc_play.lua
```

The installer runs first (Left Ctrl / Left Alt move, 1 confirms), then the game. Give each disc
its own `Source/play/...` folder: a new folder means a fresh install. All the keys:
[docs/mame-keys.md](docs/mame-keys.md). Installing on a real cabinet (DIP switch 4, holding
TEST, the PC card): [docs/workflow.md](docs/workflow.md).

### Or use the app

```sh
node app/server.mjs        # then open http://127.0.0.1:5730
```

Steps 6 to 8 (songs, theme, every build option, saved builds, discs, MAME tests) are all in
the app. Steps 1 to 5 still need the command line once.

## Repository layout

| Path | What's there |
|---|---|
| `tools/ddrshine.py` | The command line: `extract`, `library`, `build`, `builds`, `disc`, `test`. |
| `tools/disc/` | Formats: flash filesystem, music database, charts, audio, textures, movies, ISO, installer. |
| `tools/mixes/` | The SuperDisc's mixes: song export and import, engine profiles, themes, version selector. |
| `tools/patch/` | Program patches (song cap, file table, art from CD, default name, sort, speed, CD folders). |
| `tools/mame/` | The MAME dev-target patch and the Lua scripts that drive headless tests. |
| `app/` | The local web app. |
| `docs/` | Everything we worked out. Start at [docs/README.md](docs/README.md). |
| `Source/` | **Not in git.** Your disc images and BIOS, the extracted game, builds, saved builds, discs and MAME runs. |

The engine is tracked in git. Builds and anything extracted from a disc are not.

## Docs

[docs/README.md](docs/README.md) catalogues every doc and tool: disc formats, each engine, each
patch, themes, song import, the installer disc and MAME testing.

## Legal

DDRShine is an unofficial fan project. It isn't affiliated with, endorsed by or connected to
Konami. Dance Dance Revolution, DDR, BEMANI, System 573 and the related names and logos are
trademarks of Konami Digital Entertainment. This repository has no game code, data, audio or
art of Konami's beyond the screenshots above, which show the games running under MAME.
Use it only with hardware and discs you own.

Again: **no warranty. You're on your own.**
