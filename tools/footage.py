"""Footage: record MAME runs as video with audio, for a trailer and for the README's GIFs.

  DDRS_RECORD=install,play python tools/ddrshine.py test ...   record those passes of a test run
  python tools/footage.py capture [--only ID ...] [--list]      run the shot list (below) recording
  python tools/footage.py sheet MASTER                           contact sheet: a frame every 2 s
  python tools/footage.py find MASTER STILL.png                  when in MASTER a still was taken
  python tools/footage.py clip MASTER START DUR OUT [--gif W] [--speed N]   an edit-ready MP4 (+ a GIF)

A recorded pass leaves <out>/footage/<pass>.mkv: every frame at the game's own rate (59.83 Hz on
the System 573) with its audio, lossless (H.264 RGB, qp 0; FLAC audio), plus <pass>.json with the
emulated second the master starts at. Clips are cut from the masters:

* OUT.mp4: integer-scaled (nearest neighbour, so pixels stay sharp) to the largest size that fits
  1080 lines, pillarboxed to 1920x1080, H.264 CRF 12 + AAC 320k: drops into any editor.
* OUT.gif (--gif WIDTH): WIDTH wide, 20 fps, its own palette, for the README.

Footage holds Konami's graphics and music: it stays in Source/ (git-ignored) like any build.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
SOURCE = os.environ.get("DDRSHINE_SOURCE") or os.path.join(REPO, "Source")
FOOTAGE = os.path.join(SOURCE, "footage")


def ff(args, **kw):
    return subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y"] + args, check=True, **kw)


def probe(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=width,height,r_frame_rate:format=duration", "-of", "json", path],
                       capture_output=True, text=True, check=True)
    j = json.loads(r.stdout)
    s = j["streams"][0]
    num, den = s["r_frame_rate"].split("/")
    return int(s["width"]), int(s["height"]), float(num) / float(den), float(j["format"]["duration"])


# ---------------------------------------------------------------- recording (ddrshine.py test)

# MAME sizes a movie from the first frame (the BIOS screen is 256 wide) and squeezes every later
# mode into it, so recorded passes fix the size: 640x480 holds the System 573's 320x240 modes at
# exactly 2x and its 640x480 modes 1:1, with nearest-neighbour scaling.
MAME_ARGS = ["-snapsize", "640x480", "-nosnapbilinear"]


def record_env(env, script, snaps, name):
    """Point a MAME pass at record.lua, wrapping `script`. Returns the script to boot."""
    env.update(DDRS_RECORD_SCRIPT=script, DDRS_RECORD_NAME=name,
               DDRS_RECORD_LOG=os.path.join(snaps, f"{name}_record.txt"))
    return os.path.join(HERE, "mame", "lua", "record.lua")


def wants(name):
    """Does DDRS_RECORD ask for this pass? ("1" = play; else a list: install,play)."""
    v = os.environ.get("DDRS_RECORD", "").strip()
    if not v or v == "0":
        return False
    return name in (["play"] if v == "1" else [p.strip() for p in v.split(",")])


def encode(snaps, name, outdir):
    """Join a pass's AVI chunks into one lossless master and delete the chunks."""
    snaps, outdir = os.path.abspath(snaps), os.path.abspath(outdir)
    chunks = sorted(f for f in os.listdir(snaps) if f.startswith(name + "_") and f.endswith(".avi"))
    if not chunks:
        return None
    os.makedirs(outdir, exist_ok=True)
    lst = os.path.join(snaps, f"{name}_chunks.txt")
    with open(lst, "w") as f:
        for c in chunks:
            f.write(f"file '{os.path.join(snaps, c).replace(os.sep, '/')}'\n")
    master = os.path.join(outdir, f"{name}.mkv")
    ff(["-f", "concat", "-safe", "0", "-i", lst, "-c:v", "libx264rgb", "-qp", "0", "-preset", "faster",
        "-c:a", "flac", master])
    log = os.path.join(snaps, f"{name}_record.txt")
    starts = [float(l.split()[1]) for l in open(log)] if os.path.exists(log) else [0.0]
    w, h, fps, dur = probe(master)
    json.dump({"start": starts[0], "chunks": len(chunks), "width": w, "height": h, "fps": fps,
               "duration": dur}, open(os.path.join(outdir, f"{name}.json"), "w"), indent=1)
    for c in chunks:
        os.remove(os.path.join(snaps, c))
    os.remove(lst)
    return master


# ---------------------------------------------------------------- picking moments

