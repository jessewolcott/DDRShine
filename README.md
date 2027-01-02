# ⚠️ This is FAN MADE SOFTWARE for a 30 YEAR OLD COMPUTER. USE AT YOUR OWN RISK. 
# ⚠️ DON'T MESSAGE ME. NO WARRANTY EXPRESSED, IMPLIED, HINTED AT, OR DREAMED ABOUT. 
# ⚠️ YOU'RE ON YOUR OWN.

## Disclaimer: Yes, I used AI, with loads of other stuff, to make this happen. I acknowledge it openly. If you don't like that, that's ok!

> This has been tested on a real machine, and we found no issues. For any bugs or graphical inconsistencies, or feature requests, please use Github's Issues Tracker

---

# DDRShine

DDRShine builds new Dance Dance Revolution mixes for Konami's System 573 arcade hardware.
Start from your own DDR EXTREME and SuperDisc discs. Pick an **engine** (the game program), a
**song list** and a **theme**, and DDRShine builds a mix that installs and runs on the original
cabinet. Every build is tested headless in MAME before it goes near a real machine.

Builds go onto your own SuperDisc-style DVD: up to 16 mixes behind a DDR SHINE installer menu.
From that menu you can also boot whatever is already installed, or test the cabinet's
speakers, pads and lamps.

