# Song capacity: what limits the song count, and how far patching can raise it

Worked out on 2026-12-19 from the EXTREME PRO + Clarity game program (`Source/work/game_8gp.bin`,
Ghidra pseudocode `Source/work/game_8gp.c`, capstone disassembly) and MAME runs. Labels:
**observed** (read in the code or data, or seen in MAME), **derived** (computed from observed
facts), **inferred** (likely, not confirmed). Read `mdb.md` first for the record layout.

## Summary

| Level | Code changes | Max songs | Status |
|---|---|---|---|
| 0: data only | none | **248** (ids 1..248), but only 491 audio entries remain for songs, so 5 of them have no separate preview | derived |
| 1: MP3 table moved (`tools/patch/songcap.py`, patch `mp3tab`) | 42 instruction words | **248**, all with previews | prototype boots and plays in MAME (below) |
| 2: song-id space widened | about 150–250 words in about 35 functions, plus relocated arrays | about 400, then flash space runs out (about 74 KB per song) | inferred, not prototyped |

The binding limit is the **song id**. The game handles every song through its id. Ids ≥ 249
(`0xf9`) mean "not a song" in about 50 compares, and 0xfa, 0xfb and 0xff are wheel sentinels.
Every per-song array is sized 249 or 250. The mp3 table (500 entries) was the next limit and is
the one that a small, clean patch removes.

For an omnimix of every pre-EXTREME song (several hundred songs), level 2 is needed, and flash
capacity becomes the next wall. So a large omnimix is a real reverse-engineering project, not a
constant bump. A 248-song library swap or reskin needs no code changes.

## Where the program lives (observed)

- The game program is a flash file, `_unnamed/60057d71.bin` (hash `0x60057d71`): sector
  `0x100` of the onboard image (offset `0x80000`), size `0xdf000`, flags 0 (stored, not
  compressed or encrypted).
- It's a PS-X EXE: `t_addr 0x80010000`, `t_size 0xde800`, `pc0 0x80017d98`, header sp
  `0x801ffff0`. Program address *A* is at 8GP offset `0x80800 + (A − 0x80010000)`.
- `boot/checksum.dat` covers it (128 KB block sums). `songcap.py` regenerates it with
  `tools/disc/checksum.py`, as the build does. The boot loader didn't reject the patched
  program (observed in MAME). Whether real hardware checks anything else isn't known.

## Inventory of song-count bounds

### Song-id space (0..248)

| What | Where | Size / bound | Indexed by | To raise |
|---|---|---|---|---|
| id → record pointer table | `0x801bf788` | 249 × u32 (cleared by `FUN_800a78cc` loop `0xf8..0`) | song id | relocate to free RAM; patch about 8 `lui/addiu` sites plus loop bounds |
| id range checks | 49 `slti/sltiu …,0xf9` in 29 functions (song wheel `FUN_8007ebc4`…`FUN_80090254`, `FUN_800a7d6c`, `FUN_800a8008`, `FUN_800a8334`, `FUN_800a886c`, `FUN_800a9488`, `FUN_800a94f4`, `FUN_800ba470`, `FUN_80033fb4`, `FUN_8004014c`, `FUN_800697a8`, `FUN_8009e66c`) | 249 | — | bump each; plus 14 `addiu …,0xf8` clamps and `FUN_800ad5ec`'s `id−1 > 0xf7` |
| wheel sentinels | `0xfa` (extra wheel entry, e.g. in `FUN_8007ebc4`), `0xfb` (18 `slti 0xfb`), `0xff` (empty slot fill) | — | — | renumber every sentinel above the new id cap |
| per-id status byte | `0x80118550` | 249 × u8 (1 = selectable, 2–5 other states) | song id | relocate |
| song-wheel object | `+0x20a` list (249 × s16, 36 accesses), `+0x6e6` per-id flag (249 × s16, 3 accesses), `+0xabc` count clamped to `0xf8` (56 accesses) | 249 | wheel slot / song id | move both arrays out of the object into free RAM (struct-relative offsets: each access patched) |
| song list object (`FUN_800697a8`) | `+0x10` list of 249 record pointers, count at `+0x3f4` | 249 | list slot | move or enlarge the object |
| stack arrays | `FUN_800a8008` `s16[252]`, `FUN_800a8334` 3 × `s16[252]`, `FUN_8007ebc4` `int[250]` (indexed by song id) | 249–252 | song id / slot | enlarge frames or point them at a static buffer |
| unlock state | `0x8014ba9c`: 30-bit mask, one bit per unlock stage (`mdb +0x18`) | 30 stages, not per song | stage | none needed; a different unlock scheme fits here |

