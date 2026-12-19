# The 3rd-era mixes on the SuperDisc

`tools/mixes/older.py` takes the songs of four mixes on the SuperDisc DVD and writes them in
the mix export format (`docs/mix-export.md`), ready for `library add-mix`:

| Mix id | Game | Database | Audio folder | Songs exported |
|---|---|---|---|---|
| `3rdplus` | DDR 3rdMIX PLUS (GCA22 JA) | `data/mdb/ja_mdb.bin` | `/3PL/Dnnnn.DAT` (184) | 88 |
| `3rdkorea` | DDR 3rdMIX Ver.Korea (GN887 KA/KB): 3rd PLUS's list plus "KOREAN MUSICS A-D" | `data/mdb/aa_mdb.bin` | `/3KV/Dnnnn.DAT` (170) | 81 |
| `euromix1` | Dancing Stage Euro Mix (GE936 EA) | `data/mdb/ea_mdb.bin` | `/E1/Dnnnn.DAT` (78) | 34 |
| `solo2000` | DDR Solo 2000 (GC905), 4-panel charts only | `data/mdb/ja_mdb.bin` | `/S2K/M*`, `S*`, `E*` (97) | 34 |

```
python tools/mixes/older.py list   --mix 3rdplus
python tools/mixes/older.py export --mix 3rdplus 3rdkorea euromix1 solo2000   # -> Source/agents/oldmix/export
python tools/mixes/older_check.py Source/agents/oldmix/export                 # decode, length and sync check
```

Identification comes from the programs' strings (`3rdMIX`, `KOREAN MUSICS A..D`, `GN894EAA`,
`NONSTOP MEGAMIX`), the database names and the song lists, matched to MAME's game list. The
Euro Mix program also carries the string `GN894EAA`; the song list (So Good, Word Up, ...) is
Euro Mix's.

Songs repeat heavily between these four (3rd Korea is 3rd PLUS plus 14 Korean songs; Euro Mix
shares 22 with 3rd PLUS) and with Extreme. The export keeps every mix's copy; the importer picks
one (`mix_order` 3 for all four).

## Flash files

Same filesystem as Extreme (`tools/disc/ddrfs.py`, file table at the same place), but **nothing
is encrypted**: every file has flag byte 0 or 1 (LZ only). No file key is needed.

The game program is a flash file too: the one whose bytes start `PS-X EXE` (name hash
`0x8d3d1760` in all four). It loads at `0x80010000`, file offset `0x800`.

Per song, in `data/mdb/<code>/`:

| File | What |
|---|---|
| `<code>.cms` | steps and tempo (below) |
| `<code>_bk.cmt` | background, 320x240 8-bit TIM |
| `<code>_ta.cmt` | title logo, 192x55 8-bit TIM |
| `<code>_cd.cmt` | CD jacket, 128x128 8-bit TIM |
| `<code>.per` | background animation script (texture names at the end) |
| `<code>.lmp` | 2 KB; cabinet lamp data, presumably |

The program names these by suffix (`.cms`, `.lmp`, `.per`, `_cd.cmt`, `_ta.cmt`, `_bk.cmt`
sit together in its string data). Songs with a variant digit (`make2`, `para2`, `puty2`) use
the base code's folder.

## Song records (56 bytes)

| Offset | Size | Meaning |
|---|---|---|
| 0 | 4 | code |
| 4 | 1 | variant character (`'2'`) or 0 |
| 6 | 1 | song number |
| 7 | 1 | group / sort (0xff for many) |
| 8 | 1 | 5 |
| 9 | 1 | song number again (differs on a few) |
| 10 | 1 | full track: index into the audio key table |
| 11 | 1 | preview: index into the audio key table |
| 12 | 1 | flags (3rd PLUS 1/2/4/5/0x86..., Euro Mix 0x22, Solo 0) |
| 16 | 1 | single Basic (low nibble), single Another (high) |
| 17 | 1 | double Basic (low), double Another (high) |
| 18 | 1 | single Maniac (low), double Maniac (high); 0 = no chart |
| 24 | 32 | title |

