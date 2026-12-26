# Music database (`data/mdb/mdb.bin`)

The music database lists every song with its ratings, groove radar, BPM, flags and titles.
`tools/disc/mdb.py` reads and writes it, adds and removes songs, and checks the program's
limits. The shipped file round-trips byte-identically (`python tools/disc/mdb.py test`).

The file is encrypted and LZ-compressed on flash (see `disc-map.md`). Everything below is about
the decoded file (38,747 bytes). The game program is the 8GP PS-X EXE, loaded at `0x80010000`.
Function names are from `Source/work/game_8gp.c`.

Confidence labels:
- **observed:** read directly in the code or the data.
- **derived:** follows from statistics over all 241 songs, or from the charts.
- **inferred:** a likely reading that hasn't been checked in the running game.

## Loading (`FUN_800a78cc`)

- The file is loaded whole to `0x801b2f58` (observed). The next variable in memory, the
  `data/mdb/` path prefix, starts at `0x801bf758`, so the file must stay at or under
  **51,200 bytes** (`0xC800`) (inferred from the memory layout).
- The record count is the number of 128-byte records before the first record whose first byte
  is 0. Counting stops after 400 records (observed).
- The string table starts right after that all-zero terminator record, at `(count+1)·128`
  (observed: the title offsets are rebased to `0x801b2fd8 + count·0x80`). **There's no fixed
  250-slot table.** The 32,000 figure is just 249 records plus the terminator.
- Records with kind (`+6`) = 5 and id (`+8`) < 249 go into an id→record pointer table at
  `0x801bf788` (249 entries) (observed). Almost every song list loops over ids 0..248 of this
  table. The song id is the handle the game uses everywhere.
- For each record, the loader works out the song's audio (see "Audio link" below) and fills
  `+0x0c` and `+0x0e` (observed).
- It also works out the minimum and maximum of every radar value over all songs (Basic,
  Difficult and Expert only), stored at `0x801bfb78`/`0x801bfb98` (observed).

## Record layout (128 bytes, little-endian)

