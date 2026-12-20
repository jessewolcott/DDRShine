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

The song cap is **42**, the stock count, so a library change can swap songs but not add to the list. The database and audio table have room for more (above), but the id table the game walks hasn't been traced. That trace is the next step, as it was for MAX2's `--songcap`.

New songs use LOVIN' YOU as their template and get flags 0x40018. The first try used CANDY, whose low flag byte includes the hidden bit 0x80, so the new song never appeared on the wheel.

## Verified (MAME, 2026-12-19)

| Build | Result | Evidence (`Source/agents/fivemix/`) |
|---|---|---|
| stock rebuild | 6G differs only in the checksum block (3,888 bytes, 0xfe0010..0xfeffff), and 6C is identical. It boots, installs and plays LOVIN' YOU | `b-max-stock/boot_sheet.png` |
| BYE BYE BABY BALLOON removed, KUNG FU FIGHTING added (StepMania import) | KUNG FU FIGHTING takes id 1, shows on the wheel, and plays with its own background and charts. The harness's mashed input failed the song, so the run ended at FAILED / GAME OVER, not the Result screen | `b-max-kung/boot_sheet.png`, `play.wav` |
| stock list + `--theme extreme` (109/112 textures) | EXTREME title, warning screen and green Select Music / Select Difficulty on the MAX engine; MIRACLE plays | `b-max-ext/boot_sheet.png` |
