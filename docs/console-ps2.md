# PS2 home versions: how their songs are stored, and the extractor

`tools/mixes/ps2.py` exports songs from the PlayStation 2 DDR games in the common export format
([mix-export.md](mix-export.md)). Which discs are worth reading is in
[console-discs.md](console-discs.md). This page records the formats, worked out on DDRMAX (PS2,
North America, SLUS-20437) and then on the other seven PS2 discs; where a later game differs, the
section says so. Each game needs a profile in `ps2.py` (`PROFILES`).

```
python tools/mixes/ps2.py list     --disc ISO     # the song list, in chart slot order
python tools/mixes/ps2.py audiomap --disc ISO     # which audio track is each song's (once per disc)
python tools/mixes/ps2.py export   --disc ISO     # -> Source/exports/<profile mix id>/
python tools/mixes/ps2.py probe    --disc ISO     # for a new profile: file table, packs, song tables
python tools/mixes/ps2.py check    --disc ISO     # for a new profile: slot order against arcade charts
```

`--disc` takes an ISO or a MODE2/2352 BIN (MegaMiX and Fever are PS2 games pressed on CD).
`--only CODE ...` exports some songs; `--jobs N` sets the decode processes.

## Discs done

| Disc | Boot file | Export | Songs | Full tracks placed by |
|---|---|---|---|---|
| DDRMAX (NA) | SLUS_204.37 | `cs-max-na` | 71 | slot order (43 confirmed by arcade audio) |
| DDRMAX2 (NA) | SLUS_207.11 | `cs-max2-na` | 69 | title order (45 confirmed) |
| EXTREME (NA) | SLUS_209.16 | `cs-extreme-na` | 71 | slot order (32 confirmed) |
| Dancing Stage Fusion (EU) | SLES_525.98 | `cs-fusion-eu` | 54 | slot order (17 confirmed) |
| DDR FESTIVAL (JP) | SLPM_657.75 | `cs-festival-jp` | 66 | slot order with licensed songs' tracks moved to the end (27 confirmed, 18 by onsets) |
| Dancing Stage MegaMiX (EU) | SLES_515.10 | `cs-megamix-eu` | 28 | slot order (17 confirmed) |
| Dancing Stage Fever (EU) | SLES_517.57 | `cs-fever-eu` | 29 | slot order (15 confirmed) |
| DDR STRIKE (JP) | SLPM_662.42 (`gant-ddrs.iso`) | `cs-strike-jp` | 52 | onsets only: no order found, 11 weak matches |

440 songs in all. Not done: KONAMIX (PS1, needs a PS1 reader) and Party Collection (JP, optional).
Twelve songs carry the note "check it by ear": STR!KE's 11 weak onset matches and FESTIVAL's
MATSURI (J-SUMMER MIX), whose preview clip matches its track at only 0.71.

## Disc layout

| File | What it is |
|---|---|
| `SLUS_204.37` (the boot ELF) | the program; holds the file table, the song table and the song titles |
| `DATA/FILEDATA.BIN` (612 MB) | every game file back to back, no directory |
| `DATA/SOUND/SD.BIN` (90 MB) | menu music, voices and the song previews, as SVAG audio |
| `DSONG.BIN` (532 MB) | all zeros: filler that pushes the data to the faster outer edge of the disc |

## File table (in the ELF)