| Off | Size | Field (`mdb.py` name) | Meaning | Evidence |
|---|---|---|---|---|
| 0x00 | 6 | `code` | Song code: 4 characters plus an optional digit (`afro3`), NUL-padded. It names `data/mdb/<code>/…` and the audio key. Lookups compare 4 characters plus the 5th only if it's a digit (`FUN_800a8974`). | observed |
| 0x06 | u8 | `kind` | 5 = song. 6 = skipped by the song wheel and random lists (no stock record uses it). 0/2/3/4 = system BGM records, found by (kind, id) with `FUN_800a88f8`: `scal`(0,0), `sele`(2,0), `selc`(2,1), `inst`(3,0), `staf`(4,0), `stae`(4,1), `rank`(4,2), `name`(4,3). | observed |
| 0x07 | u8 | `icon` | Index into a 5-column atlas of 64×40 cells (x=`icon%5·64`, y=`icon/5·40`), drawn spinning on the song wheel (`FUN_800890c0`). Values 26–29 are licensed songs: random picks filter on `icon-26 < 4` (`FUN_800a8008`). 1–21 group the songs by origin. | observed (use) / inferred (meaning) |
| 0x08 | u16 | `id` | Song id, 1..241 in stock, max 248 | observed |
| 0x0a | s16 | `unk_0a` | **Order within the "new" sort** (the stock opening sort of Select Music): read only by the sort-key code at `0x8007f1e0`, for songs with flag 0x100. A higher value puts the song earlier in its group. Range 40–180 in stock; the 140–180 values sit on NONSTOP-cut songs, which lack 0x100, so the game never reads them. See "The new-sort order" below. | observed (code and MAME) |
| 0x0c | u16 | `mp3_full` | mp3_tab index of the full track. 0 in the file, filled at load. | observed |
| 0x0e | u16 | `mp3_preview` | mp3_tab index of the preview. 0 in the file, filled at load. | observed |
| 0x10 | u16 | `bpm_min` | Displayed BPM low. Capped at 999; (999,999) shows "???" (`FUN_80081750`). | observed |
| 0x12 | u16 | `bpm_max` | Displayed BPM high | observed |
| 0x14 | u16 | `series_id` | Konami's song number across all DDR mixes (1stMIX songs are 7–29, EXTREME songs are about 470+). Unique. Written into and matched against memory-card save structures (`FUN_800acf8c`, `FUN_800a94f4`). Keep it stable for existing songs. | observed (use) / derived (meaning) |
| 0x16 | u16 | `save_index` | Unique 0..240. It's the slot for card scores and edit data: `(save_index·4 + n)·2` → a 0x800-byte block (`FUN_800ab3a0`, `FUN_800ab2ec`, edit screens). Must be < 249. | observed |
| 0x18 | u16 | `unlock_stage` | 0 = always available. *n* = locked until bit *n*−1 of the unlock mask is set (`FUN_800a90ac`). 11 stock songs use stages 7–30. | observed |
| 0x1a | u16 | `pad_1a` | Always 0 | observed |
| 0x1c | u32 | `rating_single` | Foot ratings, one nibble each: bits 0–3 Basic, 4–7 Difficult, 8–11 Expert, 12–15 Challenge. 0 = no chart. 10 (`0xA`) is used by The legend of MAX and RANDOM. Beginner has no field and always rates 1 (`FUN_800a8cf4` returns 10 = 1 foot × 10). | observed |
| 0x20 | u32 | `rating_double` | Same for Double | observed |
| 0x24 | u32 | `flags` | See below | observed |
| 0x28 | 5×2×4 u16 | `radar[k][style][slot]` | Groove radar raw values at `0x28 + 0x10·k + 8·style + 2·slot`. Slot is Basic, Difficult, Expert, Challenge. Read through `FUN_800a9340`/`FUN_800a8da8`, which clamps to `[0, cap]` with caps 640, 374, 67, 3832, 8000 (`FUN_800a8f10`). | observed (layout) |
| 0x78 | u32 | `title` | Offset of the plain title, e.g. `Across the nightmare` | observed |
| 0x7c | u32 | `title_alt` | Offset of the display title with line breaks: `\r` = line break, `\t` = line break before a "(…)" subtitle (the `(` is dropped). Sometimes shortened, e.g. `DIVE(more deep)`. It's the same offset as `title` when no break is needed. | observed |

### Radar order (derived from charts)

Checked against `csq.py` note, jump and freeze counts on 10 songs:

| k | Offset | Data behaviour | Name |
|---|---|---|---|
| 0 | 0x28 | Multiples of BPM (peak density × BPM), e.g. 150/187/300 at 150 BPM | **Voltage** |
| 1 | 0x38 | Roughly notes per minute (1998 Expert: 311 notes / 98 s → 190; field 194) | **Stream** |
| 2 | 0x48 | About 0.7 × jump count | **Air** |
| 3 | 0x58 | 0 on most Basic charts and grows with rhythm complexity | **Chaos** |
| 4 | 0x68 | 0 when the chart has no freezes | **Freeze** |

Which of these the on-screen radar points correspond to hasn't been checked in MAME (inferred).
Formulas fitted to all 1,416 stock charts are in `tools/disc/radar.py` (L = seconds from the
0x202 event to the 0x402 event). Voltage = most notes in any 4 beats × average BPM / 4; stream =
notes per minute; air = rows with 2+ arrows per minute; freeze = share of the beats under a freeze
× 10000. Each is within about 1% of the stored value on most charts. Chaos is a fitted weighting
of off-beat notes per minute (median error 13%). `library` fills these in for imported songs.

### Flags (`+0x24`)

