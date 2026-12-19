# DDRMAX2 7thMIX: building it like EXTREME

The builder can target an older mix as well as EXTREME. MAX2 is the first one. It comes from
the SuperDisc DVD (`Source/clarity-with-stage2-dvd.iso`, flash images `IN/7G` and `IN/7C`,
CD data in `7TH/`).

```
python tools/ddrshine.py extract --mix max2                 # -> Source/workspace-max2
python tools/ddrshine.py library remove teng --mix max2
python tools/ddrshine.py library add "<StepMania song folder>" --mix max2
python tools/ddrshine.py build --mix max2                   # -> Source/build-max2 (whole DVD + CHD)
python tools/ddrshine.py test --mix max2 --song kung        # MAME: install MAX2, select and play
python tools/theme.py export DIR --workspace Source/workspace-max2   # 130 UI textures
python tools/ddrshine.py build --mix max2 --theme DIR
```

`--mix` only chooses the default folders. A workspace records its mix in `manifest.json`, and
`build` and `test` read the mix from the workspace or the build. Everything the builder needs to
know about a mix lives in one profile in `tools/mixes/mixprofile.py`.

## What MAME showed

Every run used the `ddrshine` machine with the whole DVD as a CHD. `tools/mame/lua/install.lua`
picks MAX2 in the SuperDisc menu, and then the game boots from flash. Evidence is under
`Source/agents/mixbuilder/` (git-ignored):

| Build | What happened | Evidence |
|---|---|---|
| stock DVD | MAX2 installs and boots to attract mode with the demo | `stockmax2/sheet.png` |
| stock MAX2 rebuilt by `build` | 7G differs only in `boot/checksum.dat` and its padding in the last onboard block (3,625 bytes); 7C is identical. `test --song dead` opened song select at 128.8 s, found DEAD END (id 22), played it to the Result screen, and went on to stage 2 | `build-max2-stock/late_sheet.png`, `mame_play.log` |
| `.59` removed, KUNG FU FIGHTING added (StepMania import) | KUNG FU FIGHTING took id 1 and save slot 78 from `.59`. It shows on the wheel with its own banner, plays, and reaches the Result screen. The recording matches its own track (correlation 0.99) | `build-max2-kung/late_sheet.png`, `play.wav` |
| the same plus a theme edit (`gpct/select/selob_25` inverted) | the Select Music header is drawn inverted (light bar where stock is dark), and KUNG FU FIGHTING shows its own background on "READY" | `build-max2-final/select_sheet.png` |

## The SuperDisc installer

The DVD's menu order: 3rdMIX Ver.KOREA2, 3rdMIX PLUS, 4thMIX PLUS, 5thMIX, MAX, MAX 2,
EXTREME, EXTREME PRO, DS EuroMIX, DS EuroMIX 2, DS feat. Disney's Rave (`IN/DR`),
DS feat. Dreams Come True (`IN/DCT`), DDR SOLO 2000.

- The cursor starts on the first entry, and menu-right (P1 Button 2) moves it **up**, wrapping
  round. MAX2 is therefore 8 presses away (`DDRS_MIX_PRESSES=8`).
- On the CD, EXTREME PRO is 1 press away.
- Installing MAX2 takes about 75 s of emulated time; the boot after it takes about 110 s.

## Data: same as EXTREME except where listed

