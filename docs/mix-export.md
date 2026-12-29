# Mix export format (songs from other DDR mixes, ready for the Extreme library)

Every extractor (newer mixes: `tools/mixes/newer.py`; older mixes and the earliest mixes:
their own streams) writes songs in this one format. The importer
(`python tools/ddrshine.py library add-mix <export dir>`) only reads this format, so an
extractor never has to know about the Extreme build.

Exports contain Konami data: write them under `Source/` (git-ignored), never in the repo.

## Layout

```
<export root>/                 e.g. Source/exports (the shared root for every extractor)
  <mix>/                       mix id from tools/mixes/superdisc.py (max2, 5th, 3rdplus, ...)
    catalogue.json
    <code>/                    one folder per song; <code> = the song's code in its own mix
      meta.json
      all.csq                  chart file in Extreme's format (below)
      full.mp3                 full track: plain MPEG audio
      preview.mp3              optional: the mix's own preview clip
      banner.png               optional, 256x80   (Extreme <code>_th.tim)
      banner_small.png         optional, 128x40   (Extreme <code>_ta.tim)
      title.png                optional, 192x32   (Extreme <code>_nm.tim: title text on black)
      bg.png                   optional, 320x240  (Extreme <code>_bk.cmt)
      extreme/                 optional: the same four images already as Extreme files,
        <code>_th.tim          decoded (not LZ-compressed). When present, the importer uses
        <code>_ta.tim          them byte-for-byte instead of converting the PNGs.
        <code>_nm.tim
        <code>_bk.cmt
```

Missing images are fine: the importer makes the missing ones the way the StepMania import
does (a text banner from the title, a dimmed banner as the background, the small banner
scaled from the big one, and the reverse).

## all.csq

Extreme's chart file, as `tools/disc/csq.py` reads and writes it:

- tempo chunk with **tick rate 150** (older mixes store 75; scale their ticks by 2);
- only charts Extreme can show: style `single` (0x14) or `double` (0x18), difficulty
  beginner / basic / difficult / expert / challenge. Drop the rest (couple/unison 0x16,
  battle 0x24, and so on) and list them in `meta.json` `dropped_charts`;
- keep the mix's background chunks (types 4 and 5) as they are. Their movie names may not
  exist on the Extreme disc; the importer repairs the type-5 movie script (below), so the
  extractor doesn't have to;
- the events chunk (type 2) as the mix had it: it must end the song with event 0x0402.

Missing slots (for example no Beginner chart) don't need to be filled: the importer fills
them by copying the nearest difficulty, as the StepMania importer does, and says so in its
report.

## Audio

`full.mp3` is the mix's own track **as decrypted, not re-encoded**: the game plays the raw
MPEG stream, so the chart sync of the original stays exact. Any sample rate the game plays
(the mixes all use 44.1 kHz stereo, 112-160 kbit/s). If a mix has no separate preview,
leave `preview.mp3` out and give `preview_start`/`preview_length` in `meta.json`; the
importer cuts one.

## meta.json

```json
{
  "format": 1,
  "code": "cand",
  "mix": "max",
  "mix_name": "DDRMAX 6thMIX",
  "mix_order": 6,
  "title": "CANDY",
  "title_alt": "CANDY",
  "artist": "",
  "bpm_min": 192, "bpm_max": 192,
  "ratings": {"single": {"basic": 4, "difficult": 6, "expert": 8},
              "double": {"basic": 4, "difficult": 6, "expert": 9}},
  "ratings_estimated": false,
  "charts": ["single/basic", "single/difficult", "single/expert", "double/basic", "..."],
  "dropped_charts": ["couple/basic"],
  "preview_start": 30.0, "preview_length": 15.0,
  "movie_clips": ["jbcand", "..."],
  "long": false,
  "notes": ["anything the importer or a person should know"],
  "source": {"disc": "clarity-with-stage2-dvd.iso", "onboard": "IN/6G", "card": "IN/6C",
             "files": {"all.csq": "data/mdb/cand/all.csq", "full.mp3": "6TH/D/M1DJJYDD.DAT"}}
}
```

