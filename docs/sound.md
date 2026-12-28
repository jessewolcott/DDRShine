# Sound: menu music, announcer, sound effects

A theme swap (`build --theme`, docs/theme.md) changes only pictures. This page records where the
rest of a mix's sound lives, how the program picks it, and how a build could swap it the way it
swaps textures. It was worked out on 2026-12-24/25 from the five pristine workspaces
(`Source/refs/ws-*`), the EXTREME PRO + Clarity decompile (`Source/work/game_8gp.c`) and MAME runs
of stock EXTREME and MAX2 (scratch work in `Source/agents/sound/`). *Observed* = seen in data,
MAME or a recording; *inferred* = read from code or data, not exercised.

The tool is `tools/disc/spubank.py` (read-only: lists a sound bank, exports its clips as WAV,
compares banks between mixes).

## Summary

| Sound | Where | Format | How the program picks it |
|---|---|---|---|
| Menu music (title, Select Music, course select, results, name entry, ranking, how-to-play) | CD `/DAT/E*.DAT`, entries 0–7 of `data/mp3/mp3_tab.bin` | encrypted MP3, 44.1 kHz stereo, played by the digital I/O board like song audio | by non-song records in `mdb.bin` (`sele`, `selc`, `staf` …): kind + number → record → its `E??<key>` audio |
| Announcer | one SPU sound bank on the PC card, outside the file table | SPU ADPCM, 16 kHz mono | by clip number, hard-coded at each call site: `FUN_800b2c48(n)` |
| Sound effects | the same bank | the same | the same |

Two different systems: the menu music is an audio-board MP3 like a song; the voice and effects are
PlayStation SPU samples streamed from flash. Neither depends on the song.

## Menu music (system BGM)

### Where it is (observed)

`mp3_tab.bin` entries 0–7 are the `E` files on the CD (EXTREME `/DAT`, MAX2 `7TH/D`, …), preload
priority 0 (docs/disc-map.md "Audio"). Their names follow the song rule: the five characters after
`E??` are `mdb.audio_key()` of a record code. The records are the "8 non-song records" in
`mdb.bin`. Byte 6 of a record is its kind and bytes 8–9 its number:

| Code | Kind, number | EXTREME file | Plays (EXTREME) |
|---|---|---|---|
| `scal` | 0, 0 | `E03LBF81` 16.0 s, 80 kbps | the attract loop (`FUN_800226ac`, which also starts the title cycle); *inferred* |
| `sele` | 2, 0 | `E0511J8J` 29.1 s | Select Style → Select Difficulty → Select Music. *Observed*: the recording matches the file (r 0.78–0.96) from Select Style on |
| `selc` | 2, 1 | `E04T1J8F` 23.3 s | course select (`FUN_8002709c`, `FUN_800271ec`); *inferred* |
| `inst` | 3, 0 | `E00N83R9` 31.6 s | how-to-play demo (`FUN_800225d0`, `FUN_80027ab8`); *inferred* |
| `staf` | 4, 0 | `E076B98L` 37.0 s | a result screen (`FUN_80026900`); *inferred* |
| `stae` | 4, 1 | `E065B98J` 35.1 s | around the stage end: *observed* (r 0.70–0.83) in the seconds before CLEARED/FAILED; caller `FUN_80069db0` |
| `rank` | 4, 2 | `E0243B70` 49.6 s | ranking (`FUN_800231a8`); *inferred* |
| `name` | 4, 3 | `E01H2B3J` 22.7 s | name entry (`FUN_80025518` …); *inferred* |

`FUN_800a88f8(kind, number)` finds the record (`FUN_800a8b18` walks `mdb.bin` comparing byte 6 and
bytes 8–9), and `FUN_800b0818(record+0xc)` plays the MP3 index the loader resolved for it
(`FUN_800afaa0`, the same player as songs). A system record carries no BPM or other data (all zero
past byte 16).

### Per engine (observed)