| | EXTREME | MAX2 |
|---|---|---|
| program | 8GP `0x80000`, loads at `0x80010000` | 7G `0x80000`, loads at `0x80010000` (size `0xd5800`) |
| flash file table, names, LZ | same | same |
| flash-file XOR key | 153 (`"EXTREME"`) | **67** |
| `boot/checksum.dat` | header `C1`, 0x80 onboard / **0xe0** card blocks | 0x80 / **0x80** card blocks (`checksum.card_blocks` reads the header) |
| per-song files | `all.csq`, `_th.tim` 256×80, `_ta.tim` 128×40, `_nm.tim` 192×32, `_bk.cmt` 320×240 | the same five files, same sizes, formats and flags |
| `mdb.bin` record | 128 bytes, radar 5 × 2 styles × **4** slots, titles at +0x78 | **108** bytes, radar 5 × 2 × **3** slots (no Challenge), titles at **+0x64** |
| ratings | nibbles basic, difficult, expert, challenge | basic, difficult, expert |
| flags +0x24 | every song has `0x0c` | every song has `0x18`; the series bits are `0x40000` / `0x80000` / `0x100000`. Meanings not mapped; new songs copy the template's low byte |
| chart `all.csq` | tick rate **150**; Beginner, Basic, Difficult, Expert, Challenge | tick rate **75**; Basic, Difficult, Expert in both styles, then two **empty** code-6 charts (`0x0614`, `0x0618`). Some songs also carry couple (`0x16`) and battle (`0x24`) charts |
| mp3 table | `mp3_tab.bin`, same 24-byte entries, same `S`/`M` + `audio_key(code)` names | same; 258 entries; files in **`7TH/D/`** |
| movies | `MOV/*.SBS` | **`7TH/*.SBS`** (same names, `JA…`) |
| UI textures | `rembind.bin`, 151 | `rembind.bin`, **130**, same names (`gpct/select/selob_25`, …) and the same TIM format; `theme.py` works unchanged |

The MAX2 `mdb.bin` stores some titles twice in its string table. `Mdb.build()` writes each
string once, so a rebuilt file has different string offsets that point at the same text. The
build only rewrites `mdb.bin` when the library changes, so a stock rebuild keeps the original.

## Limits (program `7G`, from MAME RAM dumps and the loader at `0x8009f198`)

| | EXTREME | MAX2 | Source |
|---|---|---|---|
| mdb buffer | `0x801b2f58`, 51,200 B | `0x801a3b28`; next data at `0x801aa728`: **27,648 B** (stock file 18,588) | RAM dump (observed), size inferred |
| records counted | 400 | **256** (`slti …,0x100` at `0x8009f1f0`) | code |
| id → record table | `0x801bf788`, 249 entries | **`0x801aa758`, 120 entries**: the loader only indexes ids `< 0x78` (`sltiu` at `0x8009f30c`) | code |
| wheel song ids | 1..248 | **1..119**. Stock uses 116 (1..116), so **3 are free**. Ids 120..138 are the 19 Nonstop/Oni-only versions (`afro3` … `wild3`): no wheel entry, save slot 0xffff, chart only | data + code |
| mp3 table | 500 entries | **320** (`slti …,0x140` at `0x800a64c0`); stock 258 | code |
| table in RAM | `0x801cc948` | `0x801b76f8` | RAM dump |
| largest stock chart | 22,212 B | 20,416 B (`dead`); the builder refuses a new chart larger than this until the chart buffer is measured | data |

Adding more than 3 songs means removing stock songs. Going past 119 would need an id patch like
EXTREME's `idcap`: the 120-entry table and every `0x78` compare would have to grow.

## Going past 119 songs: what a patch needs (not built yet)

Mapped on 2026-12-19 for a `max2_idcap` patch like EXTREME's `idcap` (docs/song-cap.md). The patch
itself isn't written: it's about the size of EXTREME's (322 words), which needs its own stream.

**Decompile.** `IN/7G` bytes `0x80800`.. (`t_size 0xd5800`) with `tools/ghidra`, pc0
`0x80017aa8`: 1,966 functions (`Source/agents/max2plus/game_7g.c`, git-ignored).

**What bounds the song ids (observed):**

| What | Where | Size |
|---|---|---|
| id limit | `sltiu …,0x78` in the loader (`0x8009f30c`) and about 70 other `slti/sltiu 0x78` sites; clamps `addiu 0x77` | ids 1..119 |
| id → record table | `0x801aa758`, 120 × u32; directly followed by the radar max/min arrays at `0x801aa938`/`0x801aa958` | 120 |
| mdb buffer | `0x801a3b28`..`0x801aa728` (27,648 B); record count at `0x801aa748`, capped at 256 | about 205 records at stock's average of 134 bytes each (18,588 B for 139 records), so about 185 wheel songs plus the 19 Nonstop/Oni-only ones |
| song-select object | `0x80110aa0` (state words at `0x80110a90`); wheel lists at `+0x16` and `+0x106`, s16 × 120 each (0xf0 apart, seen in a song-select RAM dump) | 120 |
| wheel specials | ROULETTE shows as 199; 55 `slti/sltiu/addiu 0xc7/0xc8` sites in 25 functions | ids must stay below 199 |
| Nonstop/Oni-only records | ids 120..138 (19 songs, save slot 0xffff) | must move above the new cap |

