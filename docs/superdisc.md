# The SuperDisc installer, and discs of our own

`PSX.EXE` on the SuperDisc DVD (`QSY.DXD`, `SSW.BXF` and `TSV.AXG` are byte-identical
copies, one per boot-file name a boot ROM or mod board looks for) is a PS-X EXE loaded at
`0x80300000`. It is a Konami boot shell with a mix menu written over part of it. Everything
below was read from the EXE (MIPS disassembly) and checked in MAME unless marked otherwise.

## Start-up

- The shell mounts `/cdrom` and opens **`/cdrom/IN/8G`**, its default image (path string at
  `0x80300c54`, copied to `0x80300454`). A disc without `IN/8G` stops at
  **ERROR 113 "Disc device initialization failed."** before the menu (MAME:
  `Source/agents/superdisc/try/snap-a`, then `snap-b` with `IN/8G` added shows the menu).
  The disc builder always includes `IN/8G`.

## The menu

The menu routine is at `0x80317c08` (called from `0x8030baec`). It sits where the shell's
printf used to be: the printf callers were stubbed out, and the old printf's jump table at
`0x80300a18` still points into the leftover bytes after the routine.

- **Table:** 12-byte entries `{title, onboard image path, PC card image path or 0}`. The
  pointer is a `lui/ori` pair at `0x80317c80/84` (stock: `0x803011ec`), with 13 entries.
- **Count:** `slti v0, v0, 13` at `0x80317efc` (rows drawn); `addiu v0, zero, 12` at
  `0x80317fcc` and `0x80318024` (cursor wrap, both directions).
- **Rows:** drawn at x `0x3c`, y `0x39 + 9*i`. The footer starts at y `0xcf`, so at most
  **16 rows** fit without scrolling.
- **Strings:** the titles and paths live in `0x80300ce8-0x80300ef0`. Some library code
  (`0x80318f..0x8031bc..`) still loads addresses in that block as debug-print strings. Those
  prints go nowhere since printf is stubbed (inferred).
- **Input:** P1 button 2 (the "menu right" the harness presses) steps the cursor **back**;
  the other direction steps forward. To reach entry `k` of `n` with button 2, press it
  `(n - k) % n` times (`installer.presses_for`).

On START, `0x80302010` copies the entry:

| Copy | To | Size |
|---|---|---|
| Title | `0x80300f78` | strlen + 4 bytes |
| Onboard path | `0x80300454` | 16 bytes |
| Card path | `0x80341440` | 16 bytes |

So **a path is at most 15 characters**: `/cdrom/IN/` plus 5. A 0 card path writes no card.
`0x80302274` compares a title's bytes 8-11 with the word at `0x80300d88` ("DREA" of DREAMS
COME TRUE) to single out that entry. The rewrite keeps those 4 bytes.

## What installing does

The install screen shows the onboard flash chips (31M ... 27H) and `PCCARD2`, each marked
`OK` as it is written and verified. It then reads:

> INSTALLATION COMPLETE. PLEASE 1) FLIP DIPSW4 TO THE "ON" POSITION 2) RESTART THE CABINET
> 3) HOLD TESTSW DURING BOOT TO RESET RTC MEMORY

The installer copies the two images and nothing else (`tools/mixes/superdisc.py` notes). The
game then runs from flash and reads its CD folders from the disc, which must stay in the drive.

## Our menu: `tools/disc/installer.py`

`write_menu(exe, entries)` writes a new table and strings into freed space, then patches the
pointer and the three count words. The original words are checked first.

- **Table:** right after the kept DCT word, at `0x80300d8c`.
- **Strings:** in whatever is left of `0x80300ce8-0x80300ef0`, the old table block
  `0x803011ec-0x80301288`, and the dead printf tail `0x80318128-0x803182a0`.
- **Limits:**
  - 1-16 entries;
  - titles 1-28 printable ASCII characters;
  - paths `/cdrom/...` of at most 15 characters;
  - everything together about 850 bytes. Sixteen entries fit with titles up to about 16
    characters.

`python tools/disc/installer.py list [EXE]` prints a menu.

## Several builds on one disc: `tools/patch/cdfolders.py`

Each engine names its CD folders in a few plain program strings:

| Engine | Strings (count) | A bundled build reads |
|---|---|---|
| EXTREME | `/DAT/` (1), `/MOV/` (2) | `P<nn>`, `Q<nn>` |
| MAX2 | `/7TH/` (3), audio in `7TH/D` | `P<nn>`, audio in `P<nn>/D` |
| MAX | `/6TH/` (2), audio in `6TH/D` | `P<nn>` |
| 5thMIX | `/5TH/` (1) | `P<nn>` |
| 4thMIX PLUS | `/4PL/` (6: the program and its second copy) | `P<nn>` |

The disc command renames a saved build's folders for its slot `nn` and rewrites the
strings. The renames keep the same length, and the counts are checked. The patched
art-from-CD routine spells `/MOV/` with immediates, so `artcd.set_dir` rewrites those too.
The command then regenerates the build's checksum (the build report's `seal`). Stock mixes
on the disc keep their own folders, so stock EXTREME (DAT, MOV) and two EXTREME builds
(P01/Q01, P02/Q02) coexist.

## Saved builds and discs: `tools/builds.py`

```
python tools/ddrshine.py build --save NAME [--title "MENU TITLE"] ...   # build and keep it
python tools/ddrshine.py builds save NAME ["MENU TITLE"] --out Source/build/x   # keep a finished build
python tools/ddrshine.py builds list | show NAME | title NAME "TITLE" | remove NAME | rebuild NAME
python tools/ddrshine.py disc --out Source/discs/mine/mine.iso --build A --build B --stock max2
python tools/ddrshine.py disc --out X.iso --order stock:extreme build:A stock:5th   # any order
python tools/ddrshine.py test --out Source/agents/x --chd X.chd --entry 1         # MAME: install entry 1
```

`Source/builds/NAME/` holds:
- `recipe.json`: the engine, the build options, a copy of the library, the workspace;
- the two flash images and `build-report.json`;
- `cd.json`, which lists each of the build's CD files as either `base` (unchanged, read
  from the source disc when a disc is made) or `own`;
- `cd/`, with the `own` files.

A stock-library build saves no CD files. Three added songs with all backgrounds on the CD
save about 25 MB.

`rebuild` runs the build again from the recipe. Workspace edits (theme PNGs, remaster
files) are read as they are now, not as they were.

`disc` writes a fresh ISO 9660 image (`tools/disc/isowrite.py`; nothing can be "added" to
an existing disc in place). It holds:
- the patched installer under the four boot names, `INST.STR`, `CARD.DAT`, `GAME.DAT`,
  `IN/8G`;
- each stock mix's images and folders (DCT: its root files);
- each build's `IN/B<nn>G`, `IN/B<nn>C` and renamed folders.

It also writes a CHD for MAME and a `.json` with the menu. Order on the disc: root files,
the builds' folders, the stock folders, the images.

## MAME evidence (`Source/agents/superdisc/`)

- `disc1/sd.iso`: saved builds `max2-skin` (EXTREME with MAX2's theme, stock songs) and
  `plus3` (EXTREME + 3 MAX2 songs, `--art-cd all`), plus stock MAX2.
- `t-entry1/inst_sheet.png`: the installer shows the 3-entry menu; entry 1
  `EXTREME PLUS 3` is selected and installs (onboard OK, PCCARD2), then INSTALLATION
  COMPLETE. `t-entry1/boot_sheet.png`: it boots, attract demos play with their movies
  (read from `Q02`), and the rankings say **OMNI**, plus3's changed-library default.
- `t-entry0/boot_sheet.png`: a fresh install of entry 0 `EXTREME MAX2 SKIN` boots into
  MAX2-styled ranking screens, with **DDR** names (stock library).

## Risks and unknowns

- **Disc size:** discs can be bigger than the SuperDisc DVD; a build adds its own CD files
  only. EXTREME on the DVD already reads up to LBA ~1.3 M. LBAs past the DVD's end
  (~1.36 M) are untested on a cabinet. The builds' folders are placed before the stock
  folders to keep them low.
- **Security cassette:** each engine still needs the cabinet's security cassette to accept
  it. The installer doesn't check, and the MAME target has none (unknown on hardware).
- **Real drive speed:** untested; each build reads its folders like the stock disc does.
