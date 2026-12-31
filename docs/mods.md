# Modifiers and judgments: what EXTREME and MAX2 have, and what's hidden

Worked out on 2026-12-19 from the programs (EXTREME `Source/work/game_8gp.bin` / `game_8g.bin`,
MAX2 `IN/7G` cut to `Source/agents/max2plus/game_7g.bin`, Ghidra pseudocode next to each),
the course files, the UI textures, and a MAME run of EXTREME's options screen. Labels:
**observed** (read in code or data, or seen in MAME), **inferred**.

## Short answers

- **Course-only modifiers:** neither game hides any. Every modifier EXTREME's courses use
  (BOOST, BRAKE, WAVE, x0.5, REVERSE, DARK) is already on EXTREME's Select Option screen
  (observed in MAME). MAX2's courses only use x1.5, REVERSE and DARK, which MAX2's menu offers.
- **BRAKE, WAVE and x0.5 are new in EXTREME.** MAX2 has no strings for them, no menu entries,
  and its program reads boost as a single bit, so the scrolling code has no brake/wave. Adding
  them to MAX2 means porting EXTREME's arrow-scroll code, not adding menu entries.
- **Marvelous is new in EXTREME.** MAX2 has no Marvelous judgment: no MARVELOUS graphic in its
  gameplay atlas or either results screen (normal and Oni both list PERFECT, GREAT, GOOD, BOO,
  MISS, O.K.), and its per-player state is 24 bytes smaller than EXTREME's (inferred: the
  extra counters). In EXTREME itself Marvelous belongs to Nonstop/Oni; the EXTREME PRO patch
  turns it on for normal play (below).
- EXTREME's TRICK course gives MAX 300 (`maxx`) speed code 0, which no menu choice writes. Code 0
  is **x0.25**: the scroll factor is `code ? code << 4 : 8` in 1/32 units (x1 = 32, x0.5 = 16,
  code 0 = 8). `build --speed-menu` adds it to Select Option as "x0.25" (below).

## The option word (observed)

Each player's options are one word (EXTREME `0x800f00b8` + player × `0x1427c`; MAX2
`0x800e68d8` game struct, same layout). Course entries store the same word. Decoded by
`tools/mixes/courses.py`:

| Bits | Meaning | Values |
|---|---|---|
| 0–1 | appearance | visible, hidden, sudden, stealth |
| 2 | little | |
| 5–6 | boost | off, boost, brake, wave (EXTREME); MAX2 reads only bit 5 |
| 7–11 | speed code, ×½ | 1 x0.5, 2 x1, 3 x1.5, 4 x2, 6 x3, 10 x5, 16 x8 |
| 12–13 | scroll | standard, reverse |
| 14 | freeze arrows | on when set |
| 15–16 | note skin | 0 flat, 1 normal |
| 17–18 | solo | |
| 19 | dark | |

Turn is a separate byte (`GAME+0x89`): menu entries OFF/MIRROR/LEFT/RIGHT/SHUFFLE map to codes
1, 3, 2, 4, 6. SHUFFLE picks one of codes 6–9 at random (`DAT_800ec5bc + (frame & 7)`), and
codes above SHUFFLE display as SHUFFLE.

## The options screen

