# Background movies (`MOV/*.SBS`)

How the dance-stage background movies are stored, how a song picks them, and how to
make new ones. Worked out on 2026-12-19 from the disc, the decompiled main program
(`Source/work/game_8gp.c`, Ghidra) and MAME runs. Claims are labeled **observed**
(seen in data, code or MAME), **derived** (computed from observed facts) or
**inferred** (consistent with what we saw, not confirmed).

Tool: `tools/disc/sbs.py` (info, decode to PNG, encode from any video, list each
song's movie timeline, replace a movie in an ISO).

## File format

| | |
|---|---|
| Container | None. The file is a run of fixed 8,192-byte slots, one video frame per slot, zero-padded (observed). |
| Frame | A PlayStation MDEC bitstream ("BS") frame: `u16 code count/2, u16 0x3800, u16 qscale, u16 version`, then the VLC data (observed). |
| Version | BS **v2** in every one of the 28,237 frames on the disc (observed). qscale varies per frame, 1–31. |
| Resolution | **304 × 176** (19 × 11 macroblocks). Observed: ffmpeg decodes exactly 209 macroblocks per frame, and the game sets up its decoder with `FUN_800707a8(0x130, 0xb0, 4)` (304, 176, 4 sectors per frame). |
| Frames | 80 per gameplay clip: 655,360 bytes / 8,192 (observed). One clip has 3 empty slots. Each frame uses at most 8,064 bytes (4 × 2,016: they were cut from STR sectors) (observed). |
| Audio | None (observed). |
| Frame rate | Not stored. The game chooses the speed per timeline event (see below). psxavenc writes `.sbs` at 15 fps, but that only matters for how source video is sampled. |

`ZZENDA.SBS` (the ending movie, 14,745,600 bytes) is the same format with 16,384-byte
slots: 900 frames of 304 × 176. The ending code (`FUN_8006abb0`) sets 8 sectors per
frame with `FUN_80072f2c(0x130, 0xb0, 8)` and opens `/MOV/ZZENDA.SBS` directly (observed).

Some clips hold more than one scene. For example, `JBAACF` frames 0–30 are a city and
frames 40–79 are butterflies (observed). Timeline events can start at a given frame,
so a song can use part of a clip (inferred from the event argument values, below).

Decode check:
`python tools/disc/sbs.py decode Source/agents/movies/JBGRAA.SBS out.png --sheet`.
`sbs.py` wraps the frames in fake CD-XA STR sectors so ffmpeg's `psxstr` demuxer and
`mdec` decoder handle them.

### The 10 shared clips in flash

Besides `MOV/`, the onboard flash has 11 clips in the same 80 × 8,192 format under
`data/movie/common/`. The game builds their names with `"data/movie/common/%s.sbs"`
from the list at `PTR_s_ccclca_800dafa8`:
`ccclca ccclma cccuba ccddra ccdrga ccheaa ccitaa ccltaa ccrgca ccsaca` (observed in
the program). They're 10 of the "movie-sized" unnamed files in the flash manifest
(derived by hashing the paths):

| Clip | Flash file | | Clip | Flash file |
|---|---|---|---|---|
| ccclca | `_unnamed/7ea70756.bin` | | ccheaa | `_unnamed/2a4cb035.bin` |
| ccclma | `_unnamed/60e05753.bin` | | ccitaa | `_unnamed/90114042.bin` |
| cccuba | `_unnamed/54f8b276.bin` | | ccltaa | `_unnamed/323eaefc.bin` |
| ccddra | `_unnamed/0f40186b.bin` | | ccrgca | `_unnamed/300eb338.bin` |
| ccdrga | `_unnamed/83fc596f.bin` | | ccsaca | `_unnamed/09974a92.bin` |

`data/movie/common/cddana.sbs` is the 11th. The shared clips are abstract loops
(stars, hearts, particles, and so on) that many songs cut between.

## How a song picks its movies

### 0. In short: the chart file picks them, not the song record

Worked out and checked in MAME on 2026-12-25 (Source/agents/re-movie-select/).

- **The only per-song input is the song's own `data/mdb/<code>/all.csq`, chunk type 5**
  (section 2). Nothing in the mdb record (`icon`, `series_id`, `unk_0a`, flags) takes part
  (observed: the chain below reads the record only for its code).
- The chain (observed in the program):
  1. `FUN_80075ccc` (stage start) calls `FUN_800a85ec(_DAT_800f002c)`. `_DAT_800f002c` is the
     current mdb record; `FUN_800a85ec` uses only its code (`+0x00`) to build
     `data/mdb/<code>/all.csq` and loads it to `0x802de000`.
  2. `FUN_80067d88(0x802de000)` walks the chunks to the first type 5 and keeps it in
     `DAT_800dafd8`. If there's none, or its first `u16` isn't 0, the song has no movie
     timeline. It then resolves the name list through the program's name table (section 1,
     `FUN_80073e84`) into `{3, lba, size}` entries at `DAT_800dafd4 + 0xc + 12·k`
     (k = selector 0–10), the 10 shared flash clips into `DAT_800dafd4 + 0x9c + 12·j`, and
     `cddana` into `DAT_800dafd4[0x24..0x26]` (`{5, sector, size}`).
  3. Every frame `FUN_80049df0` calls `FUN_80068224`, which finds the current event by
     beat position and plays the entry its selector names. Without a type-5 chunk it calls
     `FUN_80067c34` (the song's `_bk` still) instead.
- **Stage mode overrides the movies.** `DAT_800f004e` = 1 shows the 3D dancer stage and no
  movie (`FUN_80049df0` skips `FUN_80068224`). It is set on the difficulty screen
  (`FUN_8002709c`, `FUN_800271ec`) when an active player's byte `+0x88` (player blocks at
  `0x800f0028`, stride `0x1427c`) is 7, outside Nonstop (`DAT_800f0048 == 0`) and with
  `DAT_800f003c != 2` (observed in code). 7 is BEGINNER (inferred: BEGINNER shows the stage in
  MAME, LIGHT shows movies).
