# Big libraries: the flash file table and CD directory limits

Worked out on 2026-12-19 from the EXTREME PRO + Clarity program (`Source/work/game_8gp.bin`,
Ghidra decompile `game_8gp.c`) and MAME runs. **Observed** = seen in code or in MAME;
**inferred** = likely, not confirmed.

## The two limits

A big omnimix library hits two stock limits before the song cap (`docs/song-cap.md`):

| Limit | Where | Stock value | What happens past it |
|---|---|---|---|
| Flash file table | `FUN_8002b0c0` reads 16 sectors (0x8000 bytes) from onboard sector `0x1fc8` into RAM `0x80142be0` and counts at most `0x800` entries | 2,047 flash files. Stock uses 1,641; each added song adds 5 (`all.csq`, `_th`, `_ta`, `_nm`, `_bk`), so about 81 songs | the builder refused |
| CD directory | `FUN_800b1dxx` calls `FUN_800d1960(path_table_buf 0x801d322c, dir_buf 0x801d922c, 0x6000)`. `FUN_800d1dcc` then always reads exactly 0x6000 bytes (12 sectors) of a directory into `dir_buf` | 12 sectors. Stock `/DAT` is exactly 12 (490 records). Each added song adds 2 audio files, so about 10–25 songs depending on how full the last sector is | files in sector 13+ aren't found: the game hangs at **BOOT CHECK** (observed: NEWMIX's b30/b40/b81) |

NEWMIX's "30 or more songs hang at BOOT CHECK" was the directory limit, not the file table: its
b30 had only 1,791 flash files, but its `/DAT` had grown to 13 sectors (26,624 bytes). b5 (12
sectors) booted.

## Readers and writers (observed)

- **Flash table load:** `FUN_8002d0cc` → `FUN_8002b0c0(0x1fc8)`, once in boot (`FUN_8001bd04`),
  before the CD is set up.
- **Lookup:** `FUN_8002abe4(name, &sector, &size)`: khash of the name, binary search over the RAM
  copy (count in `0x800d8d2c`). On a miss it shows `FLASH ROM FILE ACCESS ERROR` (`FUN_8002a960`)
  and the machine drops into the BIOS. Every flash file read goes through it (`FUN_8002d0ec`,
  `FUN_8002ad28`, mp3/fpga/checksum loaders, ...).
- Nothing else in the program addresses the 0x8000-byte buffer (whole-program scan of lui/addiu
  pairs and data words: only these two functions). `_DAT_8014abe0`, right after it, is the
  flash-busy flag of `FUN_8002ae58`.
- **Boot loader** (boot PS-X EXE in the first flash block, code near 8GP offset `0x83a8`): reads
  32 sectors from `0x1fc8` (64 KB) to find the game program. Not patched; the game program's
  hash sorts early, so it stays inside any table.
- **Second table at `0xFF0000`:** 557 sorted 16-byte entries `{hash, byte offset, size, flag}`,
  identical in EXTREME, EXTREME PRO and MAX2. Not referenced by the game program; inside the boot
  loader's 64 KB read (inferred: the loader's own table). So the main table must end at
  `0xFF0000`: **3,072 entries** is the hard flash limit.
- **checksum.dat** balances block 0x7f with spare bytes at `0xFEF000` (`tools/disc/checksum.py`);
  those move to `0xFFF000` when the table reaches them.
- **CD reader state:** struct at `0x801d3214..0x801d322c`; `FUN_800b1c70` (CD init, boot) clears
  it *and both buffers* with `memset(0x801d3218, 0, 0xc014)`. Directory lookups:
  `FUN_800d1dcc(&result, "/DIR/NAME.EXT")` walks the path table, reads the directory extent
  (cached while the extent is the same) and scans records. It skips at most 0x30 zero bytes at a
  sector end, so records must be packed (`iso9660.add_files` does).

## The patch: `tools/patch/filetable.py` (12 words)

| RAM | Stock | Patched |
|---|---|---|
| flash file table | `0x80142be0`, 0x8000 | `0x801d322c`..`0x801df22c` (the two old CD buffers), 0xC000 = 3,072 entries |
| CD path table | `0x801d322c`, 0x6000 | `0x80142be0` (the old table buffer), 32 KB; path tables are one sector |
| CD directory buffer | `0x801d922c`, 0x6000 | `0x80200000`, 0x10000 = 32 sectors, about 1,360 8.3 names |

Words: the loader's base (`lui`/`addiu`/`lw`), sector count `0x10→0x18` and entry limit
`0x800→0xc00`; the lookup's base (`lui`/`addiu`); the CD init call's buffer arguments (path table
`lui`/`addiu`, directory `addiu a1,a0,0x6000 → lui a1,0x8020`, size `addiu a2,0x6000 →
lui a2,1`); and the CD init memset size `0xc014 → 0x14`. Each word is checked against its
stock value; `python tools/patch/filetable.py check 8GP` says stock / patched / unknown.

`0x80200000..0x80210000` lies in `0x801fd000..0x80210004`, boot leftovers the program never
references and the BSS clear doesn't reach (`docs/song-cap.md`, "Free RAM"). It doesn't overlap
idcap/songcap (`0x801b3000..`, `0x80210400..`, `0x80220000..`, `0x80230000..`).

Because the game now reads 32 sectors of *every* directory, each directory needs 32 sectors of
image after its start: `iso9660.pad_for_directory_reads` appends zero sectors when a directory
(usually a grown `/DAT`, which `add_files` moves to the end) is too close to the end.

## Builder

- `build` applies the patch automatically (EXTREME only) when the library has more than 2,047
  flash files or any CD directory is over 12 sectors, and reports it in `build-report.json`.
  `--filetable` forces it. Over 3,071 files or a 32-sector directory, the build refuses.
- `build --library FILE` builds from another library file without touching the workspace's
  `library.json` (used to test NEWMIX's `library.N.json` sets read-only).
- Stock and small libraries are unchanged: no patch, same bytes as before.

Capacity with the patch: 3,071 flash files ≈ (3,071 − 436 shared files) / 5 ≈ **527 songs**, more
than the 505-song cap; `/DAT` 32 sectors ≈ 1,365 records of 48 bytes: 490 stock + about 875
new ≈ 437 added songs with a full track and preview each. Both are above the song cap, so the
song cap (idcap, 505) and flash space stay the binding limits.

## Verified (MAME)

See the stream report for evidence paths. To be filled in.