def frames(master, every, size, gray=False):
    """Decode a frame every `every` seconds at `size` (w, h). Returns (times, arrays)."""
    import numpy as np
    w, h = size
    pix = "gray" if gray else "rgb24"
    fps = _fps(master)
    k = max(1, round(every * fps))      # every k-th frame, exactly (fps=1/N picks each window's last frame)
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", master, "-vf",
                        f"select='not(mod(n\\,{k}))',scale={w}:{h}:flags=area", "-fps_mode", "passthrough",
                        "-f", "rawvideo", "-pix_fmt", pix, "-"], capture_output=True, check=True)
    ch = 1 if gray else 3
    n = len(r.stdout) // (w * h * ch)
    a = np.frombuffer(r.stdout[:n * w * h * ch], np.uint8).reshape((n, h, w) if gray else (n, h, w, 3))
    return [i * k / fps for i in range(n)], a


def _fps(master):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=r_frame_rate", "-of", "csv=p=0", master], capture_output=True, text=True, check=True)
    num, _, den = r.stdout.strip().partition("/")
    return float(num) / float(den or 1)


def cmd_sheet(a):
    from PIL import Image, ImageDraw
    times, a_ = frames(a.master, a.every, (160, 120))
    cols = 8
    rows = (len(times) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * 160, rows * 132), (0, 0, 0))
    d = ImageDraw.Draw(sheet)
    for i, (t, fr) in enumerate(zip(times, a_)):
        x, y = (i % cols) * 160, (i // cols) * 132
        sheet.paste(Image.fromarray(fr), (x, y))
        d.text((x + 2, y + 120), f"{t:7.1f}", fill=(255, 255, 0))
    out = a.out or os.path.splitext(a.master)[0] + "_sheet.png"
    sheet.save(out)
    print(out, f"({len(times)} frames, every {a.every} s)")


def cmd_find(a):
    import numpy as np
    from PIL import Image
    times, fr = frames(a.master, a.step, (80, 60), gray=True)
    ref = np.asarray(Image.open(a.still).convert("L").resize((80, 60), Image.BOX), np.float64)
    err = ((fr.astype(np.float64) - ref) ** 2).mean(axis=(1, 2))
    for i in np.argsort(err)[:a.top]:
        print(f"{times[i]:8.2f} s  mse {err[i]:8.1f}")


# ---------------------------------------------------------------- clips

def cmd_clip(a):
    w, h, fps, _ = probe(a.master)
    k = max(1, 1080 // h)
    if w * k > 1920:
        k = max(1, 1920 // w)
    mp4 = a.out + ".mp4"
    os.makedirs(os.path.dirname(os.path.abspath(mp4)), exist_ok=True)
    # --speed N: a timelapse (every frame kept, played N times faster; no audio)
    fast = f"setpts=PTS/{a.speed}," if a.speed != 1 else ""
    audio = ["-an"] if a.speed != 1 else ["-c:a", "aac", "-b:a", "320k"]
    ff(["-ss", str(a.start), "-t", str(a.dur), "-i", a.master, "-vf",
        f"{fast}scale={w * k}:{h * k}:flags=neighbor,pad=1920:1080:(ow-iw)/2:(oh-ih)/2:black,setsar=1,fps={fps}",
        "-c:v", "libx264", "-crf", "12", "-preset", "slow", "-pix_fmt", "yuv420p"] + audio
       + ["-movflags", "+faststart", mp4])
    print(mp4)
    if a.gif:
        gif = a.out + ".gif"
        gw = a.gif
        gh = round(h * gw / w / 2) * 2
        flt = (f"{fast}fps={a.gif_fps},scale={gw}:{gh}:flags={'neighbor' if gw % w == 0 else 'lanczos'}")
        ff(["-ss", str(a.start), "-t", str(a.dur), "-i", a.master, "-filter_complex",
            f"[0:v]{flt},split[x][y];[x]palettegen=stats_mode=diff:max_colors=256[p];"
            f"[y][p]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle", "-loop", "0", gif])
        print(gif, f"{os.path.getsize(gif) / 1e6:.1f} MB")


# ---------------------------------------------------------------- the shot list

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sheet")
    s.add_argument("master")
    s.add_argument("--every", type=float, default=2.0)
    s.add_argument("--out")
    f = sub.add_parser("find")
    f.add_argument("master")
    f.add_argument("still")
    f.add_argument("--step", type=float, default=0.25)
    f.add_argument("--top", type=int, default=5)
    c = sub.add_parser("clip")
    c.add_argument("master")
    c.add_argument("start", type=float)
    c.add_argument("dur", type=float)
    c.add_argument("out", help="output path without extension")
    c.add_argument("--gif", type=int, metavar="WIDTH")
    c.add_argument("--gif-fps", type=int, default=20)
    c.add_argument("--speed", type=float, default=1, help="timelapse: play N times faster (drops the audio)")
    a = ap.parse_args(argv)
    {"sheet": cmd_sheet, "find": cmd_find, "clip": cmd_clip}[a.cmd](a)


if __name__ == "__main__":
    main()
