# Remastering stock songs

Goal: the same game with better audio, art and movies. Charts, timing and song set don't change.
Sources go in `<workspace>/remaster/` (usage: `tools/disc/README.md`); the build converts them,
aligns the audio to the stock track, and checks the hardware limits below.

## Hardware ceilings (measured)

### Audio

| Limit | Value | How it was measured |
|---|---|---|
| Stock format | 112 kbps joint stereo, 44.1 kHz, every track | ffprobe over all 488 `DAT` entries |
| Preload cache (`FUN_800b02a0`) | 0x1300000 bytes **minus the largest track** | decompile; build-report `preload` |
| Stock use | E sounds 2.9 MB (level 0) + previews 14,587,894 (level 1); largest track colo 1,568,918 → 866,888 bytes free | `build` on a stock workspace |
| Largest full track that keeps previews preloaded | ≈ 2.43 MB ⇒ about 160 kbps for a 112 s song, 192 kbps for ≲ 95 s | arithmetic from the above; ichi at 160k leaves 357,216 bytes |
| Previews | stay at 112 kbps: they all sit in the cache, so any growth comes straight off the budget | — |
| 160 kbps joint | plays correctly, judged identically to stock (AAA) | `synctest`, ichi Basic |
| 320 kbps joint / stereo | decodes cleanly: every 3 s window of the recording matches the built MP3 (min r 0.80 in the intro, median 0.962, same as 160k); judged Marvelous throughout the part recorded | recording correlation; see "320 kbps" below |

The cache rule is all-or-nothing per priority level: the game loads level 0 (E sounds), then level
1 (all previews), stopping at the first level that doesn't fit. A remaster that grows the largest
track shrinks the cache for everything else, so the build picks the full-track bitrate
("auto": the highest of 320/256/224/192/160/128/112 that fits) and **refuses** a build in which the
previews would stop preloading (`--allow-streamed-previews` overrides it, for tests).

### Art

| File | Stock format | Remaster output |
|---|---|---|
| `<code>_th.tim` banner | 8bpp CLUT, 256×80 | 256 colours, libimagequant + Floyd–Steinberg from any-size art (cover crop) |
| `<code>_ta.tim` small banner | 8bpp, 128×40 | from `banner_small.png`, else the banner |
| `<code>_nm.tim` title strip | 4bpp, 192×32, opaque (coloured text on black; black vanishes on screen) | 16 colours, contained, composited on black |
| `<code>_bk.cmt` background | 8bpp 320×240 (TIM layout) | 256 colours, cover crop |

The TIM keeps the stock file's VRAM position and CLUT location, so the game's loader sees the same
shape. A 16-bit direct-colour banner (no CLUT) can be built with `"experimental_16bit": {"banner":
true}` in settings.json; see "16-bit art" below for what the game does with it.

### Movies

Clips are 80 frames of 304×176 MDEC bitstream at 15 fps, each frame in a fixed 8 KB slot
(`sbs.py`). Stock clips fill the slot (frame median 8,064 bytes) at quantiser median 7
(p10/p90: 2/12). The slot, not the encoder, is the ceiling:

| Source (80 frames) | BS v2: qscale / PSNR | BS v3: qscale / PSNR |
|---|---|---|
| Synthetic fractal zoom (high detail) | 9 / 23.39 dB | 8 / 23.52 dB |
| Live-action music video | 18 / 22.03 dB | 17 / 22.21 dB |