| Field | Required | Meaning |
|---|---|---|
| `format` | yes | 1 |
| `code` | yes | the song's code in its own mix (4 lowercase letters/digits, optional 5th digit) |
| `mix`, `mix_name` | yes | mix id (superdisc.py) and display name |
| `mix_order` | yes | release order, used to keep the newest version of a song: 1 = 1stMIX, 2 = 2ndMIX, 3 = 3rdMIX and its PLUS / Korean / Solo / EuroMIX versions, 4 = 4thMIX (PLUS), 5 = 5thMIX, 6 = MAX, 7 = MAX2 and EuroMIX 2, 8 = EXTREME. Use fractions for a mix released between two others (3.5) |
| `title`, `title_alt` | yes | as the mix's database has them (`title_alt` is the line-broken display form; repeat `title` if none) |
| `artist` | no | Extreme's database has no artist; used for matching and reports only |
| `bpm_min`, `bpm_max` | yes | display BPM (from the chart's tempo map if the mix doesn't store it) |
| `ratings` | yes | feet per style and slot, Extreme slot names; omit slots without a chart |
| `ratings_estimated` | no | true when the mix had no feet (DDRMAX) and they were estimated |
| `charts`, `dropped_charts` | yes | `style/slot` of charts written / dropped |
| `preview_start`, `preview_length` | when no preview.mp3 | seconds into full.mp3 |
| `movie_clips` | no | clip names the mix's movie script uses |
| `long` | no | long version (costs 2 stages), from the source engine's own flag bit (docs/mdb.md "Long versions") |
| `notes` | no | free text |
| `source` | yes | where each file came from |

## catalogue.json

```json
{"format": 1, "mix": "max", "mix_name": "DDRMAX 6thMIX", "mix_order": 6,
 "songs": [{"code": "cand", "title": "CANDY", "dir": "cand"}],
 "skipped": [{"code": "titl", "reason": "system record"}]}
```

## What the importer does with an export

`library add-mix <export root or mix folder> ... [--from-mix ID ...] [--exclude-from-mix ID ...]
[--max-songs N] [--prefer newest|oldest] [--include-stock] [--only CODE|MIX/CODE ...] [--limit N] [--dry-run]`.
Give every export root in one call. `--from-mix` is repeatable (`--mix` is a different option:
the workspace's target game). Without it, every mix is imported except `dct`, `tkd` and Solo (name them with `--from-mix` to add them),
in fill order: mainline newest first, then Solo, then spin-offs and console discs. Songs are added until the song
cap, the flash file limit or the PC card space runs out; the left-out songs and their reasons go
in the report. The limits and version-folder bits are described in docs/mixes-newer.md. The importer:

1. reads every `meta.json`;
2. matches songs to Extreme's stock list and to each other by code, then by normalized
   title (case, spaces and punctuation ignored);
3. skips songs Extreme already has (unless `--include-stock`) and, among mixes, keeps the
   version with the highest `mix_order` (`--prefer oldest` for the lowest);
4. gives each new song a free Extreme code (its own code when free), builds the
   workspace song folder (`library/<code>/built/`) the build already understands, and adds it
   to `library.json` with `"kind": "mix"`;
5. rewrites the movie script so every clip name exists on the Extreme disc (names the
   Extreme disc lacks are replaced by stock clips);
6. re-encodes a full track over 2.4 MB (the preload budget, tools/remaster.py) at the highest
   bitrate that fits, with the StepMania path's alignment (resample to 44.1 kHz, start
   `LAME_DELAY` samples early, no Info frame), so the game's raw decode keeps the export's timing;
   previews of imported songs are streamed (priority 0xFF) rather than preloaded;
7. writes `mix-import-report.json` and `.txt` next to `library.json`: what was added, skipped
   and why, chart differences against the Extreme version of the same song, and every imported
   song's warnings, including the export's `notes` (for example uncertain sync).

Build with `--songcap N` for more than 248 songs.
