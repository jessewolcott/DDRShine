# Console discs: which home releases hold songs we don't have

Home releases of DDR have songs that never had a System 573 arcade chart. This page lists every
PlayStation and PS2 disc, from North America, Europe and Japan, that holds songs the omnimix
doesn't have yet, and how many each one adds. None of these discs are in `Source/` yet, and no
console extractor exists. Nothing past PS2 is in scope: no Xbox, GameCube, Wii or later.

## How the list was made

The songs come from RemyWiki's regional game lists, read with Playwright in December 2026:
[North American](https://remywiki.com/North_American_DanceDanceRevolution_Games),
[European](https://remywiki.com/European_DanceDanceRevolution_Games) and
[Japanese](https://remywiki.com/Japanese_DanceDanceRevolution_Games).

1. Every song table on each PS1 and PS2 game page was matched against `Source/catalogue.csv`.
   Songs whose status is stock or exported were dropped.
2. For each song left, the song page's DDR difficulty tables say which games had a chart for it.
   If any of those games is a 573 arcade mix, the song counts as arcade, not console. Charts
   only in the European Dancing Stage Fusion arcade game count as console, because that game
   isn't a 573 game.
3. Each song counts under the first disc below that has it, in the order NA, EU, JP, so no song
   is counted twice.

The results are in three files git ignores, one row per song, each with the games it's on, its
catalogue status and its arcade charts:

| File | Region |
|---|---|
| `Source/remywiki/na-console-songs.tsv` | North America |
| `Source/remywiki/eu-console-songs.tsv` | Europe |
| `Source/remywiki/jp-console-songs.tsv` | Japan |

## Core set (through 2004): 10 discs, about 121 songs

| # | Disc | Region | System | New songs |
|---|---|---|---|---|
| 1 | DDRMAX -DanceDanceRevolution- | NA | PS2 | 17 |
| 2 | DDRMAX2 -DanceDanceRevolution- | NA | PS2 | 15 |
| 3 | DanceDanceRevolution EXTREME (the NA home version, not the arcade game) | NA | PS2 | 19 |
| 4 | DanceDanceRevolution KONAMIX | NA | PS1 | 6 |
| 5 | DanceDanceRevolution Disney MIX | NA | PS1 | 5 |
| 6 | Dancing Stage PARTY EDiTiON | EU | PS1 | 5 |
| 7 | Dancing Stage MegaMiX | EU | PS2 | 7 |
| 8 | Dancing Stage Fever | EU | PS2 | 8 |
| 9 | Dancing Stage Fusion | EU | PS2 | 16 |
| 10 | DDR FESTIVAL -DanceDanceRevolution- | JP | PS2 | 21 |

What the core discs add:

- **NA:**
  - 28 licensed and original songs never in arcade (Sandstorm, Busy Child, Go West, Y.M.C.A., …);
  - 18 console-first songs that reached arcade only in SuperNOVA or later (PEACE-OUT, MAXIMIZER, Forever Sunshine, …);
  - 9 CLUB VERSiON songs;
  - KONAMIX's AFTER THE GAME;
  - 5 Disney's RAVE songs our `dr` export lacks.
- **EU:** licensed UK and European pop that is only on European discs (Teenage Kicks, The Lovecats, Freak Like Me, I BELIEVE IN A THING CALLED LOVE, …).
- **FESTIVAL:** the Japanese PS2 version of the Xbox ULTRAMIX. It is the only PS2 source for most of ULTRAMIX's Konami originals (MGS2 mission R, NEMESIS, MAD BLAST, …).

## Recommended add-ons: 2 discs, about 27 songs

| # | Disc | Region | System | New songs |
|---|---|---|---|---|
| 11 | DanceDanceRevolution STR!KE | JP | PS2 | 23 |
| 12 | Dancing Stage featuring DREAMS COME TRUE | JP | PS1 | 4 |

- **STR!KE** is the Japanese PS2 version of ULTRAMIX2: Jesper Kyd's songs, R10K, ZERO-ONE, G2, VJ Army, GYRUSS -FULL TILT-, and others.
- **DREAMS COME TRUE:** the arcade game's 13 songs are already exported as `dct`. This disc adds the 4 songs only on the home version.

## Later games (2005–2008): only if the scope widens

| # | Disc | Region | System | New songs |
|---|---|---|---|---|
| 13 | DanceDanceRevolution EXTREME2 | NA | PS2 | about 18 |
| 14 | Dancing Stage Max | EU | PS2 | 13, plus 4 also on Xbox or STR!KE |
| 15 | DanceDanceRevolution SuperNOVA | NA | PS2 | about 16 |
| 16 | Dancing Stage SuperNOVA | EU | PS2 | 9 |
| 17 | DanceDanceRevolution SuperNOVA 2 | NA | PS2 | about 25 |
| 18 | Dancing Stage SuperNOVA2 | EU | PS2 | 1 (Cara Mia) |
| 19 | DanceDanceRevolution SuperNOVA2 (Japanese version) | JP | PS2 | 1 (LEAVE ME ALONE) |
| 20 | DanceDanceRevolution Disney Channel EDITION | NA | PS2 | about 28 |
| 21 | DanceDanceRevolution X | NA | PS2 | about 6 |
| 22 | DanceDanceRevolution X2 | NA | PS2 | about 13 |

Some of these games share songs with each other, so the real total is a little below the sum of
the column. Shout, Girls Just Wanna Have Fun and Take On Me are on both the NA and EU SuperNOVA
discs, for example. Taking every one of these would push the omnimix past the 505-song cap
([song-cap.md](song-cap.md)).

## Novelty discs: only for a complete set

| Disc | Region | System | New songs |
|---|---|---|---|
| おはスタ DanceDanceRevolution | JP | PS1 | 8 (songs from a kids' TV show) |
| ときめきメモリアル2 Substories ～Dancing Summer Vacation～ | JP | PS1 | 7 (character songs) |

## Not needed

- **Everything on these discs is already in the omnimix or on a disc above:**
  - North America's first *DanceDanceRevolution* (PS1)
  - Dancing Stage EuroMIX (PS1)
  - The PS1 versions of Fever and Fusion (the PS2 versions hold all their songs)
  - Party Collection
  - The Japanese DDRMAX, DDRMAX2 and EXTREME
  - The Japanese PS1 mixes: 1st to 5th, 2ndReMIX, EXTRA MIX, BEST HITS, Disney's RAVE and TRUE KiSS DESTiNATiON
  - 2ndReMIX APPEND CLUB VERSiON vol.1 and vol.2 (no new songs; their charts come from the arcade CLUB VERSiON games)
- **Left out on purpose:**
  - The Olympics 2000 minigame (4 songs, one chart each)
  - Aerobics Revolution and Diet Channel (fitness games with cover versions, no artists credited, no banners; Aerobics Revolution runs at 30 fps)

## Ripping

- **Format:** one straight ISO per PS2 disc. For PS1 discs, BIN/CUE if the disc has CD audio tracks, otherwise ISO.
- **Folders:** one folder per game under `Source/console/`, with the region in the name, e.g. `ddrmax-na/`, `ds-fever-eu/`, `festival-jp/`.
- **Versions:** Greatest Hits and Best reprints are fine. Don't use one region's disc in place of another's: their song lists differ.
- **Disc formats:** NTSC-U, PAL and NTSC-J each have their own disc layout. The extractor will start with DDRMAX (NA), since every PS2 extractor builds on it, then add PAL and NTSC-J.
- **Extract once, keep the results:** each disc is extracted once into `Source/exports/<mix>/`, in the same format the SuperDisc extractors write ([mix-export.md](mix-export.md)). Builds then read the cached songs with `library add-mix`, and the disc isn't read again. Console exports are new song sources, like `dct` and `tkd`, so the cleanup rule applies: never bulk-delete under `Source/exports`.

## Open questions

- **Suspect "missing" rows:** some songs `Source/catalogue.csv` calls missing had charts in pre-SuperNOVA arcade mixes, so they may be variants of songs we already have, not truly missing:
  - gentle stress SENSUAL MIX
  - NEVER ENDING STORY (Power Club Vocal Mix)
  - THE WHISTLE SONG
  - ENTER THE DRAGON (notorious mix)
  - Let the beat hit em! BM II DX
  - PARANOiA MAX DIRTY MIX CLUB ANOTHER 2
  - LUV TO ME (AM MIX)
  - DROP THE BOMB (SyS.F. Mix)
  - PUT YOUR FAITH IN ME (SATURDAY NIGHT MIX)

  Check them against the exports.
- **Tino's White Horse** (Dancing Stage SuperNOVA) has no chart table on RemyWiki, so its other appearances aren't known.
