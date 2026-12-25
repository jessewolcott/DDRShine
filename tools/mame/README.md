# MAME test setup for DDRShine

Testing runs in a local MAME build with one extra machine, `ddrshine`. It's the
System 573 with DDR's digital I/O board, a 32 MB flash card in slot 2, an empty
security-cassette slot, no memory-card reader, and a CD drive that takes its
disc from `-cdrom`. That's how a SuperDisc boots on a real cabinet. The stock
`ddrextrm` entry can't be used, because it requires the original cassette and
disc dumps.

## Files

- `ddrshine-dev-target.patch`: adds the `ddrshine` machine to
  `src/mame/konami/ksys573.cpp` and `src/mame/mame.lst`. Made against MAME
  commit `a3d8e865c1` (0.289).
- `make_digital_id.py`: writes a self-made serial ID for the I/O board to
  `roms/k573_dio/digital-id.bin`. MAME's "WRONG CHECKSUMS" warning for it is
  expected.
- `lua/install.lua`: drives the SuperDisc installer. It presses **P1 Button 2**
  `DDRS_MIX_PRESSES` times (default 1: EXTREME PRO on the CD), presses Start, and
  takes screenshots. The installer menu reads the cabinet's menu buttons, not the
  dance pad. On the DVD the cursor starts on the first of 13 mixes and each press
  moves it up, wrapping round (MAX2 = 8; see `docs/mix-max2.md`).
  `DDRS_MIX_PROBE=1` presses every 2 s with a snapshot after each.
- `lua/navigate.lua`: coins, Start through the menus, scrolls to a song id and plays it.
  The highlighted-song variable differs per mix (`DDRS_SELECTED_ADDR`/`_BITS`), and
  `DDRS_WAIT_SELECT=1` waits for song select to open; `tools/mixes/mixprofile.py` has the values.
  `DDRS_OPTIONS` runs moves after the song is chosen (`H` hold Start, which opens the options
  screen; `S` Start; `U`/`D`/`L`/`R` arrows; `<`/`>` menu buttons (P1 Button 1/2), which change EXTREME's choices (docs/mods.md);
  `W` wait), with a snapshot after each:
  `DDRS_OPTIONS=HWWWWDRRRWWS DDRS_OPT_AT=0 DDRS_OPT_EVERY=0.5` (see `docs/mods.md`).
- `lua/stagecost.lua`: load with `DDRS_EXTRA_LUA` under navigate.lua. Prints the play-state block
  (highlighted song, its flags, stages per credit, stages used, event mode) on every change; set
  `DDRS_STAGE_BASE`, `DDRS_FLAGS_OFF` and `DDRS_LONG_BIT` per engine (values in the file). Used for
  the long-version check in `docs/mdb.md`.
- `lua/play.lua`: the play boot. It sets DIP switch 4 to "Flash ROM" (ON), can
  hold TEST during early boot, and takes screenshots.
- `lua/probe.lua`: tries a list of candidate inputs on a screen and takes a
  screenshot after each. Useful for finding which input a menu reads.
- `lua/listports.lua`: dumps every input and DIP switch field, then exits.

## Build (MSYS2 MINGW64)

```sh
git clone --filter=blob:none https://github.com/mamedev/mame.git /h/Github/mame
cd /h/Github/mame
git -c safe.directory=H:/Github/mame apply /h/Github/DDRShine/tools/mame/ddrshine-dev-target.patch
make -j20 SUBTARGET=ksys573 SOURCES=src/mame/konami/ksys573.cpp TOOLS=1 REGENIE=1
```

Toolchain: `pacman -S make git mingw-w64-x86_64-gcc mingw-w64-x86_64-python
mingw-w64-x86_64-libc++ mingw-w64-x86_64-lld mingw-w64-x86_64-llvm`.
`REGENIE=1` is needed whenever `mame.lst` changes. The resulting
`ksys573.exe` runs outside MSYS2.

## Files you supply (never committed)

- `roms/sys573/700a01.22g` and `roms/sys573/h8a01.bin`: the standard System 573
  BIOS.
- `Source/chd/clarity.chd`: the game disc, converted with
  `chdman createcd -i Source/clarity-with-stage2-cd.iso -o Source/chd/clarity.chd`.

## Install and boot

Run these from the MAME folder. MAME keeps the flash card contents in
`nvram/ddrshine/`; delete or move that folder to start from a blank card.

```sh
# 1. Install EXTREME PRO onto the card (about 2 minutes at roughly 8x speed)
DDRS_STOP=900 ./ksys573.exe ddrshine -cdrom H:/Github/DDRShine/Source/chd/clarity.chd \
  -window -nothrottle -sound none -skip_gameinfo -snapname "ddrshine/inst_%i" \
  -autoboot_script H:/Github/DDRShine/tools/mame/lua/install.lua

# 2. Power cycle: DIP 4 ON, hold TEST for the first 8 s, keep the disc in
DDRS_TEST_HOLD=8 DDRS_STOP=240 ./ksys573.exe ddrshine -cdrom H:/Github/DDRShine/Source/chd/clarity.chd \
  -window -nothrottle -sound none -skip_gameinfo -snapname "ddrshine/play_%i" \
  -autoboot_script H:/Github/DDRShine/tools/mame/lua/play.lua
```

To play interactively, drop `-nothrottle`, `-sound none` and the script.

## Known state (2026-12-18)

- EXTREME PRO with Clarity installs and boots to its demo loop. The loading
  screen shows "EXTREME PRO", and FAST/SLOW indicators appear in the demo.
- Not yet checked: sound (MAME flags DDR Extreme's sound as imperfect) and
  gameplay with coins inserted.

Since then (December 2026): songs are played through to the result screen by
`play.lua`, and sound is checked from `test --wav` recordings (`play.wav`): three
announcer swaps (MAX2, 3rd PLUS, DCT) were matched against the clips they should play,
at the right speed (`docs/sound.md`).