| Bit | Name in `mdb.py` | Effect (function) | Stock use |
|---|---|---|---|
| 0x00000001 | `F_DISABLED` | Song treated as absent (`FUN_800a8fc0`, every list) | none |
| 0x00000002 | `F_NO_RANDOM` | Excluded from random picks, course building and the attract list (`FUN_800a8008`, `FUN_800a8334`, `FUN_800697a8`) | RANDOM |
| 0x00000004 | `F_BIT2` | No test found: unused in EXTREME as far as can be checked (see "The new-sort order") | all 241 |
| 0x00000008 | `F_BIT3` | No test found: unused in EXTREME as far as can be checked (see "The new-sort order") | all but RANDOM |
| 0x00000010 | `F_LONG` | Long version: costs two stages outside event mode (`FUN_800243c0`, `FUN_800a7d6c`). EXTREME only; other engines use other bits (see Long versions below) | none |
| 0x00000020 | `F_EXTRA` | Forced song on Extra Stage 1 (first match by id, `FUN_8008bef4`). Outside extra stages it needs unlock bit 27 unless 0x80 is set. | The legend of MAX |
| 0x00000040 | `F_ENCORE` | Forced song on the Encore Extra Stage (`FUN_8008bef4`). Same unlock-bit-27 rule. | Dance Dance Revolution |
| 0x00000080 | `F_EXTRA_OPEN` | An 0x20/0x40 song is selectable in normal stages without unlock bit 27 (`FUN_800a7d6c`, `FUN_800697a8`) | The legend of MAX |
| 0x00000100–0x10000000 | `SERIES_BITS` | Origin bitmask. Gives the title colour class (`FUN_800a9050` → colour index via `FUN_800a910c`): 0xe0000062 → 5 (boss/hidden), 0x10000 → 2, 0xfe00 → 1, 0xe0000 → 3, else 0. In the version sort, the lowest bit from 0x200 up picks the song's folder. The folder labels, seen in MAME, are the names in `mdb.SERIES_BITS`: 0x200..0x8000 1stMIX..MAX2, then EXTREME, Solo, Club Version, 家庭用 (home) DDR, beatmania, IIDX, beatmania III, pop'n, GF/DM, Dance Maniax, Keyboardmania, ParaParaParadise and MAMBO A GO GO ([mixes-newer.md](mixes-newer.md), "Version folders"). 0x100 marks songs new in EXTREME. | all |
| 0x20000000 | `F_SURVIVOR_A` | Hidden until unlock bit 28, except a special case involving `surv3` (`FUN_800a7d6c`) | PARANOIA survivor |
| 0x40000000 | `F_CHALLENGE_LOCK` | Hidden until bit 28. Its Challenge rating reads 0 until then, except in mode `DAT_800f0048==1` (`FUN_800a8cf4`). | PARANOIA survivor MAX |
| 0x80000000 | `F_SURVIVOR_B` | Hidden until bit 28 or a stage-count condition (`DAT_800f0034 < DAT_8014ba92-2`) | TRIP MACHINE survivor |

Every random or course list also requires `(flags & 0x60)==0 || unlock bit 27` and
`(flags & 0xe0000000)==0 || unlock bit 28`.

### Long versions (costs two stages), per engine

