"""In-game sync test: does a song's chart line up with its audio as the game plays it?

  python tools/synctest.py --build Source/build/sync --song kung [--chart single/beginner]

1. Calibration run: select the song in MAME (test --song), record the audio, and find when the
   song's MP3 starts in the recording (cross-correlation with the track). D = audio start minus
   the moment the song was highlighted; it is deterministic for a given song and press script.
2. Autoplay run: press every note of the chart at audio_start + note_time, where note_time comes
   from the chart's tempo map (position 0 = start of the MP3, the convention all stock songs use).
   Presses go --latency-ms later, by default the engine's own (LATENCY_MS): the time from a press
   to the game's judging differs per engine (EXTREME 50 ms, calibrated on the stock song ichi: 0 and
   25 ms grade C with every step GREAT + FAST, 50 ms AAA, nearly all MARVELOUS).
3. Report the residual (where the audio really started in run 2 vs. where the presses assumed)
   and leave the result-screen snapshots for reading the judgments. Run it on a stock song too:
   the same judgments on both mean the imported song is synced like Konami's.
--judgments (MAX2, MAX, 5th): a debugger breakpoint at the step judge (tools/patch/marvelous.py's
hook) records every step's judgment and hit minus note time (1/150 s ticks), and the report counts
MARVELOUS (a PERFECT within +-2 ticks, as `build --marvelous` shows it), PERFECT, GREAT ... and
the latency that would centre the hits on the notes.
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

# ms from the recorded audio to the press, per engine: MAME's input path plus the engine's own lag
# from reading a press to judging it. Measured with --judgments (hit minus note time centred on 0,
# so every step lands in EXTREME's MARVELOUS window of +-2 ticks); docs/mods.md, "Autoplay timing".
LATENCY_MS = {"extreme": 50.0, "max2": 15.0, "max": 15.0, "5th": 19.0}
JUDGE_NAMES = ("PERFECT", "GREAT", "GOOD", "BOO")
# the chart the test's presses reach: EXTREME's Select Difficulty is set to LIGHT (beginner); MAX's
# Select Music opens on STANDARD (difficult), so pressing its basic chart missed nearly every step
DEFAULT_CHART = {"extreme": "single/beginner", "max": "single/difficult"}


def judge_bp(mix):
    """bpset text for tools/mame/lua/judgetap.lua at the engine's judge (the marvelous.py hook):
    the judgment index (0 PERFECT .. 3 BOO), the note's tick and the hit's tick."""
    sys.path.insert(0, os.path.join(HERE, "patch"))
    import marvelous
    e = marvelous.ENGINES.get(mix)
    if e is None:
        return None
    idx = "s2" if mix == "5th" else "s0"
    rec = "s4" if e["best_note_sp"] is None else f"d@(sp+{e['best_note_sp']:x})"
    return f'{e["judge_hook"]:x},1,{{printf "J %x %x %x",{idx},w@({rec}+8),w@({rec}+a); g}}'


def read_judgments(path, notes, t_from=0.0, t_to=1e9):
    """Counts from the judge tap's log between emulated times t_from and t_to (the song: the attract
    demo afterwards judges too): MARVELOUS (PERFECT within +-2 ticks), PERFECT .. BOO, the notes
    never judged (missed), and hit minus note time per step. 5th logs some steps twice in one frame;
    a repeat of the same note and hit is counted once."""
    counts, deltas = {"MARVELOUS": 0}, {}
    n, last = 0, None
    for line in open(path):
        p = line.split()
        if len(p) != 5 or p[1] != "J" or not t_from <= float(p[0]) <= t_to:
            continue
        if p[3:] == last:
            continue
        last = p[3:]
        i, note, hit = int(p[2], 16), int(p[3], 16), int(p[4], 16)
        d = ((hit - note + 0x8000) & 0xffff) - 0x8000
        name = "MARVELOUS" if i == 0 and -2 <= d <= 2 else JUDGE_NAMES[i] if i < 4 else f"type{i}"
        counts[name] = counts.get(name, 0) + 1
        deltas[d] = deltas.get(d, 0) + 1
        n += 1
    counts["missed"] = max(0, notes - n)
    mean = sum(d * k for d, k in deltas.items()) / n if n else None
    return {"counts": counts, "hit_minus_note_ticks": dict(sorted(deltas.items())),
            "mean_ticks": None if mean is None else round(mean, 2)}


def run_test(build, song, env_extra, seconds):
    env = dict(os.environ, **env_extra)
    cmd = [sys.executable, os.path.join(HERE, "ddrshine.py"), "test", "--out", build, "--song", song,
           "--wav", "--seconds", str(seconds)] + DISC
    subprocess.run(cmd, env=env, check=True, capture_output=True)
    log = open(os.path.join(build, "mame_play.log")).read()
    m = re.search(r"song \d+ highlighted at ([\d.]+) s", log)
    if not m:
        if "not on the wheel" in log:
            # a locked or hidden song: the run plays whatever the wheel stopped on, and every
            # press then misses (MAX's CANDY and 5th's ABSOLUTE aren't on the stock wheels)
            raise SystemExit(f"{song}: not on the Select Music wheel (locked or hidden); pick another "
                             f"song (see {build}/mame_play.log)")
        raise SystemExit(f"{song}: never highlighted (see {build}/mame_play.log)")
    return float(m.group(1))


def track_path(ws, song):
    p = os.path.join(ws, "library", song, "built", "full.mp3")
    return p if os.path.exists(p) else os.path.join(ws, "audio", "songs", song, "full.mp3")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--build", required=True, help="build folder with 8GP, 8C and ddrshine.chd")
    ap.add_argument("--song", required=True)
    ap.add_argument("--chart", help="style/difficulty the game plays (default: the engine's, DEFAULT_CHART)")
    ap.add_argument("--workspace", default=os.path.join(SOURCE, "workspace"))
    ap.add_argument("--delay", type=float, help="skip calibration: seconds from highlight to audio start")
    ap.add_argument("--seconds", type=int, default=420)
    ap.add_argument("--latency-ms", type=float,
                    help="press this much later than the recorded audio says (default: the engine's, "
                         "LATENCY_MS; EXTREME 50 ms gives AAA on the stock song ichi, 0 and 25 ms give C)")
    ap.add_argument("--judgments", action="store_true",
                    help="MAX2, MAX, 5th: record every step's judgment and timing with a debugger "
                         "breakpoint (MAME runs with -debug -debugger none)")
    ap.add_argument("--chd", help="install from this disc (made by `disc`) instead of <build>/ddrshine.chd")
    ap.add_argument("--entry", type=int, help="with --chd: the disc menu entry to install")
    ap.add_argument("--mix", help="with --chd: the engine (as `test --mix`), when the build has no build-report.json")
    a = ap.parse_args()
    build = os.path.abspath(a.build)
    if a.chd:
        DISC.extend(["--chd", os.path.abspath(a.chd)] + (["--entry", str(a.entry)] if a.entry is not None else [])
                    + (["--mix", a.mix] if a.mix else []))
    sys.path.insert(0, os.path.join(HERE, "mixes"))
    import mixprofile
    rp = os.path.join(build, "build-report.json")
    P = mixprofile.activate(mixprofile.get(json.load(open(rp)).get("mix") if os.path.exists(rp) else a.mix))
    a.chart = a.chart or DEFAULT_CHART.get(P.id, "single/basic")
    style, diff = a.chart.split("/")
    if a.latency_ms is None:
        a.latency_ms = LATENCY_MS.get(P.id, 50.0)
    tap = {}
    if a.judgments:
        bp = judge_bp(P.id)
        if bp is None:
            raise SystemExit(f"--judgments: no judge breakpoint known for {P.id} (MAX2, MAX, 5th)")
        tap = {"DDRS_MAME_ARGS": "-debug -debugger none",
               "DDRS_EXTRA_LUA": os.path.join(HERE, "mame", "lua", "judgetap.lua"),
               "DDRS_JUDGE_BP": bp, "DDRS_JUDGE_OUT": os.path.join(build, "judgments.txt")}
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
    found = run_test(build, a.song, dict(tap, DDRS_PLAY_FILE=play,
                                         DDRS_PLAY_DELAY=f"{a.delay + a.latency_ms / 1000:.4f}",
                                         DDRS_SHOT_EVERY="2"), a.seconds)
    coarse = track_start(os.path.join(build, "play.wav"), track, probes(found))
    start = refine_start(os.path.join(build, "play.wav"), track, coarse) if coarse else None
    report["play"] = {"highlighted": found, "audio_start": start,
                      "residual_ms": None if start is None else round((found + a.delay - start) * 1000, 2),
                      "latency_ms": a.latency_ms}
    shots = sorted(f for f in os.listdir(os.path.join(build, "snap")) if f.startswith("play_") and f.endswith(".png"))
    report["snapshots"] = os.path.join(build, "snap")
    if tap:
        t0 = found + a.delay
        j = read_judgments(tap["DDRS_JUDGE_OUT"], len(notes), t0 - 1, t0 + max(n[0] + n[2] for n in notes) + 2)
        if j["mean_ticks"] is not None:
            # 150 ticks a second: this latency would put the mean hit on the note
            j["centred_latency_ms"] = round(a.latency_ms - j["mean_ticks"] * 1000 / 150, 1)
        report["judgments"] = j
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