| Engine | Records with an E file | Bitrate | E total |
|---|---|---|---|
| EXTREME | inst, name, rank, scal, selc, sele, stae, staf | 80–96 kbps | 2,899,244 B |
| MAX2 | name, rank, scal, selc, sele, stae, staf (no `inst`) | 96 kbps | 2,751,790 B |
| MAX | inst, name, scal, sele, stae, staf, **titl** (no `rank`, `selc`) | 128 kbps | 5,673,690 B |
| 5thMIX | as MAX | 128 kbps | 5,062,744 B |
| 4thMIX PLUS | inst, scal, selc, sele, staf, **titl**, **tosh** (no `name` audio, `rank`, `stae`) | 128 kbps | 3,957,698 B |

The kind/number pairs agree across engines except `name` (4,3 in EXTREME and MAX2; 4,2 in MAX and
5th; 4,0 in 4th PLUS) and `staf` in 4th PLUS (4,2). So a swap must map **by code**, not by kind and
number. `titl` (kind 1, a 6–16 s title jingle) and `tosh` (kind 1, number 1, 15 s, 4th PLUS; the
code was recovered by brute force on the audio key, meaning unknown) have no record in EXTREME, so
EXTREME never asks for them.

### Swapping it

This is the easy one. The builder already re-encrypts any changed file under the workspace's
`audio/` with its entry's keys and replaces it on the CD (`cmd_build`, `changed_audio`); an
`other/E*.mp3` is handled like a song track. A menu-music swap is "copy the other mix's MP3 for each
code the engine has into `audio/other/<engine's E name>.mp3`". The names stay the engine's, so
`mp3_tab.bin` and `mdb.bin` don't change. Codes the source lacks keep the engine's own file.

The cost is the I/O-board preload cache (docs/remaster.md): E files are priority 0 and load first,
and on stock EXTREME only 866,888 bytes are free after the previews. MAX's set is 2.77 MB bigger
than EXTREME's, so dropping it in unchanged would push every preview out of the cache. The swap
must re-encode each file to at most the size of the file it replaces (EXTREME's own are 80–96 kbps)
or check the build-report `preload` figure and refuse.

**Built** (December 2026): `build --menu-music MIX` (`tools/menumusic.py`). It does the
replacement last in the build, so it knows what the preload cache has left: the new tracks share the
bytes of the tracks they replace plus that free space (less 64 KB), and when they don't fit, every
track over its share is re-encoded at one common bitrate (the highest that fits; re-encodes keep the
raw-decode timing, `mix_import.encode_aligned`, and are cached in `Source/cache/menumusic`). `selc`
falls back to the source's `sele`; other codes the source lacks keep the engine's own.
`MIX:sele,staf` swaps only those tracks. `--menu-music theme` follows `--theme`. The recipe of a
saved build keeps it, and the app's Build tab has a picker.

What fits (*observed*, planner output):

| Target | Source | Bitrate |
|---|---|---|
| stock EXTREME (781 KB of cache free) | MAX (7 tracks, 383 s) | 56 kbit/s |
| 446-song omnimix (the previews leave ~9 KB) | MAX | 40 kbit/s |
| 446-song omnimix | MAX2 (7 tracks) | 80 kbit/s (MAX2's own discs: 96) |
| 446-song omnimix | 4th PLUS (5 tracks) | 56 kbit/s |

MAX, 5th and 4th PLUS tracks are long (MAX's `stae` is 107 s, EXTREME's 35 s), so they lose the most.

*Observed* in MAME: the 446-song omnimix built with `--theme max --menu-music theme` boots and plays;
its recording matches MAX's `sele` from Select Style on (r 0.72–0.91 over 116–126 s, the track's
offset advancing with the recording), against r ≤ 0.17 for EXTREME's `sele`.

Not checked: how the game loops a menu track (the player is called with a second argument that may
be a loop flag); a source track that loops cleanly in its own mix should loop the same here, since
it's played by the same player.

## Announcer and sound effects: the SPU bank

### Where it is (observed)

Every engine has one bank on its PC card, at an address the program passes to the bank loader
`FUN_800b50d4` (EXTREME: `FUN_800b2894`, `0x98c0000`). The address is
`0x8000000 + window × 0x400000 + offset` and the reader `FUN_80035904` selects that 4 MB window and
copies from `0x1f000000 + (address & 0x3fffff)`; it never crosses a window.

| Engine | Card offset | Clips | Bytes of ADPCM | Program reference |
|---|---|---|---|---|
| EXTREME | `0x18C0000` (8C) | 151 | 2,774,528 | `lui 0x098c` at `0x800b28b0`, `0x800b2964`, `0x800b29e0` |
| MAX2 | `0xC71800` (7C) | 162 | 3,590,704 | `0x8c71800` at `0x800a976c`, `0x800a9824` |
| MAX | `0xC8A800` (6C) | 158 | 3,489,792 | `0x8c8a800` at `0x8009e3b8`, `0x8009e830` |
| 5thMIX | `0xD1C000` (5C) | 120 | 2,865,344 | `0x8d1c000` at `0x800a5678`, `0x800a5790` |
| 4thMIX PLUS | `0xD1C000` (4PC) | 117 | 2,869,216 | `0x8d1c000` at `0x8009be58`, `0x8009bf70` |

The MAX2, MAX, 5th and 4th PLUS cards also hold a second, identical 116-clip bank at `0x1D3A800`
that no program refers to: a leftover from an older card.

Layout (observed; `spubank.py` parses it, and a rebuild from the parsed clips is byte-identical to
the stock bank):

```
u32 count
count × { u32 12*i, u32 offset (from the data start), u32 size }
count × 12-byte parameters
data: SPU ADPCM, 16-byte blocks
```

Parameters, as far as read: `p[0]` 0 = the clip is kept in SPU RAM (only clip 1 in EXTREME, MAX2
and MAX, 4,128 B), otherwise streamed; `p[1]` volume (0x3c–0x7f); `p[2]` 1/2/4 (a channel or
priority group, *inferred*); `p[3]`, `p[4]` running sound numbers (identical clips carry identical
numbers in EXTREME and MAX2); `p[5]` 0x39 on EXTREME's 118 voice clips; `p[8..11]` ADSR (`ff80e0df`
on EXTREME voices, `ff80c01f` elsewhere). 5th and 4th PLUS fill the parameters differently (`p[3]`
is 0x48, 0x5a or 0x66 for all clips): an older driver.

