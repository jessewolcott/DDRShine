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
  P1 button 3 steps it forward (MAME: Alt and Space; the pad routine `0x80323210` reads bits
  13–15 of `0x1f400008`, P1 button 1 isn't read). To reach entry `k` of `n` with button 2, press it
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

**The installer's stamp:** after writing the onboard image, the installer writes its own 24 bytes
("G\*C36 ... JAA ...") over bytes `0x00-0x17` of the onboard flash, on every install (MAME). The BIOS
doesn't read them: it checks the program's checksum at `0x20` and "PS-X EXE" at `0x24`. An image
must leave `0x00-0x1f` as `0xff`, or the read-back fails with **ERROR 153, installation failed**
(chips 31M and 27M BAD). Konami's images and our builds keep nothing there.

## Our menu: `lib/k573tools/k573/installer.py`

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

`python lib/k573tools/k573/installer.py list [EXE]` prints a menu.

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

`disc` writes a fresh ISO 9660 image (`lib/k573tools/k573/isowrite.py`; nothing can be "added" to
an existing disc in place). It holds:
- the patched installer under the four boot names, `INST.STR`, `CARD.DAT`, `GAME.DAT`,
  `IN/8G`;
- each stock mix's images and folders (DCT: its root files);
- each build's `IN/B<nn>G`, `IN/B<nn>C` and renamed folders.

It also writes a CHD for MAME and a `.json` with the menu. Order on the disc: root files,
the builds' folders, the stock folders, the images.

## The graphical menu: `lib/k573tools/k573/fancymenu.py`

Discs get a graphical installer menu unless `disc --text-menu` is given:

- **Background:** a looping video, the DDRShine arrows by default.
- **Entries:**
  - the menu entries on the left, with an animated highlight and arrow;
  - the selected entry's banner and an info panel (engine, theme, song count) on the right.
- **Confirm screen:** "INSTALL THIS MIX?", START = yes, LEFT/RIGHT = back.

The controls are the stock menu's: P1 button 2 steps back, P1 button 3 forward, Start.

Three entries aren't installs:
- **BOOT INSTALLED**, first, where the cursor starts: 1P Start boots the game already in the
  onboard flash, as the BIOS does with DIP switch 4 on flash. So a cabinet can keep DIP switch 4
  on the CD and the disc in the drive: power on, press Start, play.
  `tools/mame/lua/bootinstalled.lua` runs it in MAME.
- **VERIFY INSTALLED**, just above TEST MODE: reads the onboard flash and the PC card and
  checks them against this disc's images (sums the disc builder stores per entry): MATCH with
  the installed mix's name, MISMATCH with the bad blocks and their chips (31M ... 27H), or
  EMPTY. It writes nothing. `ddrshine.py disc --no-verify` (or `make_disc(verify=False)`) leaves it out; it is also left out when
  the menu has no slot for it (more than 13 mixes). `lib/k573tools/mame/lua/verify.lua` runs it
  in MAME.
- **TEST MODE**, last: a sound, input and lamp check for the cabinet. DIP switch 1 on starts
  the menu in it. `tools/mame/lua/testmode.lua` runs it in MAME.

See k573tools' README, "Boot installed", "Verify installed" and "Test mode". Discs record these
entries in their `.json` (`menu_first`, `menu_extra`, `menu_verify`), so `test --entry N` still
counts N from the first mix.
Evidence: `Source/agents/fancymenu/menu_sheet.png` and `t-entry1/proof_sheet.png`.

**INST.STR isn't the installer's video.** PSX.EXE has no reference to it, and its menu is
text on black. INST.STR (176 x 240, 117 frames, 5 sectors a frame) is Extreme's own
instruction movie, kept on the disc for Extreme. The menu's background is ours, and the disc
keeps INST.STR as it is.

### How it goes onto the disc

The installer loads at `0x80300000` and never touches RAM `0x80220000-0x802fffff`. In MAME
that range is zero when the menu shows and unchanged through a whole install
(`Source/agents/fancymenu/ram_menu.bin`, `ram_end.bin`). The install itself uses
`0x80340000-0x803b0000`.

PSX.EXE keeps the SuperDisc DVD's exact shape, 329,728 bytes loaded at `0x80300000`: that
EXE boots on real cabinets, and a 1.2 MB EXE loaded at `0x80220000` (the first design, which
prepended the menu) did not boot on one. So the menu is its own file in the disc's root,
`MENU.BIN`, the image of RAM from `0x80220000`:

| Address | What |
|---|---|
| `0x80220000` | `menu.bin`, the menu program (`lib/k573tools/k573/fancymenu/menu.c`, `boot.c`, `test.c`, `verify.c`: about 36 KB plus 22 KB of buffers; 64 KB at most) |
| `0x80230000` | the data block, 832 KB at most: pictures, the background video, the MDEC tables |

`fancymenu.install` changes two things inside PSX.EXE's own bytes:

- **The loader stub** (`fancymenu/stub.c`, 456 bytes) goes in at `0x80300a18`. That is the
  484-byte jump table of the printf the text menu was written over: its entries point into the
  middle of the text menu's code, and no instruction or data word addresses it.
- **The menu call** at `0x8030baec`: `jal 0x80317c08` becomes `jal 0x80300a18`. The old word is
  checked first.

The stub uses the installer's own file layer: `open` (`0x80306ac4`), `read` (`0x80306c84`),
`close` (`0x80306be4`). `/cdrom` is mounted by the time the menu is called. Its steps:

1. Open `/cdrom/MENU.BIN`.
2. Read it into `0x80220000` in 64 KB pieces. While the drive works, `read` waits in a loop
   that calls the watchdog routine `0x80315898`, and the stub kicks it again after each piece.
3. Check the length, the 32-bit word sum and the data block's `FMN1` magic. The length and sum
   are written into the stub's parameter block (marker `STB1`) for each disc.
4. Flush the instruction cache (BIOS `A(0x44)`) and jump to the menu.

If anything fails, the stub runs the original text menu instead, so a missing or damaged
`MENU.BIN` still leaves a working installer. In MAME the stub loads a 660 KB `MENU.BIN` in
well under a second, and a disc with a wrong sum falls back to the text menu.

**File names:** discs are written without ISO `;1` version suffixes (`PSX.EXE`, `IN/5G`), as
on the SuperDisc DVD. MAME's BIOS finds `PSX.EXE;1` too, but a BIOS that compares names
exactly would not.

The menu does exactly what the text menu does at the end:
1. call `0x80302010` (it copies title, onboard path and card path) with the chosen 12-byte
   table entry;
2. kick the watchdog (`0x80315898`);
3. return.

Everything after that is Konami's unchanged code: the install screen, flashing, verifying.
The table is still the one `installer.write_menu` writes, so the paths and the 16-entry limit
are the same.

The menu also borrows the installer's VBlank count (`0x8034efec`, bumped by its interrupt handler) and pad reader (`0x80323210`).
It uses only VRAM x 320-639 for its pictures; the installer draws in x 0-319, y 0-479. It
draws with GPU commands, and with DMA 2 for uploads and DMA 0/1 for the MDEC. The installer's
own frame routine sets both display buffers again on the install screen.

If the data block has no entries, the menu calls the original text menu instead.

### Pictures and video

- **Pictures:** 16-bit, with 0x0000 transparent; text strips are stored run-length coded.
  - **Banners (144 x 64):** cut from the middle of each mix's title screen, the bound texture
    `title_25` and similar, read from the build's own flash images, so a theme shows up.
    They're stored as MDEC data.
  - **Text:** the title and info pictures are rendered in Press Start 2P (SIL Open Font License, `lib/k573tools/k573/fonts/`, licence in `OFL.txt`) at 8 or 16 pixels; titles too long for their row are narrowed to fit.
- **Your own banner:** `builds banner NAME picture.png` sets a saved build's banner; `none`
  goes back to the title screen. Stock mixes always use their own title screens.
- **Video:** `lib/k573tools/k573/mdecvid.py` stores MDEC run-length frames, as the MDEC takes them
  after an STR's VLC decode, so the menu needs no VLC decoder:
  - 320 x 240, column by column;
  - shown at 15 frames a second (every 4th VSync), looping;
  - the default is 32 generated frames (about 570 KB, cached in `Source/cache/`);
  - `disc --video FILE` takes any video through ffmpeg (4 seconds, 15 fps) or a folder of
    PNGs;
  - the quant scale is chosen per frame to fit the room left after the pictures;
  - `--video none` gives a plain background.
- **Decoder check:** `mdecvid.decode_frame` mirrors the hardware and MAME's psxmdec.
  `python lib/k573tools/k573/mdecvid.py demo out.png` shows a frame next to its round trip.

### Toolchain

The menu program is committed prebuilt (`lib/k573tools/k573/fancymenu/menu.bin`), so making discs
needs no compiler. To change `menu.c`:

1. Unpack PSn00bSDK's prebuilt GCC
   (https://github.com/Lameguy64/PSn00bSDK/releases, `gcc-mipsel-none-elf-12.3.0-windows.zip`)
   into `Source/toolchain/gcc/`, or point `DDRSHINE_MIPS_GCC` at a `mipsel-none-elf-gcc`.
2. Run `python lib/k573tools/k573/fancymenu.py compile`. It compiles with `-march=r3000 -G0 -O2`
   against `menu.ld`, writes `menu.bin`, and checks that the program ends before the data
   block.

`python lib/k573tools/k573/fancymenu.py preview out.png TITLE...` renders the pictures without a disc.

## DDR SHINE Battle Mode on a disc: `tools/disc/battleimages.py`

[DDRShine-BattleMode](https://github.com/jessewolcott/DDRShine-BattleMode) is a bare-metal party
game with its own installer disc. On its own, it installs with a record (`BMFL`) at byte 0 of the
onboard flash, where the SuperDisc installer's stamp lands, so its images can't go on a SuperDisc
as they are. `battleimages.py` makes an entry that can:

```sh
python tools/disc/battleimages.py BATTLE.ISO Source/discs/battle
python tools/ddrshine.py disc --out Source/discs/mine/mine.iso --order build:omni \
    disc:Source/discs/battle/battle-images.iso stock:extreme
```

- **Onboard image:** only the program. `0x00-0x1f` stay `0xff`, the BIOS checksum (BATTLE.ID's
  `boot_crc`) is at `0x20` and `PSX.EXE` at `0x24`.
- **Card image:** all `0xff`. Battle Mode doesn't use the card from the SuperDisc.
- **Data:** with no record in flash, Battle Mode reads `PACKS.BIN` and `MUSIC.BIN` by name from the
  disc's root. The entry's `.json` lists them under `files`, and `builds.py` puts a disc entry's
  `files` at the SuperDisc's root (a name another entry already uses stops the build). So **the
  SuperDisc must stay in the drive** to play Battle Mode, as it must for the omnimix.
- **No `BATTLE.ID`:** the SuperDisc leaves it out, so Battle Mode's own installer (TEST on its
  title) stops at "CAN'T READ THE DISC" before it erases anything, and Battle Mode still boots.
- **Checks first:** the program's CRC-32 against `BATTLE.ID` and the data's CRC-32 against the
  volume id, as Battle Mode's build records them.

MAME, on the 1.2 tester disc: it installs, boots with DIP switch 4 on and from BOOT INSTALLED,
plays its mini games, VERIFY INSTALLED says MATCH, and installing it over the omnimix (or the
omnimix over it) works.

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
- **Graphical menu on hardware:** the first versions hung on a real cabinet. They waited for
  GPUSTAT bit 26 between the words of each GPU command, and real hardware clears that bit after
  a command word until its parameters arrive (psx-spx, GPU "Ready Bits"). MAME keeps the bit
  set, so it never showed. The menu now sends each command whole after one idle wait, uploads
  pictures by CPU writes (GPU DMA uploads work only in V-Blank), bounds every wait, and drops
  to the text menu if the GPU or MDEC ever stalls. `lib/k573tools/mame/lua/gpurules.lua`
  flags both rule breaks in MAME (its "OURS" lines must stay empty); run it with
  `DDRS_EXTRA_LUA` on any change to `menu.c`. If a cabinet still shows a black or frozen
  menu, make the disc with `--text-menu`.
- **Real drive speed:** untested; each build reads its folders like the stock disc does.