> **Known limitations (won't fix):** 4thMIX PLUS has no long flag (cost 1). MAX2 has no two-stages-left wheel filter, so a long song picked on the final stage costs only the one stage left. EXTREME does have one: `FUN_800a7d6c` gives a long song status 2, which keeps it off the wheel, unless the stages left (`FUN_8007e310`) are exactly 2. In MAME, the four long 5thMIX songs were missing from a stage-1 wheel and were listed once stages used was 1 (docs/mixes-newer.md, "Version folders"). MAX can't import the four long versions: their charts exceed MAX's 15,532-byte chart limit. Event mode (cost 1) is from the code only.

A long version uses two stages of the credit outside event mode. Each engine tests one record flag bit
in the same stage-count routine (`stages left = played - ...`; if the bit is set and event mode,
byte `+0x13` of the game state, is off, the cost is doubled with `sll x, x, 1`). The bit differs:

| Engine | Flags at | Long bit | Stage-cost check | Stock long songs |
|---|---|---|---|---|
| EXTREME | `+0x24` | `0x10` (`F_LONG`) | `0x800244dc` | none |
| MAX2 | `+0x24` | `0x20` | `0x800241e8` | none |
| MAX | `+0x1c` | `0x20` | `0x800278fc`; the same wheel filter as 5thMIX at `0x80094430` | none |
| 5thMIX | `+0x18` | `0x1000` | `0x800242f4`; also `0x80023bec`, `0x80023e6c`, `0x80023ff8`, `0x8008032c` double a per-stage value, and `0x8009ad74` lists the song only when exactly two stages remain (see below) | `hotl` HOT LIMIT, `lbfo` B4U glorious style, `ldyn` DYNAMITE RAVE(Long ver.), `oops` OOPS!... I DID IT AGAIN(Fired Up Mix): flags `0x3018` against `0x2018` |
| 4thMIX PLUS | `+0x1c` | none found | no flag test followed by a doubling | none |

So `0x10` in a MAX2 or 5th record means something else (every stock song there has it), and `0x20` in
an EXTREME record is `F_EXTRA`. `mixprofile.Profile.long_flag` holds the bit per engine. The exporters
write `long` into `meta.json` from the source engine's bit (`newer.py` `LONG_FLAG`, `songs.py`);
`mix_import` copies it into `import.json`; `library.plan` sets the target engine's bit. Into
4thMIX PLUS a long song goes in as a normal one-stage song, and the build summary says so.
Found by scanning each program for `lw x, flags(rec)` / `andi x, x, bit` followed by `sll y, y, 1`.

**MAME check (2026-12-20).** Every engine with a bit honors it. The routine charges the cost when the
song is chosen, into the play-state block (EXTREME `0x800f0028`, MAX2 `0x800e68d8`, MAX `0x800d9758`,
5thMIX `0x800d8c88`; `+4` highlighted song record, `+8` stages per credit, `+0xa` stages used, `+0x13`
event mode). `tools/mame/lua/stagecost.lua` (through `DDRS_EXTRA_LUA`) prints that block whenever the
song or the stages-used count changes. Runs and logs are in `Source/agents/longtest/`.

| Engine | Build | Result | Picture |
|---|---|---|---|
| EXTREME | stock list plus 5thMIX `ldyn`; a second build with `0x10` on every song | normal song: used 0 to 1. Long song on stage 2 of 3: used 1 to 3, Select Music and the stage say **Final** (a normal stage 2 says 2nd) | `images/longver-extreme.png` |
| MAX2 | stock list plus `ldyn` (`0x38`) | stage 1 DEAD END: used 0 to 1. Stage 2 `ldyn`: used 1 to 3, "Final Stage". Next credit A MINUTE twice: 1, then 2 ("2nd") | `images/longver-max2.png` |
| MAX | stock list plus `ldyn` (single BASIC only, see below); a second build with `0x20` on every song | 2 stages per credit: `ldyn` as stage 1 takes used 0 to 2 and the stage says Final. With 3 stages a normal song costs 1 | `images/longver-max.png` |
| 5thMIX (control) | stock, and a build with `0x1000` on every song | 2 stages per credit: `ldyn` on stage 1 takes used 0 to 2 (Final). With 3 stages normal songs cost 1 | `images/longver-5th.png` |
| 4thMIX PLUS | not run | its stage routine (`0x800245e0`, block `0x800e8640`) has no flag test, so a long song costs 1 | |

Event mode was not run in MAME; every check above skips the doubling when `+0x13` is set.

**Where a long song is listed.** 5thMIX and MAX also filter the wheel (5th `0x8009ad74`, MAX
`0x80094430`). A long song is listed only when exactly two stages remain (the helper at MAX
`0x800767ac` returns the stages left, halved in the two-player styles). With 3 stages per credit it
appears from stage 2, with 2 stages on stage 1, and it is hidden on the final stage. The wheel marks
it "LONG VERSION". A build where every song is long shows only ROULETTE on MAX with 3 stages, and 5thMIX
never fills its wheel; with 2 stages both are normal. EXTREME and MAX2 have no such filter: a long
song is listed on every stage, and on the final stage the cost is capped at the one stage left, so
it plays as an ordinary final stage. Both behaviours end the credit after the long song, so nothing
was patched.

**MAX chart size.** Every 5thMIX long song's `all.csq`, converted for MAX, is larger than MAX's
largest stock chart (15,532 bytes; `ldyn` with all six charts is 19,148 bytes), so `library` refuses
it. The MAX test used an `ldyn` export cut to its single BASIC chart. MAX can't import the long
versions until that limit is checked or the charts are trimmed.

## String table

- It starts with one empty string at offset 0. The system records point at it (observed).
- Strings are NUL-terminated and appear only once. A record whose display title equals its title
  points both fields at the same string (observed).
- Strings mostly follow `save_index` order, but not strictly. `mdb.py` keeps the original order and
  appends new strings at the end, so unedited files stay byte-identical.
- Encoding is ASCII with `\r` and `\t` as layout codes. `mdb.py` uses latin-1 to be safe.

## Audio link (correction to disc-map.md)

The game doesn't pair songs with audio by alphabetical order. `FUN_800a7714` turns the song code
into a 5-character key. `mdb.audio_key()` reproduces it:
1. Uppercase the code.
2. Pad to 5 characters with `'A'+(sum of chars % 26)`.
3. Rotate right by one, then swap characters 1 and n−2.
4. Map each character through `FUN_800a91e4`.

The loader then searches mp3_tab for `M??<key>` (full track), then `S??<key>` (preview), then
`E??<key>` (system BGM). The two `??` characters are skipped by the matcher (`FUN_800a9238`).
All 249 records match their mp3_tab entries this way (observed; 241 songs plus 8 system records,
which use E00–E07). The alphabetical layout is how the table happens to be built.

A new song needs mp3_tab entries named `M` + any 2 characters + key, and `S` + any 2 characters +
key. The `yozo` record has no M track, so only its preview resolves.

## Graphics and titles: where each is used

| Asset | Used by | Screen | Evidence |
|---|---|---|---|
| `<code>_nm.tim` (192×32 title line) | `FUN_80094bcc`, `FUN_80095508` (path type 4 in `FUN_800a8bcc`). The same routine draws `data/course/x_nm.tim` for courses. | Song wheel title rows | observed (call) / inferred (screen) |
| `<code>_th.tim` (256×80 banner) | `FUN_80095058`, `FUN_800a28f4` (type 6) | Big banner for the selected song | observed / inferred |
| `<code>_ta.tim` (128×40) | `FUN_80095260`, `FUN_800962ec` (type 5) | Small banner (stage/result) | observed / inferred |
| `<code>_bk.cmt` (320×240) | `FUN_80042fc0` (type 7), loaded as texture "title" | Background | observed / inferred |
| `all.csq` | `FUN_800a85ec` (type 0), loaded to `0x802de000` | Gameplay | observed |
| `title` string (+0x78) | Text rendered with the font: the attract-mode scrolling song list (`FUN_800697a8`/`FUN_800698e4`, coloured by series class), the edit-data screens ("FOR %s", first 12 characters, `FUN_8003f8f4`), and card-data lists | Text screens | observed |
| `title_alt` string (+0x7c) | Copied into 32-byte entries of a card/ranking save structure (`FUN_800acf8c`) | Memory card data | observed (copy) / inferred (purpose) |

So the song wheel and banners are images. Changing a title string alone won't change what the
song wheel shows (inferred).

## Unlocking

### State (observed)

- The unlock mask is a u32 at `0x8014ba9c`, inside the backup block at `0x8014ba50`. That block
  is mirrored to the System 573's RTC NVRAM (`0x1f620000`, with checksummed sections; see the
  `RTCRAM ACCESS ERROR` check near line 13367). So unlock state lives in **NVRAM**, not flash or
  the card.