**Sample rate 16 kHz (observed):** EXTREME clips 28 and 150, decoded and resampled, match the MAME
recording best at 16,000 Hz (r 0.76 and 0.68; 15,900 and 16,100 give under 0.26).

### How the program uses it (inferred unless marked)

- At boot `FUN_800b2894` registers the bank and `FUN_800b295c` validates it: the count must be
  exactly 0x97 (151), every size non-zero, and the SPU-resident clips (`p[0] == 0`) must total at
  most 100,000 bytes. If not, the game turns all voice and effects off (`DAT_801e0766 = 0`).
  `0x800b29e0` reads the parameter table from `0x98c0718` for `0x714` bytes, so the count is also
  baked into that address.
- `FUN_800b2c48(n)` plays clip `n` (`n < 0x97`); about 140 call sites pass constants or pick from small
  local arrays with a random index (e.g. `local_30[_DAT_800f001c % 7]`). That is the "random
  comment" behaviour; there is no announcer choice, per song or otherwise. `mdb.bin` has no field
  that names a voice.
- A clip is streamed into SPU RAM in chunks (`FUN_800b4194`, `FUN_800b3f2c` →
  `FUN_800b6a34(reader, buffer, offset, size)` → `SpuWrite`). *Observed:* SPU RAM dumps every few
  seconds show clips arriving one after another as they play, so clip size isn't bound by the
  512 KB of SPU RAM (the largest stock clips are 202,896 B).

### What's in the banks (observed)

- **EXTREME:** 33 effects (0–27, 120, 121, 147–149) and 118 voice clips (28–119, 122–146, 150),
  1,932,432 B of voice.
