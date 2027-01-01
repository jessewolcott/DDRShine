# DDR 5thMIX builder

```
python tools/ddrshine.py extract --mix 5th                 # SuperDisc DVD -> Source/workspace-5th
python tools/ddrshine.py library remove teng               # (any library change; same commands as EXTREME)
python tools/ddrshine.py library add "<StepMania folder>"
python tools/ddrshine.py build --mix 5th                   # -> Source/build-5th (5G, 5C, ddrshine.chd)
python tools/ddrshine.py test --mix 5th --song kung        # MAME: install 5thMIX, select and play
python tools/synctest.py --build Source/build-5th --song kung --chart single/basic
```

The profile is `5th` in `tools/mixes/mixprofile.py`. The SuperDisc installs it with ten menu presses
(`menu_presses`).

## What is verified

Evidence is under `Source/agents/oldbuilders/` (not in git).

| Test | Result | Evidence |
|---|---|---|
| Extract | 703 files, 122 songs, 251 audio files; mdb.bin round-trips byte for byte | `ws-5th/` |
| Stock rebuild | 5C identical; 5G differs only in the checksum block (3,890 bytes, 0xFE0010..0xFEFFFF) | `b-5th-stock/` |
| Stock rebuild in MAME | installs, boots, Select Music opens at 126.8 s, DEAD END selected and played (arrow mashing, so the stage fails and the game goes to GAME OVER) | `b-5th-stock/small_sheet.png`, `mame_play.log` |
| `.59` removed, KUNG FU FIGHTING added (StepMania import) | it takes id 1, shows on the wheel with its own banner and name strip, and autoplays (`synctest.py`) all PERFECT. The stage is CLEARED and reaches the Result screen with AA. The audio residual is 0 ms (calibrated start 3.820 s after highlight) | `b-5th-kung/late_sheet.png`, `synctest_kung.json`, `play.wav` |

## Data

| What | Where | Notes |
|---|---|---|
| Flash images | `IN/5G` (16 MB onboard), `IN/5C` (32 MB card) on the DVD | file table at 0xFE4000 like EXTREME; files with flag bits 0x5800 are XORed with key 58 |
| Program | onboard 0x60000 (header) / 0x60800 (code), loads at 0x80010000 | EXTREME's sits at 0x80000 |
| Song database | `data/mdb/mdb.bin`, 129 records of 48 bytes, 122 songs | `mdb.SHORT_LAYOUTS[48]`; round-trips byte for byte |
| Charts | `data/mdb/<code>/all.csq` (LZ) | same CSQ format as EXTREME, 75 ticks/s; no beginner or challenge |
| Title banner | `<code>_ta.cmt`, 128x40 8bpp TIM (LZ) | the small banner top left of Select Music |
| Name strip | `<code>_nm.cmt`, 192x32 4bpp TIM (LZ) | the title in the song list |
| Background | `<code>_bk.cmt`, 320x240 8bpp TIM (LZ) | |
| Audio | CD folder `5TH/`, `M*`/`S*`/`E*.DAT`; `data/mp3/mp3_tab.bin` (251 entries + terminator) | EXTREME's cipher (k573mp3) with the keys in mp3_tab |
| Movies | none on the disc | the dancers are 3D characters; added songs get no movie |

### Record (48 bytes)

| Offset | Field |
|---|---|
| 0x00 | code, 4 ASCII + 2 zero bytes |
| 0x06 | kind (u8), 0x07 icon (u8) |
| 0x08 | song id (u16), 0x0e always 0x63 |
| 0x10 | single ratings, 0x14 double ratings: one nibble each for basic / difficult / expert |
| 0x18 | flags (u32), 0x1c unknown (0, 1 or 6) |
| 0x20 / 0x22 | BPM min / max |
| 0x24 | series, 0x26 save slot |
| 0x28 / 0x2c | title / alternate title: offsets into the string table that follows the records |

Flag `0x1000` marks a **long version**, which costs two stages outside event mode (stage check at
`0x800242f4`). The wheel lists it, marked "LONG VERSION", only when exactly two stages remain
(`0x8009ad74`): from stage 2 with 3 stages per credit, never on the final stage. Four stock songs carry it:
HOT LIMIT (`hotl`), B4U glorious style (`lbfo`), DYNAMITE RAVE(Long ver.) (`ldyn`) and OOPS!... I DID
IT AGAIN(Fired Up Mix) (`oops`), flags `0x3018` against the usual `0x2018`. The export writes
`"long": true` for them, and an import sets the target's own bit: EXTREME `0x10`, MAX2 and MAX `0x20`.
4thMIX PLUS has no such bit, so there they cost one stage. Table and addresses: docs/mdb.md "Long versions".

