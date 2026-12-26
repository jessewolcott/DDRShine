# Cabinet lights

Every song carries its own lamp timeline, and all five engines read and play it the same way.
DDRShine keeps each song's timeline when it moves the song between mixes. Songs that never had
one get one. Tools: `tools/disc/lamps.py` (read, make, check, backfill) and
`tools/mame/lua/lamplog.lua` (MAME lamp logger).

## How the game drives the lamps

- **Per-song data: chunk type 4 of `all.csq`.** The layout after `u32 length, u16 type`:
  `u16 1, u16 n, u16 0, i32 position[n], u8 value[n]`. Positions are in measures × 4096.
  `value` is `0x80 | mask`, and bit k of the mask lights lamp k (observed in MAME, and read in
  the code).
- **The reader (EXTREME, observed in the code).** `FUN_800a6db0` finds chunk 4 when a song
  loads and keeps a pointer at `0x801b2f50`. Each frame, `FUN_800a6e0c` calls `FUN_800a6e48`
  with the song position + 0x80 (1/32 measure early). That function applies the last entry at
  or before that position: for bit k = 0..4 it switches lamp id `table[k]` on
  (`FUN_800a6a50`) or off (`FUN_800a6ac0`).
- **Lamp table.** The table is `{16, 8, 9, 11, 12}`. Lamp ids map to I/O output bits through a
  17-entry `(group, mask)` table, then to the digital I/O board latches `0x1f6400e0..fe`
  (`FUN_800a597c`). **Both tables are byte-identical in all five engines**: EXTREME 8GP
  `0x873bc`, MAX2 7G `0x8715c`, MAX 6G `0x86b14`, 5th 5G `0x66ea8`, 4th PLUS 4PG `0x6698c`. A
  song's chunk 4 therefore means the same thing on every engine.
- **Without a chunk 4**, the pointer stays 0 and the song lights nothing. The cabinet lamps stay
  dark for the whole stage.
- **In MAME** (`ksys573.cpp` `ddr_output_callback`), observed bit by bit (2026-12-25, below):
  bit 0 = `speaker` (the neon / bass light; DIO latch `0x1f6400e6` bit 12, MAME output 28),
  bit 1 = `body left high`, bit 2 = `body left low`, bit 3 = `body right high`,
  bit 4 = `body right low`. The pad and start-button lights (`foot 1p up`…, `lamp0/1`) aren't
  driven by the chart.

## What each mix ships

| Mix | Lamp data | Style |
|---|---|---|
| EXTREME, MAX2, MAX, EuroMIX 2 | chunk 4 | `0xFF`/`0x80` pulses, one per note row of the **single Difficult** chart, 1/16 measure long. 207 of 241 EXTREME songs match that rule exactly; the rest are close variants. |
| 5thMIX, 4thMIX PLUS | chunk 4 | Hand-made, with individual lamps (`0x81`–`0x9F`), and entries before the song starts. |
| 3rdMIX PLUS, 3rd Korea, EuroMIX, Solo 2000 | `data/mdb/<code>/<code>.lmp` | 2048 bytes: one bit per 1/75 s tick from the audio start, LSB first, one channel. This is the same tick rate as the mix's `.cms`; the pulses lock to the beat (checked on 8 songs). |
| Disney's Rave, DREAMS COME TRUE | none | — |

## What the pipeline does