### Save data

| What | Where | Size | Key | Effect of more songs |
|---|---|---|---|---|
| RTC NVRAM mirror | `0x8014ba50`, 0xe5c bytes (M48T58 at `0x1f620000`, every other byte). Defaults at `0x8014abf0` | about 400 bytes of 4,076 left | — | layout change needed to store more per-song data |
| play counts (popularity sort) | `0x8014bab0`, 256 × 3 × u16 in NVRAM | 256 ids | song id | reads are guarded `id < 0x100` (`FUN_800a9bf0`), so ids ≥ 256 just get no popularity (derived) |
| edit-data directory | `0x801bfe88`, 1024 × 16 B = 256 save slots × 4 | `save_index < 0x100` checked (`FUN_800ab464`, `FUN_800ab2ec`) | `mdb +0x16` | ids ≥ 256 can't have edits. Guarded (observed); `mdb.md` keeps `< 249` as the safe rule |
| player card scores | `0x801c47f8` per player (`0x4080` stride): song-number list plus 176 single and 176 double score entries of 0x18 B (`FUN_800ae028`) | 176 per style | `mdb +0x14` series_id | already fewer than 241 songs, so the card holds a subset. More songs change nothing structurally (inferred) |
| machine high scores | not found as a per-song array | — | — | open question |

### Audio

| What | Where | Size | Notes |
|---|---|---|---|
| mp3 table | RAM `0x801cc948`, 24-byte entries, loader copy loop `slti 0x1f4` (`FUN_800af490`) | 500 entries, directly followed by `0x801cf828`. Every reader walks to the first empty entry, so a full 500 leaves no terminator: **499 usable** | patch `mp3tab` moves it |
| file load buffer | `mp3_tab.bin` is loaded to `0x80238000` first | 0x20000 bytes (5,461 entries) | fine |
| preview cache slots | `0x801d10b8`, 300 × 16 B, keyed by mp3 index | 300 entries with preload priority ≥ 0 (stock: 8 E + 241 S = 249) | more than 300 means a lookup returns NULL and reads address 7 (`FUN_800b03f0`), garbage but no crash on PS1-class (inferred) |
| preview RAM budget | `FUN_800b02a0`: `0x1300000` − largest streamed track | stock: 18.35 MB budget, previews 14.6 MB (60 KB avg) | **cliff:** priority levels are all-or-nothing. All previews are priority 1, so once their total passes the budget *every* preview drops out of preload. Spread previews over priorities 1, 2, 3… in `mp3_tab` byte 14 for big libraries (derived) |
| song ↔ audio link | name lookup `M??<key>` / `S??<key>` (`FUN_800a9238` skips chars 1–2) | — | table order doesn't matter (see `mdb.md`) |

### Music database and charts

| What | Where | Bound |
|---|---|---|
| mdb buffer | `0x801b2f58`..`0x801bf758` | 51,200 bytes: (records+1)·128 + strings |
| record count | `FUN_800a78cc` | stops at 400 |
| chart buffer | `0x802de000` (`FUN_800a85ec`) | largest stock `all.csq` 22,212 B (`surv3`). The space above it to `0x80300000` is presumably its headroom |
| course buffer | `onimode.bin` to `0x802d9000` | 20 KB to `0x802de000` |

### A Clarity patch that pins a record index (observed)

`FUN_8003a7d0`, called at the end of boot (`FUN_8001bd04`), isn't in the plain EXTREME program.
It does two things:
- Writes `0x8744` to `0x801b75f4`. That's mdb record **141** (`suns` in stock order), field
  `+0x1c` (rating_single), adding Challenge rating 8.