- Block layout:
  - `+0x4c`: the mask.
  - `+0x50`: a counter.
  - `+0x54`: time of the last unlock, in minutes since a 2000-based epoch.
  - `+0x58`: plays left until the next unlock.
- `FUN_8002cc08` resets the four fields.
- Bits 0–29 are unlock stages 1–30. Bit 30 (`0x40000000`) is set once all 30 are open and the
  counter is above 6.
- `FUN_800ba7cc` checks bit 27 (stage 28) and `FUN_800ba7e0` checks bit 28 (stage 29).
- Per-song play counts for the last 3 periods are at `0x8014bab0`: u16[3] for each of 256 ids
  (`FUN_800a9bf0`). They feed a popularity sort (`FUN_800a8334`).

### What opens a stage (observed; some details unclear)

- **Play countdown:** `FUN_800ba740(n)` subtracts *n* from the countdown. At 0, `FUN_800b9e44`
  opens the next stage: the highest set bit + 1.
- **Countdown table:** the new countdown comes from a 30-entry u32 table at `0x800173e0`:
  750×5, 700×5, 650×5, 600×5, 650×5, 700×5. It's halved if the last unlock was more than about
  7 days ago (`0x275f` minutes). If the last unlock was less than 3 days ago (`0x10e0` minutes),
  the stage index advances by one more. The exact intent of that branch isn't clear.
