# StepMania import

`tools/disc/smimport.py` converts a StepMania song folder (`.sm`, or a simple `.ssc`) into a DDR
Extreme song: `all.csq`, the four song images and an audio plan. `tools/disc/smcheck.py` checks the
result on its own. It shares no conversion code with the importer: it re-reads the `.sm`, recomputes
every note time, decodes the built bytes and compares them note by note. `tools/disc/csq2sm.py`
exports shipped charts to `.sm` and runs the round-trip test.

```sh
python tools/disc/smimport.py "Song/Song.sm" --out Source/new/song --code newx   # all.csq, TIMs+PNGs, MP3s, import.json
python tools/disc/smcheck.py  "Song/Song.sm" Source/new/song                     # PASS/FAIL report
python tools/disc/csq2sm.py export radu Source/sm/radu                           # shipped chart -> .sm
python tools/disc/csq2sm.py roundtrip                                            # all 241 songs
```

From Python, `smimport.convert(path, template=None, ...)` returns the `Csq`, its bytes, the
images, `AudioPlan(pad, preview_start, ...)`, the video file name from `#BGCHANGES`, the foot
ratings and display BPM for the mdb record, and the warnings. `write_song()` writes a folder
shaped like the workspace.

## Mapping

| StepMania | DDR Extreme | Notes |
|---|---|---|
| beat *b* | position (*b* + 4K)·1024, snapped to 1/64 measure | K = `measure_shift` (below). All shipped positions are multiples of 64, and Konami's triplets sit at 320/384/640/704 within a beat. 12ths, 24ths, 48ths and 192nds move by up to 1/128 measure (about 8 ms at 150 BPM), with a warning. `grid=1` keeps full resolution; it plays correctly in MAME (below). |
| `#OFFSET`, `#BPMS` | tempo points (position, tick); a tick is 1/150 s | There's a point at position 0 (tick 0, the first sample of the MP3), one at each BPM change and one at the end event. Ticks are rounded, so a note can be off by up to half a tick (3.3 ms). |
| `#STOPS` | two tempo points at the same position (stop start, stop end) | 23 shipped songs do this. A note on the stop beat is hit before the pause, as in StepMania. |
| `#DELAYS` | a stop one grid step (1/64 measure) earlier | Approximation, with a warning. |
| `#WARPS`, negative BPM | refused | A zero-time segment never occurs in shipped data. |
| `1` tap, `2`…`3` hold | step bit; freeze = head bit + a zero step at the tail with an arrows byte | Tail records go right after their head record, one per arrow, in arrow-bit order. Head records strictly increase in position. All 1,638 shipped charts follow these rules. |
| `4` roll | freeze | Warning. |
| `M` `L` `F` `K` | dropped | Warning with counts. |
| dance-single columns L D U R | bits 1 2 4 8 | Checked: A, PARANOiA, TRIP MACHINE and MAKE IT BETTER from a real `.sm` give note data identical to the shipped `aaaa`, `para`, `trip` and `make`, for every chart. |
| dance-double 8 columns | bits 1..0x80 (2P = 0x10..0x80) | |
| Beginner / Easy / Medium / Hard / Challenge | beginner / basic / difficult / expert / challenge | Old names (Light, Standard, Heavy, Oni…) are accepted. Edit charts, double Beginner and other step types are ignored with a warning. |
| `#TITLE` `#ARTIST` | `_nm.tim` 192×32 4bpp, rendered yellow-on-black in the shipped style | Uses Arial Bold, or Noto Sans CJK for non-Latin titles. |
| `#BANNER` | `_th.tim` 256×80, `_ta.tim` 128×40 | Cover-cropped when the aspect is within 15 % of 3.2:1. Otherwise the whole banner is shown over a blurred copy of itself. With no banner, a text banner is generated. |
| `#BACKGROUND` | `_bk.cmt` 320×240 | Cover-cropped. Falls back to the jacket or a blurred banner. |
| `#MUSIC`, `#SAMPLESTART` | `AudioPlan`, then `full.mp3` / `preview.mp3` | Preview length is 8.65 s, the length of every shipped preview. |
| `#BGCHANGES` video | `ImportResult.video` (name only) | Movies (`MOV/*.SBS`) aren't converted. |

## Events and lead-in

Every shipped song has six events: 0x0401 and 0x0102 at position 0, 0x0202 and 0x0502 at the
start (measure 1 in 182 songs), 0x0302 one beat before the end (175 songs), and 0x0402 at the end.
The importer writes these with the start at measure 1. The end goes 2 beats after the last note
or freeze tail, rounded up to a beat (shipped songs leave 0 to 24 beats, usually 2 to 3). If that
lands after the end of the audio, the end is pulled in.

`measure_shift` K is the fewest whole measures that leave `lead_in_beats` (default 4) between the
start event and the first note. Shipped charts leave at least 2, usually 8.