- **The low-life clip is `cddana`.** When the average life is low (`iVar6 < 0x46` in
  `FUN_80068224`, with the conditions there), playback leaves the timeline and plays
  `DAT_800dafd4[0x24..0x26]`, which is `data/movie/common/cddana.sbs`: an open mouth with
  the word DANGER baked into the video (observed: decoded `cddana`, and the same frames on
  screen in MAME, below).
- **To change a song's movies, edit its chunk-5 name list** (`sbs.py clips`, below), or
  edit the timeline itself for different cuts. Different names must be among the program's
  353 (section 1); an unknown name plays `JBAACF`.

```sh
python tools/disc/sbs.py clips Source/workspace/files/data/mdb/radu/all.csq                 # show
python tools/disc/sbs.py clips Source/workspace/files/data/mdb/radu/all.csq JMTDOA JMTRAA JMTENA JMTPAA
```

`clips` replaces the list in the workspace file (the builder picks it up on the next build),
keeps the timeline, refuses fewer names than the timeline's highest song selector needs or
more than 11, and checks each name against `MOV/` on the source disc.

### 1. The program's list of disc movies

`FUN_80073c04` (and the twin `FUN_80073c0c`) runs at startup. It walks a list of
**353 six-letter names** at `PTR_DAT_800eb960` in the main program (`jbaacf`, `jbaacn`, …,
`jutrah`) (observed). For each name it:

1. builds `/MOV/<NAME>.SBS`,
2. looks it up on the CD with `FUN_800d1dcc` and gets the LBA and size,
3. stores `{packed name, lba, size}` in a RAM table at `0x801afbf8` (12 bytes per entry,
   room for **0x162 = 354** entries; observed).

A name that isn't found prints `[%s] not found.` and is skipped (observed). The packed
name is 5 bits per letter (`a` = 0), first letter in the high bits.

**Consequence (derived):** the set of disc movie names is fixed in the program. You can
replace any `MOV/*.SBS` file's contents freely, but a new name needs a program patch:
the name list, and the RAM table, which is full at 354 entries and is followed
immediately by the cache-slot table at `0x801b0c98`. `tools/patch/movienames.py` is that
patch (below, "More names").

