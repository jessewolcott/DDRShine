"""Check a mix export: audio decodes, chart fits the audio, steps sit on the beats.

    python tools/mixes/older_check.py <export root> [--mix 3rdplus ...] [--json out.json]

Per song: full.mp3 decode errors (ffmpeg), duration, chart end time (event 0x0402), the
onset lag (tools/disc/onsets.py; stock Extreme songs measure about +38 ms) and its strength.
"""
import argparse
import json
import os
import statistics
import subprocess
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "disc"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "lib", "k573tools", "k573"))   # the shared k573 library (git submodule)
import csq  # noqa: E402
import onsets  # noqa: E402


def duration(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                         capture_output=True, text=True).stdout.strip()
    return float(out) if out else None


def decode_errors(path):
    p = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-f", "null", "-"], capture_output=True, text=True)
    return len([x for x in p.stderr.splitlines() if x.strip()])


def check_song(d):
    meta = json.load(open(os.path.join(d, "meta.json"), encoding="utf-8"))
    data = open(os.path.join(d, "all.csq"), "rb").read()
    c = csq.parse(data)
    end = max(p for p, e in c.events if e == 0x0402)
    end_s = csq.position_to_seconds(c, end)
    full = os.path.join(d, "full.mp3")
    res = {"code": meta["code"], "title": meta["title"], "duration": duration(full),
           "errors": decode_errors(full), "end": round(end_s, 2),
           "charts": {f"{ch.style}/{ch.difficulty}": len(ch.notes) for ch in c.charts}}
    prev = os.path.join(d, "preview.mp3")
    if os.path.exists(prev):
        res["preview"] = duration(prev)
    try:
        lag, strength = onsets.lag_ms(full, data)
        res["lag_ms"], res["strength"] = round(lag, 1), round(strength, 1)
    except Exception as e:  # noqa: BLE001
        res["lag_error"] = str(e)
    problems = []
    if res["errors"] > 1:          # one error is the usual partial last frame (stock files: 0)
        problems.append(f"{res['errors']} decode errors")
    if res["duration"] and end_s > res["duration"] + 0.5:
        problems.append(f"chart ends {end_s - res['duration']:.1f} s after the audio")
    if min(res["charts"].values()) < 20:
        problems.append("a chart with under 20 steps")
    res["problems"] = problems
    return res


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("--mix", nargs="*")
    ap.add_argument("--json")
    a = ap.parse_args(argv)
    report = {}
    for mix in a.mix or sorted(os.listdir(a.root)):
        md = os.path.join(a.root, mix)
        if not os.path.isdir(md):
            continue
        rows = [check_song(os.path.join(md, s)) for s in sorted(os.listdir(md)) if os.path.exists(os.path.join(md, s, "meta.json"))]
        strong = [r["lag_ms"] for r in rows if r.get("strength", 0) >= 5]
        print(f"{mix}: {len(rows)} songs, {sum(bool(r['problems']) for r in rows)} with problems, "
              f"lag median {statistics.median(strong) if strong else None} ms over {len(strong)} strong")
        for r in rows:
            if r["problems"] or (r.get("strength", 0) >= 5 and abs(r["lag_ms"] - 38) > 60):
                print(f"   {r['code']:6} {r['title'][:30]:30} lag {r.get('lag_ms')} ({r.get('strength')}) {r['problems']}")
        report[mix] = rows
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main()