**EXTREME** (`0x800ebfb0`): 9 rows of `0x74` bytes, each {count, P1 choice, P2 choice, name
pointer, 10 × 10-byte choice names}. At screen entry (`FUN_8009c248`) each
row's count is set to the number of non-empty names, so **the menu lists whatever names are in
the table**. Choices are written back into the option word by index (speed through the map at
`0x800ec594`; x0.5, index 6, reads the next table's first value, 1). The rows, as seen in MAME
(`Source/agents/max2plus/ext-stock/opt_sheet.png`): Speed x1 x1.5 x2 x3 x5 x8 x0.5; Boost OFF ON
BRAKE WAVE; Appearance VISIBLE HIDDEN SUDDEN STEALTH; Turn OFF MIRROR LEFT RIGHT SHUFFLE; Other
OFF LITTLE FLAT SOLO DARK; Scroll STANDARD REVERSE; Freeze Arrow OFF ON; Step BEGINNER LIGHT
STANDARD HEAVY.

It opens by **holding Start** when choosing a song (navigate.lua move `H`; a second tap doesn't).

**MAX2** (`0x800e2b74`): rows of pointers (`0x3c` bytes), ending at a pointer to an empty
string. Speed x1 x1.5 x2 x3 x5 x8; Boost OFF ON; Appear VISIBLE HIDDEN SUDDEN STEALTH; Turn OFF
MIRROR LEFT RIGHT SHUFFLE; Other OFF LITTLE FLAT SOLO DARK; Scroll STANDARD REVERSE; Freeze OFF
ON; Step LIGHT STANDARD HEAVY.

## x0.25: the TRICK course's speed on Select Option (`build --speed-menu`)

**The speed code.** FUN_80052d00 (and the same expression inside the note drawer at ~0x80052xxx,
decompile line ~33190) computes the scroll factor from the option word's speed field:
`factor = (code != 0) ? code << 4 : 8`, in 1/32 units, overridden to 0x20 (x1) in game modes 3
and 0x26. So code 1 = x0.5 and the course-only code 0 = x0.25. One HUD routine (decompile line
~30311) already has a `case 0` of its own. The song-select speed codes (FUN_80097394 /
FUN_800973dc, a 6-entry list) leave a code of 0 unchanged.

**The patch** (`tools/patch/speed.py`, three words plus the speed row's names). Select Option
turns its choice into a code through the six words at `0x800ec594` (2 3 4 6 10 16); its x0.5
choice, index 6, reads the next table's first word (the Turn map's 1), so a choice can't simply
be appended. The word before the map, `0x800ec590`, is 0: it is the last word of the 0x74-byte
replacement Step row that FUN_8009c248 copies out when `0x800f0048 == 2`, read and never
written. Starting the map one word earlier gives 0 2 3 4 6 10 16 1 without changing any data:

| Address | Stock | Patched | Role |
|---|---|---|---|
| `0x8009c690` | `addiu s6, v0, -0x3a6c` | `-0x3a70` | screen entry: choice = index of the current code |
| `0x8009c6f8` | `sltiu v0, s0, 6` | `8` | ... over all 8 entries (stock never restored x0.5) |
| `0x8009d03c` | `addiu s0, v0, -0x3a6c` | `-0x3a70` | screen exit: code = map[choice] |

The speed row then lists **x0.25 x1 x1.5 x2 x3 x5 x8 x0.5** (the screen counts non-empty names;
the font already has every glyph). x0.25 sits left of x1 because the trick only prepends. The
patch is off by default; `speed.py check IMAGE` says stock / patched / unknown.

**Driving it in MAME.** The pad arrows don't change Select Option's choice (`L`, `D` had no effect
in three runs). The options code changes the choice by `(choice - d + count) % count`, with `d`
from two input functions (FUN_8007e08c, FUN_8007e100), and Start moves the cursor down a row
(Start on EXIT leaves). `navigate.lua` gained moves `<` / `>` for P1 Button 1 / 2, held 0.25 s.
Observed: one `>` press, 4.5 s after `H`, moved Speed from x1 to x0.25, the choice left of it; a
`<` later in the same probe left it there. Which button means which direction on this screen
isn't settled (the 0.12 s presses of an earlier run did nothing). Wait about 4 s after `H`
before the first move.

**Verified in MAME** (`Source/agents/speed/x025/`, build `build --speed-menu`, 1998 Beginner):
- `evidence_x025.png`: Select Option listing x0.25 … x0.5 with x0.25 chosen; play at x0.25
  (arrows about four times closer, a small speed label under the score); play at x1 from an
  earlier run of the same build, where x1 was restored as the starting choice.
- `run_x025_sheet.png`: the whole run, options to gameplay.
- Stock build (`stock/`): 4154 bytes from the base in 8GP, 8C identical; the patched build
  differs from it in 31 bytes (3 words, the names, checksums).
- Not run: choosing x0.5 (now index 7) or other speeds through the menu after the patch; x0.5's
  code 1 comes from the unchanged Turn-map word, so it's correct by construction.

## More speeds, quarter steps included (`build --speeds`)

`tools/patch/speedset.py` gives Select Option's speed row up to 10 speeds that fit the screen
(presets `plus` = x0.5 x1 x1.25 x1.5 x1.75 x2 x2.5 x3 x8, the default; `wide` = x0.25 x0.5 x1 x1.5
x2 x3 x4 x5 x6 x8; or a comma list that includes x1). The scroll factor is computed in only two
places, the note drawer (`0x8004d77c`) and `FUN_80052cd8` (used by the step judge); both become a
lookup in a 32-entry table. Codes 0-16 keep their stock factors, and the unused codes 17-21 are
x1.25, x1.75, x0.75, x2.25 and x2.75. The menu's choice-to-code map moves into the two speed-step
helpers for Select Music pad codes (`FUN_80097394`, `FUN_800973dc`). No pad code reaches them (actions
-3/-4), and each keeps a body that returns the code unchanged. New speeds show no label under the
score and no stage icon. `--speeds` can't be combined with `--speed-menu`.

Verified in MAME (STAY, LIGHT): the row lists the set, and the menu writes code 17 for x1.25. Arrow
spacing at the same song time scales 1 : 1.24 : 1.74 for x1, x1.25 and x1.75. The autoplay sync test
judges all three the same (AAA, 99 MARVELOUS, 12 PERFECT, max combo 121).

## Courses

| | EXTREME `data/course/onimode.bin` | MAX2 `data/course/onimode.ssq` |
|---|---|---|
| courses / entries | 55 / 264 | 33 / 160 |
| modifiers used | TRICK: BOOST, BOOST+REVERSE, BRAKE+REVERSE, WAVE, speed code 0; ONIDOU 2: REVERSE+DARK; RevenG new-revenge: x0.5 | ONIDOU, ONIDOU 2: REVERSE+DARK; IR11–IR15: x1.5+REVERSE+DARK |
| song reference | packed code (6 bits per letter) + variant byte, not the song id | same |

Because courses name songs by code, renumbering song ids (for a bigger song cap) doesn't break
them. Porting other mixes' courses into EXTREME: docs/courses.md.

## Random Nonstop courses (observed)

EXTREME's Nonstop list has four random courses in `data/course/onimode.bin`: RANDOM DANCEMANIA (course 43),
RANDOM BEMANI (44), RANDOM ALL (45) and RANDOM CAPRICE (46). Their song slots hold a placeholder
(`bril`). The game replaces the placeholders with songs picked from the whole library every time a player
enters Nonstop mode. No song list is hard-coded.

**When:** `FUN_800a1c6c`, called from the mode setup (`FUN_8008bef4`) when the mode
byte `0x800f0048` is 2 (Nonstop). That happens once per credit, so each play draws new songs.

**Candidates:** `FUN_800a8008(group, -1, n, out)` scans every song id below the id cap through the id
table (`0x801bf788`, moved by idcap). A song qualifies when:
- its record is a song (`kind != 6`);
- flags bits 0 and 1 are clear (not hidden);
- it is unlocked (`FUN_800a8fc0`), including the event and extra-stage unlock checks (flags `0x60`,
  `0xe0000000`).

The group then filters on the record's wheel icon (`+0x07`):

| group | rule | used by |
|---|---|---|
| 0 | any song | RANDOM ALL, RANDOM CAPRICE |
| 1 | icon 26–29 (licensed songs) | RANDOM DANCEMANIA |
| 2 | icon not 26–29 (Konami originals) | RANDOM BEMANI |

The list is drawn without repeats using the RNG at `FUN_8001c4d0`. With `-1` as the chart filter, any song
qualifies; the course's own chart slots then pick the difficulty, falling back through the order at
`0x80016a04` when a song lacks that chart (`FUN_800a1fc4`).

**Course type:** the course header's u16 at `+0x0e`, minus 2, indexes the jump table at `0x800169d8`.
That gives 11 cases:

| type | pool | courses |
|---|---|---|
| 2 | group 1, 4 songs | RANDOM DANCEMANIA |
| 3 | group 2, 4 songs | RANDOM BEMANI |
| 4 | group 0, picks 1–4 of 8 | RANDOM ALL |
| 5 | group 0, picks 5–8 of the same 8 | RANDOM CAPRICE (different songs from ALL; chart word slot 0) |
| 7–11 | `FUN_800a8334` ranking (play counts, `FUN_800a9bf0`), slices of the top 20 | unused in stock |
| 12 | `FUN_800a8334` reverse ranking, 4 songs | unused in stock |

**Added songs qualify.** Under `--songcap`, idcap raises the picker's id bounds and moves its table and
stack lists (`0x800A80EC`, `0x800A8264`, `0x800A8374`, `0x800A8440`, `0x800A80DC/E0`, `0x800A8360/68`, and
the stack frames). It is checked on a patched image: `sltiu …, 0x21a` and the table at `0x801b3000` for
505 songs. Without `--songcap`, every id is below the stock cap anyway. Nothing more needed patching.

**The DANCEMANIA pool for imported songs.** The only gap was classification. Every added song copied
its icon from the template (`radu`, a Konami original), so licensed songs from older mixes went into
RANDOM BEMANI instead of DANCEMANIA. The mix importer now reads the song's icon in its source mix and
records `licensed` in `import.json`. The library build then gives licensed songs icon 26, the icon
EXTREME's own 50 licensed songs use (it also draws on the wheel). The source-mix rule was checked
against every song each mix shares with EXTREME, with no exceptions:

| source mix | licensed when |
|---|---|
| MAX, MAX2 | icon 2–251 (0–1 = Konami) |
| 5th, 4th Plus | icon below 40 (42, 43, 252, 255 = Konami) |

Older exports with no icon in `meta.json` re-read it from the SuperDisc. Two edge cases:
- 4th Plus's Korean licensed songs (BA KKWO, BU DAM, BYUL, …) carry Konami-range icons in the source mix,
  so they count as BEMANI, as they did on 4th Plus.
- StepMania imports always count as BEMANI.

## Marvelous in EXTREME and the EXTREME PRO patch (observed)

EXTREME keeps a mode byte at `0x800f0048` (`GAME+0x20`): 0 normal play, 1 and 2 the course
modes. Marvelous display, its score rule and the results-screen rows hang off tests of that byte.
The PRO patch's new boot code `FUN_8003a5f4` rewrites those tests at run time when PRO MODE is on
(`DAT_800ba9a4 == 0`):

| Address | Stock instruction | PRO MODE |
|---|---|---|
| `0x80079c98`, `0x80079ca0` (score per step, `FUN_80079c44`) | `lb a2,0x20(a3)` / `bne a2,v0,…` (only mode 1 takes the Marvelous score path) | `addiu a2,zero,1` / `nop`: always |
| `0x80060fd0`, `0x800610a4`, `0x800616c0`, `0x80061758` (results screen, `FUN_80060d74`) | `beqz`/`bnez` on the mode byte | flipped to `bgez`/`bltz` (always the course path, with the Marvelous row) |
| `0x80077f68` (per-step judging, `FUN_80076498`) | `bltz` on the mode byte | `bgez` |
| `0x80016d64` | a 4-byte string | changed with the third PRO option |

MAX2's mode byte is at `0x800e68f8` (its game struct is `0x9750` lower). None of these
code paths has a Marvelous tier in MAX2, so the same trick doesn't apply.

### What a Marvelous port to MAX2 would take

1. A new judgment tier in the step judge (window, combo, life and score rules), in MAX2's
   per-step function, with a counter in the per-player struct (which has no room; it would need
   a relocated counter).
2. A MARVELOUS graphic in `gpct/dance/gmob_25` (the atlas has free space below `combo`) and a
   draw call that selects it.
3. A results-screen row (MAX2's results textures `rslob_25`/`orsob_25` and the row code).
4. Score and dance-point rules.

That's a code port of a few hundred instructions across the judge, display and results; no
small patch gives it. EXTREME (or EXTREME PRO) is the engine that has it.

## Marvelous on older engines (`build --marvelous`)

`tools/patch/marvelous.py` adds MARVELOUS as a **display** judgment to MAX2, MAX and 5th
(all verified in MAME: the attract demo shows MARVELOUS!! next to PERFECT and GREAT, below).

| | EXTREME | MAX2 | MAX | 5th |
|---|---|---|---|---|
| Window tables (early, late; 1/120 s ticks) | `0x800155b8` / `0x800155d4`: -2/+2, -4/+4, -13/+11, -19/+17, -23/+27 | `0x800155dc` / `0x800155f4`: the same without the first tier | `0x800154b4` / `0x800154cc`: same as MAX2 | `0x800158e0`: same as MAX2 |
| Judgment shown | player +0xe2 = index + 1 (1 MARVELOUS) | player +0xda = index + 1 (1 PERFECT); judge `0x800748fc` | player +0xce; judge `0x8007124c` | player +0xce; judge `0x80080534` (index s2, note s4) |
| Judgment sprite | row `(type-1)*16` of `gpct/dance/gmob_25`, width table | same; widths `0x80013d1c`, drawer `0x8004f928` | same; widths `0x80013c8c`, drawer `0x8004f6b0` | 18-pixel rows of `gmob_25`; widths `0x8001415c`, drawer `0x8005b2f0` |

What the patch does on MAX2:

* **Judge:** a PERFECT step hit within -2..+2 ticks of its note (EXTREME's MARVELOUS window) is
  shown as judgment type 10. It is still a PERFECT for score, combo, life and the results counts,
  as MARVELOUS is in EXTREME's own normal play without the PRO patch.
* **Draw:** type 10 takes row 144 of `gmob_25`, EXTREME's MARVELOUS row, with that sprite's width,
  and the plain (GOOD-style) pop animation.
* **Texture:** EXTREME's MARVELOUS!! sprite is read from the EXTREME workspace at build time and
  copied into the empty row 144 of MAX2's `gmob_25`.
* **Code space:** two stubs (34 words) in the 592-byte VRAM recolour routine nothing calls
  (`0x8001e494`, the same routine `artcd.py` uses in EXTREME). Every hooked word is checked first;
  `python tools/patch/marvelous.py check <7G>` reports stock or patched.

![MAX2 MARVELOUS 1](images/marvelous-max2-1.png) ![MAX2 MARVELOUS 2](images/marvelous-max2-3.png)

What differs on MAX (`0x80021e88`, the same unused recolour routine; three hooks):

* MAX's `gmob_25` has no empty row (rows 144-239 hold the LIGHT / STANDARD / HEAVY badges).
  The largest free area is 70x16 at (36, 50), so the sprite goes there, **narrowed from 96 to
  70 pixels** (box-filtered). A full-width sprite would need a different atlas, and so a
  texture-page change in the drawer.
* A third hook at the sprite submit (`0x8004fb2c`) adds (36, 50) to the texture's U/V for type 10
  and passes that width; the stock code there (width read and V = type × 16 − 16) runs for every
  other type.

![MAX MARVELOUS](images/marvelous-max-1.png)

What differs on 5th (`0x8001ebd0`, the same unused routine; three hooks as on MAX):

* **Where the program is.** `5G` holds two programs. The game is the `PS-X EXE` at flash
  `0x60000` (loaded at `0x80010000`, so address A is at offset `0x60800 + A - 0x80010000`, not
  `0x80800` as on MAX/MAX2). A second, headerless program at `0x150800` has a similar judge with
  a PERFECT window of -5..+5; it isn't the one the game runs (patching it changed nothing in MAME).
* **Judge:** the index is s2 and the judged note record s4 (note time +8, hit time +0xa). The
  demo's judgments come from a separate random path (`0x8007f800`) but reach the same store.
* **Sprite:** judgment rows are 18 pixels (`V = type * 18 - 18`, height 17); rows 215-239 of
  `gmob_25` are empty, so the full 96-pixel sprite goes at (0, 219).

![5th MARVELOUS](images/marvelous-5th-1.png)

Not done:

* **Results screen and score:** all three engines count MARVELOUS steps as PERFECT. A MARVELOUS results row
  needs a new counter (the per-player struct has no room), a row in `rslob_25`/`orsob_25` and the
  row code: the full port in "What a Marvelous port to MAX2 would take" above.

### Autoplay timing (`tools/synctest.py`)

The MAME autoplay (`synctest.py`) first scored no MARVELOUS on these engines: MAX2 and 5th got only
GREAT and PERFECT, and MAX missed nearly every step. The patch was fine (the attract demo shows
MARVELOUS!!, and its judgments come from a separate random path). Two faults in the test caused it:

* **The press latency is per engine.** synctest pressed every note 50 ms after the recorded audio,
  calibrated on EXTREME. `synctest.py --judgments` puts a debugger breakpoint on the judge hook above
  and logs every step's hit minus note time (1/150 s ticks, the song clock). At 50 ms the hits came
  4.6 to 5.3 ticks (31 to 35 ms) late: MAX2 3..7 ticks (41 PERFECT, 101 GREAT), 5th 3..6, MAX 5..6.
  MARVELOUS is -2..+2 ticks (±13 ms), so none qualified. The game clock's zero sits 45 ms after the
  MP3's first sample on MAX2, as on EXTREME, so the extra lag is in the older engines' input path.
  synctest now uses `LATENCY_MS`: EXTREME 50, MAX2 15, MAX 15, 5th 19 ms.
* **MAX plays STANDARD.** MAX's Select Music opens on STANDARD (the `difficult` chart). synctest
  pressed the basic chart's 59 steps against STANDARD's 217, so it missed nearly every step and the stage
  failed after 15 s. With a failed stage the audio never played long enough to be found, so the
  residual was `None`. synctest's default chart is now per engine (`DEFAULT_CHART`: MAX
  `single/difficult`). A song that isn't on the wheel stops the test with a message; MAX's CANDY
  and 5th's ABSOLUTE aren't on the stock wheels.

The presses land on 60 Hz frames (2.5 ticks apart) and the game rounds note and hit ticks, so the
hits spread over about 4 ticks. A centred latency fits that spread inside MARVELOUS's 5 ticks, and
the runs are deterministic (same highlight frame, same audio start, residual 0).

Observed in MAME (`--marvelous` builds of the stock workspaces, judgments from the breakpoint,
MARVELOUS!! on screen; `Source/agents/verify-misc/b-<mix>/judgments.txt`, `synctest_<song>.json`):

| Engine | Song, chart | Latency | Hit − note (ticks) | Judgments |
|---|---|---|---|---|
| MAX2 | ABSOLUTE, single/basic (142 steps) | 50 ms | 3..7 | 0 MARVELOUS, 41 PERFECT, 101 GREAT |
| MAX2 | same | 15 ms | -2..+1 | 142 MARVELOUS |
| MAX | BYE BYE BABY BALLOON, basic chart pressed, STANDARD played | 50 ms | 5, 6 | 2 GREAT, the rest missed; FAILED |
| MAX | same, single/difficult (217 steps) | 15 ms | -2..+1 | 217 MARVELOUS |
| 5th | BABY BABY GIMME YOUR LOVE, single/basic (62 steps) | 50 ms | 3..6 | 0 MARVELOUS, 28 PERFECT, 34 GREAT |
| 5th | same | 19 ms | -1..+1 | 62 MARVELOUS |

4thMIX PLUS isn't measured; it keeps 50 ms.

## Select Music sorts (`build --default-sort`)

The sort mode is the byte at `0x800f003e`. `FUN_8007ebc4` builds the wheel and switches on it through the jump table at `0x80015984`:

| mode | sort | key |
|---|---|---|
| 1 | new (stock opening) | only songs with the "new in EXTREME" flag 0x100, grouped by title colour class, then by record `+0x0a` (`unk_0a`) with the highest first (docs/mdb.md, "The new-sort order") |
| 8 | version | origin bits 0x200..0x8000 (1stMIX..MAX2) |
| 2 | abc | first letter of the title |
| 3 | bpm | 9999 − minimum bpm |
| 4 | popularity | play counts (`FUN_800a9bf0`) |

The sort button cycles 1 → 8 → 2 → 3 → 4 (the words at `0x80015da0`). The game sets mode 1 once per game, at game start: `0x80027074 addiu v1,zero,1` stores through `sb v1,0x16(v0)`.

`tools/patch/sortdefault.py` changes only that immediate. Nonstop and Oni keep their own reset at `0x8008bf6c`. The build option is `--default-sort auto|new|version|abc|bpm|popular`. The default is `auto`, which gives version when the library adds or removes songs, and otherwise leaves the program stock. With a non-new opening sort, an empty "new" group no longer opens Select Music on an empty wheel. The library's flag stopgap (`tools/library.py`) still keeps the attract and new-sort cycle populated.

MAX2 is not examined yet; `--default-sort` refuses non-EXTREME programs.

### Title order in the version and abc sorts (`tools/patch/wheelsort.py`)

The wheel is bubble-sorted descending by a primary key, and the version sort then regroups it stably by origin. In both the abc and version sorts the stock key is `0x21a − id`, so the order is song-id order. Konami numbered EXTREME's 241 songs by uppercased title, so stock looked alphabetical. Added songs have ids in import order, so they appeared after the stock songs of each letter or folder, in import order.

`library.py` writes each song's title rank (by `title.upper()`, then id) into record `+0x1a`, a halfword that is 0 in stock and has no reader in the program. `wheelsort.py` changes three words in `FUN_8007ebc4`: `0x8007f15c` loads `lhu a1,0x1a(a0)` into a delay slot nop, and the abc key (`0x8007f29c`) and version key (`0x8007f2b0`) subtract it instead of the id. Stock ranks equal stock ids, so a stock library keeps its stock order. A RAM read of all 20 version folders in a 444-song omnimix showed every folder in title order (`tools/mame/lua/versionwheel.lua`, [testing.md](testing.md#screen-checks-scripts-for-test---script)).

RANDOM and ROULETTE are added to the wheel only in the new sort (mode 1). ROULETTE: Start spins the wheel, Start again stops it on a song.

Test harness: `DDRS_FAST_NAV=1` makes `navigate.lua` press right every 0.25 s instead of 1.5 s. It still stops on the frame the target id is highlighted, so `test --song` reaches songs deep inside version folders before the timer ends.

## Operator menu: LAMP CHECK and DIP SWITCH CHECK (`tools/patch/testmenu.py`)

In stock EXTREME PRO, LAMP CHECK and DIP SWITCH CHECK crash the machine. Clarity put its own code at
`0x8003b268..0x8003ba04`, where the original EXTREME program (8G) keeps the DIP switch screen, both
menu handlers and LAMP CHECK's helper. The menu's jump table still calls `0x8003b69c` and `0x8003b6cc`.
LAMP CHECK then runs a Clarity scene set-up with `a0` pointing at the menu's own case code, and
clears 52 bytes of it. The menu returns into those bytes and the BIOS halts (`0x9fc20190`). The
watchdog then resets a cabinet. DIP SWITCH CHECK halts the same way.

Every EXTREME (Clarity) build copies 8G's routines (`0x8003b268..0x8003bc4c`, 2532 bytes, read from
`IN/8G` on the source disc) into an unused text-drawing routine at `0x8005c880` and points the two
menu cases there. Before it writes, it checks that every function and string the routines use is
byte-identical in 8G and 8GP. Checked in MAME: both screens draw, LAMP CHECK lights the chosen lamp,
EXIT and Start return to the menu, and the watchdog keeps being kicked. A stock EXTREME PRO entry on
a disc (`stock:extreme`) is not patched and still crashes there.

## Memory cards

Builds that add or remove songs force PlayStation memory cards and the edit-data flash card off on every engine (`build --memcard auto|off|stock`). See [memcard.md](memcard.md).
