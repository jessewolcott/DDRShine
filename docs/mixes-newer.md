# Songs from the newer mixes (4thMIX PLUS to EuroMIX 2)

How the SuperDisc's newer mixes store their songs, how `tools/mixes/newer.py` exports them
(format: [mix-export.md](mix-export.md)) and how `library add-mix` puts them into the Extreme
library. Worked out on 2026-12-19 from `Source/clarity-with-stage2-dvd.iso` (read-only).
Claims are **observed** (seen in the data or in MAME), **derived** (computed from observed
facts) or **inferred** (consistent with what we saw, not confirmed).

```
python tools/mixes/newer.py export                        # all five mixes -> Source/exports
python tools/ddrshine.py library add-mix <export> --dry-run   # dedupe report only
python tools/ddrshine.py library add-mix <export>         # import the new songs
python tools/ddrshine.py build --songcap 400 ...          # more than 248 songs needs the cap patch
```

## The mixes

| Mix id | Game | Flash images | Audio folder | File key | Record | Songs with charts |
|---|---|---|---|---|---|---|
| `4thplus` | DDR 4thMIX PLUS | IN/4PG + 4PC | `4PL/` | none (mdb not encrypted) | 44 bytes | 150 |
| `5th` | DDR 5thMIX | IN/5G + 5C | `5TH/` | 58 | 48 bytes | 122 |
| `max` | DDRMAX 6thMIX | IN/6G + 6C | `6TH/D/` | 58 | 100 bytes | 42 |
| `max2` | DDRMAX2 7thMIX | IN/7G + 7C | `7TH/D/` | 67 | 108 bytes | 135 (incl. 19 challenge-only `x3` songs) |
| `euromix2` | Dancing Stage EuroMIX 2 | IN/E2G + E2C | `E2/` | 97 | 108 bytes | 68 |

All observed. "Songs with charts": song records (kind 5) whose `data/mdb/<code>/all.csq` exists;
every mix also lists a few songs it doesn't ship (no chart file), which the export skips.
4thMIX PLUS includes Korean songs (`bak8 bud4 bye5 fac6 sen7 tel3 waa1 volf`, inferred to come
from a Korean release).

Everything these mixes share with Extreme (observed):

- the flash filesystem (`lib/k573tools/k573/ddrfs.py`) and LZ compression; files with flag `0x100` are
  XOR-encrypted with the mix's own key (above);
- the chart file `data/mdb/<code>/all.csq`, same chunk types 1-5;
- the audio table `data/mp3/mp3_tab.bin` (24-byte entries, keys in bytes 0-4) and the audio
  cipher (`lib/k573tools/k573/k573mp3.py`); file names `M??<key>` / `S??<key>` with Extreme's
  `mdb.audio_key(code)` rule. A decrypted track from each mix decodes in ffmpeg without errors;
- per-song art under `data/mdb/<code>/`.

## Song records (`data/mdb/mdb.bin`)

N fixed-size records, one all-zero record, then the string table; title offsets count from the
table start, as in Extreme. Field offsets (observed by comparing AFRONOVA, .59, B4U and CANDY
across the mixes, whose values Extreme also has):

| Field | Extreme (128) | MAX2 / EuroMIX 2 (108) | MAX (100) | 5th (48) | 4th PLUS (44) |
|---|---|---|---|---|---|
| code | 0x00 | 0x00 | 0x00 | 0x00 | 0x00 |
| kind (5 = song), icon | 0x06, 0x07 | 0x06, 0x07 | 0x06, 0x07 | 0x06, 0x07 | 0x06, 0x07 |
| song id | 0x08 | 0x08 | 0x08 | 0x08 | 0x08 |
| BPM low, high | 0x10, 0x12 | 0x10, 0x12 | 0x10, 0x12 | 0x20, 0x22 | none |
| series id, save index | 0x14, 0x16 | 0x14, 0x16 | 0x14, 0x16 | 0x24, 0x26 | none |
| unlock | 0x18 | 0x18 | 0x18 (inferred) | none | none |
| feet single (u32 nibbles) | 0x1c | 0x1c | **none** | 0x10 | 0x10 |
| feet double | 0x20 | 0x20 | none | 0x14 | 0x14 |
| third rating word | | | | | 0x18 (inferred: couple) |
| flags | 0x24 | 0x24 | 0x1c | 0x18 | 0x1c |
| groove radar | 0x28, 5 x 2 x 4 u16 | 0x28, 5 x 2 x 3 u16 | 0x20, 5 x 2 x 3 u16 | none | none |
| title, display title | 0x78, 0x7c | 0x64, 0x68 | 0x5c, 0x60 | 0x28, 0x2c | 0x24, 0x28 |

