# DDRMAX 6thMIX engine (`--mix max`)

```
python tools/ddrshine.py extract --mix max --workspace WS
python tools/ddrshine.py library --workspace WS remove byeb
python tools/ddrshine.py library --workspace WS add "PATH/TO/StepMania song"
python tools/ddrshine.py build --mix max --workspace WS --out OUT [--theme extreme]
python tools/ddrshine.py test  --mix max --out OUT --song kung
```

## Data

| Item | Value |
|---|---|
| Flash images | `IN/6G` (onboard), `IN/6C` (PC card); file key 58 |
| SuperDisc installer | 9 menu-right presses from the first entry (`menu_presses`) |
| Audio / movies | `6TH/D`, `6TH/*.SBS` |
| Per-song files | the same as EXTREME: `data/mdb/<c>/all.csq`, `<c>_th.tim`, `<c>_ta.tim`, `<c>_nm.tim`, `<c>_bk.cmt` |
| Charts | 75 Hz tempo base (as on MAX2); single and double in basic, difficult and expert (chunk ids 276/280, 532/536, 788/792) |
| mdb.bin | 49 records of 100 bytes: 42 songs (kind 5, ids 1..42) and 7 others (`inst`, `name`, `scal`, `sele`, `stae`, `staf`, `titl`) |

### The 100-byte record (`mdb.SHORT_LAYOUTS[100]`)

| Offset | Field |
|---|---|
| 0x00 | code (6 bytes) |
| 0x06 / 0x07 | kind / icon |
| 0x08 | id |
| 0x0a | unk_0a |
| 0x0c / 0x0e | mp3 full / preview (filled at load) |
| 0x10 / 0x12 | bpm min / max |
| 0x14 | series_id |
| 0x16 | save_index |
| 0x18 | unlock_stage |
| 0x1c | flags. All stock songs have 0x40000 and 0x18. 0x80 marks the hidden songs (CANDY, MAX 300, true... Trance Sunrise Mix) |
| 0x20 | groove radar: 5 values × 2 styles × 3 difficulties, u16, `0x20 + 12·k + 6·style + 2·difficulty` |
| 0x5c / 0x60 | title / alternate title (string pointers) |

MAX has **no foot ratings**: the game shows only the groove radar, which the library computes from the chart. A stock rebuild of `mdb.bin` round-trips byte for byte.

## RAM (measured in MAME)

| Address | Meaning |
|---|---|
| 0x800d4754 (u16) | id of the highlighted song on the wheel (`nav.DDRS_SELECTED_ADDR`) |
| 0x801950e8 | `mdb.bin` as loaded. The next data starts at 0x8019b4e8, so 25,600 bytes are free for it (`max_file_size` 0x6400) |
| 0x801ac4c8 | `mp3_tab.bin` as loaded: 7,680 bytes, room for 320 entries (stock 92) |

## Limits

The song cap is **119** with no program patch. MAX's program is MAX2's ancestor and already sizes
its song-id code for 120 ids: 31 `slti/sltiu 0x78`/`0x79` bounds (`max2_idscan.py`'s inventory on
`IN/6G`), the same pattern MAX2's stock cap of 119 comes from. Stock MAX simply ships 42 songs.
The profile therefore allows ids 1..119, save slots 0..119 (the card loops at `0x80070e88..` and
`0x80072024..` bound at 0x78 like MAX2's) and up to 255 records (mdb room 25,600 B / 100 B).
Going past 119 would need a MAX2-style idcap patch, which hasn't been done.

Other limits: `mp3_tab` holds 320 entries (two per song plus stock's extras, so about 140 songs);
the PC card had 13.1 MB free after 18 added songs at about 70 KB each.

**Flash file table: 1,024 entries.** The loader (FUN_8002d894) reads 8 sectors into a 16 KB RAM copy at
`0x8012c248` and counts at most `0x400` entries (`sltiu` at `0x8002d8f8`), like MAX2's stock program.
Stock MAX has 348 flash files and each added song adds 5, so the table holds 135 added songs (177
in all); the song cap of 119 (77 added, 733 files) binds first. `build` refuses a MAX library over
1,024 files. In MAME, a stock build given 1,100 entries (alias entries, test only) stopped on
"NOW LOADING...(48)" at boot; the same build at 1,024 played. A MAX song-cap patch past 177 songs
would need MAX2's table move too (docs/file-table.md, "The older engines").

Verified in MAME (`Source/agents/maxcap/b60/boot_sheet.png`): 42 stock + 18 MAX2 songs (ids 43..60). The wheel shows them in order (BRILLIANT 2U, BROKEN MY HEART, BURNIN' THE FLOOR …); BROKEN MY HEART, **id 58**, loads its title card and plays (the harness's inputs fail it, so the run ends at GAME OVER, not a Result screen). Untested: card saves for save slots 43+, more than 60 songs, real hardware.

New songs use LOVIN' YOU as their template and get flags 0x40018. The first try used CANDY, whose low flag byte includes the hidden bit 0x80, so the new song never appeared on the wheel.

## Attract demo

The attract demo plays one of seven songs picked at random from a pointer table at `0x80010b58`
(roov, nori, then, wwwb, twil, byeb, witc; `FUN_800258ac`, `rand() % 7`, scene `0x800d9758` = `0x25`).
A demo pick whose song the library removed is a NULL song: the screen stays black with FREE PLAY.
The build writes a kept song over each removed code (`library.DEMO_TABLES`), repeating kept songs when
there are fewer of them than removed slots; `ddrmax300` (MAX 300 only) points all seven at `maxx`.

## Verified (MAME, 2026-12-19)

| Build | Result | Evidence (`Source/agents/fivemix/`) |
|---|---|---|
| stock rebuild | 6G differs only in the checksum block (3,888 bytes, 0xfe0010..0xfeffff), and 6C is identical. It boots, installs and plays LOVIN' YOU | `b-max-stock/boot_sheet.png` |
| BYE BYE BABY BALLOON removed, KUNG FU FIGHTING added (StepMania import) | KUNG FU FIGHTING takes id 1, shows on the wheel, and plays with its own background and charts. The harness's mashed input failed the song, so the run ended at FAILED / GAME OVER, not the Result screen | `b-max-kung/boot_sheet.png`, `play.wav` |
| stock list + `--theme extreme` (109/112 textures) | EXTREME title, warning screen and green Select Music / Select Difficulty on the MAX engine; MIRACLE plays | `b-max-ext/boot_sheet.png` |
