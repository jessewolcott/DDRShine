# DDRShine app

A local browser front end for the build tools. It runs on your machine only (127.0.0.1) and
has no dependencies beyond Node 18+ and the Python tools.

Pick the engine in the header, restore any mix's stock list ("Restore stock list from…"), and pick a
theme in Build. The whole model is in [docs/builder.md](../docs/builder.md).

```
node app/server.mjs
```

Then open http://127.0.0.1:5730.

| Tab | What you can do |
|---|---|
| Library | Browse every song as its banner. Open one for its preview audio, art, foot ratings, groove radar, a step-density strip per chart, and its background-movie timeline. Remove or put back stock songs, add StepMania folders (it lists the folders under `DDRSHINE_SONGS`, default `../TreadmillGenerator/Source`), re-import, or restore the stock list. |
| Theme | Export the game's 151 UI textures, then drop a PNG on any texture to replace it (the original is kept as `.png.orig`; Revert puts it back). "Check edits" runs `theme.py check`. |
| Build | Build a disc image into `Source/build/<name>` with the library, remaster folder and (optionally) the theme. Lists past builds and what each changed. |
| Play test | Boot a build in MAME headless, optionally selecting and playing a song on a chosen difficulty, recording the audio. Shows the snapshots and the recording. "Sync test" autoplays the Beginner chart and reports the judgments (`tools/synctest.py`). |

The log drawer at the bottom streams the running tool's output. One job runs at a time.

Deep links: `#song=radu`, `#tab=theme`.

Settings (environment variables): `PORT` (5730), `PYTHON` (python), `DDRSHINE_SOURCE` (the data
folder, default `<repo>/Source`), `DDRSHINE_SONGS` (StepMania folder to browse).