| | |
|---|---|
| ![Select Music opening in the version sort on an omnimix build](docs/images/game-select-version-sort.gif) | ![The DDR SHINE installer menu, BOOT INSTALLED selected](docs/images/installer-shine-menu.gif) |
| *An omnimix build: Select Music opens in the version sort, and every mix has its folder.* | *The installer menu: boot the installed game, install a mix, or test the cabinet.* |
| ![DDRMAX 6thMIX's engine wearing EXTREME's title screen](docs/images/theme-max-extreme-title.gif) | ![The test mode's input page: both pads with their sensors](docs/images/testmode-input.gif) |
| *DDRMAX's engine wearing EXTREME's theme.* | *The test mode: every sensor on both pads, live.* |

## Features

### Build the mix you want

- **Omnimix.** EXTREME's 241 songs plus the arcade songs it lacks from the other mixes,
  with their charts, audio, art and lamp tracks; you choose which mixes. A pick list adds
  console exclusives from the PS1 and PS2 discs you own, and no song goes in twice. The current
  build has 435 songs
  ([songlists](docs/songlists/), [console discs](docs/console-discs.md)).
- **Five engines.** EXTREME, DDRMAX2, DDRMAX, 5thMIX and 4thMIX PLUS, each with any song list.
  Start from any mix's stock list ([builder](docs/builder.md)).
- **Themes across engines.** Put one mix's menus and title on another engine: EXTREME, MAX2
  and MAX swap almost completely. The DDR MegaMIX and DDR EXTREME Plus bootlegs are themes too.
  Original art fills the gaps a theme leaves ([themes](docs/theme.md#themes-across-engines)).
- **Wheel art per theme.** Title strips for every song in the build, in the theme's style
  ([wheel art](docs/wheelart.md)).
- **Menu music and announcer from another mix** (EXTREME engine). Choose from 13 mixes'
  announcers, matched line by line, or build your own voice pack in the app
  ([sound](docs/sound.md)).
- **StepMania import.** `.sm` song folders become DDR charts, audio, banners and backgrounds
  ([StepMania import](docs/sm-import.md)).
- **Remaster.** Better audio, art and movies for stock songs, with the same charts and timing
  ([remaster](docs/remaster.md)).

### Plays right on the cabinet

- **Cabinet lights for every song** on every engine: the stock lamp tracks, the 3rd-era
  `.lmp` files, and new tracks made from the chart for imports ([lights](docs/lights.md)).
- **Bigger libraries.** EXTREME's song cap goes from 248 to 505 and MAX2's from 119 to 179,
  the flash file table to 3,071 files, and song backgrounds can load from the CD
  ([song cap](docs/song-cap.md), [file table](docs/file-table.md), [art from CD](docs/art-from-cd.md)).
- **Omnimix defaults.** OMNI as the default score name, Select Music in the version sort, and
  memory cards off, so cards never save scores under the wrong song ids ([memory cards](docs/memcard.md)).
- **MARVELOUS judgments on MAX2, MAX and 5thMIX**, x0.25 speed, and the mods hidden in
  courses exposed ([mods](docs/mods.md)).
- **EXTREME PRO's broken operator screens work again.** LAMP CHECK and DIP SWITCH CHECK crash
  stock PRO; every PRO build gets them back ([mods](docs/mods.md)).
- Every patch is checked, and stock builds stay byte-identical.

### Your own SuperDisc

- **Up to 16 mixes on one DVD:** your saved builds, the SuperDisc's stock mixes, and the
  games from [DDR5thMixFix and DDR3rdMixFix](docs/projects.md#fix-games-on-a-ddrshine-disc),
  in any order.
- **DDR SHINE Battle Mode on the disc:** the two-player party game installs from the same menu
  ([SuperDisc](docs/superdisc.md#ddr-shine-battle-mode-on-a-disc-toolsdiscbattleimagespy)).
- **The DDR SHINE installer menu.** The sunburst, logo and colours of the DDR SHINE BIOS boot
  screen, with a banner and info panel for each mix (engine, theme, song count).
- **BOOT INSTALLED.** It's the menu's first entry, selected at start. Leave the cabinet on the
  disc (DIP switch 4), press 1P Start, and the installed game boots, with no reinstall.
- **TEST MODE.** Hardware tests that need no game, also entered by booting with DIP switch 1 on:
  - **Sound:** a high chord for the top speakers and a 40 Hz tone for the woofers, on the left,
    the right or both.
  - **Input:** both pads drawn with every sensor as it registers, plus the panel buttons.
  - **Lights:** every lamp in turn on a drawn cabinet, then ALL ON.
- **Front panel buttons read straight from the JAMMA edge**, debounced, and the 2P buttons
  play notes.
- **Tested in MAME:** install any menu entry and boot it headless ([SuperDisc](docs/superdisc.md)).

<img src="docs/images/installer-shine-confirm.gif" width="32%"> <img src="docs/images/testmode-sound.gif" width="32%"> <img src="docs/images/testmode-lights.gif" width="32%">

*Installing a mix, the test mode's sound page playing the left speakers, and its ALL ON lamp test.*

### Tools

- **A local web app** for all of it: the library, themes, builds, saved builds, discs and MAME
  tests ([app](app/README.md)).
- **A MAME machine for DDR** (the 573 with DDR's I/O board, a flash card and a CD drive), and a
  test battery of build-and-play cases across every engine ([testing](docs/testing.md)).
- **Marquee art:** a print-ready 27" x 26" DDR SHINE marquee (or translite) with bleed, as a vector
  PDF and a 300 dpi TIFF, plus a Battle Mode version (`tools/marquee.py`).

## Cool stuff we can do

All of these screenshots are from MAME runs of real builds.

**A 444-song EXTREME omnimix**, every song from the SuperDisc mixes. The last one,
Zip-A-Dee-Doo-Dah, sits at song id 476. New scores are saved under OMNI. Below, SANDSTORM, one
of the console songs, autoplayed to AAA.

<img src="docs/images/omni-sandstorm-aaa.gif" width="32%"> <img src="docs/images/omni-ranking-sand.gif" width="32%"> <img src="docs/images/battery-extreme-max2-list-version-folders.png" width="32%">

**Swap themes between engines.** EXTREME wearing MAX2's, MAX's and 5th's theme; MAX2 and MAX
wearing EXTREME's. Every screen of every swap: [the theme gallery](docs/theme.md#theme-swap-gallery).

<img src="docs/images/theme-extreme-max2-select.gif" width="32%"> <img src="docs/images/theme-extreme-max-select.gif" width="32%"> <img src="docs/images/theme-extreme-5th-select.gif" width="32%">
<img src="docs/images/theme-max2-extreme-select.gif" width="32%"> <img src="docs/images/theme-max-extreme-select.gif" width="32%"> <img src="docs/images/theme-extreme-megamix-select.gif" width="32%">

**Put new songs on old engines.** EuroMIX2 songs on MAX2, 5thMIX's La Señorita on MAX, and
MAX 300 on 5thMIX.

<img src="docs/images/battery-max2-omni-select.png" width="32%"> <img src="docs/images/battery-max-119-select-b.gif" width="32%"> <img src="docs/images/battery-5th-swap-max300-play.gif" width="32%">

**MARVELOUS timing on MAX2, MAX and 5thMIX.**

<img src="docs/images/marvelous-max2-demo.gif" width="32%"> <img src="docs/images/marvelous-max-demo.gif" width="32%"> <img src="docs/images/marvelous-5th-demo.gif" width="32%">

**Install it like a real SuperDisc.** An EXTREME omnimix in MAX2's theme, stock EXTREME PRO and
DDRMAX300 (DDRMAX with only MAX 300), installed from the disc and played.

<img src="docs/images/superdisc-installing.gif" width="32%"> <img src="docs/images/superdisc-complete.gif" width="32%"> <img src="docs/images/superdisc-max300-play.png" width="32%">

## Quick start

You need your own copies of the EXTREME PRO with Clarity CD and the SuperDisc DVD in `Source/`,
Python 3.10+ with Pillow and numpy, ffmpeg, Node 18+, and MAME built with this repo's `ddrshine`
machine. **No Konami files are included here, and they never will be.**

```sh
git clone --recurse-submodules https://github.com/<you>/DDRShine.git && cd DDRShine
python tools/ddrshine.py extract                        # unpack EXTREME into Source/workspace
python tools/mixes/newer.py export                      # other mixes' songs (once; see setup)
python tools/ddrshine.py library add-mix Source/exports # every song that fits
python tools/ddrshine.py build --out Source/build/omni --theme max2 --songcap 505 --save omni
python tools/ddrshine.py test --out Source/build/omni --song radu        # headless MAME check
python tools/ddrshine.py disc --out Source/discs/mine/mine.iso --order build:omni stock:extreme
```

Or run `node app/server.mjs` and open http://127.0.0.1:5730.

The full walkthrough covers the tools, building MAME, every export, picking songs, playing a
disc in MAME and installing on a cabinet: **[docs/setup.md](docs/setup.md)**. For the cabinet
side (DIP switch 4, holding TEST, BOOT INSTALLED), see [docs/workflow.md](docs/workflow.md).

## Limitations

The short list:

- Everything is tested in MAME first. On a cabinet the installer menu and the omnimix have
  run; BOOT INSTALLED, the test mode and the new menu look haven't yet.
- MAX2 builds are verified up to the 179-song cap in MAME.
- Courses can't be added yet (stock courses are kept), and long versions cost two stages on
  most engines.
- Themes only partly apply on the 5thMIX and 4thMIX PLUS engines.
- Memory cards are off in any changed-library build, so rankings stay on the cabinet.

Everything else, with the details: [docs/limitations.md](docs/limitations.md).

## Related projects

DDRShine shares its disc and installer code with the other 573 repos through
[k573tools](https://github.com/jessewolcott/k573tools), a submodule at `lib/k573tools`. That
library holds the ISO writer, the installer menu with BOOT INSTALLED and TEST MODE, the flash
checksums and the disc builder.

- [DDR5thMixFix](https://github.com/jessewolcott/DDR5thMixFix): a 60 s song wheel and the
  1st PASS songs unlocked on 5thMIX.
- [DDR3rdMixFix](https://github.com/jessewolcott/DDR3rdMixFix): SSR by default, VIVID arrows,
  and every 3rd-era song on one wheel, for Korea2 and PLUS.
- [DDRShine-BattleMode](https://github.com/jessewolcott/DDRShine-BattleMode): DDR SHINE BATTLE
  MODE!, a two-player party game for the cabinet; it can go on a DDRShine disc.
- [700a01](https://github.com/jessewolcott/700a01): the DDR SHINE BIOS boot screen the menu's
  look comes from.
- DDRSN2Shine: the sister project for DDR SuperNOVA 2.

How they fit together, and putting Fix games on a DDRShine disc: [docs/projects.md](docs/projects.md).

## Docs

[docs/README.md](docs/README.md) catalogues every doc and tool: disc formats, each engine,
each patch, themes, song import, the installer disc and MAME testing.

## Legal

DDRShine is an unofficial fan project. It isn't affiliated with, endorsed by or connected to
Konami. Dance Dance Revolution, DDR, BEMANI, System 573 and the related names and logos are
trademarks of Konami Digital Entertainment. This repository has no game code, data, audio or
art of Konami's beyond the screenshots above, which show the games running under MAME.
Use it only with hardware and discs you own.

Again: **no warranty. You're on your own.**
