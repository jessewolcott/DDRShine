# DDR Extreme (EXTREME PRO with Clarity) disc map

What's on `Source/clarity-with-stage2-cd.iso` and how the game reads it. This was
worked out on 2026-12-19 from the disc files, the decompiled main program (Ghidra
12.2) and MAME's System 573 sources. Each fact is labeled **observed** (seen in the
data or code), **inferred** (consistent with the data, not confirmed in code) or
**unknown**.

Tools live in `tools/disc/`. `python map_disc.py <iso dir> <out dir> --extract [--audio]`
writes `files.csv`, `songs.csv`, every flash file (decrypted, decompressed, TIMs
also as PNG), and optionally the songs as MP3.

## Disc layout

| Path | What it is |
|---|---|
| `PSX.EXE`, `QSY.DXD`, `SSW.BXF`, `TSV.AXG` | The SuperDisc installer. All four are byte-identical PS-X EXEs (observed). Different boot ROMs look for different names (inferred). |
| `INST.STR` | Extreme's instruction movie, standard PlayStation STR, 176 x 240, 117 frames (observed). The installer doesn't play it: PSX.EXE has no reference to it (docs/superdisc.md). |
| `DATA00JC–32JC.BIN`, `D0000–D0031.DAT` | 1999-dated leftovers from the disc the SuperDisc was built on. They aren't in the game's file tables (unknown use). |
| `IN/8G`, `IN/8GP` | 16 MB onboard flash images: plain EXTREME and EXTREME PRO + Clarity (observed). |
| `IN/8C` | 32 MB PC-card flash image, shared by both mixes (observed). |
| `GAME.DAT` (root), `CARD.DAT` (0 bytes) | An older PRO onboard image. It differs from `8GP` in about 30 small patches (observed). |
| `DAT/` | 489 encrypted MP3s: 8 `E*` effects/system sounds, 241 `S*` previews, 240 `M*` full songs (observed). |
| `MOV/` | 353 background clips of 655,360 bytes each, plus `ZZENDA.SBS` (14 MB ending movie). They're raw MDEC frames, each starting `xx xx 00 38 …` (observed). |

The installer copies `IN/8GP` (or `8G`) into the onboard flash and `IN/8C` into the
PC card in slot 2. The game then runs from flash and reads `DAT/` and `MOV/` from
the CD (observed in the MAME install/boot).

## Onboard flash image (`IN/8GP`)

- `0x000000`: boot header and boot PS-X EXE. It's identical in 8G, 8GP and GAME.DAT.
- `0x060800`–`0x07b620`: images. PRO/Clarity changed these, presumably for the
  MARVELOUS and FAST/SLOW graphics (inferred).
- `0x080000`: **main game program**, a PS-X EXE that loads at `0x80010000`
  (`0xde800` bytes), entry `0x80017d98`. Most PRO/Clarity changes are small patches
  inside it (observed: 33 ranges, 114 KB total, mostly the image block above).
- `0xfe4000`: **file table**, 1,641 entries of 16 bytes, sorted by hash (observed,
  and matches the lookup code at `FUN_8002abe4`):
  `u32 name_hash, u16 sector (×0x800), u16 device (0 onboard, 1 PC card), u32 flags, u32 size`.
- `0xff0000`: a second 16-byte table (557 entries). Its offsets don't line up with
  the first table (unknown).

### Flags, cipher and compression (observed in code)

- `flags & 0xff`: 0 stored, 1 Konami LZ (`FUN_8002aa60`), 2 another compressor
  (`FUN_8002faac`, not ported; no named file uses it yet).
- `flags >> 8` non-zero: the data is XOR-encrypted, then decompressed
  (`FUN_8002ef94`). The key is the string `EXTREME`, with each character's base-36
  digit value summed (153). Byte *i* is XORed with
  `((key·0x4E6D + i·0x3039) >> 5) & 0xFF`. The cipher is symmetric. Only three
  files use it: `data/mdb/mdb.bin`, `data/mp3/mp3_tab.bin` and
  `data/course/onimode.bin`.