- Feet nibbles are basic, difficult, expert, then a fourth slot, as in Extreme (observed: the
  same values for the same songs). The fourth nibble isn't always Challenge in older mixes
  (EuroMIX 2 stores a small number there for songs without Challenge charts, inferred to be the
  Beginner rating), so the export only uses it when the song has a Challenge chart.
- DDRMAX shows no feet (it only had the groove radar), so its records have none. The export
  estimates them: a least-squares fit of Extreme's ratings on the groove-radar values
  (`radar.compute`), 1,404 charts: 51% exact, 95% within one foot. `ratings_estimated` is set.
- Flags and unlock fields don't mean the same bits as in Extreme; the importer doesn't copy them
  (it uses the template song's flags plus the series bit of the origin mix).
- MAX2 keeps a second record for some codes, with only a Challenge rating; the export merges
  records of the same code (highest value per nibble).

## Charts (`all.csq`)

Same chunk format as Extreme (observed, `tools/disc/csq.py`), with these differences:

| | Extreme | Older mixes |
|---|---|---|
| tempo tick rate | 150 per second | **75** (every mix here); the export doubles the ticks |
| chart modes | single/double x beginner, basic, difficult, expert, challenge | also `0x16` (couple/unison, inferred) and `0x24` with difficulty `0x10` (battle, inferred). Dropped |
| empty charts | none | MAX2 and EuroMIX 2 have empty Challenge charts for songs whose Challenge is a separate `x3` song. Dropped |
| tempo start | always `(0, 0)` | often `(0, t)` with t > 0, and start events at negative positions |
| song placement | first step about 5 measures in | first step 1-2 measures in |

Missing Beginner charts are filled with a copy of Basic at import (as for StepMania imports).

## Audio

`full.mp3` and `preview.mp3` are exported as decrypted, not re-encoded. Older mixes use 128-160
kbit/s, so their files are bigger than Extreme's (stock previews average 59 KB; these average
100-140 KB).

