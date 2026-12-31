# DDRShine app

A local browser front end for the build tools. It runs on your machine only (127.0.0.1) and
has no dependencies beyond Node 18+ and the Python tools.

Pick the engine in the header, restore any mix's stock list ("Restore stock list from…"), and pick a
theme in Build. The whole model is in [docs/builder.md](../docs/builder.md); the path from a song list to
a burned disc and a cabinet install is [docs/workflow.md](../docs/workflow.md).

```
node app/server.mjs
```

Then open http://127.0.0.1:5730.

| Tab | What you can do |
|---|---|
| Library | Browse every song as its banner. Open one for its preview audio, art, foot ratings, groove radar, a step-density strip per chart, and its background-movie timeline. Remove or put back stock songs, add StepMania folders (it lists the folders under `DDRSHINE_SONGS`, default `../TreadmillGenerator/Source`), re-import, or restore the stock list. |
| All songs | Every song from your own discs: the catalogue (`Source/catalogue.csv`) with each song's exported copies under `Source/exports` (arcade mixes and console discs `cs-*`), grouped by the mix the build takes it from, and marked in or out of the current workspace's build. Each row shows the song's generated banner (`Source/wheelart/generated/banners`, else the export's own) and its title strip in the theme you pick (`Source/wheelart/generated/<theme>/title_strip`), with a flag per theme. Filter by mix, in/out of the build, missing art, or catalogue songs no disc of yours has. "Make strips" / "Make banner" on a row, the ticked-songs buttons and "All missing …" run `tools/strips.py` / `tools/banners.py` (docs/wheelart.md). The view comes from `tools/songpool.py`, which only reads. |
| Theme | Export the game's 151 UI textures, then drop a PNG on any texture to replace it (the original is kept as `.png.orig`; Revert puts it back). "Check edits" runs `theme.py check`. |
| Voice | Three views of the announcer clips of all 13 mixes with a voice source (`tools/announcer.py`; everything is saved to `tools/mixes/announcer_roles.json`). **Label clips:** pick a mix, play each clip, type what it says and its role (Enter saves and moves on); labels made by ear win over the guesses from the game code, and a clip with the same recording in another mix shows that mix's words greyed. **Matrix:** one row per role, one column per mix (tick boxes choose the mixes). Each clip is a ▶ button (its words in the tooltip), a ✓ that approves that clip for that role (stored on the clip as `ok: {role: date}`, so it lapses if the clip later gets another role), and a ⚑ flag with an optional note. "approve all" under a role approves its whole row (flagged clips skipped); the role turns cyan when part of the row is approved and green when all of it is. A flagged clip leaves its role (role `unknown`, so swaps stop using it) until the flag is cleared, which puts the role back. In an empty cell, ↑ means the swap uses the parent role there and · that it keeps EXTREME's clip. Filters: words or role, flagged only, unused clips, not approved only. **Voice pack:** each EXTREME line and the clip that replaces it, filled by role from any mix and changed by hand, saved to `Source/voicepacks/` for the Build tab's Announcer picker. For help from friends, `tools/voicesurvey.py` makes a standalone copy of Label clips and the Matrix, plus a hosted version with a passphrase, a Send button and an admin page of votes (docs/sound.md, "Voice survey"). |
| Build | Build a disc image into `Source/build/<name>` with the library, remaster folder and (optionally) the theme. Has a menu-music picker (another mix's title, Select Music and results music, or the theme's) and an announcer picker (any mix with a role table, the theme's, or a saved voice pack), shows the room left with the chosen options (song cap, flash file table, PC card; red when over, which stops a build), and lists past builds and what each changed. Title strips and Banners (EXTREME) build with the generated wheel art from the All songs tab (`--title-strips`, `--banners generated`). |
| Saved builds | Keep a finished build (its flash images, the CD files it changed, and the recipe) under `Source/builds/<name>` with an installer menu title; retitle, rebuild from the recipe, or delete. |
| Disc | Pick saved builds and SuperDisc mixes, order the installer menu (up to 16), and build a SuperDisc-style ISO + CHD in `Source/discs/<name>`; download it. ([docs/superdisc.md](../docs/superdisc.md)) |
| Play test | Boot a build in MAME headless, optionally selecting and playing a song on a chosen difficulty, recording the audio. Shows the snapshots and the recording. "Sync test" autoplays the Beginner chart and reports the judgments (`tools/synctest.py`). |

The log drawer at the bottom streams the running tool's output. One job runs at a time.

Deep links: `#song=radu`, `#tab=theme`, `#tab=pool`, `#tab=disc&menu=build:omni,stock:max2`.

Settings (environment variables): `PORT` (5730), `PYTHON` (python), `DDRSHINE_SOURCE` (the data
folder, default `<repo>/Source`), `DDRSHINE_SONGS` (StepMania folder to browse).
