# Song coverage: every song on our discs

`tools/mixes/coverage.py` lists every song on the SuperDisc DVD and the Extreme CD, groups
duplicates with the importer's rule (`mix_import.same_song`), and says where each song can come
from. It writes `Source/exports/coverage.csv`, with the columns title, artist, mixes, best_source,
status, files_present and reason.

```
python tools/mixes/coverage.py                     # reads Source/exports, writes Source/exports/coverage.csv
python tools/mixes/coverage.py --root DIR ...      # other export roots (repeatable)
```

## What the discs hold

`clarity-with-stage2-cd.iso` is Extreme only (`IN/8G`, `8GP`, `8C`, `DAT/`, `MOV/`).
`clarity-with-stage2-dvd.iso` adds every mix below. Each has an `IN/` image and a data folder,
and all of them are extracted:

| Mix | Image | Data folder | Extractor | Songs listed | Exported |
|---|---|---|---|---|---|
| DDR EXTREME | `IN/8G`, `8GP`, `8C` | `DAT/`, `MOV/` | (the workspace) | 241 | stock |
| DDRMAX2 7thMIX | `IN/7G`, `7C` | `7TH/` | `newer.py` | 135 | 135 |
| DS EuroMIX 2 | `IN/E2G`, `E2C` | `E2/` | `newer.py` | 68 | 68 |
| DDRMAX 6thMIX | `IN/6G`, `6C` | `6TH/` | `newer.py` | 42 | 42 |
| DDR 5thMIX | `IN/5G`, `5C` | `5TH/` | `newer.py` | 122 | 122 |
| DDR 4thMIX PLUS | `IN/4PG`, `4PC` | `4PL/` | `newer.py` | 150 | 150 |
| DDR Solo 2000 | `IN/S2K` | `S2K/` | `older.py` | 54 records: songs, 9 medleys, system entries | 34 |
| DDR 3rdMIX PLUS | `IN/3PG`, `3PC` | `3PL/` | `older.py` | 89 | 88 |
| DDR 3rdMIX Ver.KOREA2 | `IN/3KG`, `3KC` | `3KV/` | `older.py` | 81 | 81 |
| DS EuroMIX | `IN/E1` | `E1/` | `older.py` | 34 songs + 2 courses | 34 |
| DS feat. Disney's Rave | `IN/DR` | `DR/` | `early.py` | 30 | 26 |
| DS feat. Dreams Come True | `IN/DCT` | root `D00xx.DAT`, `DATA..JC.BIN` | `early.py` | 13 | 13 |

The discs hold no other mix: no 1st, 2ndMIX, 3rdMIX (Japanese), Club Version or Karaoke image,
and no other data folder. Songs that appeared only in those mixes and in nothing above are not on
our discs. The audit can't name them, because it reads only the discs' own song tables.

## Totals (2026-12-20, all exports in `Source/exports`)

**459 unique songs.**

- **241** are in Extreme.
- **203** are exported and ready for `library add-mix`.
- **15** are on a disc but can't be used.

Every exported song has its chart and full track.

The best source for an exported song is the newest mix that has it:

| Best source | Songs |
|---|---|
| 5th | 63 |
| 4th Plus | 38 |
| Disney's Rave | 20 |
| EuroMIX 2 | 18 |
| Solo 2000 | 18 |
| Dreams Come True | 12 |
| MAX2 | 11 |
| 3rd Korea | 10 |
| EuroMIX | 8 |
| MAX | 4 |
| 3rd Plus | 1 |

## The 15 we can't use

| Song | Mix | Why |
|---|---|---|
| `* sorry *` | 3rd PLUS | a pulled song: chart only, no matching audio |
| Non Stop Caurse, KIC Caurse | EuroMIX | courses, not songs; their charts run past the track |
| A: … I: (9 medleys) | Solo 2000 | nonstop medleys that play several tracks in turn (skipped by decision) |
| Boom!Boom!Boom!Boom!, New York City Boy, Night Fever | Disney's Rave | disabled in that release: placeholder charts, and their audio slots play How Gee, Macarena and Surfin' U.S.A. |

Two songs left out by their own extractor are still covered, because another mix has them:

- **Solo's `fore`** (>TOGETHER & FOREVER): grouped with `toge`, which is exported.
- **Disney's Rave 5.6.7.8:** grouped with 5,6,7,8 from EuroMIX 2, which is exported.
- **Solo's `thin`** ("thin ya better D", a misspelling): this is think ya better D, which Extreme
  ships. `TITLE_FIX` in the tool maps the title so the grouping finds it.

## Notes

- **What counts as one song:** grouping follows the importer, so a song counts once when
  `library add-mix` would treat it as one. The importer's rule: the same 4-letter code with a
  related title, or the same title. A 5th code letter marks a different song (for example
  `afro3`).
- **Solo charts:** Solo 2000 songs export their 4-panel charts. The 6-panel and 3-arrow charts
  are listed in each song's `dropped_charts`.
- **Where exports live:** in `Source/exports/<mix>/<code>/`, not in agent folders, so a cleanup
  of test evidence can't remove them.
