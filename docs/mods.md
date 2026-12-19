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
- One oddity: EXTREME's TRICK course gives MAX 300 (`maxx`) speed code 0. No menu choice has
  that code. What it does on screen isn't known (not run).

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

## Courses

| | EXTREME `data/course/onimode.bin` | MAX2 `data/course/onimode.ssq` |
|---|---|---|
| courses / entries | 55 / 264 | 33 / 160 |
| modifiers used | TRICK: BOOST, BOOST+REVERSE, BRAKE+REVERSE, WAVE, speed code 0; ONIDOU 2: REVERSE+DARK; RevenG new-revenge: x0.5 | ONIDOU, ONIDOU 2: REVERSE+DARK; IR11–IR15: x1.5+REVERSE+DARK |
| song reference | packed code (6 bits per letter) + variant byte, not the song id | same |

Because courses name songs by code, renumbering song ids (for a bigger song cap) doesn't break
them.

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
