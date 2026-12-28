# The early spin-offs on the SuperDisc DVD, and the disc's loose files

`Source/clarity-with-stage2-dvd.iso` holds two Dancing Stage spin-offs that use an older engine
than every other mix on the disc: no ddrfs hash table, a plain-name flash filesystem, and their own
chart and timing files. `tools/mixes/early.py` extracts their songs into the shared export
format (`docs/mix-export.md` on the newmix stream).

```
python tools/mixes/early.py list dr|dct
python tools/mixes/early.py export dr|dct [--out DIR]     # default Source/agents/earlymix/export
```

## What everything on the disc is

| Item | What it is | Evidence |
|---|---|---|
| `IN/DR`, folder `DR/` | **Dancing Stage featuring Disney's Rave**; 30 songs in its table (numbers 40-69) | song titles in the program (Mickey Mouse March, It's a Small World (Ducking Hardcore Mix), ...), `title_disney`, Disney character animation files; the program reads `/DR/D00-D57.DAT` |
| `IN/DCT` | **Dancing Stage featuring DREAMS COME TRUE**, game code GC910 JCA (the image starts `GC910JCA`); 13 songs | titles (snow dance, LOVE LOVE LOVE, ...), artist "Dreams Come True", ranking id `dct` |
| root `D0000-D0031.DAT` | DCT's audio: encrypted MP3, D0005-D0017 previews (~18 s), D0018-D0030 full tracks | DCT's audio table points at `/D00nn.DAT` |
| root `DATA00JC-DATA32JC.BIN` | DCT's background images: Konami LZ, each a 77,344-byte TIM | decompress to TIM headers |
| `PSX.EXE`, `QSY.DXD`, `SSW.BXF`, `TSV.AXG` | the SuperDisc installer, four identical copies under the boot file names different boot ROMs and mod boards look for | identical bytes; menu strings "SUPERDISC INSTALLER", "1P LEFT/RIGHT = SELECT MIX" |
| `GAME.DAT`, `INST.STR`, `CARD.DAT`, `MOV/` | DDR EXTREME's own CD files (identical on the CD and DVD ISOs): GAME.DAT is an Extreme onboard image (8164 of 8192 sectors equal to IN/8G), INST.STR the instruction movie (PlayStation STR), CARD.DAT empty | MD5 against the CD ISO |
| `3KV/` | data folder of `IN/3KG`/`3KC` (DDR 3rdMIX Ver.KOREA2 in the menu) | 3KG's program reads `/3KV/...` |
| `S2K/` | data folder of `IN/S2K` (DDR Solo 2000) | S2K's program reads `/S2K/...` |

The installer (PSX.EXE) lists 3rdMIX Ver.KOREA2, 3rdMIX PLUS, 4thMIX PLUS, 5thMIX, MAX, MAX 2,
EXTREME, DS EuroMIX, DS EuroMIX 2, DS feat DISNEY'S RAVE, SOLO 2000 and (for DCT) a title
drawn as an image. It only copies `/cdrom/IN/<mix>G` (and `C` where present; `8GP` for the Clarity
Extreme) into flash; each game then reads its own CD folder by fixed paths.

## Flash filesystem (IN/DR, IN/DCT): `tools/mixes/early_iffs.py`

- 0x100-byte directory entries: byte 0 = 0x01, name from byte 1; location at the entry's end:
  `+0xF6` bank (0-3), `+0xF8` u32 address in the 4 MB flash window (0x1F000000-0x1F3FFFFF),
  `+0xFC` u32 size. Image offset = bank × 4 MB + (address − 0x1F000000).
- Each 4 KB flash block holds 0xF00 bytes of file data and a 256-byte block header at 0xF00
  (it starts with a flash address); file data skips the headers.
- IN/DR also holds stale copies of the directory above 14 MB (a previous install); the live one
  is below. IN/DCT has one copy (around 14 MB).
- Checked: all 30 DR and 17 DCT chart files pass their own count checks; DCT's 447 `.lz` images
  decode with Konami LZ. DR's `.lz0` images only partly decode (279 fail): another compressor,
  not needed for songs.

## Songs

| | Disney's Rave (`dr`) | DREAMS COME TRUE (`dct`) |
|---|---|---|
| program | PS-X EXE at IN/DR + 0x60000, text at 0x80010000 | PS-X EXE at IN/DCT + 0x24 |
| song table | 0x80014080, 0x40 bytes a song | same record layout, found by its artist pointer |
| audio table | 0x800A2D58 | 0x800DDE34 |
| audio files | `/DR/Dnn.DAT` | `/D00nn.DAT` (18-byte prefix before the first frame, stripped) |

Song record: `+0` u16 display BPM (DCT shows 100 for most songs: not a tempo), u16 song number;
`+4` title, `+8` artist, `+0xC` title image name; `+0x10` u8 preview, u8 full track: index into the
audio table, file number = index − 2.

Audio table entry (0x20 bytes): path pointer, u16 n, u16 key1; u16 key2, u8 key3 — the same
three keys as Extreme's `mp3_tab.bin`, decrypted by `lib/k573tools/k573/k573mp3.py`.

Charts `seq<NNN>01.bin`: 10 × (u32 present, u32 count, u32 start), then 8-byte events from 0x78:
u16 arrows (1 L, 2 D, 4 U, 8 R; second pad << 8), u8 measure, u8 fraction of the measure (/256),
u32 type (4 = note, 256 = end of chart). Slots: 0-2 single Basic/Trick/Maniac, 3 single S.Maniac
(DCT), 4-6 couple (dropped), 7-9 double Basic/Trick/Maniac (DR has no double Maniac).
Mapped to Extreme Basic/Difficult/Expert/Challenge.