- **Unlock codes:** `FUN_800ba0d0` ORs in bits decoded by `FUN_800ba7f4`. `FUN_800ba2bc` builds
  a machine key from the security cassette ID (`INCORRECT SECURITY CASSETTE`). These look like
  per-machine operator unlock codes (inferred).
- **Which songs a stage opens** (`FUN_800ba470`, used by the operator info screen
  `FUN_80053df4`):
  - Song stages: every record with `unlock_stage == n`.
  - Stage 28: `lege` and `ddre` (the mask bit gates the 0x20/0x40 boss rules).
  - Stage 29: `ripm`, `surv` and `surv3` (the 0xe0000000 bits).
  - Courses use the same mask (`FUN_800a2c34`): nonstop courses 1..31, oni courses 32..63.

### The PRO/Clarity program unlocks everything at boot (observed)

- **8G** (the other program on the disc): the boot routine `FUN_8001bd04` calls
  `FUN_8002a7a0(1)` (instruction at `0x8001bfac`).
- **8GP:** it calls a new routine `FUN_8003a7d0(1)` instead (inside the patched block
  `0x8003a5f4–0x8003a880`). That routine:
  - writes `0x8744` to `0x801b75f4`,
  - **sets the unlock mask to `0xffffffff`**,
  - sets `0x8012abd0/d4`,
  - then applies PRO option code patches (`FUN_8003a5f4`).
- So in Clarity every unlock stage is open on every boot. The `unlock_stage` and 0x20000000+
  bits currently have no effect, except the extra-stage forcing from flags 0x20/0x40.

### What a different unlock scheme needs

1. **Everything open (current behaviour):** no change. To make it independent of the program
   patch, use `Mdb.unlock_all()`. It clears `unlock_stage` and the 0xe0000000 bits, and adds
   0x80 to boss songs.
2. **A custom staged scheme:**
   - Set `unlock_stage` (1–30) on the songs to hide.
   - Stop the boot code forcing the mask: replace `sw a0,-0x4564(at)` at RAM `0x8003a7fc` with
     `nop`. That's flash `IN/8GP` offset `0x0aaffc`, bytes `9c ba 24 ac` → `00 00 00 00`
     (observed bytes; not tried in MAME).
   - Optionally edit the countdown table at `0x800173e0` (flash `0x080800 + 0x73e0`) to set the
     pace.
   - Stages 28 and 29 are tied to the hard-coded song codes above (`lege`, `ddre`, `ripm`,
     `surv`, `surv3`). Keep those codes, or patch the strings at `0x800174f8–0x8001751c`.
   - `boot/checksum.dat` covers the program, but nothing enforces it at boot; the build reseals
     it so the test menu's FLASH ROM CHECK passes (see `disc-map.md`, "boot/checksum.dat").