The ratings agree with Extreme's for the shared songs (BUTTERFLY 3/4/5 single, 4/5 double).
Records `titl tosh sele selc inst name netp staf rand` are system entries, `scal` has no chart,
and 3rd PLUS's `stri` is titled `* sorry *` (a pulled song: chart, no matching audio). Euro Mix's
`kicc` "KIC Caurse" and `nons` "Non Stop Caurse" are courses; they are skipped because their
charts run a minute past their track.

**Solo 2000's records don't fit this**: bytes 10/11 don't index its key table (the M/S/E files
are named `M<idx><hash>`, `S<idx><hash>` and built at run time from `%c%c%c%s.DAT`), and bytes
16-18 rate the 6-panel charts. The exporter finds each Solo song's track itself: candidates
are the M and E tracks at least as long as the chart and at most 30 s longer; each is scored by
beat match (`onsets.lag_ms` strength); tracks are then given out one per song, strongest match
first, and a song keeps its track only if the match is at least 1.5x its best score on any
track nobody else took (right tracks score 5-69, the runner-up 1-7). The preview is the `S`
file with the same name suffix. Scores are cached in `Source/agents/oldmix/solo_scores.json`.
Two songs get no clear track and are skipped (`fore`, and `thin` whose best track is taken by
a stronger match). Feet are estimated from steps per minute (a fit on the 267 rated 3rd PLUS
single charts: exact 40 %, within one foot 88 %). Solo's nine "A:".."I:"
nonstop medleys play several tracks in turn and are skipped.

## Charts (`.cms`)

```
u32 header_size                      0x14 + 8 per extra tempo point
(u32 position, u32 tick) x n         tempo map; ticks at 75 per second; n = (header_size - 4) / 8
chart blocks, chained by size, ended by a u32 0:
  u32 size  u8 style  u8 difficulty  6 x 0  ff ff ff ff
  (u32 position, u16 pad1, u16 pad2) x steps
  u32 end_position                   the song end (same in every block)
```

- **Positions** use Extreme's scale: a measure is 4096.
- **Panels**: one nibble per arrow, value 1: bit 0 Left, 4 Down, 8 Up, 12 Right (`0x0001`,
  `0x0010`, `0x0100`, `0x1000`). In single charts both masks are equal; in double charts the
  first is the left pad and the second the right pad.
- **style**: 0 single, 1 couple (two different charts, one per player), 2 double. Solo 2000:
  0 = 6-panel (second mask `0x0001` Up-Left, `0x0100` Up-Right), 1 = plain 4-panel (second mask
  always 0), 2 = a 3-arrow set (Down, Up-Left, Up-Right).
- **difficulty**: 0 Basic, 1 Another, 2 Maniac -> Extreme basic, difficult, expert.
- Every file holds all 3 x 3 blocks. A slot the mix doesn't have repeats another chart of the
  same style (BUTTERFLY's double Maniac is its double Another; rating 0): the exporter drops a
  chart that has no rating and repeats a kept one.
- No freeze arrows in this era.

Checked against Extreme: BUTTERFLY's single Basic/Another/Maniac and double Basic/Another
convert step for step identical to Extreme's charts (same arrows, same spacing, 5 measures
apart).

### Conversion to all.csq

- tempo ticks x 2 (150 per second);
- Extreme's tempo maps start at `(0, 0)`, the audio start; these start at a positive tick
  (BUTTERFLY: position 0 at 7.68 s). The exporter shifts every position by a whole number of
  measures and adds a lead-in tempo segment from `(0, 0)` whose BPM is close to the song's, so
  beats keep their arrow colours and the audio is untouched;
- events: Extreme's standard six (`0x0401`, `0x0102` at 0; `0x0202`, `0x0502` at measure 1;
  `0x0302` one beat before the end; `0x0402` at the end position);
- couple charts and Solo's 6-panel and 3-arrow charts are listed in `dropped_charts`;
- no background chunks: the importer gives the song stock movies.

## Audio