More detail on the list and the table (observed in the program, 2026-12-25):

- The list is 354 pointers: 353 names and a last one to an empty string, which ends the loop.
  The strings are 8-byte slots at `0x800148c0`–`0x800153c8`. The loader copies at most 6
  letters, uppercases them and writes them over `"/MOV/"` at `0x800153c8`, then appends
  `".SBS"` (`0x800153d0`) with `FUN_8001c4fc`. Nothing else in the program refers to the
  strings or the pointers (whole-program scan for data words and `lui`/`addiu` pairs).
- `FUN_80073c0c` is not a second function: it is `0x80073c04` + 8, inside the loader. Nothing
  calls it. The loader has one caller (`0x8001bf74`, at boot).
- The lookup `FUN_80073e84(name6, &lba, &size)` packs the six letters and searches the table
  linearly. It stops at the first zero entry. **An unknown name gets entry 0's clip
  (`jbaacf`)** and returns -1. Song setup ignores the return value.
- One more routine reads the table: `FUN_800746c0(buf, index)` writes an entry's name as text.
  Nothing calls it.
- `FUN_800d1dcc` keeps the last directory it read, so the 353 lookups read `MOV/` once.

### 2. The song's timeline: chunk type 5 of `all.csq`

Each song's chart file has a type-5 chunk, which `tools/disc/csq.py` keeps as raw
bytes. `FUN_80067d88` (song setup) finds it, and `FUN_80068224` (called every frame)
plays it (observed). Layout after the chunk's `u32 length, u16 type`:

```
u16 0                     must be 0 (the game ignores the chunk otherwise)
u32 n                     number of events
i32 position[n]           measure × 4096, same units as the step charts
u32 command[n]
u32 m                     number of song clips (1–8 seen; the code allows 11, selectors reach 10)
u32 name[m]               clip names, 5 bits per letter, FIRST letter in the LOW bits;
                          a value ≥ 27 ends the name
```

All 241 songs have this chunk. Every name in them is one of the 353 disc names. Only 4
disc clips are used by no song: `jsbapa jsrera jstera juhmsa` (observed).

**Command word:**

- **byte 1, clip selector** (observed in `FUN_80068224`):
  - `0–9`: index into this song's name list.
  - `0x14–0x1D`: shared flash clip `ccclca…ccsaca`.
  - `0x28`: `cddana`.
- **byte 0, operation:**
  - The high nibble is the op. Values seen: 1 (3,927), 4 (2,431), 5 (271), 6 (409),
    9 (241, one per song: the last event), 2, 3.
    - **Op 4** maps the song's beat position to a frame: `frame = (elapsed / (arg × 1024))
      × frames mod frames`, so the clip plays exactly once every `arg` beats, locked to the
      music (observed in code; 1024 = one beat).
    - **Op 5** chains with the previous events into a sequence (observed loop over `>>4 == 5`).
    - **Op 9** stops or holds (inferred).
  - Bits 2–3 set the direction: 0 or 1 forward, 2 backward (observed: `FUN_80072f88` step sign).
  - Bits 0–1 set the play mode (2 = ping-pong, inferred).
- **byte 2, argument:** beats per pass for op 4 (4, 8, 16 typical), or a start frame for op 1
  (values up to 80) (inferred from the value distribution).
- **byte 3:** always 0.

Example: `python tools/disc/sbs.py songs --code radu` (GRADUATION):

```
radu: JBGRAD JBGRAA JBGRAC JBGRAB
  measure    9.00  op 0x45  jbgrad           arg 8
  measure   13.00  op 0x15  flash:cccuba     arg 0
  measure   17.00  op 0x45  jbgraa           arg 8
  ...
  measure   51.00  op 0x95  flash:ccclca     arg 0
