# DDR 4thMIX PLUS builder

```
python tools/ddrshine.py extract --mix 4thplus             # SuperDisc DVD -> Source/workspace-4thplus
python tools/ddrshine.py library remove teng
python tools/ddrshine.py library add "<StepMania folder>"  # new songs go in ALL MUSIC only
python tools/ddrshine.py build --mix 4thplus               # -> Source/build-4thplus (4PG, 4PC, ddrshine.chd)
python tools/ddrshine.py test --mix 4thplus --song kuna    # MAME: install, SELECT GENRE -> ALL MUSIC, play
python tools/synctest.py --build Source/build-4thplus --song kuna --chart single/basic
```

The profile is `4thplus` in `tools/mixes/mixprofile.py`. The SuperDisc installs it with eleven menu
presses.

## What is verified

Evidence is under `Source/agents/oldbuilders/` (not in git).

| Test | Result | Evidence |
|---|---|---|
| Extract | 785 files, 150 songs, 307 audio files; mdb.bin round-trips byte for byte | `ws-4thplus/` |
| Stock rebuild | 4PC identical; 4PG differs only in the checksum block (3,625 bytes, 0xFE0010..0xFEFFFF) | `b-4p-stock/` |
| Stock rebuild in MAME | installs and boots. SELECT GENRE -> ALL MUSIC, Select Music opens at 149.2 s, and DEAD END (32) is found on the wheel at 286 s and played (arrow mashing, so the stage fails) | `b-4p-stock/late_sheet.png`, `mame_play.log` |
| `.59` removed, KUNG FU FIGHTING added | it takes id 1 with no genre bits. In SELECT GENRE the cursor goes to ALL MUSIC and Select Music opens as "ALL MUSIC" with it highlighted; its banner shows on the wheel and on Select Step | `b-4p-kung/late_sheet.png`, `mame_play.log` |
| the same song, autoplayed (`synctest.py`, BASIC) | reaches the Result screen with grade B; audio residual 0 ms. This run went through PLAYER'S BEST: five genre presses wrapped past ALL MUSIC, which showed the wrap | `b-4p-kung/run1/late_sheet.png`, `run1/synctest_kuna.json`, `run1/play.wav` |

The B grade (not AA as on 5thMIX) comes from 4thMIX PLUS's tighter timing window with the 50 ms
latency calibrated on EXTREME, not from the chart. The residual is 0 ms and every note was hit.

## Data

| What | Where | Notes |
|---|---|---|
| Flash images | `IN/4PG` (16 MB onboard), `IN/4PC` (32 MB card) | file table at 0xFE4000; no file is XOR-encrypted (key 0) |
| Program | onboard 0x60000 (header) / 0x60800 (code), loads at 0x80010000; a second copy at 0x150000 | |
| Song database | `data/mdb/mdb.bin`, 159 records of 44 bytes, 150 songs | `mdb.SHORT_LAYOUTS[44]`; round-trips byte for byte |
| Charts | `data/mdb/<code>/all.csq` (LZ) | 75 ticks/s; every song has single, couple and double per difficulty plus battle |
| Wheel banner | `<code>_ta.cmt`, 192x55 8bpp TIM (LZ) | the slanted banner on the Select Music wheel |
| Background | `<code>_bk.cmt`, 320x240 8bpp TIM (LZ) | |
| Audio | CD folder `4PL/`; `data/mp3/mp3_tab.bin` (307 entries + terminator) | EXTREME's cipher; full tracks (`M`) have 0xff in bytes 14-15 and play from CD |
| Movies | `4PL/4THMOV.SBS`, `EMICM.SBS` | shared background movies; added songs use the template's |

### Record (44 bytes)

| Offset | Field |
|---|---|
| 0x00 | code, 0x06 kind, 0x07 icon, 0x08 song id (u16) |
| 0x10 / 0x14 / 0x18 | single / double / couple ratings, one nibble per difficulty (BASIC, TRICK, MANIAC) |
| 0x1c | flags (u32): genre bits from 0x100 up, see below |
| 0x20 | unknown u32 |
| 0x24 / 0x28 | title / alternate title string offsets |

