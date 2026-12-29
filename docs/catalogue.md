# Song catalogue: what we have, what's missing, what's hidden

`tools/catalogue.py build` writes `Source/catalogue.csv`: one row per distinct song, with its
artist, whether we can build it, every exported copy of it, and the RemyWiki pages it appears on.
`tools/wheelart.py dump` reads the artists from it.

## Inputs

| File (under `Source/`, git-ignored) | What it is |
|---|---|
| `exports/<mix>/<code>/meta.json` | every song we can build (the mix exporters) |
| `docs/songlists/extreme-omnimix.csv` (repo) | stock EXTREME's titles |
| `remywiki/songs.tsv` | RemyWiki song tables for every arcade release up to EXTREME (26 pages) |
| `remywiki/cs-songs.tsv` | the same for console releases up to EXTREME CS and ULTRAMIX (42 pages) |
| `remywiki/hidden.csv` | songs found in the flash data with no song record (below) |
| `remywiki/artists-extra.tsv` | artists RemyWiki gives only on song pages, and fixes for titles two songs share |

RemyWiki refuses plain HTTP clients, so the tables were read in a browser with Playwright: each
mix page's tables with a Song and an Artist column, one row per song. The pages and the
extraction are in the session that made them; rerun the same way to refresh.

## Matching titles

Titles are compared uppercased with everything but letters, digits, kana, kanji and hangul
removed. The game data romanises Japanese and Korean titles (KAKUMEI for 革命, BA KKWO for
바꿔), so `catalogue.ALIAS` maps RemyWiki's spelling to the game's. A title that is a prefix of
another counts only when it is at least half the length (MICKEY is not MICKEY MOUSE MARCH), or
when our title just lacks a subtitle and only one RemyWiki title fits (TURN ME ON).

Two pairs of different songs share a title, so the catalogue and the importer
(`mix_import.DIFFERENT_SONGS`) tell them apart by song code:

| Code | Song | Code | Song |
|---|---|---|---|
| `twen` | 20,November / DJ nagureo (EXTREME) | `nove` | 20,NOVEMBER (D.D.R. version) / N.M.R feat. DJ nagureo; EuroMIX2 titles it plain 20,NOVEMBER |
| `skyh` | SKY HIGH / DJ MIKO (Solo 2000, EXTREME) | `kyhi` | SKY HIGH / LUCYFER (4thMIX PLUS, 5thMIX) |

Before this, the importer took both `nove` and `kyhi` for EXTREME's songs and left them out of
the omnimix. Spin-offs also reuse codes for other songs (Dreams Come True's `snow` is snow
dance, not ever snow), so a code match counts only when the titles are related.

## Duplicates

No song is in the omnimix twice. Titles that repeat are other versions Konami shipped as their
own songs, with their own charts: remixes (B4U and B4U(B4 ZA BEAT MIX)), long versions
(DYNAMITE RAVE(Long ver.)), and the NONSTOP MEGAMIX cuts (AFRONOVA(FROM NONSTOP MEGAMIX)).

## Hidden songs in the flash data

The flash file table stores hashes of file names, not names. Hashing `data/mdb/XXXX/XXXX.cms`
(and the art and lamp files) for every four-character code `[a-z0-9]{4}` and keeping the matches
whose hash isn't a known song's finds song folders with no song record:

| Mix data | Code | Song | Has |
|---|---|---|---|
| 3rdMIX PLUS | `tota` | TOTAL RECALL / ULTIMATE HEIGHTS (from beatmania 5thMIX) | single and double Basic/Another/Maniac, lamps, background, banner, CD art |
| 3rdMIX Ver.Korea | `cant` | CAN'T TAKE MY EYES OFF YOU (70's Remix) / BEAT BOX | the same |
| EuroMIX | `beat` | BEATS LIKE THIS / UNKNOWN PROJECT | the same |
| 3rdMIX Ver.Korea | `xana` | XANADU (the omnimix has it from 5thMIX) | the same |
| EuroMIX | `stri` | STRICTLY BUSINESS (the omnimix has it from Ver.KOREA2) | the same |

None of the three new songs has audio on the disc: each mix's audio table lists exactly the
files in its CD folder. Their charts end at about 80 s. Nothing else turned up in EXTREME,
MAX2, MAX, 5thMIX, 4thMIX PLUS, EuroMIX2 or Solo 2000, and the four codes Ver.KOREA2 skips
(kor1, kor3, kor4, korb) left no files.

