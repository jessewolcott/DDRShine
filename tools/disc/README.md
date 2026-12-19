# Disc tools

These are Python 3 tools for the DDR Extreme SuperDisc. They need Pillow for PNG
output. See `docs/disc-map.md` for the formats.

- `ddrfs.py`: the flash file system. It handles the name hash, table lookup, the
  `EXTREME` XOR cipher and decompression.
- `konami_lz.py`: the game's LZ decoder, ported from `FUN_8002aa60`.
- `k573mp3.py`: MP3 encryption for `DAT/*.DAT`, ported from MAME's `k573fpga` (BSD-3-Clause).
- `tim.py`: converts PlayStation TIM images to PIL images.
- `map_disc.py`: writes `files.csv` and `songs.csv`, and optionally extracts
  everything.

```sh
"/c/Program Files/7-Zip/7z.exe" x -oSource/iso Source/clarity-with-stage2-cd.iso
python tools/disc/map_disc.py Source/iso Source/extract --extract        # flash files + PNGs
python tools/disc/map_disc.py Source/iso Source/extract --audio          # + MP3s (slow)
```

All output goes under `Source/`, which is git-ignored.

`tools/ghidra/` holds the Ghidra headless scripts used to decompile the main
program. The program has no ELF wrapper, so REA's Windows Ghidra route doesn't
accept it; these scripts drive Ghidra directly instead:

```sh
analyzeHeadless.bat <proj dir> ddrx -import Source/work/game_8gp.bin -processor MIPS:LE:32:default \
  -loader BinaryLoader -loader-baseAddr 0x80010000 -scriptPath tools/ghidra \
  -preScript SeedPsxFunctions.java 0x80017d98 -postScript DumpAllPseudocode.java <out.c>
```

`game_8gp.bin` is bytes `0x80800`–`0x15f000` of `IN/8GP`.

## Working folder and build (`tools/ddrshine.py`)

```
python tools/ddrshine.py extract                 # ISO -> Source/workspace (files/, base/, manifest.json, songs.csv)
python tools/ddrshine.py build                   # workspace -> Source/build (8GP, 8C, ddrshine.iso, ddrshine.chd)
python tools/ddrshine.py test [--script LUA]     # install the build in MAME (fresh nvram), boot it, write boot_sheet.png
```

- Edit files in `Source/workspace/files/`. Images are TIMs with a `.png` next to them. Edit the PNG at the
  same size. Colors already in the original palette are kept exactly; otherwise a new palette is built
  (median-cut down to 16 or 256 colors). Edit the `.tim`/`.bin` directly for anything else.
- `build` repacks only files whose PNG or binary differs from `manifest.json`. It recompresses (LZ) and
  re-encrypts each file per its flags, keeps a file in place if it still fits, and otherwise moves it to free
  sectors on the same device. Then it updates the file table, regenerates `boot/checksum.dat`, patches
  `IN/8GP` and `IN/8C` into a copy of the ISO, and runs `chdman`.
- An unchanged build gives a byte-identical `8C`. `8GP` differs only in `checksum.dat` and the unused
  padding at 0xFEF000–0xFF0000, which balances the last block's checksum. The original PRO image fails its
  own check on 12 blocks; the rebuilt one passes all of them.
- Files with compression type 2 are extracted raw and can't be rebuilt yet.
- `tools/mame/lua/songselect.lua` inserts two coins and presses Start through to gameplay
  (`DDRS_COIN_AT`, `DDRS_START_EVERY`, `DDRS_SHOT_EVERY`).
