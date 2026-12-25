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
| Theme | Export the game's 151 UI textures, then drop a PNG on any texture to replace it (the original is kept as `.png.orig`; Revert puts it back). "Check edits" runs `theme.py check`. |
| Voice | Label announcer clips by ear (EXTREME, MAX2, MAX: play, type what it says, pick a role; saved to `tools/mixes/announcer_roles.json`, ear labels win over code-derived guesses), a Matrix of roles × mixes (all 13 mixes with a voice source, chosen by tick box: one row per role, and per mix a play button per clip (its words in the tooltip), a ✓ that approves that clip for that role (saved on the clip as ok: {role: date}; the role turns green when every clip shown is approved) and a ⚑ flag with notes, both saved in the role table; ↑ or · marks a mix that lacks the role and uses its parent role or keeps EXTREME's), and make a voice pack: each EXTREME line and the clip that replaces it, filled by role from MAX2 or MAX and adjusted by hand, saved to `Source/voicepacks/` for the Build tab's Announcer picker. |
| Build | Build a disc image into `Source/build/<name>` with the library, remaster folder and (optionally) the theme. Has menu-music and announcer pickers (the announcer list includes saved voice packs), a menu-music picker (another mix's title, Select Music and results music, or the theme's), shows the room left with the chosen options (song cap, flash file table, PC card; red when over, which stops a build), and lists past builds and what each changed. |
| Saved builds | Keep a finished build (its flash images, the CD files it changed, and the recipe) under `Source/builds/<name>` with an installer menu title; retitle, rebuild from the recipe, or delete. |
| Disc | Pick saved builds and SuperDisc mixes, order the installer menu (up to 16), and build a SuperDisc-style ISO + CHD in `Source/discs/<name>`; download it. ([docs/superdisc.md](../docs/superdisc.md)) |
| Play test | Boot a build in MAME headless, optionally selecting and playing a song on a chosen difficulty, recording the audio. Shows the snapshots and the recording. "Sync test" autoplays the Beginner chart and reports the judgments (`tools/synctest.py`). |

The log drawer at the bottom streams the running tool's output. One job runs at a time.

Deep links: `#song=radu`, `#tab=theme`, `#tab=disc&menu=build:omni,stock:max2`.

Settings (environment variables): `PORT` (5730), `PYTHON` (python), `DDRSHINE_SOURCE` (the data
folder, default `<repo>/Source`), `DDRSHINE_SONGS` (StepMania folder to browse).