```

**So:** movie choice is scripted per song and isn't random. A song's own clips usually
have names that share a prefix (`jbgra*` for GRADUATION). Many songs also reuse popular
clips: `jehall` appears in 16 songs, `jfhtaa` in 15 (observed). The shared flash clips
are cut in between.

The playback code also has a performance branch: when the players' life gauges are low,
it stops following the timeline and pins a clip and speed (the
`iVar6 < 0x46` / `DAT_800dafd4 + 0x98` path). The clip is `cddana`, the DANGER mouth
(observed in MAME on 2026-12-25, see section 0).

### 3. Loading and caching

- Before the song starts, `FUN_80067d88` resolves each name to `{lba, size}`
  (`FUN_80073e84`) and starts loading up to 8 clips into **8 cache slots**
  (`DAT_801b0c98`, 20 bytes each, LRU by `FUN_80074514`) (observed).
  - In detail (observed in `FUN_80067d88`): it unpacks every name of the chunk-5 list into six
    lowercase letters (a 5-bit value of 27 or more becomes a 0 byte and ends the list), then for
    up to 11 names calls `FUN_80073e84`, stores `{lba, size}` in the song's clip list
    (`DAT_800dafd4 + 0x10 + 12·k`), clamps the size to `0xA0000`, and finds a cache slot by
    **LBA** (`FUN_800745a0`). So a clip is known to the cache by where it is on the disc, not
    by its name; two names for one file would share a slot.
- A clip's size is clamped to `FUN_8007445c()` = **0xA0000** (655,360 bytes) (observed).
- `FUN_80074424` places the slots at `0x3000 − 0x140·(k+1)` for k = 0–7, in 2 KB sector
  units (observed). 0x140 sectors is exactly 0xA0000 bytes, and the 8 slots span sectors
  0x2600–0x3000, which is 0x1300000–0x1800000 bytes (derived).
  - This is the digital I/O board's RAM, directly above the 0x1300000-byte MP3 preview
    cache in `docs/disc-map.md` (inferred: the numbers fit exactly).
  - The board streams MDEC frames from there.
- Frames per clip = size / (sectors per frame × 2048) (`FUN_80072eb4`, `FUN_80072e60`).

## Limits

| Limit | Value | Source |
|---|---|---|
| Resolution | 304 × 176 for gameplay (the code accepts ≤ 320 × 240) | `FUN_800707a8` call, range checks in `FUN_80072f2c` |
| Frame slot | 8,192 bytes (4 sectors) for gameplay, 16,384 for ZZENDA (accepts ≤ 8 sectors) | same |
| Clip length | ≤ 0xA0000 bytes = **80 frames** (anything longer is truncated on load) | `FUN_8007445c`, clamp in `FUN_80067d88` |
| Clips per song | ≤ 8 cached at once, selectors 0–9 | slot table, selector check |
| Disc clip names | 353 named in the program, RAM table cap 354; **1,020** with `tools/patch/movienames.py` | `PTR_DAT_800eb960`, `0x162` loops |

**DVD (derived):** clip size, not disc space, is what limits movies. A file larger than
655,360 bytes would load only its first 80 frames. Longer or larger clips need program
patches:

- raise the `0xA0000` constant,
- re-lay out the 8 cache slots in I/O-board RAM, which competes with the preview cache,
- for more than 354 names, move the RAM name table (done: "More names", below).

## More names: `tools/patch/movienames.py` (older mixes' clips)

Songs imported from MAX, MAX2 and EuroMIX 2 name clips that aren't in EXTREME's list (MAX
216, MAX2 271, EuroMIX 2 26 names; 323 different ones over all their exports). The 34 songs
of theirs that EXTREME hasn't (so that `add-mix` imports them) need 64 new names. The patch gives
the program more names; the build copies the clips onto the disc.

**The patch** (EXTREME PRO program only; each changed word checked against its stock value):

1. **Name list:** packed u32 names (the RAM table's key, first letter in the high bits) replace
   the strings and pointers: 706 words at `0x800148c0` and 354 at `0x800eb960`. A zero word
   ends the list. The stock 353 come first, so entry 0 (the fallback clip) is still `jbaacf`.
2. **Loader:** `FUN_80073c04` is rewritten in place (89 of its 160 words; the rest are nops). For each name it
   builds `/MOV/<NAME>.SBS` from the stock strings at `0x800153c8`/`0x800153d0` (so
   `cdfolders.py` still renames the folder), calls `FUN_800d1dcc`, stores the entry, calls
   `FUN_8002a9f0` like the stock loop, and prints `[%s] not found.` for a missing file. It zeroes
   the rest of the table.
3. **RAM table:** moved to `0x801fd000`–`0x801fffd0`, **1,020 entries**. The region is boot
   leftovers that no instruction refers to, **except two 24-byte records at `0x801fffd0` and
   `0x801fffe8`**, which the program uses (Ghidra names `DAT_801fffd0`, `DAT_801fffe8`; observed
   being written in MAME during a second stage). So docs/song-cap.md's "0x801fd000–0x80210004
   never referenced" is not quite right for its last 48 bytes below `0x80200000`. The file-table
   patch's directory buffer starts at `0x80200000`.
4. **Lookup** `FUN_80073e84` and `FUN_800746c0` point at the new table, bound `0x162` → 1,020.

Capacity: 1,020 names, so 667 more than stock; every older-mix clip name in the exports is 323.

```
python tools/patch/movienames.py check  <8GP>          # stock / patched (N names) / unknown
python tools/patch/movienames.py names  <8GP>          # the names the program loads
python tools/patch/movienames.py apply  <in> <out> NAME...
```

**The build** (`ddrshine.py build`, EXTREME, on by default; `--mix-movies off` turns it off):
`tools/mixes/mixmovies.py` looks at every song imported with `library add-mix`. The importer
(`mix_import.repair_movie`) swapped each clip name EXTREME doesn't know for a popular stock clip,
keeping the timing. The build compares the song's chart with its export's own chart. If the
timelines are equal, then for each swapped name whose clip is on the SuperDisc DVD (searched in the
song's own folder first, then `6TH/` MAX, `7TH/` MAX2, `E2/` EuroMIX 2; the same name holds the
same bytes in every folder, apart from `jedjta`, which EXTREME's MOV already has), the build:

- puts the original name back (`sbs.set_song_clips`);
- adds the file to the build's `MOV/` (the directory grows, so the file-table patch's 32-sector
  directory reads turn on automatically);
- applies `movienames.py` with the new names.

A clip that isn't on the DVD keeps its stand-in. Without the DVD (`DDRSHINE_DVD`), nothing changes.
A stock build is byte-identical with and without this (checked 2026-12-25).

Each new clip costs 655,360 bytes of disc and 12 bytes of RAM table; boot does one more CD
directory lookup per name (`FUN_800d1dcc` keeps the directory it read, so it's cheap).

**Verified in MAME (2026-12-25, observed).** Workspace: stock EXTREME plus `add-mix --only then
just cari` (MAX's FLASH IN THE NIGHT, MAX2's JUSTIFY MY LOVE, EuroMIX 2's CARIBBEAN QUEEN). Build:
`--open-on then --default-sort new`, giving 374 names (21 new) and 21 clips added to `MOV/`. Then
`test --song then`, with a Lua tap that dumped the RAM table and the 8 cache slots every 20 s
(`Source/agents/oldmix-movies/b2/`).

- From 60 s to the end (360 s, two stages of FLASH IN THE NIGHT), the table at `0x801fd000` held
  exactly the 374 names in the patched list, with LBAs and sizes equal to the ISO's (all 21 new
  clips found; 655,360 bytes each). It never changed, and the records at `0x801fffd0` were left
  to the game.
- While the song played, the cache slots held the LBAs of `JARETA JATSMA JAMMIA JABFCA JABFCD
  JARSTA JABFCB JABFCC`: the song's own MAX clips, in its list order.
- Screenshots during the stage show those clips: JARETA's red tunnel with cyan rings, JAMMIA's
  red arrows over stars, JABFCA's red crystal over stars. They match the frames decoded from the
  DVD's `6TH/` files (`b2/sheet_a.png` against `ref/refs4.png`). Without the build step the
  chart names stand-ins (`jfbfud jmkatb ...`), so these clips couldn't be on screen.
- An earlier build put the table's end at `0x80200000`. The game wrote into its last 48 bytes
  during a second stage, which is how the records at `0x801fffd0` were found. The table now stops
  short of them.

Not checked in MAME: JUSTIFY MY LOVE and CARIBBEAN QUEEN in play (their charts and clips were
checked in the build: names restored, files on the disc, all names in the loaded table), and a
full omnimix build with all 64 names.

Within the current limits a DVD only gives room for different content, not more of it,
unless the program is patched. Replacing all 353 clips costs the same 226 MB as today.

**Quality headroom (derived):** the originals use only 8,064 of 8,192 bytes per frame.
psxavenc fills up to 8,192 (observed; MAME plays it). Beyond that, the routes are:

- 8 sectors per frame (16 KB, as ZZENDA uses). This halves the frames per clip
  under the same 0xA0000 cap.
- A larger clip cap (needs patches).
- A larger resolution, which needs the display code (`FUN_80067c34` draws 320 × 240 from
  VRAM in 128-pixel strips) to be checked.

## Making a new movie

Encoder: **psxavenc 0.3.1** (WonderfulToolchain), the official Windows release
`psxavenc-windows.zip` (sha256 `b44a4cf5…e51`, one `psxavenc.exe`). It has an `sbs`
output type: `-t sbs [-v v2|v3] [-s WxH] [-a frame_size]`. It always writes 15 fps and
resamples the input to that rate.

```sh
python tools/disc/sbs.py encode my_clip.mp4 JBGRAA.SBS --start 12.5 --fit crop
# = ffmpeg: -ss 12.5, fps=15, crop to 4:3, scale 304x176, clone-pad to exactly 80 frames -> y4m
#   psxavenc -t sbs -v v2 -s 304x176 -I -a 8192 in.y4m out.sbs
#   then pad/truncate to 80 x 8192 = 655,360 bytes
python tools/disc/sbs.py replace Source/build/ddrshine.iso JBGRAA JBGRAA.SBS
```

- Feed psxavenc **y4m**, not MKV or MP4. With an MKV input at 15 fps it produced 81
  frames and drifted; with y4m it produced exactly 80. There's still a ±1-frame
  duplicate or drop near the start (observed with numbered test frames).
- Encode **80 frames**. Timeline events address start frames up to 80, and the code
  clamps to the last frame if a clip is shorter (`FUN_80072ad8` caller).
- `--speed` samples source time faster or slower, since 80 frames is 5.3 s at 15 fps.
  An op-4 event stretches the whole clip over `arg` beats anyway.
- Use BS v2 to match the originals. v3 wasn't tested.

To give a **new song** movies without touching the program, either:

- overwrite existing clips (every song that names a clip changes), or
- point the new song's type-5 chunk at existing names and write new content into
  clips you have reassigned (for example the 4 unused `jsbapa jsrera jstera juhmsa`,
  or the clips of a song you remove).

`sbs.pack_name` gives the 5-bit name packing for writing the chunk.

## Verification in MAME

Done on 2026-12-19 (observed).

**Setup:**

1. `ddrshine.py build --out Source/agents/movies/build --no-chd` (no workspace changes).
2. Replaced all 353 `MOV/*.SBS` in place. Each replacement is a psxavenc clip in a
   solid color showing its own name and the frame number
   (`Source/agents/movies/enc_all.py`).
3. `chdman createcd`, then `ddrshine.py test --out Source/agents/movies/build
   --script Source/agents/movies/songselect_right.lua`. That script is a scratch copy of
   `songselect.lua` that also:
   - presses **P1 Button 3** (the menu "right" button) once on the difficulty screen to
     pick LIGHT,
   - holds Start back while it does,
   - taps all four arrows every 2 frames during play so the song isn't failed.

   Env: `DDRS_COIN_AT=110 DDRS_START_EVERY=3 DDRS_SHOT_EVERY=2 DDRS_RIGHT_FROM=134.6
   DDRS_RIGHT_UNTIL=135.0 DDRS_MASH_FROM=153`.

**Results:**

- **GRADUATION (`radu`), LIGHT:** the screen shows the custom clips in exactly the
  order the decoded timeline predicts. Snapshots are in
  `Source/agents/movies/verified/snap_radu_light/`, with a contact sheet at
  `verified/radu_light_sheet.png` and a strip at `verified/radu_strip.png`. The order:
  1. the song's `_bk` still image (until measure 9),
  2. `JBGRAD`,
  3. shared clip `cccuba` (hearts),
  4. `JBGRAA`,
  5. `ccsaca` (particles),
  6. `JBGRAC`,
  7. `ccheaa` (heart tunnel),
  8. `JBGRAB`,
  9. … back to the `_bk` image at the end.
- **Frame numbers jump around** (27, 70, 31, 73 …). This fits the beat-locked and
  ping-pong modes, not linear playback.
- **psxavenc frames that use the full 8,192 bytes play fine.**
- **BEGINNER doesn't show movies.** It shows the 3D dancer stage instead.
  `songselect.lua` as committed stays on BEGINNER, so it never shows movies.
- **The attract-mode demo also plays disc movies.** It shows the custom `JMCUB*`,
  `JMHYP*`, `JMFLCA`, `JMSWR*` clips (`verified/demo_sheet.png`, plain
  `ddrshine.py test`, 420 s). They come from the demo song's timeline (inferred).
- **The 304 × 176 frame fills the whole 320 × 240 game screen** (observed in the
  snapshots). Clips are shown at 4:3 with non-square pixels, so `sbs.py encode` fits the
  source to 4:3 first (`--fit crop|pad|stretch`) and then scales it to 304 × 176.

### Changing a song's clip list (2026-12-25)

Observed. Build `Source/agents/re-movie-select/build`: the stock EXTREME workspace with only
GRADUATION's (`radu`) chunk-5 list changed from `JBGRAD JBGRAA JBGRAC JBGRAB` to
`JMTDOA JMTRAA JMTENA JMTPAA` (ABSOLUTE's clips) with `sbs.py clips`. No `MOV/` file and no
mdb field changed. Run: `DDRS_HARDER=1 DDRS_SHOT_EVERY=2
DDRS_WATCH=<the 8 slot LBA words 0x801b0c98 + 20·k> ddrshine.py test --song radu --seconds 400`.

- **The cache loads the new clips.** As the stage starts, slots 0–3 get LBAs 292582,
  293862, 293222, 293542 (`mame_play.log`, t = 134.7–138.8 s). In the built image those are
  `MOV/JMTDOA`, `JMTRAA`, `JMTENA`, `JMTPAA`, in list order. None of radu's own clips
  (`JBGRA*`, LBAs 228262–229222) were loaded.
- **The screen shows them.** After the `_bk` still, measure 9 shows `JMTDOA` (green card
  fan) where stock shows `JBGRAD` (red, schoolgirl), and later `JMTRAA` (falling cards on
  dark) (`verified/radu_swapped_play_sheet.png`, compared with `sbs.py decode` sheets).
- The autoplayer's mashing failed the song at about measure 20, so the later events weren't
  seen. The low-life frames in between are `cddana`.
- The slot word at `+0` is the clip's LBA (`+4` board sector, `+8` size, `+0xc` state 0 free
  / 1 in use / 2 loading / 3 loaded, `+0x10` last-use tick; `FUN_800741e0`, `FUN_80074424`).
  A Lua read of `0x801b0c98 + 20·k` therefore names the clips a song has loaded.

## Open questions

- The exact meaning of ops 1/2/3/6/9, the direction and mode bits, and byte 2 for each op.
  The constants are read from `FUN_80068224` but not fully traced.
- Where menus get their backgrounds: the 4 clips no song uses (`jsbapa jsrera jstera
  juhmsa`) may be used by other modes (Oni or ending?). Not checked.
- Whether BS v3 (better compression, so better quality at the same size) decodes in the
  game's software VLC decoder. Not tested.
- The low-life path's exact trigger (the life average and the `DAT_800f0042` and mode
  conditions in `FUN_80068224`). The clip itself is `cddana` (answered above).
