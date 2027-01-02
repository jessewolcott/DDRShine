# Setting up DDRShine

From a fresh clone to a disc you can burn. The [README](../README.md) has the short version.

Tested on Windows 11 with Python 3.10, Node 24 and MAME 0.289. The commands below are for
Git Bash or MSYS2; in PowerShell set variables with `$env:NAME = "..."` instead of `export`.

## 1. Install the tools

| Tool | Version | Used for |
|---|---|---|
| [Python](https://www.python.org/) | 3.10 or newer | every tool in `tools/` |
| Pillow and numpy | `pip install pillow numpy` | textures, banners, themes, the installer menu and its video |
| [ffmpeg](https://ffmpeg.org/) | on `PATH` | audio and movie conversion |
| [Node](https://nodejs.org/) | 18 or newer | the web app (no `npm install` needed) |
| [MSYS2](https://www.msys2.org/) | MINGW64 shell | building MAME (step 3) |

## 2. Clone this repo and add your files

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
| Optional: the DDR MegaMIX / DDR EXTREME Plus install discs | see [Bootleg themes](theme.md#bootleg-themes-megamix-and-extreme-plus) | `--theme megamix` / `--theme extremeplus` |
| System 573 BIOS (`700a01.22g`, `h8a01.bin`) | `<MAME folder>/roms/sys573/` | MAME tests |

To keep the data somewhere else, set `DDRSHINE_SOURCE` to that folder (or `DDRSHINE_DVD` for
just the DVD image).

## 3. Build MAME with the `ddrshine` machine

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
scripts: [tools/mame/README.md](../tools/mame/README.md).

## 4. Unpack a workspace

```sh
python tools/ddrshine.py extract                 # EXTREME, from the CD image -> Source/workspace
python tools/ddrshine.py extract --mix max2      # another engine, from the DVD -> Source/workspace-max2
```

A workspace is the unpacked game the builder works from: its song list (`library.json`), songs
and remaster folder.

## 5. Export other mixes' songs and themes (for omnimixes and theme swaps)

Once, from the DVD (this takes a while; everything lands in `Source/exports` and `Source/themes`):

```sh
python tools/mixes/newer.py export      # 4thMIX PLUS, 5thMIX, MAX, MAX2, EuroMIX 2, Solo ...
python tools/mixes/older.py export      # the 3rdMIX-era mixes
python tools/mixes/early.py export dr  --out Source/exports   # the earliest discs
python tools/mixes/early.py export dct --out Source/exports
python tools/mixes/themes.py export-all # every mix's UI textures, for --theme (bootlegs too, if their discs are there)
```

Format and per-mix notes: [docs/mix-export.md](mix-export.md).

## 6. Pick the songs

```sh
python tools/ddrshine.py library add-mix Source/exports        # every exported song that fits
python tools/ddrshine.py library select --dry-run              # or: exactly the songs picked in Source/catalogue.csv (docs/catalogue.md)
python tools/ddrshine.py library add path/to/stepmania/song     # a StepMania folder
python tools/ddrshine.py library list                           # what the build will hold
```

`library remove CODE`, `keep CODE` and `restore [--from MIX]` take songs out, put them back, or
start again from a mix's stock list ([docs/builder.md](builder.md)).

## 7. Build and test in MAME

```sh
python tools/ddrshine.py build --out Source/build/omni --theme max2 --songcap 505 \
    --save omni --title "MY OMNIMIX"
python tools/ddrshine.py test --out Source/build/omni --song radu    # headless: boots, plays, screenshots
```

A changed song list gets the omnimix defaults on its own: OMNI on the loading screen and as
the default score name, the version sort, memory cards off. Every option is in
`python tools/ddrshine.py build --help` and [docs/builder.md](builder.md#build-options).

## 8. Make an installer disc and play it

```sh
python tools/ddrshine.py disc --out Source/discs/mine/mine.iso --order build:omni stock:extreme
```

Games from a Fix repo's own installer disc (DDR5thMixFix, DDR3rdMixFix; see
[projects.md](projects.md)) go on with `disc:PATH.iso#N`, game N of that disc counting from 0:

```sh
python tools/ddrshine.py disc --out Source/discs/mine/mine.iso --order build:omni \
    "disc:H:/Github/DDR5thMixFix/Source/out/DDR5thMixFix.iso" stock:extreme
```

A folder that clashes with another entry's is renamed in that game's program (5thMIX Fix's
`DAT` becomes `5TH` next to EXTREME), and its checksum is resealed.

DDR SHINE Battle Mode goes on from a small disc made of its own first:
`python tools/disc/battleimages.py BATTLE.ISO Source/discs/battle`, then
`disc:Source/discs/battle/battle-images.iso` in `--order`
([superdisc.md](superdisc.md#ddr-shine-battle-mode-on-a-disc-toolsdiscbattleimagespy)).

That writes `mine.iso` (burn it to a DVD-R for the cabinet) and `mine.chd` (for MAME). To play
it yourself, from the MAME folder:

```sh
./ksys573.exe ddrshine -cdrom <DDRShine>/Source/discs/mine/mine.chd \
    -nvram_directory <DDRShine>/Source/play/mine/nvram -cfg_directory <DDRShine>/Source/play/mine/cfg \
    -window -autoboot_script <DDRShine>/tools/mame/lua/disc_play.lua
```

The installer runs first (Left Ctrl / Left Alt move, 1 confirms), then the game. Give each disc
its own `Source/play/...` folder: a new folder means a fresh install. All the keys:
[docs/mame-keys.md](mame-keys.md). Installing on a real cabinet (DIP switch 4, holding
TEST, the PC card): [docs/workflow.md](workflow.md).

## Or use the app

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
| `docs/` | Everything we worked out. Start at [docs/README.md](README.md). |
| `Source/` | **Not in git.** Your disc images and BIOS, the extracted game, builds, saved builds, discs and MAME runs. |

The engine is tracked in git. Builds and anything extracted from a disc are not.