The arcade discs say the same (*observed*, December 2026):

- **3rdMIX PLUS game and install CDs** (`DDR_3RDPLUS_GM.ISO`, `_IN.ISO`): the same 184 audio files
  as the DVD's 3rdplus, byte for byte, and the same 973-file flash with the same 98 song records.
  The records use all 184 audio entries, no flash file is big enough to be a track, and the
  disc has no unreferenced sectors. Only the program differs (CD paths, and the switch and
  security reads the SuperDisc copy hard-wires). The program also keeps a leftover five-song
  course, `xana, foll, tota, rock, endo`: TOTAL RECALL was meant for a course too. Its audio
  exists only in beatmania 5thMIX.
- **Dancing Stage EuroMIX arcade CD**: the same game as the DVD's euromix1 (78 audio files and
  the flash data identical; only the program's CD paths and switch reads differ). No audio for
  `beat`, and none of the first Dancing Stage's three songs.

## Missing songs

`status = missing` rows are songs RemyWiki lists that no export has, with the pages they're on.
By source, for the releases up to EXTREME:

| Source | Songs |
|---|---|
| 2ndMIX CLUB VERSiON 1 and 2 (arcade; also the CLUB VERSiON Dreamcast disc) | 33 |
| Dancing Stage, the first European release (arcade) | 3 |
| Dancing Stage featuring DREAMS COME TRUE (PS1 extras) | 4 |
| Japanese consoles: DDRMAX2 CS, EXTREME CS, Party Collection, Oha Suta, Tokimeki, Olympics 2000 | 32 |
| North American PS2: DDRMAX, DDRMAX2, EXTREME | 37 |
| ULTRAMIX (Xbox) | 28 |
| European consoles: MegaMiX, Fever, Fusion, PARTY EDiTiON | 34 |

Every one needs that game's data and, for the console games, a new extractor. [console-discs.md](console-discs.md) lists the PS1 and PS2 discs for all three regions and what each adds.

Dancing Stage featuring TRUE KiSS DESTiNATiON's 9 songs came off its arcade CD in December 2026
(`tools/mixes/tkd.py`, [mixes-early.md](mixes-early.md)) and are exported as mix `tkd`. That disc
also has one unused song as CD audio only (tracks 12 and 13: a 114 s track and its preview, no
record, chart or art), so it can't be built.

## Picking a library: `library select`

The catalogue's `pick` column (first column; `1` picks a row, and the picks survive
`catalogue.py build`) is the song list of a build. `library select` makes a workspace's library
exactly those songs:

```
python tools/ddrshine.py library select --save-picks --workspace WS   # start from WS's current library
# edit Source/catalogue.csv: clear and set `pick` (or keep a list: --save-picks FILE, then --picks FILE)
python tools/ddrshine.py library select --dry-run --workspace WS      # the plan and the room left
python tools/ddrshine.py library select --workspace WS                # apply it, then build as usual
```

A picks file has one song per line: a catalogue key, a song code, an export version (`mix/code`,
which also chooses that version, e.g. `4thplus/oose` instead of the newest `5th/oose`) or a title;
`#` starts a comment. `--save-picks FILE` writes one with each song's title and artist.

What select does (tools/mixes/picks.py):

- picked songs the engine has stay stock; unpicked engine songs are removed (never the
  Nonstop/Oni-only records; engine songs the catalogue doesn't list are kept);
- imported songs still picked stay as they are; the rest are removed;
- the other picked songs are imported from their exports (newest mix's version unless the pick
  names one, or `--prefer oldest`); picked songs with no data (`missing`, `hidden-no-audio`) are listed
  and skipped.

Before changing anything it checks the plan against the three limits and prints the room left:

| Limit | Size | 446-song omnimix |
|---|---|---|
| Songs (`--max-songs`, the build's `--songcap`) | 505 | 59 free |
| Flash file table | 3,071 files (4 to 5 per song) | 851 free |
| PC card | 32 MB card image (about 38 to 76 KB per song) | about 8.3 MB free |

If the plan is over any of them it stops and says by how much, so you unpick and run it again.
The song cap is the one that runs out first. The CD image isn't limited by the game but grows
about 1.9 MB per added song (1.09 GB at 444 songs: fine for MAME and DVD, too big for a CD-R).
Builds past 446 songs haven't been played in MAME yet: test one before relying on it.
