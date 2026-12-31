# Workflow: from a song list to a cabinet

The whole path, in the web app (`node app/server.mjs`, http://127.0.0.1:5730) or on the
command line. Each step names both.

## 1. Pick the engine and the songs

- **Engine:** the header's Engine selector picks the game program (EXTREME, MAX2, MAX,
  5thMIX, 4thMIX PLUS). Each engine has its own workspace (`Source/workspace[-mix]`), made
  once with `python tools/ddrshine.py extract --mix MIX`.
- **Library tab:** remove or keep stock songs, add StepMania folders, and import other
  mixes' songs.
  - **Restore stock list from…** starts from any mix's song list (the version selector).
  - CLI: `ddrshine.py library add | add-mix | remove | keep | restore --from MIX`
    (docs/builder.md, docs/mix-export.md).

## 2. Pick a theme

- **Build tab:** the Theme selector maps another mix's UI onto the engine
  (docs/theme.md, `tools/mixes/themes.py`).
- **Theme tab:** export the textures, replace PNGs, and build with "My edited theme
  folder".

## 3. Build and test

- **Build tab:** Build writes `Source/build/<name>`, holding the flash images, a disc
  image and a CHD.
- **Play test tab:** boots it in MAME and can play a song.
- CLI: `ddrshine.py build --out Source/build/NAME [--theme MIX] [--songcap N] ...`, then
  `ddrshine.py test --out Source/build/NAME [--song CODE]`.

## 4. Save the build

A saved build keeps what a disc needs:
- the flash images;
- the CD files the build changed (stock files are read from the source disc later);
- a recipe: the engine, the options and a copy of the library.

Ways to save:
- **Build tab:** tick "Save it for discs as" before building.
- **Saved builds tab:** pick a finished build folder, name it, and give it an installer
  menu title.
- CLI: `build ... --save NAME --title "MENU TITLE"`, or
  `builds save NAME "MENU TITLE" --out Source/build/x`.

The Saved builds tab lists, retitles, rebuilds (from the recipe) and deletes saved builds.
CLI: `builds list | show | title | rebuild | remove`.

## 5. Make a disc

**Disc tab:** click saved builds and SuperDisc mixes to add them to the installer menu,
order them with the arrows (up to 16), name the disc, and press Build disc. The disc lands in
`Source/discs/<name>/` (`.iso`, `.chd`, `.json`) and can be downloaded from the tab.

CLI:
```
python tools/ddrshine.py disc --out Source/discs/mine/mine.iso --order build:omni stock:extreme stock:max2
```

Each saved build gets its own CD folders, so any number of builds of one engine share the
disc with the stock mixes (docs/superdisc.md).

**The installer menu** is graphical by default:
- **Background:** a looping video;
- **Banners:** each entry's banner, from its title screen, so a reskinned build shows its theme;
- **Info panel:** engine and theme as mix versions (EXTREME, MAX2...; a build without a theme shows its engine's), song count;
- **Confirm:** a confirm screen before installing.

On the **Disc tab**, pick the menu style and the background video (the default arrows, none,
or a video file on this computer).

On the **Saved builds tab**, **Banner…** shows a build's banner, and you can replace it with
your own picture. Or from the CLI:
```
python tools/ddrshine.py builds banner omni my-banner.png      # none = back to the title screen
python tools/ddrshine.py disc --out ... --video intro.mp4      # or --video none, or --text-menu
```

## 6. Check it in MAME

`python tools/ddrshine.py test --out Source/discs/mine/run1 --chd Source/discs/mine/mine.chd --entry N`
installs menu entry N (0 = first) on a fresh MAME machine, power-cycles it and boots the
game. On a graphical-menu disc it also presses Start on the confirm screen. `--entry` reads the menu from `mine.json`. Snapshots of the menu and the install land
in `run1/snap/inst_*`, the boot in `run1/boot_sheet.png`.

`DDRS_MAME_ARGS` adds MAME options to the play boot of `test`. For example, `-debug -debugger none -log`
lets a Lua script (via `DDRS_EXTRA_LUA`) set breakpoints and watchpoints with `cpu.debug:bpset` /
`wpset`. Their `logerror` output goes to `error.log` in the MAME folder. Lua write taps miss writes
to main RAM there; watchpoints catch them.

To play a disc yourself, start MAME with `tools/mame/lua/disc_play.lua`. It opens the installer;
press J after an install to boot the installed mix. The keys are in [mame-keys.md](mame-keys.md).

## 7. Install on the cabinet

A System 573 with the Digital I/O board (MP3 audio), a DVD-capable ATAPI drive (discs are
DVD-sized; a disc under 700 MB also burns to CD-R), a 32 MB PC card in slot 2 for engines
that use one, and the security cassette the engine expects.

1. **Burn** the `.iso` to a DVD-R (or CD-R if it fits) at a low speed, as plain data (ISO
   9660; no extra session, no Joliet needed).
2. **Boot from the disc:** set **DIP switch 4 OFF** so the BIOS boots the CD drive, put the
   disc in and power on. The SuperDisc installer menu appears.
3. **Pick an entry** with the 1P left/right buttons and press **1P START**. The installer
   writes the onboard flash and the PC card (each chip shows OK) and then shows
   INSTALLATION COMPLETE.
4. **Boot the game:** as the screen says, flip **DIP switch 4 ON**, restart the cabinet, and
   **hold the TEST button while it boots** to reset the RTC memory (the old mix's settings
   and scores don't apply to the new one).
5. **Leave the disc in the drive.** The game reads its songs, movies and (with art-from-CD)
   backgrounds from its folders on the disc.

Or leave **DIP switch 4 OFF** for good. The menu's first entry, **BOOT INSTALLED**, is selected
when it appears, so one press of **1P START** boots the installed mix with no install. After a
new install, hold TEST while pressing START on it, in place of step 4's held boot (the game
checks TEST as it starts; untested on a cabinet).

To check what's in the flash, pick **VERIFY INSTALLED** (just above TEST MODE): it reads the
onboard flash and the PC card and shows MATCH with the mix's name, MISMATCH with the bad blocks
and chips, or EMPTY. It writes nothing.

To switch mixes, install another entry from the same disc (with DIP 4 OFF). The disc is the
library; the flash holds one installed mix at a time.

What's verified: steps 2-4 in MAME (docs/superdisc.md, MAME evidence). On a real cabinet
it's unverified: drive speed, burned-media compatibility, LBAs past the SuperDisc DVD's
size, and the cassette.