3. **A different trigger** (e.g. clears, a date, or a card) needs new code. The natural hook is
   `FUN_800a90ac` (per-song lock test) or the mask itself.

## Limits for library management

| Limit | Value | Source |
|---|---|---|
| Records (songs + 8 system) | ≤ 399 (loader stops after 400) | `FUN_800a78cc` (observed) |
| Song ids | 1..248 (table of 249) → **at most 248 songs** | `FUN_800a886c` etc. (observed) |
| `save_index` | unique, 0..248 | card/edit code loops (observed) |
| `series_id` | unique; 0xFFFF = none | matched against card data (observed) |
| mdb.bin size | ≤ 51,200 bytes; now 38,747 (≈156 bytes per extra song) | memory layout (inferred) |
| Per-id status array | 249 bytes at `0x80118550` | `FUN_800a7d6c` (observed) |
| mp3_tab | 500 entries (see `disc-map.md`) | — |

`Mdb.validate()` checks the first five.

## `tools/disc/mdb.py`

- `parse(bytes) → Mdb`, and `Mdb.build() → bytes`. Builds are byte-identical for the stock file
  (tested).
- `Record` dataclass with all the fields above, plus `rating(style, slot)`,
  `set_rating(...)` and `series()`.
- `Mdb.add(rec)` allocates a free id, `save_index` and `series_id` (from 1000). `Mdb.remove(code)`
  removes a record. Both rebuild the string table: unused strings are dropped and new ones
  appended.
- `Mdb.unlock_all()`, `Mdb.validate()`, and `audio_key(code)`.
- CLI: `python tools/disc/mdb.py test|dump|json [mdb.bin]`.

Self-test results:
- Round-trip of the 249-record file is identical.
- Removing `radu` and re-adding it at the same position gives the original bytes.
- Adding a new song (id 242) parses back and validates (38,903 bytes).

## Open questions

- ~~`+0x0a` (`unk_0a`)~~ Answered (2026-12-25): it orders the songs in the "new" sort. See "The
  new-sort order (`unk_0a`)" below.
- Flag bits 0x04 and 0x08: still no reader (see the same section). They look unused. Keep them set
  (0x0c) on new songs to match stock.
- ~~How a song picks its background movies.~~ Answered (2026-12-25): no record field takes part.
  The movies come from chunk type 5 of the song's own `data/mdb/<code>/all.csq`, which the game
  finds by the record's code alone. Swapping that chunk's clip list changed the clips in MAME
  with the record untouched (docs/movies.md, "How a song picks its movies").
- Which radar field is which on-screen axis, and the formula that produces the raw values.
- The 3-day branch in `FUN_800b9e44`, the meaning of `DAT_800f0048` (probably Nonstop/Challenge
  mode), and the special `surv3` condition in `FUN_800a7d6c`.
- Whether the 51,200-byte buffer limit is real. Check what else lives near `0x801bf758`.
- Nothing here has been checked in MAME yet. Every statement comes from the decompile and the data.

## The new-sort order (`unk_0a`)

**What it does (observed).** `unk_0a` is the order key of the "new" sort, sort mode 1. That's the
sort Select Music opens in on a stock build (docs/mods.md). The decompile missed the reader:
Ghidra couldn't resolve the sort-key `switch` in the wheel builder (`FUN_8007ebc4`, "Jumptable with
0 entries at 0x8007f1b0"). So the cases never show up in `game_8gp.c`. The jump table is at
`0x80015984`, indexed by sort mode − 1. Case 1 (`0x8007f1b8`):

```
if (flags & 0x100) == 0: skip the song         ; only songs new in EXTREME are listed
g = FUN_800a9030(rec) + 1                       ; title colour class + 1 (FUN_800a9050)
if g == 6: g = 4  elif g == 4: g = 6
key = (g < 4 ? g << 20 : g << 16) - (s16) rec[+0x0a]     ; 0x8007f1e0: lh v1, 0xa(v0)
```