- **LZ format:** a control byte gives 8 flags, LSB first.
  - Flag 0: one literal byte.
  - Flag 1, then byte *b*:
    - `b < 0x80`: copy `(b>>2)+3` bytes from distance `((b&3)<<8)|next`.
    - `0x80 ≤ b < 0xC0`: copy `((b>>4)&3)+2` bytes from distance `(b&0xF)+1`.
    - `0xC0 ≤ b < 0xFF`: `(b&0x3F)+8` literal bytes follow.
    - `0xFF`: end.
- **Name hash:** a CRC with polynomial `0x04C11DB7`, fed the low 6 bits of each
  character, LSB first.

## Songs

`data/mdb/mdb.bin` (the music database, encrypted and compressed, 38,747 bytes) holds:
- **Song records:** 128-byte records starting with the song code. There are 241
  songs (those with a chart file) and 8 non-song records: `inst name rank scal selc
  sele stae staf`. Bytes 8–9 are a 1-based song ID. The other fields (BPM,
  difficulty ratings, flags) aren't decoded yet.
- **Title table** after the records: English titles as text, such as "Midnite Blaze"
  and "ORION.78(civilization mix)". How titles link to records is unknown.

Each song `<code>` has exactly five files (observed for all 241):

| File | Content |
|---|---|
| `data/mdb/<code>/all.csq` | Step charts, LZ-compressed. Chunks start with `u32 length, u16 type` (inferred); not decoded yet. |
| `data/mdb/<code>/<code>_bk.cmt` | 320×240 8-bit background image (a TIM despite the name) |
| `data/mdb/<code>/<code>_th.tim` | 256×80 banner |
| `data/mdb/<code>/<code>_ta.tim` | 128×40 small banner |
| `data/mdb/<code>/<code>_nm.tim` | 192×32 4-bit title/artist line |

Internal codes aren't titles: `teng` is ".59" and `abso` is "ABSOLUTE".

### Audio

`data/mp3/mp3_tab.bin` is encrypted and compressed. It has 489 entries of 24 bytes
(observed in the loader at `0x800af5xx`):
`key1 u16 LE, key2 u16 LE, key3 u8, name[10], source u8 at +15`.
Source 0 builds the path `/DAT/<name>.DAT` on the CD. Source 1 builds
`data/mp3/enc/<name>` in flash.

- **Order (observed):**
  - Entries 0–7: `E*` sounds.
  - Entries 8–248: `S*` previews.
  - Entries 249–488: `M*` full songs.
- **Song pairing (observed in code and data):** the game derives a 5-character key from the
  song code (`FUN_800a7714`, ported as `mdb.audio_key`) and looks up `M??<key>` (full track)
  and `S??<key>` (preview) in this table; the two characters after the letter are ignored. All
  241 songs resolve this way; one song has no full track. GRADUATION (`radu`) → key `4HB7U` →
  preview `S4L4HB7U`, confirmed in MAME. (An earlier "alphabetical order" reading matched only
  160 songs by coincidence.) New songs need mp3_tab entries named this way.
- **Preloading (code):** byte 14 of an entry is a preload priority. Entries with byte
  14 ≥ 0 are cached in the digital I/O board's RAM (budget 0x1300000 bytes minus the
  largest streamed track), so many large previews could exceed it.
- **Decryption (observed):** MAME's `k573fpga` cipher, with the keys from the table.
  A decrypted full song walks cleanly through 4,123 MP3 frames (about 1:48) to the
  end of the file. There's a 4–8 byte prefix before the first frame. Encrypting our
  own MP3s is the same cipher run the other way.

## Other files

- `data/course/onimode.bin` (encrypted and compressed): Oni/Challenge courses, with
  names like "NAOKI neo-standard". Course images are `data/course/nonNN_{in,nm,ta,th}.tim` (NN = 01..25; found by hashing).
- `data/fpga/fpga_mp3.bin`: the audio board's FPGA bitstream. Leave it alone.
- `data/tim/wfont/wfont_w.bin` (font), `data/tex/{subbind,rembind}.bin`,
  `boot/checksum.dat`, `data/movie/common/cddana.sbs`.
- **Unnamed:** 306 files.
  - 251 are TIMs:
    - 151 are the theme textures `data/<name>.cmt`, named by `data/tex/rembind.bin`
      (`docs/theme.md`, `tools/theme.py`);
    - 100 are the course images above.
  - 38 are 122,880-byte raw blocks (probably dancers).
  - 10 are movie-sized.
  - The rest are a few others.

