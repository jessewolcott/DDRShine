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
- **checksum.dat** balances block 0x7f with spare bytes at `0xFEF000` (`lib/k573tools/k573/checksum.py`);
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

Capacity with the patch (EXTREME base, 1,641 stock files, 490 `/DAT` records):

| Limit | Room for added songs |
|---|---|
| flash table, 3,071 entries, 5 files per song | about 286 |
| `/DAT`, 32 sectors of 48-byte records, 2 per song | about 435 |
| song cap (idcap) | 505 |
| **flash space** (observed: NEWMIX's 81-song library builds; 90, 95, 100 and 134 stop with "no room ... on the PC card"; about 6.5 MB of card space is free in the base, 134 KB onboard) | **about 85** |

So after this patch, flash space is the binding limit. Getting past it needs smaller per-song art
(`_bk`/`_ta`/`_nm`), sharing files, or moving art to the CD: a separate project.

## The older engines: 1,024 entries (MAX2, MAX, 5thMIX, 4thMIX PLUS)

Checked on 2027-01-01 from each program on the SuperDisc DVD (scratch scanner and MAME runs under
`Source/agents/filetable/`, not in git). EXTREME's loader reads 16 sectors; the four older programs
read **8 sectors (16 KB) from onboard sector `0x1fc8` into RAM and count at most `0x400` entries**
(observed). The flash image may hold more, but the RAM copy keeps only the first 1,024 hashes, so
every file whose hash sorts after them is missing. The lookup binary-searches the RAM copy; on a miss
it computes a `FLASH ROM FILE ACCESS ERROR` message but the call that would show it is a `nop`
(observed on MAX at `0x8002d174`, as on MAX2), so it returns with the sector and size unset and the
reader goes on with garbage (MAX2's failure mode: docs/mix-max2.md).

| Engine | Loader (reads, counts) | RAM copy, 16 KB | Count | Lookup | Stock files | Files per song | Room in the table |
|---|---|---|---|---|---|---|---|
| MAX2 (`7G`) | FUN_8002ab3c: 8 sectors, `sltiu …,0x400` at `0x8002aba4` | `0x801393d0` | `0x800cf808` | FUN_8002a660 | 829 | 5 | 39 songs (**155** total); `--songcap` moves it (2,048) |
| MAX (`6G`) | FUN_8002d894: 8 sectors (`0x8002d8b0`), `sltiu …,0x400` at `0x8002d8f8` | `0x8012c248` | `0x800c112c` | bases at `0x8002d41c`/`0x8002d420` and `0x8002d470`/`0x8002d4a4` | 348 | 5 | 135 songs |
| 5thMIX (`5G`) | FUN_80029df8: 8 sectors (`0x80029e14`), `sltiu …,0x400` at `0x80029e5c` | `0x8011c4c0` | `0x800cd0d0` | `0x80029980`/`0x80029984`, `0x800299d4`/`0x80029a08` | 703 | 4 | 80 songs |
| 4thMIX PLUS (`4PG`, program at `0x60000`) | FUN_8002a8dc: 8 sectors (`0x8002a8ec`), `sltiu …,0x400` at `0x8002a938` | `0x8010cb78` | `0x80110b78` | `0x8002a634`/`0x8002a638`, `0x8002a688`/`0x8002a68c` | 785 | 3 | 79 songs |

(The second program copy in `4PG` at `0x150000` has the same 8-sector, `0x400` loader.)

Each engine's other limits bind first, so no library the builder accepts reaches 1,024 files there:

| Engine | Song cap (no patch) | Most files a library can have | Binding limit |
|---|---|---|---|
| MAX | 119 (42 stock + 77 added) | 348 + 5 × 77 = 733 | song cap (and mp3_tab's 320 entries) |
| 5thMIX | 122, the stock count: swap, don't grow | 703 | song cap |
| 4thMIX PLUS | 150, the stock count | 785 | song cap |
| MAX2 | 119, or up to 179 with `--songcap` (1,144 files) | 1,024 without `--songcap`, 2,048 with it | song cap |

So the table only matters once a song-cap patch lets MAX grow past 177 songs (135 added) or
5thMIX / 4thMIX PLUS grow by about 80. No relocation patch is written for them: there is nothing to
test it with yet. It would be MAX2's seven words (the loader's base, sector count and limit and the
lookup's bases above) plus free RAM verified the same way; the count word stays where it is.

**Builder:** each profile carries `file_table` (`tools/mixes/mixprofile.py`: 0x400 for the four older
engines, 0x7FF for EXTREME). `build` refuses a library over it with the engine's name, the limit and
the stock count (`ddrshine.py`, before the layout); `--filetable` is refused off EXTREME.
`mix_import.table_files()` and `limits()` (and so `add-mix`, `picks.py` and the app's room report)
use the same limit, and count the engine's own files per song (5thMIX 4, 4thMIX PLUS 3).

**Reproduced in MAME** (2027-01-01): a stock build of each engine, then
`Source/agents/filetable/scratch/alias_old.py` adds alias entries with low hashes (pointing at
`mp3_tab.bin`'s sectors, no flash space) so the table has exactly 1,024 or 1,100 entries; at 1,100
the 76 real files that sort last fall past the RAM copy. Evidence in `Source/agents/filetable/evidence/`.

| Build | What falls out | MAME (`test --song`) |
|---|---|---|
| MAX, 1,024 entries | nothing | boots; FLASH IN THE NIGHT (`then`, id 10) played to the stage end |
| MAX, 1,100 | 76 files, among them `data/fpga/fpga_mp3.bin` and 51 song files of 27 songs | stuck on "NOW LOADING...(48) PLEASE WAIT" from 75 s to the end of the 300 s run. A PC probe (`scratch/probe.lua`): the count at `0x800c112c` reads 1,024; from 78 s the CPU sits in the BIOS exception loop (`pc 0x9fc20190`); a RAM dump at 100 s holds high-entropy data from `0x80114400` to `0x801c3000`, over the table copy: the failed lookup's garbage read, as on MAX2 |
| 5thMIX, 1,024 | nothing | boots; TRIP MACHINE CLIMAX (id 117) played to the stage end, then a second stage (the target, ABSOLUTE, isn't on 5thMIX's wheel, so the harness started what was highlighted) |
| 5thMIX, 1,100 | 76 files (mostly unnamed system files; `abso_bk.cmt`) | white screen from 3 s, scene stays 0 for 300 s |
| 4thMIX PLUS, 1,024 | nothing | boots; DEAD END (id 32) played to the stage end |
| 4thMIX PLUS, 1,100 | 76 files, among them `dead/all.csq` and `dead_bk.cmt` | boots and opens Select Music, but after DEAD END is chosen the screen freezes on Select Step for the rest of the 380 s run |

## Verified (MAME, 2026-12-19)

Builds and runs are under `Source/agents/filetable/` (not in git).

| Build | What | Result |
|---|---|---|
| `stock` | no library changes | 8GP differs from the base in 4,154 bytes (checksum regeneration, as before), 8C identical, `filetable.py check` says stock |
| `t30` | NEWMIX's 30 songs, `--songcap 300`; `/DAT` 13 sectors, so the patch is applied | before the patch: BOOT CHECK hang (NEWMIX's b30). With it: boots, all 30 on the wheel, THE VIBE IS RIGHT plays |
| `t30c400` | same 30 songs, `--songcap 400` | boots, wheel normal |
| `t21` | 22 songs (44.1 kHz audio only), `--songcap 300`, then 1,280 test aliases (`tools/test/alias_stress.py`, test only) → 3,031 entries, table end `0xFEFD80`, checksum spare bytes moved | boots, reaches song select. FLASH IN THE NIGHT (`then`: chart index 2,935, banner 2,958, title 2,702, all past the old 2,047) plays to CLEARED and the result screen with its banner (`t21/play_sheet.png`, `t21/play.wav`) |

The first version of the patch (table only, then table + directory buffer) still hung. A RAM
dump showed the moved table cleared by the CD init memset, which is why the 12th word exists.

## Boot hang at BOOT CHECK, re-verified (2026-12-25)

NEWMIX's "boot hang above 1,666 flash files" ([mixes-newer.md](mixes-newer.md)) was retested with
one variable at a time. Each build starts from a stock EXTREME build made by the current builder
(which includes `fastlookup` and `wheelsort`). Each was installed and booted in MAME with
`ddrshine.py test --song`. Evidence is under `Source/agents/boot-hang/` (not in git), made with
its `exp.py` (test only).

| Build | Flash files | `/DAT` | Program | MAME (observed) |
|---|---|---|---|---|
| `A`: stock + 405 low-hash alias entries | **2,046** (b81's count) | 12 sectors | stock | boots; STAY (Organic house Version) (`tayy`, id 203) played to the Result screen |
| `D`: stock + 60 dummy `0000NNNN.DAT` records (sorted first, so 24 stock previews move to sector 13) | 1,641 | **13 sectors** | stock | stuck on **BOOT CHECK** for the whole 300 s run (scene 0) |
| `DP`: `D` + `filetable` | 1,641 | 13 sectors | patched | boots; id 203 played to the Result screen |
| `b40u`: 40 imported songs (`add-mix --limit 40`, `--art-cd off`, NEWMIX's b40 count), patch removed after the build | 1,841 | 14 sectors | stock | stuck on BOOT CHECK (330 s) |
| `b40new`: the same 40 songs, as `build` makes them (`--songcap 300 --art-cd off --open-on cats --default-sort new`) | 1,841 | 14 sectors | patched (automatic) | boots; **CAT'S EYE (Ventura Mix), id 313**, played to the Result screen, audio in `play.wav` |

The flash file count doesn't matter below 2,047 entries; the directory size alone causes the hang.

**Why it hangs instead of showing an error** (observed in code and RAM):
- At boot, the mp3 table loader `FUN_800af490` looks up `/DAT/<name>.DAT` for every CD audio
  entry with `FUN_800d1dcc`. That function scans only the 0x6000 bytes it read (12 sectors) and
  returns -12 (not found) for a record in sector 13 or later.
- The loader retries 10 times and then calls `FUN_8002a960("CDROM FILE NOT FOUND")`. In this
  program that function computes its arguments but has a `nop` at `0x8002a9a0` instead of a call
  (probably Clarity's error-screen removal; inferred). So it returns, the retry counter goes
  negative, and the loader retries forever.
- A Lua probe of `D` (`probe.lua`, every 5 s): from t=60 s the PC stays in `FUN_800d1dcc`
  (`0x800d21xx`) and its helpers (`FUN_800d2ac0` strchr, `FUN_8002ed54` memcpy, `FUN_80017f74`
  strcmp). The reader's directory size is 0x6000. The scene stays 0.
- `DP` at the same times: directory size 0x10000; by t=95 s it is past the lookups and in
  attract (scene 0x1f).

**The real stock limit:** stock `/DAT` holds 488 files in 11 full sectors plus 5 records (230
bytes) of the 12th, at 44 records of 46 bytes per sector. So **39 more files** fit: about 19
added songs with a preview and a full track each. With the patch: 32 sectors (about 435 added
songs, see the capacity table). The importer's flash-file limit is now 3,071
(`mix_import.FILE_LIMIT`). In practice, card space and the song cap are the binding limits, and
the 444-song omnimix boots and plays ([testing.md](testing.md)).

## Problems found along the way (not this patch)

- **81 songs (NEWMIX's `library.81.json`, songcap 400):** with this patch it boots past BOOT
  CHECK, but the wheel lists only ROULETTE and choosing a song (the timer runs out) drops into
  the BIOS. The same patch and songcap with 30 songs are fine, so some other per-library limit
  (wheel, sort or group tables) breaks between 30 and 81 songs. Still open.
- **32 kHz audio:** several imported previews are 32 kHz (stock audio is all 44.1 kHz). In MAME,
  scrolling the wheel from a 44.1 kHz preview to a 32 kHz one stops the emulator with `Fatal
  error: set_sample_rate called while in stream_update`. Real hardware isn't tested. Resampling
  to 44.1 kHz at import avoids it.
- **Flash space** binds at about 85 added songs (see the capacity table above).
