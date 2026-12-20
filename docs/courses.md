# Nonstop and Oni courses: other mixes' courses in EXTREME

`build --courses omni` adds MAX2 and EuroMIX2 courses to EXTREME's `data/course/onimode.bin`. It
uses as many free slots as there are. `tools/mixes/coursemerge.py list` shows every candidate.
Labels: **observed** (decompile or MAME), **checked** (byte comparison), **inferred**.

```
python tools/mixes/coursemerge.py list                      # candidates, status, songs
python tools/ddrshine.py build --courses omni ...           # fill the free slots
python tools/ddrshine.py build --courses my.json ...        # {"add": [...], "drop": [...]}
```

## Which mixes have courses

| Mix | File | Courses |
|---|---|---|
| EXTREME | `data/course/onimode.bin` | 55: 30 Oni (Challenge), 25 Nonstop (6 of them random or ranking) |
| MAX2 | `data/course/onimode.ssq` | 33: 18 Oni, 15 Nonstop (IR1–IR15) |
| EuroMIX2 | `data/course/onimode.ssq` | 9 Nonstop, an older header (`x[0] = 2`); 7 are named "COURSE NAME" in the file |
| MAX, 5th, 4th Plus | none found | Their Nonstop modes have no course file under the usual names. Any course data sits in the program, not decoded |

The 3rd-era mixes, Solo, Disney's Rave and Dreams Come True have no course modes.

**What's new (checked):** EXTREME already carries 12 of MAX2's Oni courses byte for byte. The rest
are new:
- **MAX2 Oni (6):** NEARLY = 130, TEMPO CHANGER, FINE CHOISE, COOL7, POP8, ONIDOU (10 songs).
- **MAX2 Nonstop (15):** IR1–IR15, its Internet Ranking courses.
- **EuroMIX2 Nonstop (9):**
  - the 7 courses named "COURSE NAME" get placeholder names `EURO2 NONSTOP n`;
  - 2 with real names clash with EXTREME's, so they get a ` (EUROMIX2)` suffix.

## The course block (observed)

```
u32 size
u16 h[8]   h[0] 9, h[1] course number, h[2] = h[4] song count, h[6] unlock bit (1-based; 0 = open),
           h[7] menu order within its mode
u16 x[8]   x[0] 3 (2 in EuroMIX2), x[1] course type, x[2]/x[3] banner textures (0 = none),
           x[4]/x[5] course time single/double, x[6] name offset from x[6] (4 + 12 * songs)
entries    u32 song: 6-bit packed code, high byte variant = 0x21 + digit (0x23 = para2, 0x24 = gher3)
           u32 chart word   u32 option word (docs/mods.md)
name       NUL-terminated, padded to 4 bytes; the file ends with a zero u32
```

- **Course number:** `FUN_800a1980` loads the file and keeps a pointer per course number 1–63
  (the table at `*0x801b2b88`). Numbers below 0x20 go to the Oni list, 0x20 and up to the
  Nonstop list.
- **Unlock bit:** `FUN_800a24d0` hides a course whose unlock bit isn't set.
- **Menu order:** the course menu (`FUN_8007ebc4`, the same routine as the song wheel) collects
  numbers 1–31 (Oni) or 32–63 (Nonstop), at most 31, and sorts them by `h[7]`.
- **Course type:** see "Random Nonstop courses" in docs/mods.md for types 2–12.

**MAX2 → EXTREME (checked against the 12 courses Konami itself carried over):**
- **Chart words:** the low byte names one chart slot in MAX2 (`0x02`, `0x03`, `0x06`). EXTREME
  stores single and double slots in one byte, so it becomes `n * 0x11` (`0x22`, `0x33`, `0x66`).
  The high half is unchanged.
- **Option words:** the bits are the same.
- **Header:** `x = (3, 17, 0, 0, t1, t2, off, 0)` (type 17, no banner) and `h[6] = 0`.

EuroMIX2 courses are converted the same way.

## Limits in EXTREME (observed)

| | Oni | Nonstop |
|---|---|---|
| course numbers | 1–31 | 32–63 |
| menu entries | 31 (`if (0x1f < n) break`, stack arrays of 31) | 31 |
| used by stock | 30 | 25 |
| **free** | **1** | **6** |

Raising this isn't a few checked words:
- every course routine bounds the number with `< 0x3f`, about 20 sites;
- the pointer table and a byte array that follows it (`+0x104`, one byte per course) would move;
- the menu builder keeps its course lists in 31-entry stack arrays inside the song-wheel routine,
  so its frame would grow.

So `--courses omni` fills the free slots in this order:
1. MAX2's Oni courses, starting with NEARLY = 130;
2. IR11–IR15 and IR1, which use the hardest MAX2 songs.

Everything else is reported as skipped. A JSON spec can drop stock courses to make room, for
example `{"drop": ["PLAYER'S BEST 1-4", ...], "add": ["IR2", ...]}`. A course is also skipped when
one of its songs isn't in the built library.

Rankings for the added course numbers aren't verified.
