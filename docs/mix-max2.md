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

Adding more than 3 songs means removing stock songs, unless the program is patched:
`build --mix max2 --songcap N` (120 <= N <= 179, `tools/patch/max2_idcap.py`) allows N songs.

## Going past 119 songs: `build --mix max2 --songcap N`

```
python tools/patch/max2_idcap.py layout --songs 160   # where everything goes
python tools/ddrshine.py build --mix max2 --songcap 160
python tools/patch/max2_idcap.py check IN/7G          # stock / ('patched', NID) / unknown
```

`--songcap N` gives NID = N + 1 id slots (song ids 1..N). The cap stops at **179**: the 19
Nonstop/Oni-only records move to ids N+1..N+19, which must stay below ROULETTE's 199. The mdb
buffer is not moved; at stock's average record size (134 B) its 27,648 bytes hold about 205
records, which is 179 + 19 + 4 system records, so the two limits meet. `mdb.validate` still
checks the real file size. The 179-song omnimix below has 205 records in a 26,942-byte mdb.bin.

**What the patch changes** (192 words, each asserted against its stock value; decompile
`Source/agents/max2plus/game_7g.c`, scratch scripts in `Source/agents/max2cap/`):

| What | Stock | Patched | Sites |
|---|---|---|---|
| song-id bounds | `slti/sltiu/addiu 0x78`, clamps `0x77` | NID, NID−1 | 43 in 25 functions: loader `0x8009f30c`, status setup FUN_8009f7a0, lookup FUN_8009f9b4, the wheel (FUN_8007b254 … FUN_80086a4c), status clears FUN_8001f8d8/FUN_80025c44, record searches FUN_800a04b8/FUN_800a0524, song list FUN_80067854 |
| id → record table | `0x801aa758`, 120 × u32 | `0x802d8000` | 4 lui/addiu pairs + the clear loop's end |
| per-id status bytes | `GAME+0x284f0` (`0x8010edc8`), 120 B | `0x802d8400`, 256 B (Nonstop ids write `status[id]` too; stock they spilled into the table at `0x8010ee40`) | 7 `lui 2` + 6 `ori`; one `lui` sits in the delay slot of FUN_8007b254's loop branch (`0x8007b9c8`) |
| song-select object | `0x80110aa0`, 0x2604 B | `W = 0x802d0000`, `lui a0,0x802d` at the 4 `parent+8` sites; memset size at `0x800860c4` | 5 |
| its per-id arrays | `+0x16` / `+0x106` (wheel lists, s16), `+0x49e` (s16), `+0x810` (u8), `+0x888` (12 B), `+0xe28` (48 B), `+0x2534` (u8), all 120 entries | past the old end, NID entries (the two lists NID+32: group headers 200+k and ROULETTE share them) | 62 immediates, the list copy's `−0xf0` distance and FUN_8007b254's 0xff fill (`+0x1f4`, 0x77) |
| song list (scene 0x17, FUN_80067854) | 120 pointers at `+0x10`, count at `+0x1f0`, memset 500 | count at `+0x10+4·(NID+1)` | 8 |
| mp3 table | `0x801b76f8`, 320 entries | `0x802d8800`, 640 entries | 19 lui + 22 addiu + the copy limit |
| flash file table (RAM copy) | `0x801393d0`, 16 KB: FUN_8002ab3c reads 8 sectors from onboard sector `0x1fc8` and counts up to `0x400` entries | `0x802e0000`, 32 KB: 16 sectors, up to `0x800` entries | 2 lui + 3 addiu/lw (the loader and the lookup FUN_8002a660), the sector count, the entry limit |

**The file table was the 155-song wall.** Each added song adds 5 flash files (`all.csq`, `_th`,
`_ta`, `_nm`, `_bk`) to stock's 829, so 155 songs make exactly 1,024 entries, all the stock
loader keeps. At 160 (1,049 entries) the 25 files whose hashes sort last are missing from the
RAM copy. One of them is `data/gpct/select/mslta_25.cmt`, which Select Music loads on its way in.
The lookup misses and returns flags `0xffffffff` with an uninitialised sector and size; the
reader (FUN_8002a8d4) takes them as an encrypted file, decrypts flash into its staging buffer at
`0x801213d0` and runs on through RAM. It overwrote everything up to past `0x801c7c68`, the sound
driver's handler pointer, and the next sound tick took a data bus error at `0x800ac470`; the CPU
then sat in the BIOS exception loop (`pc 0x9fc20190`) behind the "Go for it!" screen. Found with
MAME: a RAM dump (high-entropy data from `0x80121400` to `0x801cac00`, the BIOS's saved
registers), a debugger write watchpoint (writer `0x8002ea74` in the decrypt FUN_8002e980, called
from FUN_8002a8d4) and breakpoints on the loader (the last name looked up before the crash).
Scratch Lua: `Source/agents/max2cap/{pcprobe,wpprobe,bpprobe}.lua`.

