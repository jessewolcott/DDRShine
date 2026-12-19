# Songs from the newer mixes (4thMIX PLUS to EuroMIX 2)

How the SuperDisc's newer mixes store their songs, how `tools/mixes/newer.py` exports them
(format: [mix-export.md](mix-export.md)) and how `library add-mix` puts them into the Extreme
library. Worked out on 2026-12-19 from `Source/clarity-with-stage2-dvd.iso` (read-only).
Claims are **observed** (seen in the data or in MAME), **derived** (computed from observed
facts) or **inferred** (consistent with what we saw, not confirmed).

```
python tools/mixes/newer.py export                        # all five mixes -> Source/agents/newmix/export
python tools/ddrshine.py library add-mix <export> --dry-run   # dedupe report only
python tools/ddrshine.py library add-mix <export>         # import the new songs
python tools/ddrshine.py build --songcap 400 ...          # more than 248 songs needs the cap patch
```

## The mixes

| Mix id | Game | Flash images | Audio folder | File key | Record | Songs with charts |
|---|---|---|---|---|---|---|
| `4thplus` | DDR 4thMIX PLUS | IN/4PG + 4PC | `4PL/` | none (mdb not encrypted) | 44 bytes | 150 |
| `5th` | DDR 5thMIX | IN/5G + 5C | `5TH/` | 58 | 48 bytes | 122 |
| `max` | DDRMAX 6thMIX | IN/6G + 6C | `6TH/D/` | 58 | 100 bytes | 42 |
| `max2` | DDRMAX2 7thMIX | IN/7G + 7C | `7TH/D/` | 67 | 108 bytes | 135 (incl. 19 challenge-only `x3` songs) |
| `euromix2` | Dancing Stage EuroMIX 2 | IN/E2G + E2C | `E2/` | 97 | 108 bytes | 68 |

All observed. "Songs with charts": song records (kind 5) whose `data/mdb/<code>/all.csq` exists;
every mix also lists a few songs it doesn't ship (no chart file), which the export skips.
4thMIX PLUS includes Korean songs (`bak8 bud4 bye5 fac6 sen7 tel3 waa1 volf`, inferred to come
from a Korean release).

Everything these mixes share with Extreme (observed):

- the flash filesystem (`tools/disc/ddrfs.py`) and LZ compression; files with flag `0x100` are
  XOR-encrypted with the mix's own key (above);
- the chart file `data/mdb/<code>/all.csq`, same chunk types 1-5;
- the audio table `data/mp3/mp3_tab.bin` (24-byte entries, keys in bytes 0-4) and the audio
  cipher (`tools/disc/k573mp3.py`); file names `M??<key>` / `S??<key>` with Extreme's
  `mdb.audio_key(code)` rule. A decrypted track from each mix decodes in ffmpeg without errors;
- per-song art under `data/mdb/<code>/`.

## Song records (`data/mdb/mdb.bin`)

N fixed-size records, one all-zero record, then the string table; title offsets count from the
table start, as in Extreme. Field offsets (observed by comparing AFRONOVA, .59, B4U and CANDY
across the mixes, whose values Extreme also has):

| Field | Extreme (128) | MAX2 / EuroMIX 2 (108) | MAX (100) | 5th (48) | 4th PLUS (44) |
|---|---|---|---|---|---|
| code | 0x00 | 0x00 | 0x00 | 0x00 | 0x00 |
| kind (5 = song), icon | 0x06, 0x07 | 0x06, 0x07 | 0x06, 0x07 | 0x06, 0x07 | 0x06, 0x07 |
| song id | 0x08 | 0x08 | 0x08 | 0x08 | 0x08 |
| BPM low, high | 0x10, 0x12 | 0x10, 0x12 | 0x10, 0x12 | 0x20, 0x22 | none |
| series id, save index | 0x14, 0x16 | 0x14, 0x16 | 0x14, 0x16 | 0x24, 0x26 | none |
| unlock | 0x18 | 0x18 | 0x18 (inferred) | none | none |
| feet single (u32 nibbles) | 0x1c | 0x1c | **none** | 0x10 | 0x10 |
| feet double | 0x20 | 0x20 | none | 0x14 | 0x14 |
| third rating word | | | | | 0x18 (inferred: couple) |
| flags | 0x24 | 0x24 | 0x1c | 0x18 | 0x1c |
| groove radar | 0x28, 5 x 2 x 4 u16 | 0x28, 5 x 2 x 3 u16 | 0x20, 5 x 2 x 3 u16 | none | none |
| title, display title | 0x78, 0x7c | 0x64, 0x68 | 0x5c, 0x60 | 0x28, 0x2c | 0x24, 0x28 |