v3 (better DC coding) gains one quantiser step, about 0.15 dB. The game decodes in software
(Konami's decoder, v2 tables); v3 isn't tested in the game, so the default stays `v2`
(`movie_codec` setting). Best results come from sources that are already 304×176-friendly (4:3
crop, little noise, no fine film grain) and from choosing the clip's 5.3 s with `movies` settings
(`start`, `speed`). Frame rate is fixed by the movie script: op 4 restarts the clip every `arg`
beats, so a replacement clip should loop well at the song's tempo.

## Alignment

`remaster.align(stock, source)`:

1. coarse cross-correlation of the whole song at 4 kHz (finds any offset, either sign);
2. five 2 s probes at 15/35/55/75/90 % of the song, each searched ±50 ms at 44.1 kHz with a
   parabolic sub-sample peak and a Pearson correlation;
3. the shift is the median of the good probes. The build refuses when fewer than 4 probes reach
   `min_correlation` (0.5), when they drift more than `max_drift_ms` (1 ms), or when the start
   matches and the end doesn't (a different speed or edit). `offset_ms` forces an offset.

Then the source is encoded with the arcade MP3 rules (`docs/sm-import.md`): no LAME Info frame,
start 1105 samples early for the encoder+decoder delay, exactly the stock length. Loudness is
matched to the stock track by RMS, capped so peaks stay under 0 dBFS. The preview is re-cut from the
remaster at the stock preview's position (found by correlating the stock preview against the stock
full track), with the stock length and 0.3 s / 1.5 s fades.

Measured on a synthetic remaster of ichi (stock track delayed 347.1 ms, EQ'd, +2 dB, resampled to
48 kHz FLAC): found +347.09 ms (error −0.31 samples, 7 µs), r = 0.978, drift 0.001 ms, 0.9 s.
A different song is refused (r ≈ 0.1); the same song 0.1 % faster is refused (r 1.0 at the start,
0.07 at the end).

## Verification in MAME

Build with `remaster/ichi/{audio.flac, banner.png, title.png, background.png}` plus
`remaster/movie/jfnmba.mp4` (generated fractal clip), all made locally, then `synctest.py --song
ichi --chart single/basic` (latency 50 ms) against a stock build played the same way:

| Build | Grade | Marv / Perf / Great… / Miss | Max combo | Score |
|---|---|---|---|---|
| stock | AAA | 105 / 72 / 0 / 0 (1 OK) | 180 | 462 |
| remaster, 160 kbps (auto) | AAA | 111 / 66 / 0 / 0 (1 OK) | 180 | 468 |

The remastered song plays with its new banner on the wheel, the new background and the generated
clip in the movie slots, and judges the same as stock (all Marvelous/Perfect; the split moves by a
few notes between any two runs). Recording correlation against the built MP3 is ≥ 0.84 in every
3 s window after the intro (median 0.962; stock 0.970), so there are no dropouts.

A stock build (empty remaster folder) differs from the original flash only in the checksum and
padding areas (4,154 bytes inside 0xfe0000–0xfe4000 / 0xfef000–0xff0000; 8C identical).

### 320 kbps

Both 320 kbps joint stereo and 320 kbps plain stereo play to the end with no dropouts: the MAME
recording matches the built MP3 in every 3 s window, exactly as 160k does. So the MP3 decoder isn't
the limit; the preload cache is. A 101 s song at 320k is 4.0 MB, which leaves too little cache
for the previews (level 1 isn't loaded; build-report `levels_loaded: 0`). In those builds the
song wheel behaves differently: the harness's wheel navigation picked other songs before ichi
(probably because previews then stream from the disc). The 420 s run reached ichi as stage 2 and
judged Marvelous through combo 123 before the recording ended; the 600 s reruns played ichi again
as the Final stage after calibrating on an earlier play, so their result screens aren't
meaningful. This is why the build refuses such libraries by default, and why "auto" stops at the
bitrate that keeps the previews preloaded.

### 16-bit art

A 16-bit direct-colour `_th.tim` (no CLUT, 256×80, same VRAM origin) displays correctly on the
song-select screen: the test gradient came through without palette banding. It's twice as wide in
VRAM (256 halfwords instead of 128), so it can overwrite whatever sits next to the banner in VRAM.
That wasn't seen on the select screen but isn't proven safe, so it stays opt-in
(`experimental_16bit`); the default 256-colour conversion with dithering is close for photographic
art.

## Gaps

- 320k with smaller previews (e.g. 96 kbps previews to make room) isn't measured; the
  `preview_bitrate` setting only re-encodes remastered songs' previews.
- BS v3 movies aren't tried in the game.
- 16-bit art: only the big banner is tested, on one screen; VRAM neighbours unchecked.
- A stock preview that isn't cut from the full track (correlation under 0.5) is kept as it is,
  not remastered; the build says so.