The build now refuses a MAX2 library with more than 1,024 flash files without `--songcap`, and
more than 2,048 with it (2,048 entries end at onboard `0xFEC000`, below the checksum spare bytes
at `0xFEF000`). 179 songs use 1,144. `max2_idcap.py check` reports builds patched before this fix (185 words) as
`unknown`; rebuild them.
MAX, 5thMIX and 4thMIX PLUS have the same 8-sector, 1,024-entry loader; `build` refuses them over
1,024 files too ([file-table.md](file-table.md#the-older-engines-1024-entries-max2-max-5thmix-4thmix-plus)).

Not changed on purpose: the card's save-slot loops (FUN_800338d0, FUN_8003fb34: slots < 0x78),
the card score save's id check (FUN_800a4508: ids 1..119), coordinates (`0x80080088`,
`slti 0x79` at `0x80082558`, `0x800851d0`), frame counters and sound ids. Display values do
not move: ROULETTE 199, group header 200+k and the 0xff filler are all >= NID.

**How the sites were found.** Every `0x77/0x78` immediate in the id code was classified by
hand from the decompile. The object's array accesses come from a register trace from the
scene's three entry points (FUN_800860b4, FUN_80086a4c, FUN_80089304) through every callee
given the object: 46 functions; an access counts when its base register holds the object and
the immediate lands in a different array than the register's own offset. A RAM search found
no stored copy of the object's address. The free RAM (`0x802c572b..0x80300000`) has no static
references and stayed zero in 25 RAM dumps over attract, song select, gameplay and results.

**Library side** (`tools/disc/mdb.py`, `tools/library.py`): with `--songcap` on MAX2 the
wheel ids are 1..N, the Nonstop/Oni-only records are renumbered to N+1.. at build
(`mdb.renumber_extras`; courses name songs by code, not id), and save slots stay 0..119: songs
past them share save_index 0xffff like the Nonstop/Oni-only records, so their scores aren't
saved to the card. The mp3 check uses 640 entries.

**Verified in MAME:**

| Build | Result | Evidence (`Source/agents/max2cap/`) |
|---|---|---|
| omnimix, **179 songs** (116 stock + 63 `add-mix` songs from EuroMIX 2, 5thMIX and MAX; 1,144 flash files), `--songcap 179`, 2026-12-30 | `test --song-id 179`: Select Music opens at 128.8 s, IF YOU WERE HERE (**id 179**, the last song; the wheel wraps to ABSOLUTE after it) is highlighted at 139.5 s (`snap/play_0002.png`), plays to its stage end and the Result screen, then stage 2's Select Music, and plays again | `b179/mame_play.log`, `b179/snap/` |
| omnimix, 160 songs (the build that hung), `--songcap 179`, with the file-table fix | THE CUBE (**id 160**) highlighted at 139.5 s, played to the Result screen, stage 2 played | `b160f/mame_play.log`, `b160f/snap/` |
| omnimix, 160 songs, before the fix | reproduced the hang: scene 0xc at 128.4 s, highlighted id stays 0xffff, from 129 s the CPU is in the BIOS exception loop | `b160/probe.txt`, `b160/ram200.bin` |
| stock MAX2 rebuilt after the fix (no `--songcap`) | 7G differs in 3,625 bytes, 7C identical | `bstock/`, `buildstock.log` |
| 116 stock + 12 3rdMIX Korea songs (`add-mix`, 128 songs), `--songcap 160` | Song select opens; the wheel scrolls past the old cap through ids 117..128 (`play_0013.png`). GRADIUSIC CYBER (AMD G5 MIX), **id 128**, plays and reaches the Result screen at stage 1 (`play_0011.png`), stage 2 plays it again; the attract Oni rankings show afterwards | `b-cap128/snap/`, `b-cap128/mame_play.log` |
| stock songs only (116), `--songcap 160` | Song select opens at 128.8 s and YOZORA NO MUKO (id 116) is highlighted at 185.9 s, as in the unpatched build; it plays and the game returns to song select for stage 2 (`play_0014.png`) | `b-cap116/snap/`, `b-cap116/mame_play.log` |
| stock MAX2 rebuilt (no `--songcap`) | 7G differs in 3,625 bytes (checksum and padding), 7C identical | `b-stock2/` |
| stock EXTREME rebuilt | 8GP differs in 4,154 bytes, 8C identical (unchanged) | `b-extreme/` |

**Untested:** starting a Nonstop or Oni course with the patch (only the attract mode's Oni
ranking screens were seen), edit data, memory cards, the "group" wheel sort with more than
119 songs in one group, real hardware.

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
  - `--unlocks stock` and remasters are refused outside EXTREME; `--songcap` works on EXTREME
    (`idcap.py`) and MAX2 (`max2_idcap.py`) only;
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
  of up to ±6.7 ms per tempo point. `synctest.py` on MAX2 presses `single/basic` 15 ms after
  the audio (stock ABSOLUTE: all 142 steps MARVELOUS with `--marvelous`, docs/mods.md
  "Autoplay timing"); imported charts aren't measured yet.
- **Imported videos:** a song's own video needs free clip names in `7TH/`. Which MAX2 clips are
  unused (`songmovie.UNUSED_CLIPS` lists EXTREME's) hasn't been worked out.
- **Remaster:** `remaster.py` is EXTREME-only.
- **Songs from the shared export format:** `library add-mix --mix max2` works (12 3rdMIX Korea
  songs imported and played; it now takes the banner template from the profile). Their banners
  use EXTREME's thumbnail layout, which looks slightly off on MAX2's wheel.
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