Each program holds a table `{char *path; u32 key; u32 k3}` (3rd PLUS at `0x800c013c`, 184
entries; found by scanning for runs of pointers to `/<folder>/<name>.DAT` strings). The files are
encrypted with the cipher Extreme uses (`tools/disc/k573mp3.py`, MAME `k573fpga::decrypt_default`)
with **k1 = key & 0xffff, k2 = key >> 16, k3 = k3 & 0xff**; the program writes them to the
digital I/O board itself instead of reading `data/mp3/mp3_tab.bin`. All files decrypt to MPEG-1
layer III, 44.1 kHz stereo, 128 kbit/s, GOGO-style, with a few junk bytes before the first
frame like Extreme's own files. They are exported as decrypted, not re-encoded. ffmpeg reports one
decode error on many of them (a partial last frame); the game plays the raw stream either way.

`tools/mixes/older_keys.py` is a known-plaintext key search (for GOGO files whose first frames
are padded with "GOGO..."), kept for files whose keys are not in a table; it recovers test keys
in about 35 s but found nothing for these files, which don't start with GOGO padding.

## Sync

Two measurements disagree, and the game decides:

- **Offline** (`onsets.lag_ms`, steps vs audio onsets, same songs): Extreme's versions measure
  +28 to +40 ms (stock median +38), the 3rd-era charts -15 to +11 ms. That suggested moving the
  steps 40 ms earlier, and the first exports did.
- **In the game** (`tools/synctest.py` in NEWMIX's worktree: MAME autoplay presses every note
  at its chart time, measured from where the song's audio starts in the recording). It does not
  see a chart offset (moving the steps moves the presses too); it shows whether the game's clock
  agrees with the audio. Stock songs grade AAA with presses 50 ms late. 3rd-era imports don't:

  | Song (single Basic) | steps vs original | presses +50 ms | presses +0 ms |
  |---|---|---|---|
  | HAVE YOU NEVER BEEN MELLOW (68 steps) | 40 ms earlier | C: 68 GREAT, all SLOW | AAA: 63 MARVELOUS, 5 PERFECT |
  | THAT'S THE WAY (98 steps) | 13 ms later | C: 98 GREAT, all SLOW | not run |

  So the game's clock runs about 50 ms ahead of these files' audio compared with stock files,
  whatever the chart offset. The cause is open: ffmpeg decodes every frame (frames x 1152 =
  samples, nothing dropped), so it is not a skipped frame. Candidates: the 2 stray bytes before
  the first frame, the lead-in tempo segment (both songs start 2 measures shifted), and the
  importer's handling of untagged arcade MP3s.

Combining the two: the game judges a stock song about 12 ms after the beat (50 ms harness
centre minus +38 ms onset lag). A 3rd-era song with onset lag L0 (median -2 ms on the original
charts) and steps moved S ms earlier is judged at -(L0 + S) after the beat. Equal when
S = -12 - L0, about -10 ms. Hence `SYNC_MS = -10`: the steps move one 75 Hz tick (13 ms) later
than the original chart. `older_check.py` then measures about 50 ms below stock (its outlier
rule centres on +38 ms; a uniform shift is expected). This rests on two songs' in-game runs; if
the clock offset turns out to come from the lead-in or the importer, fix it there and set
`SYNC_MS` back to about +40 (S = 38 - L0, the offline rule). Lags near +-170 or +-240 ms are the detector
locking half a beat off (Extreme's own BUTTERFLY measures -180), not real offsets.

## Verified / not verified

Verified:
- every song record, chart and art file of the four mixes reads; all audio decrypts to valid
  MP3 (ffprobe) and the chart ends within its track (`older_check.py`, report in
  `Source/agents/oldmix/check.log`);
- chart format: step-for-step equality with Extreme's BUTTERFLY charts; ratings equal Extreme's;
- sync in the game: see "Sync" (two MAME autoplay runs, and the run after the correction in the
  stream report);
- `library add-mix` (NEWMIX importer) imports `3rdplus/have` and `3rdkorea/kor2` with check
  PASS; the built disc boots, selects HAVE YOU NEVER BEEN MELLOW, plays it to the Result screen.

Not verified:
- the cause of the ~50 ms in-game clock offset; two songs measured, so per-song spread is unknown;
- the lead-in tempo segment's effect on the game's "ready/go" timing;
- Solo 2000's audio choice is by beat matching, not by the game's own lookup;
- `.lmp` and `.per` contents; record bytes 7, 9 and 12.
