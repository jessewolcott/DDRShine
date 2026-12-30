# Footage: video and GIFs from MAME

The README's GIFs and the trailer footage come from real MAME runs, recorded with sound.

## Recording a run

Set `DDRS_RECORD` on any `test` run (and so on any battery or `synctest.py` run, which call it):

```
DDRS_RECORD=install,play python tools/ddrshine.py test --out <build> ...
DDRS_RECORD=play python tools/battery.py --root Source/footage/battery --force --only theme-extreme+max2
DDRS_RECORD=play python tools/synctest.py --build <build> --song sand
```

- `DDRS_RECORD`: which passes to record. `1` means `play`. A list like `install,play` names the passes.
- `DDRS_RECORD_FROM`: the emulated second to start recording at. Use 40 to skip the boot check.
- `DDRS_RECORD_CHUNK`: seconds per AVI file. The default is 60 and 30 is safer: raw 640x480 is about 55 MB/s.

[`tools/mame/lua/record.lua`](../tools/mame/lua/record.lua) wraps the pass's own script and records every frame with its audio. `-sound none` still mixes the audio, so the recording has it. The movie size is fixed at 640x480 with nearest-neighbour scaling. Without that, MAME sizes the movie from the BIOS screen, which is 256 wide, and garbles every later screen mode. At 640x480 the 573's 320x240 modes are exactly 2x and its 640x480 modes are 1:1.

After the run, [`tools/footage.py`](../tools/footage.py) joins the chunks into
`<out>/footage/<pass>.mkv` and deletes them. The master is lossless (H.264 RGB qp 0, FLAC) at
the game's 59.83 Hz. `<pass>.json` next to it records the emulated second the master starts at.

## Cutting clips

```
python tools/footage.py sheet <master>                   # a frame every 2 s, timestamped
python tools/footage.py find <master> docs/images/x.png  # when in the master a still was taken
python tools/footage.py clip <master> START DUR out/name --gif 480
```

`clip` writes two files:

- `name.mp4`: the master scaled by the largest whole factor that fits 1080 lines (2x for a
  640x480 master, so 1280x960), pillarboxed to 1920x1080, H.264 CRF 12 with AAC 320k. It drops
  into any editor.
- `name.gif`: only with `--gif WIDTH`. It is that wide, 20 fps, with its own palette, for the README.

Footage holds Konami's graphics and music. It stays in `Source/footage/`, which is git-ignored.
The README GIFs are screenshots in motion, under the same terms as the screenshots
([limitations.md](limitations.md)).

## Logo and social previews

`python tools/social.py` makes each repo's GitHub social preview (1280x640) in the DDR SHINE look, as
`<repo>/.github/social-preview.png`. GitHub only takes the image through
Settings > General > Social preview.

`python tools/social.py --logo DIR` writes the DDR SHINE logo for video:

- `ddrshine-logo.svg`;
- `ddrshine-logo-3840.png`, transparent;
- title cards on the boot-screen stage at 3840x2160 and 1920x1080.