## `boot/checksum.dat` (flash checksums)

**What it is.** An 8 KB file at onboard offset `0xFE0000` (sector `0x1fc0`, stored, not
compressed). Its 16-byte header is `"C1"`, then the block counts as u16s: onboard 0x80,
PCCARD1 0, PCCARD2 0xe0 (MAX2: 0x80). After that come 4 bytes per 128 KB block at
`0x10 + index*4`: `[sum_lo lane0, sum_lo lane1, sum_hi lane0, sum_hi lane1]`. The index is
the block for onboard blocks 0..0x7f and `block - 0x380` for card blocks 0x400..0x4df. A block
sum is the 16-bit end-around-carry sum of every other byte (lane 0 = even bytes = chips 31x,
lane 1 = odd = 27x). Block 0 skips its first 0x20 bytes, where the installer writes a 24-byte
machine ID. The file checks itself: the folded sums of its even bytes and of its odd bytes
must each be 1. It covers all of both flash images, including the boot shell, the game
program and `checksum.dat` itself (`lib/k573tools/k573/checksum.py`).

**Who reads it.**

| Reader | Where | When | What happens on a mismatch |
|---|---|---|---|
| Test menu FLASH ROM CHECK (item 4 of MAIN MENU) | `FUN_80039a6c` (state machine), `FUN_80041178` (load + `FUN_80040ff8` header/self-check), `FUN_8004125c` (block sum), `FUN_80041314` (stored value); screen `FUN_80039fc8` | Only when an operator runs it | Onboard: the chip (31M/L/J/H = lane 0 of banks 0–3, 27M/L/J/H = lane 1) shows BAD and the check goes on. Card: it stops at the first bad block with "CHECK SUM DATA ERROR / SECTOR n IS BAD" (n = block number in decimal, 0x400 + card block). A file that fails its self-check is replaced by zeros with a `C1`/0x80 header, so every block reads BAD (the "CHECK SUM MASTER DATA ERROR" state 6 is set and then overwritten with 3 at `0x80039ba4`, so it never shows) |
| Flash boot shell (PS-X EXE at onboard `0x24`, loaded at `0x80300000`, "BOOT VER1.9") | `0x8030b834` (boot device 0 = ONBOARD only) → `0x8030d518` reads 8 KB from bank 3 + `0x3e0000` (that is onboard `0xFE0000`, a fixed address, not the file table) → `0x80302a6c` → task runner `0x80301280` with the CHECKSUM task `{0x80301cbc, 0x80301f70, 0x80302908}`; worker thread `0x8030248c`/`0x803025d8`, block sum `0x80302928` | Every boot from flash | None. The task's frame routine ends `b 0x80302468; li v0, 0` at `0x803023cc`, so it returns 0 on its first frame. The runner then calls the exit routine, which deletes the worker thread, and the result code at `0x803023d4` (Checksum error 147/177, "If you have the latest CD-ROM, please replace … reinstall") can't be reached. The installer's own shell (`PSX.EXE` on the disc) has the unpatched version (`bnez v0` and then the result check at `0x80302464`), but it only runs it when it boots from ONBOARD. The flash shells of all five engines (8GP, 7G, 6G, 5G, 4PG) have the patched bytes at file offset `0x2be8` |
| Installer | — | — | Copies the images as they are. The installed flash equals the image except for the 24-byte ID at onboard `0x00` (compared from MAME nvram). It doesn't regenerate or check `checksum.dat` |

The game program has no other reader (`FUN_80041348`, a 2 KB-sector variant of the check, has
no callers), and nothing between the boot loader and the attract mode looks at it. The shipped
EXTREME PRO `8GP` fails its own file on 12 blocks (0–7, 9–0xb: boot shell and program; 0x7f),
and the original `8G` on 7. Konami evidently patched the program after making the file.

**MAME evidence (observed)** (`Source/agents/re-checksum/`; flash written straight into a
MAME nvram copied from an installed stock build, TEST held at power-on, then TEST MODE →
FLASH ROM CHECK → YES):