- **Effects are shared:** EXTREME and MAX2 have 33 byte-identical clips (0–27 at the same numbers;
  EXTREME 120, 121, 147, 148, 149 = MAX2 135, 136, 158, 159, 160); MAX shares 30 with both. 5th and
  4th PLUS share 113 of their clips with each other and none with the newer three.
- So the **announcer differs** between every newer engine, while the **effects** of EXTREME, MAX2
  and MAX are the same samples. Only 5th/4th PLUS have their own effects (and their own announcer).

Which clip plays where, from MAME (stock discs, `DDRS_EXTRA_LUA=spudump.lua`: SPU RAM at each scene
change, matched against the clips; a clip is listed under the scene it was uploaded in, and
clips under about 1 KB aren't detected):

| Scene (u16, docs/testing.md) | EXTREME clips | MAX2 clips |
|---|---|---|
| title `0x1e` | 150 | 161 |
| caution `0x1c` | 2, **28** | 2, **28** |
| Select Style `0x09` | 20, 138, 141 | 18, 20, 151, 154 |
| Select Difficulty `0x0d` | 72, 92 | 73, 79 |
| Select Music `0x0c`, until the song is chosen | 112 | 127 |
| stage intro `0x01` / `0x02` | 3, 86 / 3, 115 | 3, 102 / 3, 132 |
| stage `0x04` | 4, 5, 33, 34, 60, 64, 67, 108, 118, 148 | 4, 5, 6, 39, 40, 50, 123, 124, 134 |
| stage end | 110 | — |
| Result `0x06` and back to Select Music | 19, 126 | 19, 138 |

The two banks have the same shape (effects first, the title call last, the caution line at 28) but
voice numbers drift apart (MAX2 has 12 more voice clips). A voice swap therefore needs a **role
table** per engine, not a 1:1 copy by number.

### Proof: two MAX2 lines in EXTREME (observed)

`Source/agents/sound/swap1`: a copy of an installed stock EXTREME (MAME nvram), the card rebuilt
with EXTREME clip 150 ← MAX2 161 (title call) and EXTREME 28 ← MAX2 28 (caution line), keeping
EXTREME's parameters for both slots (the bank grows from 2,778,156 to 2,785,948 bytes, ending at
`0x1b6829c`, inside its window). The game booted with sound on (the validation passed), the SPU
dumps show the MAX2 data uploaded in those scenes, and the recording (`swap1/play.wav`) matches:

| Recording | EXTREME 150 | MAX2 161 | EXTREME 28 | MAX2 28 |
|---|---|---|---|---|
| stock (`ext1/play.wav`) | **0.68** at 123.4 s | 0.04 | **0.76** at 125.2 s | 0.05 |
| swapped (`swap1/play.wav`) | 0.05 | **0.63** at 123.5 s | 0.05 | **0.70** at 125.2 s |

So the bank is self-describing: any clip of any size can go in any slot as long as the count, the
resident budget and the window hold. Nothing in the program needed a change.

### Built: `--announcer` (December 2026)