Timing `ttb<NNN>02.bin`: u16 pairs, two header pairs, then (beats in the measure, start time in
1/75 s) per measure, then (0, end time). Measures can have 2 beats. The times count from the start
of the MP3: with no offset the notes sit +16 ms (median, 40 songs) before the music's onsets
(`tools/disc/onsets.py`; stock Extreme +38 ms, StepMania imports about −14 ms).

### Exported (Source/agents/earlymix/export)

- **dr: 26 songs.** Skipped: Boom!Boom!Boom!Boom!, New York City Boy and Night Fever (placeholder
  charts: these songs are disabled in this release and their audio slots serve How Gee,
  Macarena and Surfin' U.S.A.), 5.6.7.8 (shares Twilight Zone's audio; its chart doesn't fit it).
- **dct: 13 songs**, with single S.Maniac (exported as Challenge) and double Maniac.
- Feet are estimated (the newmix stream's radar fit): the game's own ratings aren't decoded.
- No banners: DR's art is in `.lz0` images not yet decoded, DCT's title art is untested; the
  importer makes text banners.

## Open points

- **Full-track size (dr):** all 26 Disney's Rave tracks are 256 kbit/s, 2.9-3.8 MB, above the
  ~2.43 MB that leaves Extreme's previews preloaded (docs/remaster.md). The export keeps them
  as decrypted (the format's rule); they need re-encoding at ≤ 160 kbit/s in the import, or
  the format needs an exception. DCT's are 1.5-1.8 MB.
- **Sync of 10 songs not confirmed:** the onset check finds them 110-290 ms off (beat-level
  ambiguity is likely; the other 29 cluster at +5..+25 ms). Listed in each meta.json's notes;
  test them in MAME (`tools/synctest.py`) before release.
- No MAME boot of DR/DCT was attempted: the strings and tables identify both games.

## Dancing Stage featuring TRUE KiSS DESTiNATiON (`tkd`, separate CD)

`Source/DancingStage feat True Kiss Destination/DSfeatTKD.CUE` (GN884 JAA, 2000; not on the
SuperDisc DVD). `tools/mixes/tkd.py` reads the BIN/CUE directly:

```
python tools/mixes/tkd.py list | match | export [--disc CUE] [--out DIR]   # default Source/exports
```

- **Disc:** track 1 MODE2/2352 (ISO 9660: `PSX.EXE`, the flash installer, and `GN884JA.BIN`, the
  16 MB onboard flash image), tracks 2-33 Red Book audio. Song music is **CD-DA**, not k573 MP3:
  tracks 10-33 are preview (24 s) / full (~100 s) pairs; 2-6 system music; 7-9 silent.
- **Flash:** `GN884JAA` header, PS-X EXE header at +0x24, text at +0x824 (0x80010000). Same
  plain-name filesystem as DR/DCT (`early_iffs.py`), one directory copy (entries 4-11 MB).
- **Song record** (0x50 bytes, 11 of them from 0x800B3140): title/artist pointers (lower case:
  "pure mind 120"), u16 song number ×4, u8 preview track, u8 full track (= CD track numbers),
  i16 ratings at +0x1C on another scale. Select-wheel art: `mussel_label_<num>.lz` (112×40 TIM).
- **Charts** `seq<NNN>00.bin`: 12 × (u32 present, u32 count, u32 start) then 4-byte events from
  0x90 (u8 pad-1 arrows, u8 pad-2 arrows, u8 measure, u8 fraction/256); no end events.
  Slots: 4 single easy, 0-2 single Basic/Trick/Maniac, 3 single hardest, 5-7 couple, 11 double
  easy, 8-10 double Basic/Trick/Maniac. Exported as single Beginner/Basic/Difficult/Expert/
  Challenge and double Basic/Difficult/Expert; couple and double easy dropped.
- **Timing** `ttb<NNN>01.bin`: (beats, start in 1/75 s) per measure from measure 0, then (0, end),
  counted from the start of the CD track (INDEX 01). No header pairs (unlike DCT).
- seq/ttb numbers are not song numbers (`SEQ_OF`: seq003 and seq009 don't exist). Found by the
  onset fit of every chart against every track, the two 176-BPM songs by length. All 11 charts
  then sit +8..+17 ms before the music's onsets (How do you think? +42, SEXY PLANET −10) with no
  offset; the onset check needs a narrow window (±100 ms), the music is periodic.
- **Export:** 11 songs in `Source/exports/tkd`: the 9 TKD originals (vict, prec, howd, pure, digi,
  helo, afri, over, resp) plus CELEBRATE NITE and SEXY PLANET (Extreme codes nite, sexy; the
  importer skips them as stock). Audio is encoded from the CD at 160 kbit/s with the LAME_DELAY
  alignment (`mix_import.encode_aligned`), 1.9-2.3 MB. Feet estimated (radar fit).
- **Unused audio:** tracks 12/13 are a 12th preview/full pair (113.8 s, the preview is the
  full track from 44 s) with no song record, chart or art. No other chart data in the flash.
- Hidden-song brute force (docs/catalogue.md) doesn't apply: file names are stored in plain
  text, and every seq/ttb/label file belongs to a song record.