`tools/patch/max2_idscan.py` lists every candidate site by function: 0x77–0x7b give 175
immediates in 69 functions, many of which are screen coordinates or struct offsets rather than
ids, so each needs classifying.

**A workable target** is ids 1..0xa0 or so, below the 199 specials and still one byte, so no
id has to widen to 16 bits (EXTREME's patch had to, past 248). The steps:

1. raise every id-bound compare from 0x78 to the new cap N (and the 0x77 clamps to N−1);
2. move the id → record table and the radar arrays to free RAM, sized N;
3. grow or move the song-select object's two s16 lists (and any other per-id arrays the
   classification finds), the way `idcap` moved EXTREME's object to `0x80230000`;
4. move the mdb buffer if the library outgrows 27,648 bytes;
5. renumber the 19 Nonstop/Oni-only records to ids above N. Courses name songs by code, not id
   (`tools/mixes/courses.py`), so they keep working;
6. survey free RAM in MAME (as `Source/agents/songcap/survey.lua` did for EXTREME); MAX2's map
   is different;
7. check save slots: stock uses 0..115 plus 0xffff; card and edit data limits not mapped.

## Marvelous and modifiers

See docs/mods.md. In short: MAX2 has no Marvelous judgment at all (no graphic, no results row,
no code path), so it can't be switched on the way EXTREME PRO does it for EXTREME. MAX2's courses
use only x1.5, REVERSE and DARK, all of which its options menu already offers; BRAKE, WAVE and
x0.5 are EXTREME additions that MAX2's engine doesn't implement (its boost is one bit).

## RAM variables (for `navigate.lua`)

| | EXTREME | MAX2 |
|---|---|---|
| highlighted song id | `0x800ebf44` (u32) | **`0x800e68f6` (u16)**. It reads `0xffff` until song select opens; ROULETTE is 199 |
| game state | `0x8011a2a0` top, `a4` mode, `a8` sequence, `ac` sub-screen | **`0x80110a90` top, `a94` mode, `a98` sequence, `a9c` sub-screen**: the same four-word machine, `0x9810` lower |

Observed values (stock run, one snapshot per screen):

| Screen | top | mode | sequence | sub-screen |
|---|---|---|---|---|
| attract (logos, title) | 3 | 1 | 2–3 | 1 |
| caution | 3 | 2 | 0 | 1 |
| Select Style | 3 | 2 | 1 | 0 |
| Select Difficulty (Light / Standard / Heavy) | 3 | 2 | 1 | 1 |
| "Go for it!" | 3 | 2 | 1 | 2 |
| Select Music, then "1st Stage" | 3 | 2 | 1 | 3 |
| gameplay | 3 | 2 | 4 → 5 | 7 |

`navigate.lua` gains `DDRS_SELECTED_ADDR` and `DDRS_SELECTED_BITS`, and `DDRS_WAIT_SELECT=1`:
it presses Start until the highlighted-song variable leaves 0xffff, then scrolls. That replaces
fixed timings, which differ between mixes: MAX2 reaches song select about 12 s sooner than
EXTREME. On MAX2, menu-right moves the wheel up.

## Menu flow

The same screens as EXTREME, in the same state machine:

1. attract;
2. coin and Start;
3. caution;
4. Select Style;
5. Select Difficulty (three cards; Start confirms, menu-right does nothing);
6. "Go for it!";
7. Select Music (wheel with ROULETTE; the Edit Data hint);
8. "1st Stage";
9. play;
10. Result;
11. back to Select Music for stage 2.

What is not mapped yet:

- the enter/update/exit function tables (the top-level loop references `0x80110a90` at
  `0x8001c544`/`0x8001c610`/`0x8001c62c`);
- Nonstop and Oni;
- the timers.

## Unlocks: not mapped

- Records carry an unlock stage at +0x18, with 16 distinct values from 0 to 27. Where the
  program keeps the unlock mask is unknown.
- One candidate (`0x800e2f94`) turned out to be a cached record pointer.
- The SuperDisc's MAX2 program may or may not open everything. Songs with an unlock stage did
  appear on the wheel in the runs; whether every one is selectable wasn't checked.

