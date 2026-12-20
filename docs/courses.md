# Nonstop and Oni courses: other mixes' courses in EXTREME

`build --courses FILE` adds MAX2 and EuroMIX2 courses to EXTREME's `data/course/onimode.bin`.
**Stock EXTREME courses are never dropped or replaced.** A port needs a free slot past the stock
count that is verified safe; none is yet, so every port is refused with a reason. `tools/mixes/coursemerge.py list` shows every candidate.
Labels: **observed** (decompile or MAME), **checked** (byte comparison), **inferred**.

```
python tools/mixes/coursemerge.py list                      # candidates, status, songs
python tools/ddrshine.py build --courses my.json ...        # {"add": [...]}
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
| menu entries the builder allows | 31 (`if (0x1f < n) break`) | 31 |
| used by stock | 30 (menu slots 1–30) | 25 (menu slots 1–25) |

**Adding a 31st Oni course hangs the game (observed in MAME).** With NEARLY = 130 as course 31,
menu slot 31, the Challenge course screen stays blank with its timer stopped. The same build
without the added course shows the course list normally. Something past the menu builder sizes
its data to the stock count. That's probably per-slot course state such as rankings or clear
marks, but it isn't traced.

**Policy: stock courses are never replaced, and the stock count is a hard limit.** Oni menu slot 31
is free but blanked the screen, and Nonstop slots 26–31 are untested. `VERIFIED_SAFE_SLOTS` in
`tools/mixes/coursemerge.py` lists the menu slots a port may use; it is empty, so ports are refused.
A slot goes on that list only after a MAME run shows the course list and plays the course. Lifting
the limit for good needs the structure that blanked the screen traced and grown, plus:
- the `< 0x3f` bound in about 20 course routines;
- the pointer table and the per-course byte array after it (`+0x104`);
- the menu builder's 31-entry stack arrays inside the song-wheel routine.

**Earlier test, replacing a course (no longer allowed):** in `Source/agents/courses/b2`
(`swap4.png`), TRICK was dropped and NEARLY = 130 put in its slot 8. The Challenge course list
showed NEARLY's five songs and stage 1 played to the result screen, but the list and result screen
still said TRICK: EXTREME draws course names and banners from textures tied to the course number
(`cosNN`), not from the name string. A port in a new slot will need new name and banner textures.

`--courses FILE` takes `{"add": [candidate names]}`; a `"drop"` key is an error. A course is
skipped or refused, with the reason reported, when:
- no verified-safe slot of its mode is left (the hard limit);
- one of its songs isn't in the built library;
- EXTREME already has it.

`--courses omni` asks for every new course. Today it adds nothing and lists why, and
`onimode.bin` stays stock.