- **Newer-mix exports** (`newer.py`) keep chunk 4 byte for byte. `mix_import`, `library` and
  `mixprofile.adapt_chart` (the other engines' chart form) all carry it through unchanged.
- **3rd-era exports** (`older.py`) now convert the `.lmp` to a chunk 4 on the exported tempo map:
  `0xFF` while the bit is on, `0x80` while it is off.
- **Spin-off exports** (`early.py`) and **StepMania imports** (`smimport`) now get one from the
  chart, using EXTREME's rule (`lamps.from_chart`). Before this, an SM import copied the
  template song's chunk 4, so the lights flashed to another song's steps. There is one
  exception: a `csq2sm` round trip (a `#DDRCODE` imported over that same song) keeps the
  original lamps, so the round trip stays byte-identical.
- **`mix_import.convert`**: an export without a chunk 4 gets one from the chart, with a warning.
- **Backfill**: `python tools/disc/lamps.py backfill [--mix …] [--dry-run]` adds a chunk 4 to
  existing exports that lack one. It takes 3rd-era songs from the DVD's `.lmp` and the other
  songs from the chart. It was run on 2026-12-20 over the 276 exports of 3rdplus, 3rdkorea,
  euromix1 and solo2000 (all from `.lmp`), and dr and dct (from the chart). The originals are in
  `Source/agents/lights/exports-backup/`.

`python tools/disc/lamps.py show FILE.csq` summarises a chart's timeline.

## Checked in MAME

The logger is `tools/mame/lua/lamplog.lua`. Load it with `DDRS_EXTRA_LUA=…lamplog.lua
DDRS_LAMP_LOG=out.log` on `ddrshine.py test --song`. To compare a log with a chart:
`python tools/disc/lamps.py check LOG CHART --from SECONDS`. A lamp on-edge counts as seen
within 50 ms, with one common song start. Runs are in `Source/agents/lights/`.

| Build | Song | Result |
|---|---|---|
| MAX2 stock | ABSOLUTE (MAX2) | all 4 cabinet lamps: **252/252** on-edges of chunk 4 seen |
| MAX2 + 2 added songs | ABSOLUTE (MAX2) | **252/252**, at the same offsets: identical to stock |
| EXTREME + 3rdMIX PLUS HAVE YOU NEVER BEEN MELLOW (`.lmp` → chunk 4) | have | **151/151** edges while the stage ran (the harness's stage ends at ~80 s; after that the edges are absent) |
| MAX2 + the same song | have | the same as on EXTREME |
| 5thMIX + MAX's MAX 300 (swap) | maxx | the first 21 edges in a row match (Extreme-style data on the 5th engine); then the harness's stage ends |
| 5thMIX stock | (the timer picked RHYTHM AND POLICE) | inconclusive: the stage failed within seconds |

### Spin-offs, StepMania imports, per-bit order (2026-12-25)

One EXTREME build with seven added songs, built with `--open-on` listing all seven (it now takes
`CODE,CODE,...`) so they are the whole "new" wheel; 10 stock songs were removed to keep the
previews inside the preload cache. Songs played with `synctest.py` (every note pressed), so each
stage runs to the end. Runs are in `Source/agents/mame-checks/` (`run-<code>/lamps.log`).

| Song | Chunk 4 from | Result |
|---|---|---|
| Macarena (Disney's Rave, `maca`) | the chart (`from_chart`) | all 4 cabinet lamps: **149/149** on-edges seen |
| snow dance (DREAMS COME TRUE, `snow` → `snoa`) | the chart | **238/238** |
| SHINE CLICK TEST (synthetic `.sm`, `zclk`) | the chart | **209/209** |
| SHINE OFF GRID (synthetic `.sm`, notes off the 1/64 grid) | the chart | 108/112 (the 4 missed are pulses closer together than the 50 ms tolerance) |
| SHINE LAMP BITS (synthetic, `zlmp`) | hand-made: one bit alone per measure (`0x81`, `0x82`, `0x84`, `0x88`, `0x90`, five cycles), then `0x9F` | each bit lights exactly one output, in the order in the list above; `0x9F` lights all five |

- **Per-bit order** (from `zlmp`, anchored on the `0x9F` section, which lights all five outputs at
  once): bit 0 `speaker`, bit 1 left high, bit 2 left low, bit 3 right high, bit 4 right low. The
  lamp table is byte-identical in all five engines, so 5th-style data (`0x81`–`0x9F`) means the
  same on every engine. Inferred, not played on the 5thMIX engine.
- **The neon bit** is MAME's `speaker` output. In an `0xFF` pulse, `speaker` goes off when the
  chart says (after 1/16 measure), but the four body lamps go off about 50 ms later.
- **Timing against the music:** the lamp on-edges come **+90 ms** (±10, one frame) after the
  chart's nominal time (position − 0x80) measured from where the song's audio really starts in
  the recording. It is the same on all four songs (90.0, 89.9, 90.2 ms; off-grid 85 ms), so the
  lamps lag the music by the same amount on converted and imported songs. No stock song was
  measured this way.
- `tools/disc/lamps.py check`'s song start is only good to a beat or a measure on a regular
  pattern: it picks the first start that matches every edge.

Still unchecked: a 5thMIX-engine stock song with its hand-made lamps (the harness fails it early).

When the cabinet lamps light outside gameplay (attract mode, menus), the program drives them,
not the chart.