**Audio sign convention:** StepMania puts beat 0 at −`#OFFSET` seconds in its audio file. Position
0 must be the first sample, so the audio needs
`pad = OFFSET + K · 240 / bpm0` seconds: prepend silence when it's positive, trim from the start
when it's negative. `render_audio()` applies the pad with ffmpeg (44.1 kHz stereo, 160 kbps).

## Template and background chunks

Chunks 4 and 5 are background-animation timelines. Their layout is `u16 head, u16 n, u16 0, i32
position[n]`, followed by a payload:
- Chunk 4: one byte per entry, and the first position is −99999.
- Chunk 5: a variable payload.

Their positions are in measures, so they follow any tempo, and they end 0 to 24 beats before the
song's end event. The importer copies them unchanged from a template song. By default that's the
shortest shipped normal song at least as long as the new chart, so the animation runs to the end.
Image TIM headers are the same for every shipped song apart from three 33-row title images.

## Missing charts

Normal shipped songs have all seven of single and double Basic/Difficult/Expert plus single
Beginner, and some add Challenge. Challenge-only songs carry only those chunks and have rating 0
for the rest in the mdb. With `fill_missing=True` (the default), a missing slot is filled with the
nearest difficulty of the same style. If there are no double charts at all, a single chart goes on
the 1P side. `ImportResult.ratings` gives the mdb feet (1–10, with 0 for no chart). Beginner has no
rating field.

## Size ceilings

- The largest shipped `all.csq` is 22,212 bytes. Anything over that gets a warning.
- Over 32 KiB the import is refused unless `allow_oversize=True`. This is a provisional ceiling:
  the game's chart buffer size isn't known yet. A 45,316-byte chart played fine in MAME (below).
- The most step records in a shipped chart is 618. Anything over that gets a warning.

## Results

- **Round trip** (`csq2sm.py roundtrip`, all 241 shipped songs: export to `.sm`, import, compare):
  - 238 are byte-identical.
  - 3 (`jamj`, `memo`, `stoi`) have their last tempo point before the end event, and the game
    extrapolates past it. The import puts that point at the end event instead, so the timing is the
    same but the points differ.
  - `smcheck` passes 240. The exception is `memo`: by extrapolation its end event is 3.2 s past the
    end of its audio. That's shipped data; see the open questions.
- **Real `.sm` files** (13 DDR 1st–3rd mix songs from TreadmillGenerator): all pass `smcheck`. The
  worst note error is 3.0 ms.

## Open questions

- `memo`: what the game does past the last tempo point.
- The game's real chart buffer size (45 KB worked; see below). Nothing larger was tried.
- What the game picks on BEGINNER when a song has no Beginner chart: a 209-step chart (single
  Difficult or Expert, which have the same count in the test song); the screenshots don't say which.

## Checked in MAME (2026-12-25)