The wheel lists keys in ascending order, with ties going to the higher song id first. So the groups
come out as:
1. class 5 (boss/hidden: `0xe0000062`);
2. class 3 (`0xe0000`);
3. class 0;
4. class 1 (`0xfe00`);
5. class 2 (`0x10000`).

Inside a group, a **higher `unk_0a` comes first**. The read is a signed halfword, so 65535 counts
as −1. Other cases for comparison: 3 is 9999 − `bpm_min`, 4 is play counts, 7 is 0xf9 − id.

**MAME evidence.** Every run used stock EXTREME PRO (`Source/chd/clarity.chd`).
- **Read tap.** A Lua read tap on the whole record area logged every reading PC and field. It
  covered the boot, four full attract loops (demo play and rankings included), coin-in, Select
  Music, a song, its result and the attract loop after it.
- **Only one reader of bytes `+0x0a`/`+0x0b`:** `0x8007f1e0`, run once per wheel build over
  exactly the 84 records with flag 0x100. The only other reads are by the LZ decoder at load
  (`FUN_8002aa60`, back-references at `0x8002aaf8`/`0x8002ab50`) and the BIOS RAM test.
- **Pokes.** We changed `unk_0a` in RAM after load and logged one lap of the wheel in the new sort,
  read from the highlighted-song variable `0x800ebf44` as the wheel turned. The order changed, and all 84 entries matched the key formula above exactly in each run:
  - stock;
  - CUTIE CHASER(MORNING MIX) 51→200, TRIP MACHINE survivor 97→0, Across the nightmare 87→1;
  - The legend of MAX 111→30, 321STARS 83→300, The Least 100sec 92→65535 (sorted last, so the
    value is signed), SAKURA 102→75.
- **No other reader.** The tap found no other screen that reads the field.

**Not covered.** Nonstop and Challenge (no navigation for them yet). Static checks found no other
reader. The only `lh`/`lhu 0xa` right after the record getter `FUN_800a886c` is this one.

**Other engines.** DDRMAX2 (`0x8007b894`) and DDRMAX (`0x80077230`) have the same sort-key code
after their record getters. MAX's stock values are a permutation of 1..42, a strict order, and
MAX2's are 1–9.

**For library builds.** New records copy `unk_0a` from the template record (`radu`, 62;
`tools/library.py`). On EXTREME, StepMania imports get flag 0x100 and so join the new sort. Mix
imports get their origin bit instead, unless the library's opening-list stopgap gives them 0x100.
Imported songs with 0x100 all tie at 62, so they sort by id, highest first, within their colour group.
Giving each song its own `unk_0a` would order the new sort. The 140–180 values on the NONSTOP-cut
songs are never read, because those songs lack 0x100.

**Flag bits 0x04 and 0x08 (unused as far as checked).**
- **Read tap.** In the same runs, every reader of the flags word tested other bits: 0x1, 0x2,
  0x10, 0x20, 0x40, 0x80, 0x100, `0xe0000062`, `0x10000`, `0xfe00`, `0xe0000`, `0x20000000` and
  `0x40000000`.
- **Static scan.** Over every `lb`/`lh`/`lw` at offset `0x24` followed by `andi 4/8/0xc` or a
  shift of 2–3, the only hit is `FUN_800a227c` (`0x800a2384`/`0x800a239c`). That copies a
  course-entry modifier bitfield, not a song record.
- **Not covered.** A test through a copied flags word, or one in the Nonstop/Challenge screens,
  isn't ruled out.

## Trap for library tools: Clarity patches record 141 at boot

Clarity's boot hook `FUN_8003a7d0` also writes `0x8744` to `0x801b75f4`: the Single foot-rating
word (+0x1c) of mdb record **141** (`suns`), adding a Challenge rating (observed; found by the
song-cap investigation, see `docs/song-cap.md`). If a rebuilt mdb.bin moves, adds or removes
records before index 141, that write lands on another song. The store instruction is at
`0x8003a7e8`. A library build must either keep `suns` at index 141 or NOP that store and put
the rating into the record itself.