**Preload budget (derived from `tools/remaster.py`):** the I/O board caches every preloaded
preview plus the largest full track in 19 MB, and the stock previews already take 14.2 MB. 134
more previews can't fit, so mix songs' previews get the full tracks' priority (`0xFF`: played
from disc, not preloaded), and a full track over 2.4 MB is re-encoded to fit (the timing rule
of `smimport.render_audio`, so the game's raw decode lines up with the original).

## Art

| Mix | Banner 256x80 (`_th.tim`) | Small 128x40 (`_ta`) | Title 192x32 (`_nm`) | Background 320x240 (`_bk.cmt`) |
|---|---|---|---|---|
| MAX, MAX2, EuroMIX 2 | yes (same TIM format) | yes | yes | yes |
| 5th | no: the small one scaled up | `_ta.cmt` | `_nm.cmt` | yes |
| 4th PLUS | no: its 192x55 wheel banner, letterboxed | from the banner | no: rendered from the title | yes |

Two 5th songs (`iwas`, `seve`) have an unreadable `_ta.cmt`; the importer makes a text banner.

## Movies

- MAX, MAX2 and EuroMIX 2 use Extreme's movie script (chunk 5), but many clip names aren't on
  the Extreme disc (only 23 of MAX's 239, 107 of MAX2's 363, 158 of EuroMIX 2's 184 are). The
  importer replaces missing names with popular stock clips and keeps the timing.
- 4th PLUS and 5th use another script format (chunk 5 doesn't start with 0); the importer makes
  a beat-locked script of stock clips, like the StepMania import.
- Their own clips are on the DVD (`6TH/*.SBS`, `7TH/*.SBS`, `E2/*.SBS`, 4th's single `4THMOV.SBS`).
  **The EXTREME build now uses them** (2026-12-25; `build --mix-movies off` to skip): for each
  MAX, MAX2 and EuroMIX 2 song, the build puts the original clip names back in its chart, copies
  those clips from the DVD into the build's `MOV/`, and patches the program's name list
  (`tools/mixes/mixmovies.py`, `tools/patch/movienames.py`, up to 1,020 names; see
  [movies.md](movies.md#more-names-toolspatchmovienamespy-older-mixes-clips)). The 34 songs these
  mixes have that EXTREME hasn't need 64 new names, 42 MB of disc. The import step still writes
  the stand-ins; only the build swaps them back.
- 4th PLUS and 5th still get stock clips: their scripts are in another format (not handled).

## Dedupe (`library add-mix`)

Songs match when they have the same 4-letter base code and related titles, or the same title.
A fifth code character is a different song (`afro3` is AFRONOVA's challenge-only NONSTOP version).
Songs Extreme has are skipped; among mixes the newest version is kept (`mix_order`). The report
(`<workspace>/mix-import-report.txt`) lists every decision, and for skipped songs the chart
differences against Extreme's version (they're mostly the same steps 5 measures earlier).

## Limit: the flash file table (blocks the full omnimix)

Every imported song adds **5 flash files** (`all.csq`, `_th.tim`, `_ta.tim`, `_nm.tim`,
`_bk.cmt`). The stock 8GP has **1,641** table entries. The game reads at most **2,047**, so about
**81 new songs** fit (1,641 + 81 × 5 = 2,046), for **322 songs** in all. All 134 new songs from
the five newer mixes need 2,311 entries. (The earlier 505-song cap test reused stock files, so it
never hit this.)

**Where the build refuses** (observed): `tools/ddrshine.py` build step 2, `if len(files) >= 0x800:
raise SystemExit("... flash files; the file table holds 2047")`. `len(files)` = the manifest's
entries + `Plan.add_files` - `Plan.remove_files`. The table is written in step 4 at `TABLE_START`
(sorted by hash, all-zero end entry).

**The loader** (observed in `Source/work/game_8gp.c`):

- `FUN_8002b0c0(0x1fc8)` (called from line ~14680): `FUN_8002ae58(param_1, 0x10, &DAT_80142be0, 0)`
  reads **16 flash sectors (0x8000 bytes = 2,048 entries)** from onboard sector `0x1fc8`
  (byte `0xFE4000`, `ddrfs.TABLE_START`) into RAM at **`0x80142be0`**, then counts entries until an
  all-zero one, stopping at **`0x7ff`**; the count goes to `DAT_800d8d2c`.
- `FUN_8002abe4` (line ~13048) is the lookup: a search over `DAT_80142be0` using the count
  `DAT_800d8d2c` (u32 hash at +0, then sector/device at +4, flags at +8, size at +0xc).
- The 14 references, all in those two functions: game_8gp.c lines 13048, 13055, 13059, 13061
  (`&DAT_80142bec`), 13062 (`&DAT_80142be4`), 13067 (`&DAT_80142be8`) in `FUN_8002abe4`; 13231,
  13232, 13233, 13234, 13236, 13238, 13240, 13246 in `FUN_8002b0c0`. Other accesses could go
  through computed pointers the decompiler didn't name: check the assembly for `0x8014`/`0x2be0`
  pairs too.
- The RAM after the buffer (`0x80142be0 + 0x8000 = 0x8014abe0`) is in use (the unlock mask is at
  `0x8014ba9c`), so a bigger table needs the buffer moved to free RAM (the song-cap patch moved
  other arrays to `0x80230000`; see song-cap.md for what is free).

**Flash space** (observed in the stock 8GP): the table occupies `0xFE4000`–`0xFEA690`;
`0xFEC000`–`0xFF0000` is all `0xFF` (16 KB, room for 1,024 more entries if the table grows in
place to 3,072 entries = 0x18 sectors); `0xFF0000`–`0xFF14CC` holds other 16-byte records
(starting `14ff1700 e2a0c600 …`; unidentified, keep it); `0xFF4000`–`0x1000000` is all `0xFF`.
3,071 entries would allow (3,071 − 1,641) / 5 = **286 new songs** (527 total, past the 505 cap).

**Test set for a raised limit:** the private workspace `Source/agents/newmix/src/workspace` with
`library.full.json` copied to `library.json` (all 134 new songs; 2,311 entries) and
`build --songcap 400`. It must build, boot, and `test --song-id` must reach the last ids.

## Verified

All MAME evidence is under `Source/agents/newmix/` (not in git). The workspace copy is
`src/workspace` (`DDRSHINE_SOURCE=Source/agents/newmix/src`).

**Extraction** (`newer.py export`): 517 song versions exported (4thplus 150, 5th 122, max 42, max2
135, euromix2 68). After dedupe, 298 distinct songs, of which **134 are not in Extreme**: 4thplus 38,
5th 63, euromix2 18, max2 11, max 4. All 134 import with check PASS (`library add-mix`; report
`src/workspace/mix-import-report.full.txt`).

**Stock build unchanged** after the merge with the mix profiles: an empty library still gives
4,154 bytes of difference in 8GP and an identical 8C.

**One song per mix, played to the Result screen** (`b5`, `--songcap 300`, 5 imported songs;
`test --song <code> --wav`, `DDRS_RIGHT_EVERY=0.4`). In every run the target was highlighted
(`ddrshine: song N highlighted`), the song was played, and the 2nd-stage select followed.
`newer_audiocheck.py` found the song's own preview (streamed, priority 0xFF) and full track in
`play.wav`, with correlation scores of 0.86–0.99:

| mix | song | id | evidence (`runs/`) |
|---|---|---|---|
| 4thplus | boom BOOM BOOM DOLLAR | 246 | `test_boom.txt`, `snap_boom/`, `play_boom.wav` |
| 5th | hotl HOT LIMIT | 245 | `b5/hotl_sheet.png` (Result screen), `b5/play_hotl.wav` |
| max | then FLASH IN THE NIGHT | — | imported after the merge (check PASS); not played |
| max2 | drif DRIFTING AWAY | 243 | `test_drif.txt`, `snap_drif/`, `play_drif.wav` |
| euromix2 | cott COTTON-EYE JOE | 242 | `test_cott.txt`, `snap_cott/`, `play_cott.wav` |
| 5th (bonus) | byeb BYE BYE BABY BALLOON | 244 | `test_byeb.txt`, `snap_byeb/` |

**Series bits:** HOT LIMIT with 0x2000 didn't come up in the first run, but stock 5thMIX songs carry
0x2000 and show, so the bit doesn't hide songs. The scroll most likely didn't reach the 5thMIX
group before the select timer ran out. Imported songs now carry their origin bit (below), checked
in MAME in the version sort ("Version folders" below). HOT LIMIT is also a long version, and the wheel
lists a long version only when exactly two stages remain (`FUN_800a7d6c`), so on stage 1 of 3 it is
hidden in every sort.

**Synctest** (`tools/synctest.py`, single/beginner):

- hotl: residual 20 ms (`runs/sync_hotl.txt`). The judgments weren't kept: the snapshots were
  overwritten by the next run.
- cott (flagged: onset −201 ms): residual 20 ms, Result **grade C, 88 GREAT, all SLOW**, 0 miss
  (`runs/sync_cott.txt`, `runs/snap_sync_cott/play_0087.png`). **Superseded:** this C was a
  harness error, not the chart (see "Sync of imported charts" below).

### Sync of imported charts (resolved 2026-12-26)

Old charts are judged on time; the importer needs no normalization, and none was added. The
"all GREAT SLOW" (and other mismatched synctest grades) came from two errors in the test harness:

1. **Highlight time rounded to 0.1 s.** `navigate.lua` printed `song N highlighted at %.1f s`, and
   synctest added its calibrated delay to that rounded time, while the autoplay counted from the
   exact time. So every press was off by `exact − rounded`, up to ±50 ms, fixed per song and
   build. Seen in MAME, same build: ichi highlighted at 128.6730 s (presses 26.9 ms early), cott
   130.1579 (42.1 ms early), nove 129.2570 (43.0 ms early). The print now has 4 decimals.
2. **Audio start not repeatable.** In some play runs the music started 40 ms before the
   calibration run (ichy and ich1, residual 40 ms), so every press was 40 ms late: grade C, all
   GREAT SLOW. The residual is printed but nothing used it; synctest now prints a WARNING when it's
   more than 5 ms.

**Evidence (observed in MAME, build `Source/agents/sync-old-charts/b1`, `b2`; single/basic,
presses 50 ms after the audio, exact highlight times, residual 0):**

| Song | Chart | Result |
|---|---|---|
| ichi (stock) | Extreme's, tempo (0, 0) | AAA: 157 MARVELOUS, 20 PERFECT (SLOW) |
| ichx (ichi imported with `add-mix`, same MP3 and chart bytes) | (0, 0) | AAA: 155 / 22 |
| ichy (ichi's chart rewritten as (0, 480), everything 2 measures earlier, events at −8192) | (0, t) | AAA: 155 / 22 |
| ich2 (as ichy, lamp sentinel −99999 kept) | (0, t) | AAA: 157 / 20 |
| cott COTTON-EYE JOE (EuroMIX 2) | (0, 2) | AAA: 80 / 31, 0 GREAT |
| nove 20,NOVEMBER (EuroMIX 2) | (0, 556), events at −4096 | AAA: 72 / 31, 0 GREAT |

Results in `r1_<song>/exact/` and `r1_ichy/`, `r2_ich2/` (`synctest.out`, `snap/`), sheets
`results2.png`, `results3.png`. With the 0.1 s rounding, the same songs at the same 50 ms got B or C
with every step FAST (`results1.png`), and ichy and ich1 got C, all SLOW, with the 40 ms residual.

**The game's clock (observed, `clocklog.lua`):** P1's song clock (`0x800f01d4`, ticks at 150/s)
logged every frame next to the recording. Its zero is **45.6 ms after the MP3's first sample** for
ichi, ichx and cott alike (`clockfit.py`; fit residual ≤ 0.55 ticks). So imported MP3s, played
untouched, get the same clock as stock ones, and the files' audio starts no differently. The
recording follows the track with no gap or skip through the song (`drift.py`).

**The code (read in `Source/work/game_8gp.c`):** the song clock is the I/O board's MP3 counter /
294 (44,100 / 150; `FUN_800b089c`, `FUN_800b096c`); `FUN_800b1238` starts playback and resets the
counter. Position to tick (`FUN_80075a24`) interpolates linearly between tempo points from the
first point's own tick, so (0, t) and positions before 0 work like (0, 0) with a lead-in. That
matches `csq.position_to_seconds`.

So a chart from an older mix plays as its tempo map says, relative to the MP3's sample 0, as in
its own game (inferred: the older digital mixes use the same board and counter). Normalizing
(0, t) to (0, 0) would change nothing in play. Every export has its first events at −4096 or 0.

**Boot limit (more important than the file table):** builds with 30 or more imported songs hang at
BOOT CHECK: b30 (1,791 flash files; both `--songcap 300` and 400), b40 (1,841) and b81 (2,046,
322 songs). b5 (1,666 files) boots and plays. Ruled out: the songcap value, card data past 28 MB
(b30 ends at 0x1BDF1B1) and mdb.bin size (idcap moves that buffer). Open: an entry limit between 1,666
and 1,791 (b30's table plus its end entry is exactly 0x7000 bytes, so a boot-time copy into a
0x7000-byte buffer would fit), or one bad song among b30's 25 extra songs. The importer's default
limit was therefore 1,666 files (`DDRS_FILE_LIMIT` overrides it), room for 5 new songs.

**Solved (2026-12-25): the hang wasn't the flash file count.** It was the CD's `/DAT` directory
growing past 12 sectors. The stock program reads only 12 sectors (0x6000 bytes) of a directory.
Stock `/DAT` already fills 11 sectors and 5 records of the 12th, so about 39 more 46-byte records
fit: about **19 added songs** at 2 audio files each. b5 (10 files) fit; b30 (60 files) made 13
sectors. In the 13th sector, the boot-time audio lookup (`FUN_800af490`) can't find a file. Its
error call (`FUN_8002a960`) has a `nop` at `0x8002a9a0` where the error screen would be
(probably a Clarity change; inferred). So the loader retries the lookup forever, with BOOT CHECK
on screen. `tools/patch/filetable.py` reads 32 sectors, and `build` applies it automatically. Details and
MAME evidence: [file-table.md](file-table.md) ("Boot hang at BOOT CHECK, re-verified"). The
importer's limit is now 3,071 flash files (`mix_import.FILE_LIMIT`).

**Full build:** the build with all 134 songs refuses (2,311 flash files; see the limit above).
The reduced set `src/workspace/library.81.json` (81 new songs: all of euromix2, max2 and max, plus
24 each from 5th and 4thplus) builds as `b81` (`--songcap 400`): **322 songs**, 330 mdb records,
ids up to **354** (74 ids above 248). `ddrshine.iso` is **838 MB**, `ddrshine.chd` 759 MB, and the
flash images are full size (16 MB 8GP, 32 MB 8C).
That build hung at BOOT CHECK (the `/DAT` limit above, before the patch), so ids past 248 were not
played then. The omnimix with every exported song (444 songs) now boots and plays
([testing.md](testing.md), `omni-extreme`).

## Fill order, limits and version folders (`library add-mix`)

- **Roots:** give every export root in one call, e.g. `library add-mix <newmix>/export
  <oldmix>/export <earlymix>/export`. Dedupe and fill order then span all of them. The console discs
  are included by default (only the songs on `CONSOLE_KEEP`), and so is `dr`; `dct`, `tkd` and Solo only
  when named with `--from-mix`;
  `--exclude-from-mix` leaves mixes out.
- **Fill order:** mainline newest first (by `mix_order`), then Solo, then spin-offs. Songs are added
  until a limit is reached. Each left-out song is listed with its reason in mix-import-report.txt.
  The limits:
  - the song cap: `--max-songs`, default 505;
  - flash files: up to 3,071 with the big-library patch ([file-table.md](file-table.md); was
    1,666 before the boot hang was explained, see above);
  - PC card space: 32 MB less the stock files. The estimate is the export's chart plus half its
    PNG bytes, sector-rounded.
- **Origin bit** (`mdb.SERIES_BITS`, `mix_import.origin_bit`): from the song's first mainline mix
  among all its exported versions, by `int(mix_order)`:
  - 3rdMIX PLUS, 3rd Korea and EuroMix → 3rdMIX (0x800);
  - 4thMIX PLUS → 4thMIX (0x1000);
  - EuroMix2 → MAX2 (0x8000).

  Songs found only in Solo get "DDR Solo" (0x20000). Songs only in the spin-offs (Disney's Rave,
  Dreams Come True, TRUE KiSS DESTiNATiON) get 0x80000, the folder labelled 家庭用 DDR (home DDR):
  each of them had a PlayStation release. 1stMIX and 2ndMIX songs have no 1st or 2nd export, so
  `mix_import.EARLY_ORIGIN` names them (5 from 1stMIX, 12 from 2ndMIX); without it they would go to
  3rdMIX. "New in EXTREME" (0x100) is no longer set on mix imports. The build applies both
  corrections to songs imported earlier too (`mix_import.fix_origin`), so no re-import is needed.

  **Version folders, checked in MAME (2026-12-25).** The version sort (mode 8, `FUN_8007ebc4`) puts a
  song in the folder of its lowest series bit from 0x200 to 0x10000000. It leaves out songs with
  flag 0x2 (RANDOM) and songs whose status byte isn't 1 (long versions before the second-to-last
  stage). The folder labels are by bit, from a 20-entry table at `0x800159b0`. A song with no series
  bit gets a 21st folder whose label reads past the table and shows garbled pixels. The labels as
  seen in MAME are now the names in `mdb.SERIES_BITS`:

  ![Version folder labels by series bit](images/version-folder-labels.png)

  Test: an omnimix of the full export set (241 stock + 214 imported = 455 songs, `--songcap 505`),
  run with `Source/agents/version-sort/versionwheel_snap.lua`: `versionwheel.lua` plus a screenshot
  and the group keys (`+0x954`) for each folder. `compare.py` there checks every folder's ids
  against the records' bits. The first build had three faults:
  - 1stMIX and 2ndMIX songs (HAVE YOU NEVER BEEN MELLOW, KUNG FU FIGHTING, BOOM BOOM DOLLAR,
    SMOKE...: 17 songs) were in 3rdMIX. The 3rd-era records flag these songs as carried over
    (flags bit 0), and RemyWiki's song lists give the mix each first appeared in.
  - The 41 spin-off songs were in **beatmania III**: 0x400000's label. The old name "Konami game"
    was a guess from TwinBee and feeling of love, which are beatmania III songs.
  - The four long versions (hotl, lbfo, ldyn, oops) were missing on stage 1. That is the game's
    stock long-song rule: `FUN_800a7d6c` sets their status to 2 unless two stages remain.

  After the fixes, all 20 folders matched the records: 454 songs, each in exactly one folder, none
  missing, and RANDOM left out. The 1stMIX folder had 11 songs (5 imported) and 2ndMIX 23 (12
  imported). In this run, stages used was set to 1 in RAM, so the four long versions also listed,
  under 5thMIX. Nothing crashed while opening and closing every folder. Evidence is in
  `Source/agents/version-sort/` (`before-versionwheel.txt`, `fixed-versionwheel.txt`,
  `fixed-compare.txt`, and the `before/snap` and `omni-fixed/snap` screenshots).

  ![1stMIX folder with imported songs](images/version-folder-1stmix.png)
- **Dry run over all exports** (`Source/agents/newmix/dryrun-all-report.txt/.json`): 793 versions,
  367 distinct songs, **203 new** after dedupe. By mix:

  | mix | new songs |
  |---|---|
  | 5th | 63 |
  | 4thplus | 38 |
  | dr | 20 |
  | euromix2 | 18 |
  | solo2000 | 18 |
  | dct | 12 |
  | max2 | 11 |
  | 3rdkorea | 11 |
  | euromix1 | 8 |
  | max | 4 |

  At the old 1,666-file limit, 5 fit (all euromix2) and 198 were left out by "flash file table". At
  2,047 entries, 81 would fit. With the 3,071-entry patch, all 203 fit (the 444-song omnimix).

## Open questions

- ~~**Sync of old charts**~~: resolved. cott's all-GREAT SLOW was the test harness (rounded
  highlight time, audio-start residual). With both fixed, cott, nove and (0, t) rewrites of ichi
  judge AAA like stock ichi, and nothing is normalized (see "Sync of imported charts"). Still open:
  synctest results measured before 2026-12-26 (3rd-era `SYNC_MS` in `older.py`, sm-import's ichi
  against KUNG FU table) carry the same up-to-±50 ms press error and should be rerun.
- ~~**Boot hang** above 1,666 flash files~~: solved. It was the 12-sector `/DAT` read, not the
  file count (see above).
- ~~**Version folders**~~: checked in MAME. Every imported song is in its mix's folder after the
  1st/2ndMIX and spin-off fixes (see "Fill order, limits and version folders"). Open: spin-offs
  share 家庭用 DDR with EXTREME's home-version songs, because there is no dedicated label. A folder of
  their own: `build --folders` with a `mix:dr`-style rule ([builder.md](builder.md#custom-folders---folders)).
- **Movies:** MAX, MAX2 and EuroMIX 2 songs play their own clips on EXTREME builds (program
  patch `movienames.py`); 4th PLUS and 5th songs still get popular stock clips.
- **MAX ratings** are estimated from the radar values (51% exact, 95% within 1 foot).
- ~~**File table:** 2,047 entries would cap the omnimix at about 81 new songs~~: solved by
  `tools/patch/filetable.py` (3,071 entries, 32-sector directories).
