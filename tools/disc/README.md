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
- `spubank.py`: the SPU sound bank on the PC card (announcer and effects): parse,
  pack, check against the program's boot validation, write; ADPCM decode/encode,
  resampling and conversion between mixes' rates (`docs/sound.md`).
- `voice_newer.py`, `voice_older.py`, `voice_early.py`: every other mix's announcer
  clips as PCM at the rate its game plays them (5th, 4th PLUS, EuroMIX 2; 3rd PLUS,
  3rd KOREA, EuroMIX, Solo 2000; Disney's Rave, DCT, TKD), for `tools/announcer.py`.
- `battleimages.py`: DDR SHINE Battle Mode's disc as a SuperDisc entry (program-only
  onboard image, its data at the disc root; `docs/superdisc.md`).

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
python tools/ddrshine.py test [--script LUA] [--wav]  # headless MAME: install (fresh nvram), boot, boot_sheet.png, play.wav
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
- Song audio is decrypted to `Source/workspace/audio/songs/<code>/preview.mp3` and `full.mp3`
  (system sounds in `audio/other/`). To replace a track, overwrite the MP3, or put a
  `.wav/.flac/.ogg/.m4a/.aiff` with the same name next to it; the build converts that with ffmpeg
  (44.1 kHz stereo, 160 kbps). The build re-encrypts the track with its table keys and writes it
  into `DAT/` on the ISO, appending it to the end of the disc if it grew. The game finds DAT files
  through the ISO directory at boot, so moving them is safe. Tested in MAME: a 30 s tone given as
  GRADUATION's preview played on Select Music.
- A song's audio is found by a key derived from its code (`mdb.audio_key`), not by position (see `docs/disc-map.md`).
- Files with compression type 2 are extracted raw and can't be rebuilt yet.
- `tools/mame/lua/songselect.lua` inserts two coins and presses Start through to gameplay
  (`DDRS_COIN_AT`, `DDRS_START_EVERY`, `DDRS_SHOT_EVERY`).

## Song library (`ddrshine.py library`)

```
python tools/ddrshine.py library list [--all]          # what the build will contain vs stock
python tools/ddrshine.py library add <StepMania folder>... [--code abcd] [--template radu]
python tools/ddrshine.py library remove <code>...      # a stock song or an added one
python tools/ddrshine.py library refresh <code>        # re-import an added song from its source copy
python tools/ddrshine.py library restore               # back to the stock song list
python tools/ddrshine.py build
python tools/ddrshine.py test --song <code> --wav      # select and play that song in MAME
```

- `library.json` in the workspace records the changes. Each added song keeps a copy of its
  StepMania folder (videos excluded) in `workspace/library/<code>/source/` and the converted
  files in `.../built/` (chart, banners, title strip, background, MP3s, `import.json`, and
  `check.txt` from the independent checker). The build refuses a song whose check failed.
- The build regenerates `mdb.bin` and `mp3_tab.bin`, removes and adds flash files (new song files
  go on the PC card, like stock songs), rewrites the flash file table, encrypts new audio into
  `DAT/` (moving the directory when it grows), and verifies every new file reads back.
- When the record order changes, the build disables Clarity's boot-time write into record 141
  and puts that rating in `suns`'s record instead.
- A song folder's video becomes background clips under free disc clip names (`docs/sm-import.md`,
  "Videos"); without one, a song reuses a stock song's movie script (`--template`).
- Groove radar values are computed from the charts (`radar.py`, fitted to the stock songs).
- `add` also measures where the music's beats fall against the notes (`onsets.py`) and warns
  when a `.sm` offset looks wrong.
- `build --unlocks stock` brings back EXTREME's play-count unlocks (`docs/unlocks.md`).
- Limits: 248 songs (song id), 499 audio-table entries, flash space (`docs/song-cap.md`).
- Tested in MAME (2026-12-19): two stock songs removed, three StepMania songs added; the new
  songs appear on the wheel with their banners, and KUNG FU FIGHTING played to the result screen
  with its own audio. `tools/synctest.py` autoplays a chart in MAME: imports are judged within
  about 6 ms of stock songs against the music (`docs/sm-import.md`, "Sync in the game").
- `test --song` finds the song by watching the highlighted-song id at RAM `0x800ebf44` (found by
  matching wheel banners against RAM dumps), because the wheel's start position varies by run.

## Remastering stock songs (`workspace/remaster/`)

Better audio, art and movies for the stock songs, with the same charts and sync. Drop sources in
`<workspace>/remaster/` (or pass `build --remaster DIR`); an empty or missing folder changes nothing.

```
remaster/<code>/audio.flac        any format ffmpeg reads; aligned to the stock track automatically
remaster/<code>/banner.png        any size; cropped to 256x80 (and 128x40 unless banner_small.png)
remaster/<code>/title.png         title strip, 192x32, 16 colours, on black
remaster/<code>/background.png    320x240, 256 colours
remaster/movie/<CLIP>.mp4         replaces a background clip everywhere it's used (MOV/*.SBS or a
                                  flash common clip such as ccclca); .sbs files are copied as is
remaster/settings.json            defaults for all songs; remaster/<code>/settings.json per song
python tools/ddrshine.py build [--remaster DIR]
```

- The build prints each song's alignment (offset, correlation, drift) and refuses a source that
  isn't the same mix, or that drifts (different speed or edit). `offset_ms` in settings.json
  forces an offset.
- The full track gets the highest bitrate that keeps every preview preloaded ("auto"); the build
  refuses a library whose previews would stop preloading (`--allow-streamed-previews` overrides,
  for measurements). Details and measured limits: `docs/remaster.md`.