## Builder changes

- `tools/mixes/mixprofile.py`:
  - one profile per mix: images, key, record layout, tick rate, chart slots, CD folders,
    installer presses, limits, MAME navigation;
  - `activate()` sets the module-level settings;
  - `adapt_chart()` turns an EXTREME-format chart into the mix's form.
- `ddrfs.crypt` uses `DEFAULT_KEY` (153).
- `mdb.set_layout()`: record size, radar slots, rating slots, stock limits, and ids outside the
  wheel.
- `csq` keeps unknown styles and difficulties (couple, battle, `0x10`) and writes them back
  unchanged. All 135 MAX2 and 241 EXTREME charts round-trip byte for byte.
- `checksum` reads the card block count from the header.
- `ddrshine.py`:
  - `--mix` on every command;
  - image names, audio and movie folders come from the profile;
  - `--songcap`, `--unlocks stock` and remasters are refused outside EXTREME;
  - `test` passes the installer presses and the navigation settings.
- `library.py`:
  - the template song, flags, rating and radar slots and the mp3 cap come from the profile;
  - added charts are converted with `adapt_chart` and size-checked;
  - Clarity's record-141 patch applies only to EXTREME;
  - an imported song's own video is skipped on MAX2: it keeps the template's movies, and the
    report says so.
- `appdata.py` (the local app) reads the workspace's mix.

**EXTREME unchanged:**

- A stock EXTREME build gives the usual 4,154 bytes (checksum and padding) in 8GP and an
  identical 8C.
- With a library change (remove `teng`, add `kung`), the old and new code produce the same plan:
  `mdb.bin`, `mp3_tab.bin`, the added files, the DAT files and the record-141 patch.

## Known gaps

- **Chart timing:** imported charts are timed at 150 ticks/s and rounded to MAX2's 75, an error
  of up to ±6.7 ms per tempo point. Sync wasn't measured with `synctest.py` on MAX2: its
  Beginner-based autoplay needs a chart MAX2 doesn't have.
- **Imported videos:** a song's own video needs free clip names in `7TH/`. Which MAX2 clips are
  unused (`songmovie.UNUSED_CLIPS` lists EXTREME's) hasn't been worked out.
- **Remaster:** `remaster.py` is EXTREME-only.
- **Songs from the shared export format:** `library add-mix` (NEWMIX stream, `docs/mix-export.md`)
  writes EXTREME-format charts. On MAX2 they go through the same `adapt_chart` at build, so they
  should work once that importer is merged; not tried.
- **Preload cache:** the check uses EXTREME's measured budget. MAX2 runs on the same I/O board,
  and its stock previews fit.
- Locked songs, Nonstop/Oni with a changed song list, and real hardware are untested.

## 5thMIX and 4thMIX PLUS: what it would take

Checked on the DVD:

| | 5thMIX (`5G`/`5C`) | 4thMIX PLUS (`4PG`/`4PC`) |
|---|---|---|
| flash filesystem | same table, LZ; key 58 | same; `mdb.bin` not encrypted |
| program | **`0x60000`** (not `0x80000`), loads at `0x80010000` | `0x60000` and a second copy at `0x150000` |
| `mdb.bin` record | **48 bytes**: code, kind, id, ratings, BPM; **no title strings, no radar** | **44 bytes**, similar |
| per-song files | only `all.csq` and `_bk.cmt`; **no `_th`/`_ta`/`_nm` banners**, so the banners and titles are stored somewhere else (an atlas or a shared file; not found yet) | the same |
| charts | 75 ticks; single, couple, double, battle | the same |
| checksum header | `C1`, 0x80 / 0x80 | the same |
| mp3 table | 251 entries, same format | 307 entries |

A profile for either needs:

1. a record parser for the short layout (a new `set_layout` mode, not just new numbers);
2. finding where song banners and titles live, which is the main unknown;
3. the program offset in the profile, for anything that patches code;
4. the same RAM search for the highlighted song and the screen state, and the same loader scan
   for the limits;
5. `adapt_chart` that keeps couple charts if the mix needs them.

The installer presses are 10 for 5thMIX and 11 for 4thMIX PLUS.
