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