| Variant | Boot | FLASH ROM CHECK shows |
|---|---|---|
| shipped PRO `8GP`/`8C` (unsealed) | normal: NOW LOADING, warning, Konami, attract | 31M, 31H, 27M, 27H BAD; others OK; CARD OK (as `checksum.verify` predicts) |
| stock build, one byte flipped in `ccddra.sbs` (onboard `0xB00100`, block 0x58 lane 0) | normal | 31J BAD, all else OK |
| stock build, one byte flipped in `hyst_th.tim` (card `0x461800`, block 0x423) | normal | onboard all OK; CARD BAD, "CHECK SUM DATA ERROR SECTOR 1059 IS BAD" |
| stock build, one byte flipped inside `checksum.dat` (self-check fails) | normal | every chip BAD, CARD BAD, "SECTOR 1024 IS BAD" (the zeroed fallback table) |
| both flips above, then `checksum.regenerate` (what the builder does) | normal | all nine OK, CHECK COMPLETE |

A flash-read tap during a normal boot of the stock build (`tools/flashtap.lua` there) shows
the shell reading `0xFE0000-0xFE1FFF` (PC `0x8030d5b8`), the checksum worker summing 51 KB of
block 0 (PC `0x80302960`), and then nothing more from it. The game program is running 0.6 s
later. The shell shows "NOW BOOTING", never a CHECKSUM screen.

**What it means for builds.** Wrong checksums never stop a boot. They only make the operator's
FLASH ROM CHECK report BAD chips. The builder reseals anyway (`ddrshine.py build` step 5,
`builds.py` reseal, `songcap.py`, `alias_stress.py`), so a rebuilt image passes the check, which
the shipped one doesn't. `checksum.regenerate` recomputes every block except 0x7f and balances
0x7f back to its stored value with the spare bytes at `0xFEF000` (`0xFFF000` once the file
table reaches them). It balances the file's own self-check with its unused bytes
`0x1C00-0x1FFF` (the card entries end at `0x590`), so the result matches the game's algorithm
in every respect checked here: block 0's 0x20-byte skip, the lane split, the fold, the card
index offset 0x380 and the self-check. Keep `checksum.dat` at `0xFE0000`: the shell reads it
there by address (the builder never moves it; it refuses an edited `checksum.dat`). The game's
check always walks card blocks 0x400–0x4df, whatever the header says.

## Not yet known

- ~~How each song picks its background movies from `MOV/`.~~ Answered: by name, from chunk
  type 5 of the song's `all.csq` (a list of 6-letter names, looked up in a 353-name table in
  the program that resolves `/MOV/<NAME>.SBS` on the CD at boot). Checked in MAME by swapping
  one song's list (docs/movies.md).
- The rest of the song record fields, and the CSQ chart chunk formats.
- Names for the remaining unnamed files (raw blocks, movie-sized, others), and the second flash table at `0xff0000`.
- Compression type 2.
- ~~`boot/checksum.dat`: whether the game verifies flash contents.~~ Answered: only the test
  menu's FLASH ROM CHECK compares it; nothing checks it at boot or install. See
  "boot/checksum.dat" below.

## Charts (`all.csq`)

Decoded in `tools/disc/csq.py`; all 241 files round-trip byte-identically. Chunks: tempo
(positions in measure/4096, times in 1/150 s ticks), six events (start, end), one step chunk
per chart (single/double × Basic, Difficult, Expert, Beginner, Challenge; freezes are zero
step bytes with an arrows byte each), and two chunks kept raw: type 4, the cabinet lights
(docs/lights.md), and type 5, the background-movie timeline and clip names (docs/movies.md).

## Capacity limits (from code and data)

| Limit | Value | Source |
|---|---|---|
| mdb records | song id 1–248 → 248 songs; ≤399 records; mdb.bin ≤51,200 bytes (inferred from the next variable in RAM) | loader counts records to the first all-zero one; strings follow it (see docs/mdb.md) |
| mp3_tab entries | 500 (8 system + 2 per song → 246 songs) | loader loop `< 500`; RAM table at 0x801cc948 is followed by other data |
| Flash | onboard 1.3 MiB free, card 10.5 MiB free; ~74 KB per song | manifest |
| Preview cache | 0x1300000 bytes of digital I/O RAM minus the largest track | `FUN_800b02a0` |
| Disc | none found: a track placed at 1.1 GB played in MAME | test with a padded image |

Title strings: records end with two u32 offsets (title and line-broken title) into the
string table, which starts right after the all-zero terminator record. Full field table in
`docs/mdb.md`.
