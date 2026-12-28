"""Measure the 3rd-era exports' sync against Extreme's own versions of the same songs.

  python tools/mixes/older_sync.py [EXPORT_ROOT] [--mix ...] [--json OUT]

For every exported song whose code is also an Extreme song (workspace/files/data/mdb/<code>/all.csq
and workspace/audio/songs/<code>/full.mp3):
  s  = audio offset: remaster.align(Extreme full.mp3, export full.mp3), so a sound at Extreme time t
       is at t + s in the export's audio (both decoded by ffmpeg the same way);
  delta = median over matched notes (same style, difficulty and arrows, nearest within 150 ms) of
       export note time - (Extreme note time + s): how much later the export's steps sit against
       its music than Extreme's do (Extreme's audio starts at a different point, so s is ~1-2 s).
Moving the export's steps delta earlier makes it judge like Extreme's. Also reports the bytes
before each export file's first MP3 frame.
"""
import argparse
import json
import os
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(TOOLS, "disc"))
sys.path.insert(0, os.path.join(TOOLS, "..", "lib", "k573tools", "k573"))   # the shared k573 library (git submodule)
sys.path.insert(0, TOOLS)
import csq  # noqa: E402
import remaster  # noqa: E402

SOURCE = os.environ.get("DDRSHINE_SOURCE") or os.path.join(os.path.dirname(TOOLS), "Source")


def note_times(c):
    out = {}
    for ch in c.charts:
        out[(ch.style, ch.difficulty)] = [(csq.position_to_seconds(c, p), a) for p, a in ch.notes if a]
    return out


def chart_offset(exp, ext, shift_s=0.0):
    """Median of export note time - (Extreme note time + shift_s) over matched notes."""
    diffs = []
    for key, notes in exp.items():
        ref = [(t + shift_s, a) for t, a in ext.get(key) or []]
        if not ref:
            continue
        j = 0
        for t, a in notes:
            while j + 1 < len(ref) and ref[j + 1][0] <= t:
                j += 1
            best = None
            for k in (j - 1, j, j + 1, j + 2):
                if 0 <= k < len(ref) and ref[k][1] == a and abs(ref[k][0] - t) < 0.15:
                    if best is None or abs(ref[k][0] - t) < abs(best):
                        best = t - ref[k][0]
            if best is not None:
                diffs.append(best)
    return (statistics.median(diffs), len(diffs)) if diffs else (None, 0)


def lead_bytes(path):
    d = open(path, "rb").read(4096)
    for i in range(len(d) - 1):
        if d[i] == 0xFF and d[i + 1] & 0xE0 == 0xE0:
            return d[:i].hex()
    return None


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("root", nargs="?", default=os.path.join(SOURCE, "exports"))
    ap.add_argument("--mix", nargs="*")
    ap.add_argument("--workspace", default=os.path.join(SOURCE, "workspace"))
    ap.add_argument("--json")
    a = ap.parse_args(argv)
    ws = a.workspace
    report = {}
    for mix in a.mix or sorted(os.listdir(a.root)):
        md = os.path.join(a.root, mix)
        if not os.path.isdir(md):
            continue
        rows = []
        for code in sorted(os.listdir(md)):
            exp_csq = os.path.join(md, code, "all.csq")
            ext_csq = os.path.join(ws, "files", "data", "mdb", code, "all.csq")
            ext_mp3 = os.path.join(ws, "audio", "songs", code, "full.mp3")
            if not (os.path.exists(exp_csq) and os.path.exists(ext_csq) and os.path.exists(ext_mp3)):
                continue
            row = {"code": code, "lead_bytes": lead_bytes(os.path.join(md, code, "full.mp3"))}
            try:
                al = remaster.align(ext_mp3, os.path.join(md, code, "full.mp3"))
                row["audio_ms"] = round(al["shift"] / remaster.SR * 1000, 2)
                row["r"] = al["median_r"]
            except (Exception, remaster.RemasterError) as e:  # noqa: BLE001  (RemasterError is a SystemExit)
                row["error"] = str(e)[:120]
            if "audio_ms" in row:
                dc, n = chart_offset(note_times(csq.parse(open(exp_csq, "rb").read())),
                                     note_times(csq.parse(open(ext_csq, "rb").read())), row["audio_ms"] / 1000)
                row["matched"] = n
                if dc is not None:
                    row["delta_ms"] = round(dc * 1000, 2)
            rows.append(row)
            print(f"  {mix:9} {code:5} {json.dumps(row)}", flush=True)
        ds = [r["delta_ms"] for r in rows if "delta_ms" in r and r.get("matched", 0) >= 50]
        if ds:
            q = statistics.quantiles(ds, n=4) if len(ds) > 3 else [min(ds), statistics.median(ds), max(ds)]
            print(f"{mix}: {len(ds)} songs; delta median {statistics.median(ds):.1f} ms, "
                  f"quartiles {q[0]:.1f} .. {q[-1]:.1f}, range {min(ds):.1f} .. {max(ds):.1f}", flush=True)
        report[mix] = rows
    if a.json:
        with open(a.json, "w") as f:
            json.dump(report, f, indent=1)


if __name__ == "__main__":
    main()