- Sets the unlock mask `0x8014ba9c` to all ones (everything unlocked).

**A library tool that reorders, adds or removes records before index 141 will make this write
land on the wrong song.** Either keep `suns` at record 141, set its rating in the data, or patch
the store out (the instruction is at `0x8003a7e8`).

## Free RAM (main RAM 4 MB, `0x80000000`–`0x80400000`)

Static layout (observed in code):
- `0x80010000`–`0x800ee800`: program text and data.
- `0x800ee758`–`0x801fcf60`: BSS, cleared by the entry point `FUN_80017d98`.
- `0x80238000` (mp3_tab load and other temporary loads, 128 KB), `0x80258000`, `0x80260000`,
  `0x802d9000` (courses), `0x802de000` (charts): fixed buffers referenced by `lui` constants.
- `0x80300000`–about `0x80351000`: the boot loader (the boot PS-X EXE in flash at `0x20` has
  `t_addr 0x80300000`). Boot parameters are read through `FUN_800c2c7c`. Leave this region alone.
- The stack runs near the top of RAM (sp seen up to `0x803fef40` in MAME). The game also uses
  the scratchpad (`0x1f800000`).
- `0x801fd000`–`0x80210004`: 77 KB of random-looking data present at boot, never referenced
  by the program. Probably boot-loader leftovers (inferred).
- The program makes no heap calls (no BIOS A0:33/39 `malloc`/`InitHeap`) (observed).

MAME survey (`Source/agents/songcap/survey.lua`): at t=70 s every all-zero 1 KB page from
`0x801fd000` up was filled with a pattern. The run then went attract → coin → mode and
difficulty select → song select → two stages of gameplay → results → ranking, until t=420.
Pages still holding the pattern:

| Range | Size | Static references | Verdict |
|---|---|---|---|
| `0x80210400`–`0x80238000` | 159 KB | none (no `lui` constant and no data word points here) | **use this for relocated tables** |
| `0x80283400`–`0x802d9000` | 343 KB | inside the span starting at `0x80260000` that was partly written (to `0x80283400`) | probably the tail of a variable-size buffer: avoid |
| `0x802e0400`–`0x80300000` | 127 KB | above the chart buffer at `0x802de000`; `surv3` alone reaches `0x802e36c4` | chart buffer headroom: avoid |
| `0x80368c00`–`0x80388800` and other pieces above `0x80300000` | about 350 KB in total | boot loader area | avoid unless the loader is shown to be dead |

Not exercised in the survey: Oni/Nonstop courses, edit mode, double play, the test menu, card
play. A region that's free in those runs could still be used by those modes.

## Prototype: `tools/patch/songcap.py` (patch `mp3tab`)

- Moves the mp3 table from `0x801cc948` to `0x80220000` and raises the copy limit from 500
  to 1,500 entries (36,000 bytes, ends `0x80228ca0`).
- It changes 19 `lui 0x801d` words, 22 `addiu` words and one `slti`. That's every address in
  the program that falls inside the table (whole-binary scan of immediates and data words).
  Each `lui` register was checked to feed only table addresses.
- Every word is asserted against the stock value before it's written. `check` reports whether
  an image is stock or patched. `checksum.dat` is regenerated.
- Usage:
  - `python tools/patch/songcap.py build`: stock `Source/workspace/base` plus the patch →
    `Source/agents/songcap/build/{8GP,ddrshine.iso,ddrshine.chd}`.
  - `python tools/patch/songcap.py test --wav`: installs and plays in MAME.
  - `python tools/patch/songcap.py apply IN OUT`: patches any 8GP.

  To use it with the main build, run `apply` on `Source/build/8GP` and put the result back
  into the ISO. It isn't wired into `ddrshine.py` yet.

### MAME result

The patched build was installed with `install.lua`, power cycled, and run with
`songselect.lua` (2026-12-19).

- **Boot:** the patched program booted. The run went through the title, CAUTION, Select Style,
  Select Difficulty and HOW TO PLAY screens to **Select Music**. The stock list was shown
  (GRADUATION, 1998, LA COPA DE LA VIDA, LOVE♥SHINE, …), with a preview playing.
