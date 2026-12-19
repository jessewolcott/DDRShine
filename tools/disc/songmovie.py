"""A song's own music video as background movies (all.csq chunk 5 + MOV/*.SBS clips).

The game can only play clips whose names are in the program's fixed list of 353 (docs/movies.md),
so an imported song borrows names: the 4 disc clips no stock song uses, plus clips used only by
songs the library removes. This module does the two halves:

  encode(video, csq_bytes, video_start, out_dir)  at import: cut the song into SEGMENTS
      measure-aligned parts and encode one 80-frame clip per part (movie.json + clipN.sbs).
  script(movie, names)  at build: the chunk-5 body for the clips the song actually got.

Each part plays with op 4 (beat-locked, as Konami's song clips do): the clip covers the first
`beats` beats of its part (at most ~8 s, so the video moves at roughly 10 fps or better), loops
every `beats` beats, and the next part starts the next clip. Op 9 at the end stops the movie,
two measures before the song's end event, like the stock songs.
"""
import json
import os
import struct

import csq
import sbs

SEGMENTS = 8          # the game preloads up to 8 clips into its cache slots (docs/movies.md)
MAX_SECONDS = 8.0     # longest stretch of video one 80-frame clip covers
OP_PLAY = 0x45        # op 4 (beat-locked), forward: what stock songs use for their own clips
OP_STOP = 0x95
UNUSED_CLIPS = ("jsbapa", "jsrera", "jstera", "juhmsa")   # on the disc, used by no stock song


def _events(c):
    ev = {e: p for p, e in c.events}
    return ev.get(0x202, csq.MEASURE), ev[0x402]


def plan(csq_bytes, segments=SEGMENTS):
    """[(start_pos, loop_beats)] for each part, and the stop position."""
    c = csq.parse(csq_bytes)
    start, end = _events(c)
    m0 = start // csq.MEASURE
    m_stop = max(m0 + 1, end // csq.MEASURE - 2)
    total = m_stop - m0
    segments = max(1, min(segments, total))
    parts = []
    for i in range(segments):
        a = m0 + total * i // segments
        b = m0 + total * (i + 1) // segments
        pos = a * csq.MEASURE
        t0 = csq.position_to_seconds(c, pos)
        beats = 4
        while beats + 4 <= (b - a) * 4 and beats + 4 <= 252 and \
                csq.position_to_seconds(c, pos + (beats + 4) * csq.MEASURE // 4) - t0 <= MAX_SECONDS:
            beats += 4
        parts.append((pos, beats))
    return parts, m_stop * csq.MEASURE


def encode(video, csq_bytes, video_start, out_dir, segments=SEGMENTS, psxavenc=None):
    """Encode one clip per part. video_start: game-audio seconds at which video frame 0 plays.
    Writes out_dir/clipN.sbs and out_dir/movie.json; returns the movie dict."""
    os.makedirs(out_dir, exist_ok=True)
    c = csq.parse(csq_bytes)
    parts, stop = plan(csq_bytes, segments)
    clips = []
    for i, (pos, beats) in enumerate(parts):
        t0 = csq.position_to_seconds(c, pos)
        t1 = csq.position_to_seconds(c, pos + beats * csq.MEASURE // 4)
        speed = (t1 - t0) / (sbs.FRAMES / sbs.FPS)
        name = f"clip{i}.sbs"
        sbs.encode(video, os.path.join(out_dir, name), start=max(0.0, t0 - video_start), speed=speed,
                   psxavenc=psxavenc)
        clips.append({"file": name, "position": pos, "beats": beats, "video_seconds": [t0 - video_start, t1 - video_start]})
    movie = {"video": os.path.basename(video), "video_start": video_start, "stop": stop, "clips": clips}
    json.dump(movie, open(os.path.join(out_dir, "movie.json"), "w"), indent=1)
    return movie


def script(movie, names):
    """Chunk-5 body for the clips named `names` (k <= len(movie clips)): part i plays the clip
    chosen for it; with fewer names than parts, parts share clips (spread evenly)."""
    clips = movie["clips"]
    k = len(names)
    if not 1 <= k <= min(len(clips), 10):
        raise ValueError(f"{k} clip names for {len(clips)} parts")
    use = [round(j * (len(clips) - 1) / max(1, k - 1)) for j in range(k)] if k > 1 else [0]
    pos, cmd = [], []
    for i, part in enumerate(clips):
        sel = min(range(k), key=lambda j: (abs(use[j] - i), use[j] > i))   # nearest chosen clip
        pos.append(part["position"])
        cmd.append(OP_PLAY | sel << 8 | part["beats"] << 16)
    pos.append(movie["stop"])
    cmd.append(OP_STOP | 0x14 << 8)          # like stock songs: stop, naming a shared flash clip
    body = struct.pack("<HI", 0, len(pos)) + struct.pack(f"<{len(pos)}i", *pos) + \
        struct.pack(f"<{len(cmd)}I", *cmd) + struct.pack("<I", k) + \
        struct.pack(f"<{k}I", *[sbs.pack_name(n) for n in names])
    return body, use


def set_script(csq_bytes, body):
    """Replace the chart file's chunk 5."""
    c = csq.parse(csq_bytes)
    c.raw = [(t, body if t == 5 else b) for t, b in c.raw]
    return csq.build(c)