Synthetic songs (a click track made by `make_sm.py`: a 2 kHz click on every beat, 4 kHz on the
downbeat, and charts written to test one thing each), imported with `library add`, built into one
EXTREME build with `--open-on` listing them, and played with `synctest.py` (every note pressed at its
time). Everything is under `Source/agents/mame-checks/` (`tools/` has the generator and the
scripts; `run-<code>/` has each run's log, snapshots and recording).

| Case | Song | Result |
|---|---|---|
| An imported song in game | `zclk`, 150 BPM, all eight charts, 64 grid | Plays to the result screen. Single Basic (109 steps, 9 freezes): **109 MARVELOUS of 109**, all 9 freezes OK, when presses are 38 ms after the clicks in the recording. Presses at 23 ms: 52 MARVELOUS + 57 PERFECT, all FAST; at 53 ms: 77 + 32, all SLOW. So the judging centre is about 38 ms after the audio, against about 50 for stock `ichi` in the same harness ("Sync in the game" above), inside the MARVELOUS window. |
| LAME encoder delay | `zclk` | Not late. The built `full.mp3`, decoded raw (it has no Info frame, so ffmpeg skips nothing), has every click within 0.05 ms of its beat. In the game the song is judged as above, so the arcade decoder plays it with no extra delay beyond what `render_audio` already removes. |
| Positions off the 1/64 grid (`grid=1`) | `zoff`, 50 BPM; every note 1/192 measure (25 ms) off the 64 grid: 12ths, 24ths, 48ths, 192nds | **203 MARVELOUS, 5 PERFECT (SLOW), 0 FAST**, full combo, 208 steps. Snapping to the 64 grid would put every press 25 ms off (PERFECT, half FAST), so the game uses the full-resolution positions. The arrows also show at their places. `grid=1` works in game; the default (64) stays, as it matches every shipped chart. |
| Over 32 KiB | `zbig`: 8 charts × 992 steps (16th streams, 64 measures), `all.csq` **45,316 bytes** (imported with `allow_oversize=True`; `smcheck` fails it on size, which was overridden for the test) | Loads, plays and reaches the result screen: the harness's judgments add up to all 992 steps of single Basic. Then a second stage. So 45 KB and 992 steps per chart work. `all.csq` loads to `0x802de000` (`FUN_800a85ec`), and the decompiled program names no other address up to `0x803fff00`. The 32 KiB refusal stays as a cautious default. |
| A missing Beginner chart | `zbeg`: no Beginner, `fill_missing=False` | The song is on BEGINNER's wheel and plays to the result screen, but the game plays a **209-step chart** (as single Difficult and Expert are), with freezes, not an easy one. The radar shows "No Data". So `fill_missing=True` (the default: Beginner = a copy of Basic) is the right choice. |
| Cabinet lamps of imports | all of the above | See [lights.md](lights.md#spin-offs-stepmania-imports-per-bit-order-2026-12-25). |

Notes on the harness:
- `synctest.py`'s calibration can't find a click track in the recording (it's periodic), and on
  `zoff` it found a start two pattern cycles off. These runs set `--delay` by hand: the click phase in
  the recording, with the measure taken from the cabinet lamps (which lag the audio by a constant
  90 ms; [lights.md](lights.md)).
- `navigate.lua` now logs the highlight time with four decimals; `synctest.py` adds the delay to
  that, so a delay worked out from an older one-decimal log is off by the rounding.
- To play BEGINNER on EXTREME, keep the profile from poking LIGHT (for example
  `DDRS_SCENE_POKE=fff0:800f00b0=0`, a scene that never occurs). Poking `800f00b0=0` instead left the
  game on the "Let's move on" loading screen for the rest of the run, also with a song that has a
  Beginner chart.
- The `library add` onset check reports +177 ms on these click tracks (and −122 ms on `zbig`). The
  clicks are exact (above), so that check is unreliable on a bare click track. It isn't an importer
  bug.

## Sync in the game (measured 2026-12-19)

> **2026-12-26:** these runs used the highlight time rounded to 0.1 s, so each song's presses were
> up to ±50 ms off by a fixed amount (see [mixes-newer.md](mixes-newer.md), "Sync of imported
> charts"). The ichi/KUNG FU comparison and the 50 ms latency need a rerun. With exact times, stock
> ichi grades AAA (157 MARVELOUS, 20 PERFECT SLOW) at 50 ms.

`tools/synctest.py` plays a chart in MAME by pressing every note at its time, measured from where
the song's audio really starts in the recording. Then it reads the judgments on the result screen.

- **MP3 encoding fix.** LAME writes an "Info" frame and 1,105 samples of encoder delay. ffmpeg
  skips both; the arcade's decoder plays them, so the first imports reached the game ~51 ms late
  (every step GREAT + SLOW). `render_audio` now writes no Info frame (`-write_xing 0`) and starts
  the source 1,105 samples early, so the raw decoded stream starts with the song's first sample.
- **Result.** The game's judging centre, compared with the beats as heard (onsets, `onsets.py`):

  | Song | Beats vs notes | Judging centre vs notes | Judged after the beat |
  |---|---|---|---|
  | ichi (stock) | +38 ms | ≈ +63 ms (+50: 33 Fast, +75: 28 Slow) | ≈ 25 ms |
  | KUNG FU FIGHTING (import) | −23 ms | ≈ −4 ms (0 ms: 72 Marvelous, 3 Slow) | ≈ 19 ms |

  So an imported song is judged within about 6 ms of a stock song against the music: inside the
  Marvelous window. The bitrate doesn't matter (112 and 160 kbps measured the same).
- **Harness latency.** Pressing exactly at the recorded audio grades the stock song C (all GREAT +
  FAST). `synctest.py` therefore presses 50 ms later on EXTREME (`--latency-ms`; the older engines
  have their own, docs/mods.md "Autoplay timing").
- **Import check.** `library add` measures where the music's beats fall against the notes. The
  imports median is −14 ms (12 of 13 songs within −26..+9 ms). It warns beyond ±45 ms: Butterfly's
  `.sm` has no `#OFFSET` and its beats land +188 ms from the notes, so it's off in StepMania too.

## Videos

A song folder's video (the first video in `#BGCHANGES`, else `#BACKGROUND`) becomes background
movies (`tools/disc/songmovie.py`):

- At `library add`, the song is cut into 8 measure-aligned parts and one 80-frame clip is encoded
  per part. Each clip covers up to 8 s of the video from where that part starts (12 beats at 116
  BPM), and it loops beat-locked (op 4) until the next part.
- At `build`, songs get clip names from a free pool, since new names need a program patch. The
  pool is the 4 disc clips no stock song uses (`jsbapa jsrera jstera juhmsa`), plus every clip used
  only by removed songs. Names are shared out evenly; a song with fewer names than parts reuses
  clips. A song that gets none keeps its template's stock movies.
- Tested in MAME: That's The Way (I Like It) on Light played its own video across 4 clips.