- Feet nibbles are basic, difficult, expert, then a fourth slot, as in Extreme (observed: the
  same values for the same songs). The fourth nibble isn't always Challenge in older mixes
  (EuroMIX 2 stores a small number there for songs without Challenge charts, inferred to be the
  Beginner rating), so the export only uses it when the song has a Challenge chart.
- DDRMAX shows no feet (it only had the groove radar), so its records have none. The export
  estimates them: a least-squares fit of Extreme's ratings on the groove-radar values
  (`radar.compute`), 1,404 charts: 51% exact, 95% within one foot. `ratings_estimated` is set.
- Flags and unlock fields don't mean the same bits as in Extreme; the importer doesn't copy them
  (it uses the template song's flags plus the series bit of the origin mix).
- MAX2 keeps a second record for some codes, with only a Challenge rating; the export merges
  records of the same code (highest value per nibble).

## Charts (`all.csq`)

Same chunk format as Extreme (observed, `tools/disc/csq.py`), with these differences:

| | Extreme | Older mixes |
|---|---|---|
| tempo tick rate | 150 per second | **75** (every mix here); the export doubles the ticks |
| chart modes | single/double x beginner, basic, difficult, expert, challenge | also `0x16` (couple/unison, inferred) and `0x24` with difficulty `0x10` (battle, inferred). Dropped |
| empty charts | none | MAX2 and EuroMIX 2 have empty Challenge charts for songs whose Challenge is a separate `x3` song. Dropped |
| tempo start | always `(0, 0)` | often `(0, t)` with t > 0, and start events at negative positions |
| song placement | first step about 5 measures in | first step 1-2 measures in |

Missing Beginner charts are filled with a copy of Basic at import (as for StepMania imports).

## Audio

`full.mp3` and `preview.mp3` are exported as decrypted, not re-encoded. Older mixes use 128-160
kbit/s, so their files are bigger than Extreme's (stock previews average 59 KB; these average
100-140 KB).

**Preload budget (derived from `tools/remaster.py`):** the I/O board caches every preloaded
preview plus the largest full track in 19 MB, and the stock previews already take 14.2 MB. 134
more previews can't fit, so mix songs' previews get the full tracks' priority (`0xFF`: played
from disc, not preloaded), and a full track over 2.4 MB is re-encoded to fit (the timing rule
of `smimport.render_audio`, so the game's raw decode lines up with the original).

## Art

| Mix | Banner 256x80 (`_th.tim`) | Small 128x40 (`_ta`) | Title 192x32 (`_nm`) | Background 320x240 (`_bk.cmt`) |
|---|---|---|---|---|
| MAX, MAX2, EuroMIX 2 | yes (same TIM format) | yes | yes | yes |
| 5th | no: the small one scaled up | `_ta.cmt` | `_nm.cmt` | yes |
| 4th PLUS | no: its 192x55 wheel banner, letterboxed | from the banner | no: rendered from the title | yes |

Two 5th songs (`iwas`, `seve`) have an unreadable `_ta.cmt`; the importer makes a text banner.

## Movies

- MAX, MAX2 and EuroMIX 2 use Extreme's movie script (chunk 5), but many clip names aren't on
  the Extreme disc (only 23 of MAX's 239, 107 of MAX2's 363, 158 of EuroMIX 2's 184 are). The
  importer replaces missing names with popular stock clips and keeps the timing.
- 4th PLUS and 5th use another script format (chunk 5 doesn't start with 0); the importer makes
  a beat-locked script of stock clips, like the StepMania import.
- Their own clips are on the DVD (`6TH/*.SBS`, `7TH/*.SBS`, `E2/*.SBS`, 4th's single `4THMOV.SBS`).
  Using them needs new names in the program's 354-entry movie list (a program patch; see
  [movies.md](movies.md)).

## Dedupe (`library add-mix`)

Songs match when they have the same 4-letter base code and related titles, or the same title.
A fifth code character is a different song (`afro3` is AFRONOVA's challenge-only NONSTOP version).
Songs Extreme has are skipped; among mixes the newest version is kept (`mix_order`). The report
(`<workspace>/mix-import-report.txt`) lists every decision, and for skipped songs the chart
differences against Extreme's version (they're mostly the same steps 5 measures earlier).

## Verified

(filled in below)