No BPM, series or save-slot fields.

### Charts

Because every stock song carries couple and battle charts, the profile sets `couple_battle`. The importer
then writes single, couple and double per difficulty, plus a battle chart:

- **couple:** each player's notes are the single chart's, with player 1 in the low nibble and player 2 in the high nibble.
- **battle:** built from the single TRICK chart, or from BASIC when there is no TRICK.

StepMania's own `dance-couple` charts are ignored. The largest stock all.csq is 22,884 bytes.

## Menu flow and genres

Title -> style -> SELECT GENRE (with a countdown) -> Select Music (slanted banner wheel) -> Select Step (BASIC /
TRICK / MANIAC).

SELECT GENRE lists ALL MUSIC, KONAMI ORIGINAL -SIDE A-, -SIDE B-, EURO&RAVE&SPEED, POPS -SIDE A-, -SIDE B-,
COVERS&CLASSICS, SPECIAL SELECTION and PLAYER'S BEST. The cursor opens on POPS -SIDE A-; right moves
it up and wraps from ALL MUSIC to PLAYER'S BEST. When the countdown ends, the highlighted genre opens.

- **ALL MUSIC:** every song in the database.
- **PLAYER'S BEST:** ranked by play counts. With a fresh nvram it also lists every song.
- **The other genres:** each takes the songs whose record carries its flag bit. Two bits are confirmed from the CONTENTS panel: **0x400 = POPS -SIDE A-** (27 songs) and **0x8000 = KONAMI ORIGINAL -SIDE B-**. Bits 0x200, 0x800, 0x2000, 0x4000, 0x10000 and 0x20000 belong to the remaining genres; that mapping isn't resolved yet. The program has (group, mask) tables at 0x80016120, but their order doesn't follow the screen.

**Added songs:** `library add` keeps only the template's low flag byte (`tpl.flags & 0xFF`). A new song
therefore carries no genre bit and appears in ALL MUSIC (and PLAYER'S BEST) only, as requested. Every
stock song keeps its own bits.

| RAM (u16) | Meaning |
|---|---|
| 0x800e8656 | highlighted song id; 0xffff outside Select Music (`DDRS_SELECTED_ADDR`) |
| 0x800faed8 | SELECT GENRE cursor |
| 0x801678b0 | `mdb.bin` as loaded (10,052 bytes); zeros follow up to 0x8016a4b0 |
| 0x8016a4e4 | id -> record pointer table (150 entries) |

The profile's navigation:

- coin at 110 s;
- START every 3 s until 123 s, so no START lands on SELECT GENRE;
- four right presses at 130-136 s, which put the cursor on ALL MUSIC;
- the countdown opens Select Music at about 149 s;
- navigate.lua then presses right until the target id is highlighted (`DDRS_RIGHT_AT`, new in navigate.lua).

## Limits

| Limit | Value | Source |
|---|---|---|
| songs (ids) | 150 | stock count |
| records | 159 | stock count |
| mdb.bin | 11,264 bytes (0x2C00) | the gap after the loaded copy (0x801678b0..0x8016a4b0) |
| mp3_tab entries | 308 | stock + terminator |
| all.csq | 22,884 bytes | largest stock chart |
| flash files | 1,024 | the loader (FUN_8002a8dc) reads 8 sectors into RAM at 0x8010cb78 and counts up to 0x400 (`sltiu` at 0x8002a938; the second program copy at 0x150000 has the same loader); stock has 785, 3 per song, so about 79 more songs |

With 1,100 table entries (alias entries, test only) a stock build boots and opens Select Music,
but DEAD END, whose chart and background had fallen past the 1,024th entry, froze the game on
Select Step; at 1,024 it plays. `build` refuses a library over 1,024 files (docs/file-table.md,
"The older engines").

As for 5thMIX, the song cap is the stock count (swap, don't grow) until the loader's tables are traced.