MAME check (2026-12-20), `ldyn` imported into each engine:

| Engine | Long song costs 2 stages? | Where it is listed |
|---|---|---|
| 5thMIX (stock) | yes: stages used 0 to 2, stage shows FINAL | only with exactly two stages left |
| MAX | yes, same as 5thMIX | same as 5thMIX (MAX has the same filter) |
| MAX2 | yes: stage 2 of 3, used 1 to 3, "Final Stage" | every stage; on the final stage it costs 1 |
| EXTREME | yes: stage 2 of 3, used 1 to 3, Select Music and stage show Final | every stage; on the final stage it costs 1 |
| 4thMIX PLUS | no (static: no flag test), costs 1 | every stage |

The 5thMIX long charts are too big for MAX's chart limit, so `library` refuses them there for now
(docs/mdb.md). Pictures: `images/longver-5th.png`, `images/longver-max.png`, `images/longver-max2.png`,
`images/longver-extreme.png`.

![5thMIX: ldyn on stage 1 of 2 (FINAL) and its stage; below, every song flagged long with 3 stages (empty wheel) and a stock 3-stage credit](images/longver-5th.png)

No radar values (`radar_slots` 0), so `mdb.FIELDS` comes from `SHORT_LAYOUTS` and every byte the
builder doesn't set is kept from the record it copies (`Record.raw`, the template song's record for
added songs).

### Charts

83 songs hold single, couple and double per difficulty plus a battle chart; 39 hold single and double only.
The importer writes single and double (`couple_battle` is off for 5thMIX). The largest stock all.csq is
25,860 bytes (`max_chart_size`).

### Broken stock banners

`iwas_ta.cmt` and `seve_ta.cmt` don't decompress with `konami_lz` (it runs off the end). extract keeps
their raw bytes and marks them not editable; the game shows them, so the decoder misses a case.
build writes them back unchanged.

## Menu flow

Title -> style -> character -> Select Music. Select Music is one song wheel in title order. There are no
categories or sort options, so an added song simply joins the wheel in its id's place.

| RAM (u16) | Meaning |
|---|---|
| 0x800d8ca0 | highlighted song id; 0xffff outside Select Music (`DDRS_SELECTED_ADDR`) |
| 0x80185de0 | `mdb.bin` as loaded (9,288 bytes); zeros follow up to 0x80188d80 |
| 0x80188db4 | id -> record pointer table (122 entries) |

With coin at 110 s and START every 3 s, Select Music opens at about 127 s with Remember You (97)
highlighted; navigate.lua then presses right until the target id is highlighted.

## Limits

| Limit | Value | Source |
|---|---|---|
| songs (ids) | 122 | stock count; `max_song_id` |
| records | 129 | stock count; `max_records` |
| mdb.bin | 12,192 bytes (0x2FA0) | the gap after the loaded copy before the next data (0x80185de0..0x80188d80) |
| mp3_tab entries | 252 | stock + terminator |
| all.csq | 25,860 bytes | largest stock chart |
| flash files | 1,024 | the loader (FUN_80029df8) reads 8 sectors into RAM at 0x8011c4c0 and counts up to 0x400 (`sltiu` at 0x80029e5c); stock has 703, 4 per song, so about 80 more songs |

With 1,100 table entries (alias entries, test only) a stock build stays on a white screen from
boot; at 1,024 it plays. The song cap binds first today; `build` refuses a library over 1,024 files
(docs/file-table.md, "The older engines").

The song cap is the stock count: a library change can swap songs (remove one, add one) but not grow the
list. The id table at 0x80188db4 has room after its 122 entries, but nothing has shown how far the game
walks it, so growing the list needs the loader traced first (as for MAX2: `docs/mix-max2.md`).

## Preload

5thMIX's own disc already exceeds the I/O-board preload budget measured on EXTREME (its previews don't all
fit). build compares a library build with its stock disc and refuses only a build that preloads less than
stock.

## Long versions: known limitations

> **Known limitations (won't fix):** 4thMIX PLUS has no long flag (cost 1). EXTREME and MAX2 have no two-stages-left wheel filter, so a long song picked on the final stage costs only the one stage left. MAX can't import the four long versions: their charts exceed MAX's 15,532-byte chart limit. Event mode (cost 1) is from the code only.
