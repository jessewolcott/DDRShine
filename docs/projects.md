# The project family

DDRShine is one of several repos that share tools and findings about Konami's System 573 and
the DDR games on it. This page says what each one is, what it shares, and how they fit together.

| Repo | What it is | Uses k573tools | Visibility |
|---|---|---|---|
| [DDRShine](https://github.com/jessewolcott/DDRShine) | Builds new mixes (engine × song list × theme) and SuperDisc-style installer discs. | yes, `lib/k573tools` | private |
| [k573tools](https://github.com/jessewolcott/k573tools) | The shared library: ISO images, the installer menu, flash checksums, the disc builder, MAME scripts. | (is it) | private |
| [DDR5thMixFix](https://github.com/jessewolcott/DDR5thMixFix) | 5thMIX fixes: a 60 s song wheel and the 1st PASS songs unlocked. | yes, `lib/k573tools` | public |
| [DDR3rdMixFix](https://github.com/jessewolcott/DDR3rdMixFix) | 3rdMIX Korea2 and PLUS fixes: SSR by default, VIVID, every 3rd-era song on one wheel. | yes, `lib/k573tools` | public |
| [DDRShine-BattleMode](https://github.com/jessewolcott/DDRShine-BattleMode) | DDR SHINE BATTLE MODE!: a two-player party game of mini games for the cabinet, with its own installer disc. | no | private |
| [700a01](https://github.com/jessewolcott/700a01) | The DDR SHINE BIOS: an animated boot screen for the 573's 700A01 BIOS, and a map of the BIOS. | no | public |
| DDRSN2Shine | The sister project for DDR SuperNOVA 2 on Python 2 hardware (a PS2 with an I/O board). | no | private |

None of them hold Konami data. Each reads the user's own discs from a git-ignored `Source/`
folder at run time.

## k573tools: the shared library

One copy of the code every 573 repo needs, added to each as a git submodule at
`lib/k573tools`. Fixes made in it reach every repo when its submodule is moved forward.

**What it has** (its own README lists every module):

- `iso9660.py` / `isowrite.py`: read, patch and write ISO 9660 images. Identical files are
  stored once.
- `installer.py`: the SuperDisc installer's menu table in `PSX.EXE`: read it, write a new
  one, and work out the button presses that reach an entry (for MAME runs).
- `fancymenu.py` and `fancymenu/`: the **graphical installer menu**, a MIPS program that
  replaces the installer's text menu. It has a banner and info panel per entry and a confirm
  screen, with the DDR SHINE look (the 700A01 boot screen's sunburst, logo and colours). Two
  more entries come with it:
  - **BOOT INSTALLED**, first and selected at start, starts the game already in the flash
    without installing anything. So a cabinet left on DIP switch 4 boots the disc menu, and
    one press of 1P Start plays.
  - **TEST MODE** checks the cabinet without a game. Sound plays a chord on the top speakers
    and 40 Hz on the woofers, left, right or both. Input shows each pad's sensors as they
    register. Lights walks every lamp on a drawn cabinet, then ALL ON. DIP switch 1 boots
    straight into it.

  The menu reads the front panel buttons straight from the JAMMA edge, debounced, and the 2P
  buttons play notes. It follows the real GPU's rules, bounds every wait and kicks the watchdog.
- `mdecvid.py`: an optional background video for the menu, as MDEC frames.
- `checksum.py`, `cdpaths.py`, `ddrfs.py`: the flash image's `checksum.dat`, the CD paths
  inside a game program (rename a folder, rename the boot images), and the flash file system.
- `discbuild.py`: the installer-disc builder behind each Fix repo's `makedisc.py`: games,
  presets, folder renames, checks, ISO, CHD and a JSON report.
- MAME Lua scripts that install a disc and boot the result.

DDRShine's `tools/builds.py` has its own disc planner (saved builds, stock SuperDisc mixes,
Fix games) and uses k573tools for the ISO, the menu and the checksums.

## The Fix repos

Each one fixes one SuperDisc game and ships its own installer CD, built from the user's own
disc with k573tools' `discbuild.py`.

- **DDR5thMixFix**: the 20 s Select Music timer becomes 60 s (any length from 1 to 546), and
  the nine 1st PASS songs and the hidden character are open from the first boot.
  `python tools/disc/build5thfix.py`.
- **DDR3rdMixFix**: Korea2 and 3rdMIX PLUS boot into STEP STEP REVOLUTION, always show the
  play-style menu, default to VIVID arrows, always list the AMD remixes, and hold all 106
  3rd-era songs (EuroMIX's eight too) on one A to Z wheel with 60 s to pick.
  `python tools/merge3.py k2`, `python tools/merge3.py plus`, then
  `python tools/disc/build3rdfix.py`.

### Fix games on a DDRShine disc

A DDRShine disc can carry a Fix repo's games next to its own builds and the stock mixes. Give
`disc` the Fix disc's ISO, with the game's number on that disc after `#`:

```sh
python tools/ddrshine.py disc --out Source/discs/super/super.iso --order \
    build:extreme-omni-max2 \
    "disc:H:/Github/DDR5thMixFix/Source/out/DDR5thMixFix.iso" \
    "disc:H:/Github/DDR3rdMixFix/Source/out/discs/DDR3rdMixOmni/DDR3rdMixOmni.iso#0" \
    "disc:H:/Github/DDR3rdMixFix/Source/out/discs/DDR3rdMixOmni/DDR3rdMixOmni.iso#1" \
    stock:extreme
```

The game's flash images and CD folders are copied from that disc. A folder another entry
uses is renamed in the game's program, and its `checksum.dat` resealed: 5thMIX Fix reads
`/DAT/`, like EXTREME, so here it reads `/5TH/`. The Fix disc's own `.json` report must sit
next to its ISO. The `ddrshine.py disc --disc PATH.iso#N` option does the same after the
stock mixes. A Fix game on a DDRShine disc doesn't need that repo's k573tools to be up to
date: only its game images and folders are taken. The menu is DDRShine's.

Battle Mode goes on the same way, from the small disc `tools/disc/battleimages.py` makes of its
own (`disc:Source/discs/battle/battle-images.iso`): the SuperDisc installer overwrites the start of
the flash, where Battle Mode's own install keeps its record. See
[superdisc.md](superdisc.md#ddr-shine-battle-mode-on-a-disc-toolsdiscbattleimagespy).

## 700a01: the DDR SHINE BIOS

An animated boot screen for the 573's 700A01 BIOS. The DDR SHINE logo flies in, flashes and
sparkles while the self-test runs, with the static and colour bars gone. The repo also maps
how the BIOS works (`FUNCTIONS.md`); BOOT INSTALLED starts a game from the flash the way the
BIOS shell does. The menu's DDR SHINE look comes from this boot screen. Its two logo layers are in
k573tools (`k573/art/`, MIT, from 700a01).

## DDRSN2Shine

The same goal as DDRShine, for DDR SuperNOVA 2 (and SuperNOVA 1) on Konami's Python 2 arcade
hardware. It builds mixes from the user's own hard disk image and tests them in PCSX2, and it
runs a private e-amusement-compatible server. It shares the DDR SHINE logo with these repos,
but no code: the hardware is different.

## Moving k573tools forward

Changes go into k573tools first, then each repo moves its submodule:

```sh
cd lib/k573tools && git pull && cd ../..
git add lib/k573tools && git commit -m "Update k573tools to <commit>: <what changed>"
```

After a menu change, rebuild a repo's discs to get it. Discs already built keep the menu they
were made with.