N entries of 8 bytes: u16 file id, u24 offset and u24 length, both in 2048-byte sectors of
`FILEDATA.BIN`. Ids ascend; the files' sector ranges chain one after another. There are no names:
the game refers to files by id. root670's
[ddr-tools](https://github.com/root670/ddr-tools) (`filedata-tool.py`) documents the format and
lists the table for several builds by ELF size. The table's shape is distinctive enough to find
by scanning (ascending ids whose ranges chain and cover most of `FILEDATA.BIN`):

| Game | Boot file | ELF size | Table (file offset, entries) |
|---|---|---|---|
| DDRMAX (NA) | SLUS_204.37 | 0x19D568 | 0x168320, 577 |
| DDRMAX2 (NA) | SLUS_207.11 | 0x265854 | 0x1A0810, 795 |
| EXTREME (NA) | SLUS_209.16 | 0x48211C | 0x1966A8, 825 |
| DDR FESTIVAL (JP) | SLPM_657.75 | 0x4B1288 | 0x1A2298, 1105 |
| Dancing Stage Fusion (EU) | SLES_525.98 | 0x49A0C0 | 0x1A4E40, 1035 |
| Dancing Stage MegaMiX (EU) | SLES_515.10 | 0x223208 | 0x189E10, 631 |
| Dancing Stage Fever (EU) | SLES_517.57 | 0x26EC80 | 0x1A0288, 860 |
| Party Collection (JP) | SLPM_624.27 | 0x2996C8 | 0x1A1548, 459 (ddr-tools) |

| DDR STRIKE (JP) | SLPM_662.42 | 0x1D1F20 | 0x1CB7E8, 2951 |

STR!KE splits its data over `FILEDATA.BIN`, `FILEDT02.BIN` and `FILEDT03.BIN`; the table's sectors
run on from one file to the next (entry 1572 starts at sector 524316, the first sector of
`FILEDT02.BIN`), so the reader treats the parts as one file.

On DDRMAX (NA) the 577 files are 477 IPU movies, 79 SVAG tracks, one TCB image and 20 packs.

## Song table (in the ELF)

Two layouts:

- **MAX, MAX2, MegaMiX, Fever:** records of 20 bytes (71 at virtual address 0x240FA0 on DDRMAX
  NA): `char code[8]`, u32 index, u8, u8, u16, u32 pointer to the title. Pack slots run in index
  order (below).
- **EXTREME, Fusion, FESTIVAL, STR!KE:** records of 160 bytes with the code inline (`char
  code[6]` then fields: BPMs, the song's id at +24, ...), one per chart slot in slot order, ending
  with a `rand` record (the random-song entry). The lists are alphabetical by title. Titles are
  in a separate name table of records `u32 id, char *code, char *title, char *subtitle, ...`;
  the extractor finds them as a small id followed by a pointer to a lowercase code and a pointer
  to text (a title stored right after its code, padded to 8 or 16 bytes, wins over one stored
  elsewhere; runs of code pointers 8 bytes apart are lists, not records).

Codes are the arcade codes (`maxx`, `pevo`, `sand`, ...); console songs have codes of their own
(`ilik`, `blas`, `ylea`, ...). A code can mean different songs on different discs: `peac` is
Peace Out on DDRMAX but Peace! on the DREAMS COME TRUE disc. The title is the display title.

## Packs

The song data are in packs, one `FILEDATA.BIN` file each: u32 offsets (the first is 4 x the
number of entries), then the entries, each compressed with the arcade's Konami LZ
(`lib/k573tools/k573/konami_lz.py`; the PS2 decoder at 0x1535A0 is the same algorithm). On
DDRMAX (NA):

| File id | Entries | What |
|---|---|---|
| 641 | 71 | charts: one `all.csq` per song |
| 639 | 71 | art: per song a sub-pack (3 offsets) of three TCB images |
| 642 | 71 | each song's movie script: a chart chunk of type 5 |
| 638 | 111 | TCB images (other screens) |

Entries run in the order of the song table's index field, each song taking the next slot. The
index isn't exact on DDRMAX (NA): gentle stress (AMD SEXUAL MIX) stores 46 (Healing Vision's)
where its slot is index 43's, so the profile overrides it. The order was checked by matching each
PS2 chart against the arcade exports: 54 of the 71 charts are note-for-note copies of an arcade
chart with the same code, and the other 17 (the console songs and the CLUB VERSiON songs) fill the
slots left over, with the expected BPMs (Sand Storm 136, I Like To Move It 123).

### Charts

The arcade `all.csq` format ([../tools/disc/csq.py](../tools/disc/csq.py)) with tick rate 75
instead of 150; the extractor doubles the ticks. Every DDRMAX (NA) chart has single and double
Basic, Difficult and Expert, and no movie chunks (types 4 and 5 are in pack 642). Later discs add
Beginner and Challenge; a chart with no notes (MAX2's JAM & MARMALADE and LONG TRAIN RUNNIN' have
empty Challenge charts) is dropped. The game stores
no foot ratings; the export estimates them with the DDRMAX formula (radar values, as
`tools/mixes/newer.py` does), so `ratings_estimated` is true.

### Movie scripts

Pack 642's type-5 chunks number the PS2's own clips rather than naming arcade clips, so they
aren't exported. The importer makes a beat-locked script of stock clips when a chart has none.

### TCB images

| Offset | Field |
|---|---|
| 0x00 | "TCB" and 13 zero bytes |
| 0x10 | u32 size from here; u32 palette bytes + 0x10; u32 pixel bytes + 0x10 |
| 0x1C | u16 ?, u16 colours (256 or 16), u16 3, u16 ? |
| 0x24 | u16 width, u16 height |
| 0x40 | GIF tag, then the pixels (8bpp, or 4bpp low nibble first) |
| after the pixels | GIF tag, then the palette: RGBA, alpha 0-0x80 |

256-colour palettes are in the PS2's CSM1 order: in each block of 32 entries, entries 8-15 and
16-23 are swapped (unswapping them makes the images about 40% smoother, measured over 30 images).
On DDRMAX (NA) a song has three images: background 320x240 8bpp, title 192x32 4bpp, banner
256x80 8bpp, the sizes of the arcade's `_bk`, `_nm` and `_th`. From MAX2 on there is no background
(the importer then uses a dimmed banner), and the title is 162x48 from EXTREME on and 224x32 on
STR!KE. The extractor names images by size and writes `bg.png`, `title.png` (on black, as
Extreme's title strips are; other sizes shrunk to fit 192x32 and centred), `banner.png` and
`banner_small.png` (scaled to 128x40).

## Audio

Full tracks are SVAG files in `FILEDATA.BIN`. The songs' tracks are the SVAGs over 64 s; six
shorter system clips (6 to 60 s) sit after them on DDRMAX (NA) and before them on MAX2 and
MegaMiX, and each disc has a few spare long tracks that belong to no song. Their order differs by
disc, so `audiomap` works it out once per disc and writes `tools/mixes/ps2-audio/<boot>.json`,
which `export` follows (each `meta.json` records how its track was chosen in
`source.full_match`):

1. **Anchors.** A song that also has another export (an arcade mix, or another console disc) is
   matched to a track by loudness envelopes: correlation 0.75 or more and 0.15 clear of the next
   track. Scores are 0.8 to 0.99 against about 0.5 for the next best.
2. **Order.** The other songs go, in the disc's order (chart slot, or title on MAX2), into the
   free tracks between the anchors on either side. Only anchors that keep the order bound a gap:
   FESTIVAL keeps its licensed songs' tracks (Kids In America, Like A Virgin, ...) at the end.
3. **Onsets.** A gap whose song and track counts differ, and every song on STR!KE, is matched
   by onset alignment (each chart's note times against each track's spectral flux,
   `tools/disc/onsets.py`), over tracks 0-15 s longer than the chart's last note, solved as one
   assignment. A weak match (under twice the next best) that still sits in order between its
   neighbours is accepted; the others are noted in `meta.json` to check by ear.

What `audiomap` found: DDRMAX (NA), EXTREME, Fusion, MegaMiX and Fever keep chart slot order.
MAX2 keeps (nearly) title order: CELEBRATE NITE (EURO TRANCE STYLE) comes before CELEBRATE NITE,
and Busy Child sorts as if it began with GET B (the profile's `sort_as`). On STR!KE each song
owns a block of about 55 files (its track, a 320x240 background, MPEG clips), but no order or
table linking blocks to songs turned up, so its tracks rest on onsets alone.

SVAG: "Svag", u32 data bytes, u32 sample rate (44100), u32 channels (2), u32 interleave (0x2000).
The header is written again at 0x400; data starts at 0x800. Each channel's 0x2000-byte blocks
alternate; the audio is PS-ADPCM (16-byte blocks of 28 samples). The extractor decodes it and
encodes 160 kbit/s MP3 with ffmpeg (no Info frame, as the StepMania import writes). Sync checked
with `tools/disc/onsets.py`: onsets at notes +5 ms (Sand Storm) and +23 ms (I Like To Move It),
against +26 ms for an arcade MAX export and the importer's 45 ms tolerance.

Previews are 15.2 s SVAG clips in `DATA/SOUND/SD.BIN` (75 of its 115 clips on DDRMAX NA), in no
order the table gives; STR!KE has no `SD.BIN`, and its songs' previews start at 35% of the track. The extractor shortlists three songs per clip by envelope correlation, then finds
the clip in the full track on the raw samples (a 2 s window 5 s in, past the fade-in); a match
above 0.95 sets `preview_start` (Sand Storm: 43.55 s, correlation 0.999); clips left over are
then tried against every song still without one. A preview matches whatever track a song was
given, so previews confirm nothing about the track choice: that is `audiomap`'s job. Previews aren't
exported as files: the importer cuts one from `preview_start`/`preview_length`.

## Export

`Source/exports/cs-<mix>-<region>/`: every song in the song table, arcade copies included.
The `cs-` prefix marks a console mix. Each `meta.json` says where every file came from (pack id
and entry, SVAG id, SD.BIN offset and match score, and how the track was chosen).

The importer (`tools/mixes/mix_import.py`) imports only console exclusives from `cs-` mixes:

- A console song that any arcade export has is never imported, even when that arcade mix is left
  out of the import (Solo, DCT and TKD are left out by default). Titles match with accents folded,
  so La Señorita Virtual matches EXTREME's La Senorita Virtual.
- Two versions with the same code are one song even when a disc misspells the title
  (BIZZARE/BIZARRE LOVE TRIANGLE, TOMMOROW/Tomorrow PERFUME), so no song is added twice.
- `ARCADE_ELSEWHERE` lists console songs that had a System 573 arcade chart on a game we have no
  export of: 22 DUNK, GAMBOL, DEEP IN YOU, RUGGED ASH and PARANOiA MAX (DIRTY MIX) -CLUB ANOTHER
  VER.-, all from 2ndMIX CLUB VERSiON 2 (RemyWiki's chart tables). They are not imported either.
- Songs that reached arcade only from SuperNOVA on (Forever Sunshine, Choo Choo TRAIN, …) never
  had a 573 chart, so they count as exclusives.
- The default import (no `--from-mix`) takes only the console exclusives on `CONSOLE_KEEP`:
  Busy Child and Sand Storm. Name a `cs-` mix with `--from-mix` to import all its exclusives.
- The songs dropped and why are listed under "not console exclusives" in mix-import-report.txt.

Exclusives fill after mainline, like the spin-offs, and go to the 家庭用 DDR (home DDR) version folder.