`tools/announcer.py` and `spubank.write()`: the bank is rebuilt with the engine's 151 slots and
parameters, each voice slot taking a source clip of the same role (`tools/mixes/announcer_roles.json`;
a missing role falls back to its parent, then to the engine's own clip), or the clip a voice pack
names (the app's Voice tab, `Source/voicepacks/*.json`). The build writes it before the file layout
and keeps its sectors from new files; a smaller bank frees the rest of the stock extent. `pack()` of
the parsed stock banks is byte-identical for EXTREME, MAX2 and MAX (5th and 4th PLUS pack
differently; their clips come in through `voice_newer.py`, below). The role table comes from the
decompiles (`Source/agents/announcer/`, `Source/agents/voice/`) and is being checked by ear in the
Voice tab. *Observed* in MAME builds of EXTREME with a full table: `--announcer max2` (title and
caution lines), `3rdplus` (title, caution, Select Music) and `dct` (Select Music), each at its
original speed in the right scene. The other sources haven't been run.

### Announcer sources: every mix (December 2026)

`tools/announcer.py` takes the announcer from any mix with a voice source. The EXTREME, MAX2 and MAX
banks are read by `spubank`; the others come from extractors that return each clip as PCM at the
rate its game plays it (`tools/disc/voice_<family>.py`: `MIXES`, `clips(mix)`). Every source clip is
converted to the engine's rate and re-encoded for the bank. Roles come from each program's call
sites (decompiles in `Source/agents/voice/`, notes there per family) and are merged into
`tools/mixes/announcer_roles.json` as guesses; `"same"` links a clip to the identical recording in
another mix.

| Mix | Where the voice is | Voice clips | Rate (how measured) | EXTREME lines a swap fills |
|---|---|---|---|---|
| EXTREME | SPU bank, card 8C 0x18C0000 | 118 | 16,000 (MAME) | own |
| MAX2 | SPU bank, 7C 0xC71800 | 129 | 22,050 (MAME) | 100 |
| MAX | SPU bank, 6C 0xC8A800 | 128 | 22,050 (MAME) | 98 |
| EuroMIX 2 | SPU bank, E2C 0x1C40800 | 155 | 22,050 (MAME) | 93; the MAX/MAX2/EXTREME announcer, ~90 near-identical recordings |
| 5thMIX | SPU bank (older driver), 5C 0xD1C000 | 83 | 22,050 voice, 18,000 title (program pitch tables; MAME) | 67 |
| 4thMIX PLUS | SPU bank (older driver), 4PC 0xD1C000 | 83 | 22,050 (pitch tables; MAME) | 68; same recordings as 5th in slots 0-81 |
| 3rdMIX PLUS | SPU sample bank on the 3PC card outside the file table (list 0x7F8000, data 0x400000) | 203 (76 never played) | 18,000 (program pitch 0x688; MAME, 8 clips r 0.44-0.97) | 79 |
| 3rdMIX Ver.KOREA | the same 228 clips as 3rd PLUS (3KC) | 203 | 18,000 | 79 |
| EuroMIX | flash files data/vab/ddr3.lst + ddr3.vas: a trimmed copy of 3rd PLUS | 83 | 18,000 | 76 |
| Solo 2000 | 36 VAB files | 51 | 22,050; game2/end tones 20,812 (MAME) | 40: its own DJ lines |
| Disney's Rave | VAB files in the early flash FS (IN/DR) | 32 | 22,050 (libsnd pitch; MAME) | 15: no gameplay comments or grades in this engine |
| DREAMS COME TRUE | VAB files (IN/DCT) | 55 | 22,050; mode lines 18,900 (libsnd pitch; MAME, and *observed* at the right speed in an EXTREME build) | 28 |
| TRUE KiSS DESTiNATiON | VAB files (GN884JA.BIN on its CD) | 55 | 22,050 (computed, same clips as DCT) | 28 |

Shared recordings (`announcer.py twins A B --link`, r ≥ 0.85 on 8 kHz cross-correlation): EXTREME,
MAX2, MAX and EuroMIX 2 share one announcer, and 219 strong twin pairs (EXTREME–MAX2, EXTREME–MAX,
MAX2–MAX, EXTREME–EuroMIX 2, 5th–3rd PLUS) link them; the Voice tab shows a labelled twin's words
on the others. As a check on the code-derived roles: 185 of the 219 pairs had been given the same
role independently in the two programs; the other 34 are gauge-band differences (a comment counted
"good" in one mix, "mid" in another), clips one mix never plays, and "Let's DDR" serving as the
caution line in EXTREME (MAME: clip 28 on the caution screen) but as the idle title call in MAX and MAX2.

The early engine (Disney's Rave, DCT, TKD) speaks only in menus, how-to-play, stage clear/fail and
results, so a swap from it keeps EXTREME's voice for gameplay comments and most result lines; a voice
pack can fill those from another mix. The Voice tab's Matrix shows every role across the mixes, with
an approval per clip: "this mix's sound fits this role", stored on the clip as `ok: {role: date}`, so it
lapses by itself if the clip is later given another role ("approve all" does a role's whole row). Flagging a
clip takes it off its role (role `unknown`, so a swap no longer uses it; the old role is kept in
`was_role` and put back when the flag is cleared).

**Voice survey (crowd-sourced checking).** `python tools/voicesurvey.py` writes
`Source/voicesurvey/voice-survey.html`: one self-contained page (about 14 MB: 1,378 clips as 48 kbps
MP3, the 965 distinct recordings stored once) with a landing page explaining the project, the
Label clips and Matrix views of the Voice tab, and an export bar. A reviewer's labels, approvals
and flags stay in their browser (localStorage) until "Export my review" downloads them as JSON;
"Load a review" carries them to another browser. `announcer.py merge-review FILE... [--dry-run]`
records each file under the reviewer's name (`"reviews": {name: {says, role, flag, flagRole, ok}}`
on each clip) and prints what they said; the owner's own labels, approvals and flags are never
changed. The page holds Konami's recordings, so it stays in `Source/` (git-ignored); the template
`tools/voicesurvey.html` and the builder have no game data.

The builder also writes the hosted version, `Source/voicesurvey/site/`, for a web server behind
nginx. Its `setup.sh` (from `tools/voicesurvey-setup.sh`; passphrases and domain as variables)
installs it and is safe to re-run: it installs nginx and Node 18+ if missing (NodeSource when the
distro's is too old), copies the site to `/srv/voice-survey` without touching `config.json` or
`reviews/`, sets a passphrase only when it changed, writes a hardened systemd unit, adds an
`include` of its nginx snippet to the server block for `DOMAIN` (backed up to
`/var/backups/voice-survey`, and put back if `nginx -t` fails), then checks the page through nginx.
`server.mjs` (from `tools/voicesurvey-server.mjs`, Node 18+, no dependencies) asks for a passphrase
before serving the page (`node server.mjs passphrase survey|admin [phrase]`, stored as scrypt
hashes in `config.json`, 30-day signed cookies, 8 wrong tries per address per 15 minutes). Served
this way the page shows **Send my review** instead of Export: each browser keeps a random token, and
a send replaces that reviewer's last one (`reviews/<token>.json`). `/admin`, under a second
passphrase (`tools/voicesurvey-admin.html`), shows the votes: totals, coverage by mix, who helped
(with "leave out" for spam or tests), a table by role, and every clip with its ✓ and ⚑ votes,
suggested words and roles, and flag notes, with playback. Clips get a status: agreed (yes votes, no
flags), contested (both) or rejected (flags only). **Download all reviews** gives one bundle
(`"survey": "ddrshine-voice-bundle"`) that `merge-review` takes like a single export; two reviewers
with the same name come out as `Sam` and `Sam (2)`.

### Fitting a bank into an engine

| Limit | EXTREME | Note |
|---|---|---|
| clip count | exactly 151 | checked at boot; also in the parameter-table address. Keep the engine's count and slot order |
| SPU-resident clips | ≤ 100,000 B | keep the engine's `p[0]` per slot (only clip 1 is resident) |
| 4 MB window | `0x1800000`–`0x1BFFFFF`: 3,407,872 B for the whole bank, stock uses 2,778,156 | 629,716 B (≈ 69 s of 16 kHz ADPCM) of headroom. More needs the three `lui 0x098c` words moved to another window |
| free flash after the bank | `0x1B66500`–`0x1BFFFFF` is blank in stock 8C | a build may already put files there (`_free_runs` takes any all-0xFF sector), so a bigger bank must be written before files are placed and its sectors counted as used |
| checksum | `boot/checksum.dat` covers card blocks to `0x1C00000` | not enforced at boot (lib/k573tools/k573/checksum.py); the builder regenerates it anyway |

Source compatibility into EXTREME: MAX2 and MAX voices are the same driver and format (same
parameter layout, identical shared effects), so their clips drop in with EXTREME's parameters
(but **not the same rate**: MAX2 and MAX play their banks at 22,050 Hz, *observed* in MAME, r 0.85 and 0.82 for their title calls; EXTREME at 16,000 Hz. The program plays every clip at its own rate, so a moved clip must be resampled, or it plays at 73 % speed: `spubank.convert()` decodes, resamples and re-encodes, 41–51 dB SNR on a re-encode round trip; *observed* at the right speed in MAME afterwards). Every other source is
read as PCM at its own rate (the table above) and goes through the same resample and re-encode.

## Proposal (December 2026; status)

Status: `--menu-music` and `--announcer` are built (above, and [builder.md](builder.md#build-options));
`--announcer` takes any of the 13 voice sources, not only the five newer engines named below.
`--sfx` is not built: EXTREME, MAX2 and MAX share their effects, so it matters only for 5th/4th PLUS.
The rest of this section is the original design.

Three build options, one per sound layer, plus a theme default:

```
ddrshine.py build --menu-music MIX   # E files, by record code
ddrshine.py build --announcer MIX    # voice slots of the SPU bank, by role
ddrshine.py build --sfx MIX          # effect slots of the SPU bank, by role
ddrshine.py build --theme max2 --sound theme   # the theme's mix for all three
```

Each takes a mix id (`extreme`, `max2`, `max`, `5th`, `4thplus`) or `engine` (default: the
engine's own). For EXTREME, `--sfx max2|max` is a no-op today (identical samples); it matters for
5th/4th PLUS.

What would change:

- `tools/disc/spubank.py`: add `pack()` (the scratch `Source/agents/sound/bank.py` has it, verified
  byte-identical on stock) and a `write(card, mix, clips)` that checks count, resident budget and
  window.
- New `tools/mixes/soundmap.py`, like `theme_rects.py`: per engine, slot → role (`title_call`,
  `caution`, `select_style`, `select_difficulty`, `select_music`, `song_chosen`, `stage_intro`,
  `combo_good_N`, `combo_bad_N`, `failed`, `cleared`, grades, `result`, `name_entry`,
  `game_over`, … and the effect roles) and role → source slots. A role the source lacks keeps the
  engine's clip; a role with several source clips cycles through them. Roles come from the call
  sites (`FUN_800b2c48` with constants and random arrays, e.g. the gameplay comments in
  `FUN_8003b2c4`: 0x32–0x3b) and from MAME timelines like the table above.
- `tools/ddrshine.py build`: menu music as workspace audio replacements (re-encoded to fit the
  replaced file's size, `preload` checked); the bank written to the card **before** files are
  allocated, its sectors marked used; both listed in build-report `"sound"`.
- `tools/theme.py` / `tools/mixes/themes.py`: a theme can name a default `sound` mix; the app's
  Build tab gets three pickers.
- Tests: `tools/mame/lua/spudump.lua` (from `Source/agents/sound/spudump.lua`: SPU RAM at each
  scene, via the `:spu_ram` save item) plus a recording check, as in the proof; a battery case per
  option.

Risks:

- **Wrong line in a slot.** Without a role table, a swapped bank says the wrong thing at the wrong
  time (e.g. a "Good!" for a miss). This is the real work; nobody has listened to the clips yet.
- **Preload cache** for menu music from MAX/5th/4th PLUS (128 kbps, up to twice EXTREME's size).
- **Card space** in the bank's window when a build is already near full (omnimix).
- **Validation failure** turns off all voice and effects silently: check count/resident/sizes at
  build time.

Open questions:

- The role of every voice clip in each engine: mapped from the call sites for all 13 mixes, being
  checked by ear (Voice tab approvals). Clips no code path plays (76 in 3rd PLUS, 66 in EuroMIX 2,
  35 in DCT) are still unknown.
- Whether 5th/4th PLUS effects behave under EXTREME's ADSR/volume parameters (their voices are
  22,050 Hz, measured, and are resampled).
- How menu tracks loop, and whether a longer or shorter source loop sounds right on screens whose
  animation is timed to the engine's own track.
- What `p[2]`, `p[3]`, `p[4]` do in the driver, and whether EXTREME's voice ADSR (`ff80e0df`) suits
  MAX2 voices.
- `tosh` in 4th PLUS (kind 1, number 1): what screen.