- **Gameplay:** two stages played, with sound. `play.wav` is non-silent from t=120 s onward
  (RMS about 2,300–5,300). Screenshots: `Source/agents/songcap/build/boot_sheet.png` and
  `Source/agents/songcap/verify_sheet.png`.
- **RAM check:** `Source/agents/songcap/verify.lua` read the table locations during the run.
  | Build | `0x801cc948` (old table) | `0x80220000` (new table) |
  |---|---|---|
  | Patched | empty | 489 entries |
  | Stock | 489 entries | empty |

  In both builds, song id 1's resolved indices (full 459, preview 219) are the same.
- **Not tested:** more than 500 entries. Building a 504+ entry `mp3_tab.bin` needs new audio
  files and songs.

## Recommended approach

1. **Libraries of up to 248 songs need no code patch.** Give each song a unique id 1..248 and a
   unique `save_index` < 249, and keep `mdb.bin` ≤ 51,200 bytes. Watch the Clarity record-141
   poke above.
2. Apply `mp3tab` whenever more than 245 songs need their own preview, or if audio entries are
   added freely (it removes the 499-entry limit).
3. Watch the preview budget. Once the preview total gets near 18 MB, give `mp3_tab` byte 14
   several priority levels so that previews drop gradually instead of all at once.
4. **Omnimix (more than 248):** treat it as a project. Use a real assembler workflow (armips or
   similar, with symbols from the Ghidra project) instead of word patches. Steps:
   - Relocate the id table, the status bytes, both wheel arrays and the list object into
     `0x80210400`–`0x80238000`, and the mdb buffer too if more than about 300 songs.
   - Raise the 0xf9 bounds and the 400-record cap, and renumber the wheel sentinels.
   - Give the 252/250-entry stack arrays static buffers.

   Then decide what songs with ids ≥ 256 lose: popularity counts and edits (both already
   guarded). Per-song RAM is about 180 bytes, so about 600 songs fit in the 159 KB region.
5. **Flash is the next limit.** It takes about 74 KB per song: 39 KB background, 21 KB banner,
   5 KB chart, 9 KB small images. The onboard image has 1.3 MiB free and the card 10.5 MiB, so
   about 160 more songs fit: about 400 in total. Beyond that:
   - share or drop the 39 KB backgrounds (the game may accept a common one; not checked), or
   - find whether the program can read song files from the CD, as it does for `DAT/` audio
     (unknown).

## Risks

- Id expansion touches the song wheel's object layout, and that object (`param_1` of
  `FUN_8007ebc4`, more than 0x48ac bytes) is shared by about 10 functions. A missed access
  corrupts memory silently.
- Byte-sized song id storage hasn't been ruled out (course data, link play, card formats).
- Free-RAM evidence comes from one emulated session. Untested modes may use
  `0x80210400`–`0x80238000` through a computed pointer (no static reference was found).
  Real hardware RAM isn't zeroed at power-on. The relocated mp3 table doesn't depend on that,
  because the loader copies the terminator entry.
- Real-hardware boot checks beyond `checksum.dat` aren't known. The test menu's flash check
  uses `checksum.dat` (`FUN_80039a6c`, see `checksum.py`).
- The preview cache NULL dereference above 300 preloaded entries (`FUN_800b03f0`) hasn't been
  tried.
- Machine high-score storage hasn't been located.

## Verified vs inferred

- **Observed:**
  - the program's location and format
  - mdb loading, the 400-record cap and the buffer address
  - the id table and its 0xf9 bounds
  - the status byte array, the wheel arrays and the stack arrays
  - the NVRAM layout, play counts, the edit directory and its 0x100 guard
  - the mp3 table, its 500-entry loop and missing terminator handling
  - the 300-slot cache and the preview budget logic
  - the Clarity record-141 poke
  - the survey regions
  - the patched program booting and playing in MAME
- **Derived:** the 248-song level-0 limit, the 499-entry mp3 limit, the preview-budget cliff,
  the per-song flash cost and the about-400-song flash limit.
- **Inferred:** the size estimate for the id-expansion patch, `0x801fd000` being loader
  leftovers, the regions to avoid, and the per-song RAM cost.
