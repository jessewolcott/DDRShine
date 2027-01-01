# Song wheel art and title strips

Each song on the Select Music wheel is drawn from a **title strip**: `data/mdb/<code>/<code>_nm.tim`
(`_nm.cmt` on the 5th-era engines), 192x32, 4 bits per pixel, the title and artist in yellow on black.
The game tints the strip itself (blue/cyan on the wheel), and black is see-through on screen.

Songs taken from other mixes bring strips drawn in that mix's style. Some 3rd-era and spin-off songs
have none at all, so an omnimix wheel mixes several lettering styles. To fix that, every song gets a new
strip in one theme's style, made with Claude Design, and `build --title-strips` puts them in.

## The steps

1. **Dump the art:** `python tools/wheelart.py dump` writes every mix's art under `Source/wheelart/<mix>/`.
   It also writes a `todo.csv` per theme mix (songs with no art in it) and `kinds.csv`, which lists
   every art kind with its size and colours.
2. **Make the design packs:**
   ```
   python tools/wheelart.py design --workspace Source/agents/sdtest/ws-omni
   ```
   This writes one pack per theme (EXTREME, MAX2, MAX, 5th) under `Source/wheelart/design/<theme>/`.
   It empties each folder first, so it is for a first run only; once the generator pages are saved
   there, keep them (see [Strips to redo](#strips-to-redo)).

   | File | What it is |
   |---|---|
   | `style.md` | The theme's lettering, measured from its real strips: palette, line heights, how the artist is set. |
   | `prompt.md` | The prompt for Claude Design. |
   | `reference/`, `reference_x4/` | 24 real strips, at 1x and at 4x, and `reference/index.csv` with what each says. |
   | `sheets/` | Contact sheets of all of the theme's real strips. |
   | `songs.csv` | Every picked song in `Source/catalogue.csv` (446): code, title, artist. Codes are the build's own when `--workspace` is given; the songs whose codes clash were renamed, e.g. DCT `snow`→`snoa`. |
   | `redo.csv`, `redo.md` | Strips to make again (below), with the full upload and save paths. |

3. **Generate:** upload `songs.csv`, `style.md`, `reference_x4/` and `reference/index.csv` with
   `prompt.md`. Save the PNGs as `Source/wheelart/generated/<theme>/title_strip/<code>.png`
   (lowercase theme folder: `extreme`, `max2`, `max`, `5th`).
4. **Build:** `python tools/ddrshine.py build ... --theme extreme --title-strips theme`. See below.

## The style of each theme

| Theme | Title | Artist line |
|---|---|---|
| EXTREME | Upright, extra wide, heavy | `/ ARTIST` (space after the slash) |
| MAX2 | Heavy italic | `/ Artist` |
| MAX | Heavy italic | `/Artist` |
| 5th | Squared techno italic, thick outline | `/Artist` |

The artist comes from `Source/catalogue.csv` (RemyWiki). Fixes go in `Source/remywiki/artists-extra.tsv`,
keyed by code or by `mix/code` when two mixes share a code. Licensed covers credit the composition
(e.g. *Superstition* / Stevie Wonder). RANDOM and *How Gee* have no artist.

## Strips to redo

`Source/wheelart/strip-titles.tsv` lists strips that must be generated again and the text to use. Its
columns are code, title, artist and reason, and `#` starts a comment. The text replaces the catalogue's
in `songs.csv` and `redo.csv`. It holds titles that need symbols or scripts the first pass got wrong:

- symbols: BRE∀K DOWN!, CANDY☆, CANDY♥ and ♥LOVE² シュガ→♥;
- the Japanese titles of the 3rd-era, Solo and Dreams Come True songs, in kana and kanji rather than romaji;
- the Korean songs, in Hangul.

After editing it, redraw the changed strips with `tools/strips.py` (below), which reads the same file:

```
python tools/strips.py --force --only CODE...
```

The new PNGs overwrite the old ones in the same `title_strip/` folder.

Do not rerun `wheelart.py design` for this. It deletes and rewrites each `Source/wheelart/design/<theme>/`
folder, and with it the `title-strips.html` generator pages that `strips.py` runs. Those pages came out of
Claude Design and cannot be made again by the tool.

## Checking a set

Before building, check that every PNG:
- is 192x32 RGB with no alpha;
- uses only yellow tones (R≈G, B≈0) on black;
- is not blank;
- does not touch the right edge (a sign that the text was cut off).

The builder reduces each strip to 16 colours without dithering. A preview of that reduction looks the
same as the PNG.

## `build --title-strips DIR|theme`

- `theme` means `Source/wheelart/generated/<--theme>/title_strip/`. A folder path works too.
- Every song in the build that has `<code>.png` gets that strip, stock songs and imported songs alike.
  Songs with no PNG keep their own strip.
- Three stock EXTREME strips are 192x33 (`dgen`, `stoi`, `suns`). The PNG is padded with a black row to fit.
- It is an error if the workspace, theme or remaster has already changed a stock song's strip.
- The build prints `title strips: N from DIR; K keep their own; U PNGs match no song`.

Tested in MAME on a 454-song omnimix with all four themes: each build replaced 446 strips, booted,
showed the new strips on Select Music, and played a song.

## Every song, not only the picked ones: `tools/strips.py`

The generator pages draw only the songs they were made for. `python tools/strips.py` runs each theme's
page headless in Chrome with every song in `Source/catalogue.csv`, so any song list in any of the four
themes has a strip in the same style. The page's own entries are kept as they are. Every other song gets
its catalogue title, its artist (or RemyWiki's), and any override in `strip-titles.tsv`. It writes only
missing strips; `--force` rewrites them all. `--check` redraws the page's own songs and compares them
with the strips on disk. Codes follow the omnimix build (`Source/workspace/library.json`). If a second
song shares a code, its strip is written as `<mix>_<code>.png`.

## Banners: `tools/banners.py` and `build --banners DIR|generated`

`python tools/banners.py [--sheet]` writes a banner (256x80) and a small banner (128x40) for every
non-stock catalogue song to `Source/wheelart/generated/banners/{banner,banner_small}/<code>.png`. It
uses the best art any of the song's mixes has:

| Method | Source | What it does |
|---|---|---|
| copy | MAX, MAX2, EuroMIX 2, 4thMIX PLUS, console discs | Takes the real banner as it is. |
| logo | 3rdMIX PLUS, 3rdMIX Korea, EuroMIX, Solo 2000 | Scales the title logo up into x 6..182, over the song's dimmed background. The import places the logo at its own size, so it looks small. |
| jacket | 5thMIX | 5thMIX's own banners are tight crops. This finds the lettering in the full jacket and frames it. |
| text | No art at all (Disney's RAVE, Dreams Come True, TRUE KiSS DESTiNATiON) | Draws a DDR SHINE style banner from the title and artist. |

The game draws the song's version badge over the banner's top right (about x 185-255, y 0-45, animated).
The logo and text banners keep their lettering in x 6..182, left of it. Checked in MAME on an EXTREME
omnimix (MAX2 theme, `--banners generated`): the text banners of Disco Inferno, It's a Small World
(Ducking Hardcore Mix) and Supercalifragilisticexpialidocious and the jacket banner of 17才 show
clear of the badge. Before the fix, the logo of (Mucho Mambo)Sway ran under it.

`sources.csv` records the method and the source mix for each banner. `--sheet` writes contact sheets of
the logo, jacket and text banners.

A song that is not in the build and shares a stock code is written as `<mix>_<code>`, so it can't
replace a stock banner.

`build --banners generated` (or a folder with the same layout) replaces the banner and small banner of
every song in the build that has a PNG, stock and imported alike. It reduces each image to 256 colours
without dithering. The build prints `banners: N songs from DIR`.
