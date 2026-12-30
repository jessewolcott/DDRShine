"""In-game sync test: does a song's chart line up with its audio as the game plays it?

  python tools/synctest.py --build Source/build/sync --song kung [--chart single/beginner]

1. Calibration run: select the song in MAME (test --song), record the audio, and find when the
   song's MP3 starts in the recording (cross-correlation with the track). D = audio start minus
   the moment the song was highlighted; it is deterministic for a given song and press script.
2. Autoplay run: press every note of the chart at audio_start + note_time, where note_time comes
   from the chart's tempo map (position 0 = start of the MP3, the convention all stock songs use).
   Presses go --latency-ms (default 50) later: calibrated on the stock song ichi (0 ms and 25 ms
   grade C with every step GREAT + FAST, 50 ms grades AAA, all MARVELOUS).
3. Report the residual (where the audio really started in run 2 vs. where the presses assumed)
   and leave the result-screen snapshots for reading the judgments. Run it on a stock song too:
   the same judgments on both mean the imported song is synced like Konami's.
Needs numpy and ffmpeg. Each run installs from the build's CHD (fresh nvram), ~5 minutes.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
SOURCE = os.environ.get("DDRSHINE_SOURCE") or os.path.join(REPO, "Source")   # data folder (git-ignored)
sys.path.insert(0, os.path.join(HERE, "disc"))
sys.path.insert(0, os.path.join(HERE, "..", "lib", "k573tools", "k573"))   # the shared k573 library (git submodule)
import csq  # noqa: E402
import mdb as mdbmod  # noqa: E402
from ddrfs import FlashFS  # noqa: E402


def load_pcm(path, t0=0.0, dur=None, rate=4000):
    import numpy as np
    cmd = ["ffmpeg", "-v", "quiet", "-ss", str(t0)] + (["-t", str(dur)] if dur else []) + \
          ["-i", path, "-ac", "1", "-ar", str(rate), "-f", "s16le", "-"]
    return np.frombuffer(subprocess.run(cmd, capture_output=True).stdout, np.int16).astype(np.float64)


def track_start(wav, track, probe_times, rate=4000):
    """Where (seconds into the recording) the track's sample 0 plays, from several probes."""
    import numpy as np
    full = load_pcm(track, rate=rate)
    starts = []
    for t0 in probe_times:
        snip = load_pcm(wav, t0, 4, rate)
        if len(snip) < rate * 3:
            continue
        snip -= snip.mean()
        sn = np.linalg.norm(snip)
        n = 1 << int(np.ceil(np.log2(len(full) + len(snip))))
        c = np.fft.irfft(np.fft.rfft(full, n) * np.conj(np.fft.rfft(snip, n)), n)[:len(full) - len(snip) + 1]
        cs = np.concatenate([[0], np.cumsum(full * full)])
        en = cs[len(snip):] - cs[:-len(snip)]
        v = np.where(en > 0.05 * np.median(en), np.abs(c) / (np.sqrt(en) * sn + 1e-9), 0)
        i = int(v.argmax())
        if v[i] > 0.8:
            # refine to the sample at 48 kHz around the coarse match
            starts.append(t0 - i / rate)
    return sorted(starts)[len(starts) // 2] if starts else None


def refine_start(wav, track, coarse, rate=48000):
    """Sample-accurate start near a coarse estimate."""
    import numpy as np
    full = load_pcm(track, 20, 3, rate)            # 3 s of the track starting at 20 s
    rec = load_pcm(wav, coarse + 19.5, 4, rate)    # recording around where that should be
    full -= full.mean()
    rec -= rec.mean()
    n = 1 << int(np.ceil(np.log2(len(full) + len(rec))))
    c = np.fft.irfft(np.fft.rfft(rec, n) * np.conj(np.fft.rfft(full, n)), n)[:len(rec) - len(full) + 1]
    lag = int(np.argmax(c))
    return coarse + 19.5 + lag / rate - 20


def chart_notes(data, style, diff):
    c = csq.parse(data)
    ch = next(x for x in c.charts if x.style == style and x.difficulty == diff)
    out, open_heads = [], {}
    ends = iter(ch.freeze_ends)
    for pos, step in ch.notes:
        t = csq.position_to_seconds(c, pos)
        if step == 0:
            arrows = next(ends)
            for b in range(8):
                if arrows & (1 << b) and b in open_heads:
                    k = open_heads.pop(b)
                    out[k][2] = max(out[k][2], t - out[k][0] + 0.03)
            continue
        out.append([t, step & 0xF, 0.05])
        for b in range(4):
            if step & (1 << b):
                open_heads[b] = len(out) - 1
    return out


DISC = []   # --chd/--entry: install from a disc's menu instead of the build's own CHD


def run_test(build, song, env_extra, seconds):
    env = dict(os.environ, **env_extra)
    cmd = [sys.executable, os.path.join(HERE, "ddrshine.py"), "test", "--out", build, "--song", song,
           "--wav", "--seconds", str(seconds)] + DISC
    subprocess.run(cmd, env=env, check=True, capture_output=True)
    log = open(os.path.join(build, "mame_play.log")).read()
    m = re.search(r"song \d+ highlighted at ([\d.]+) s", log)
    if not m:
        raise SystemExit(f"{song}: never highlighted (see {build}/mame_play.log)")
    return float(m.group(1))


def track_path(ws, song):
    p = os.path.join(ws, "library", song, "built", "full.mp3")
    return p if os.path.exists(p) else os.path.join(ws, "audio", "songs", song, "full.mp3")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--build", required=True, help="build folder with 8GP, 8C and ddrshine.chd")
    ap.add_argument("--song", required=True)
    ap.add_argument("--chart", default="single/beginner")
    ap.add_argument("--workspace", default=os.path.join(SOURCE, "workspace"))
    ap.add_argument("--delay", type=float, help="skip calibration: seconds from highlight to audio start")
    ap.add_argument("--seconds", type=int, default=420)
    ap.add_argument("--latency-ms", type=float, default=50.0,
                    help="press this much later than the recorded audio says (MAME audio/input latency; "
                         "50 ms gives AAA on the stock song ichi, 0 and 25 ms give C)")
    ap.add_argument("--chd", help="install from this disc (made by `disc`) instead of <build>/ddrshine.chd")
    ap.add_argument("--entry", type=int, help="with --chd: the disc menu entry to install")
    ap.add_argument("--mix", help="with --chd: the engine (as `test --mix`), when the build has no build-report.json")
    a = ap.parse_args()
    build = os.path.abspath(a.build)
    if a.chd:
        DISC.extend(["--chd", os.path.abspath(a.chd)] + (["--entry", str(a.entry)] if a.entry is not None else [])
                    + (["--mix", a.mix] if a.mix else []))
    style, diff = a.chart.split("/")
    sys.path.insert(0, os.path.join(HERE, "mixes"))
    import mixprofile
    rp = os.path.join(build, "build-report.json")
    P = mixprofile.activate(mixprofile.get(json.load(open(rp)).get("mix") if os.path.exists(rp) else a.mix))
    fs = FlashFS(os.path.join(build, P.onboard), os.path.join(build, P.card))
    notes = chart_notes(fs.read(f"data/mdb/{a.song}/all.csq"), style, diff)
    track = track_path(a.workspace, a.song)
    report = {"song": a.song, "chart": a.chart, "notes": len(notes)}
    probes = lambda t: [t + 25 + 12 * k for k in range(4)]

    if a.delay is None:
        found = run_test(build, a.song, {}, a.seconds)
        coarse = track_start(os.path.join(build, "play.wav"), track, probes(found))
        if coarse is None:
            raise SystemExit("calibration: couldn't find the track in the recording")
        start = refine_start(os.path.join(build, "play.wav"), track, coarse)
        a.delay = start - found
        report["calibration"] = {"highlighted": found, "audio_start": start, "delay": a.delay}
        print(f"calibration: highlighted {found:.3f} s, audio starts {start:.4f} s, delay {a.delay:.4f} s")

    play = os.path.join(build, "autoplay.txt")
    with open(play, "w") as f:
        for t, mask, hold in notes:
            f.write(f"{t:.4f} {mask} {hold:.3f}\n")
    found = run_test(build, a.song, {"DDRS_PLAY_FILE": play,
                                     "DDRS_PLAY_DELAY": f"{a.delay + a.latency_ms / 1000:.4f}",
                                     "DDRS_SHOT_EVERY": "2"}, a.seconds)
    coarse = track_start(os.path.join(build, "play.wav"), track, probes(found))
    start = refine_start(os.path.join(build, "play.wav"), track, coarse) if coarse else None
    report["play"] = {"highlighted": found, "audio_start": start,
                      "residual_ms": None if start is None else round((found + a.delay - start) * 1000, 2),
                      "latency_ms": a.latency_ms}
    shots = sorted(f for f in os.listdir(os.path.join(build, "snap")) if f.startswith("play_") and f.endswith(".png"))
    report["snapshots"] = os.path.join(build, "snap")
    json.dump(report, open(os.path.join(build, f"synctest_{a.song}.json"), "w"), indent=1)
    print(json.dumps(report, indent=1))
    res = report["play"]["residual_ms"]
    if res is None or abs(res) > 5:
        # the audio started at another time than in the calibration run (seen: 20 and 40 ms), so
        # every press was off by the residual and the judgments don't measure the chart; run it again
        print(f"WARNING: residual {res} ms: the presses were that far off the audio; rerun before "
              f"reading the judgments")


if __name__ == "__main__":
    main()
