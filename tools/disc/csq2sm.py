"""DDR Extreme chart (all.csq) -> StepMania .sm, and the round-trip test over every shipped song.

    python tools/disc/csq2sm.py export CODE OUT_DIR [--mdb DIR] [--audio DIR]
    python tools/disc/csq2sm.py roundtrip [--mdb DIR] [--audio DIR] [--out DIR] [--codes a,b,c]

Export: position 0 = tick 0 = audio start, so #OFFSET is 0. Each tempo segment becomes a #BPMS entry
at its start, each pair of tempo points at the same position becomes a #STOPS entry. Rows per measure
are the fewest of 4/8/16/32/64 that place every note exactly (every shipped position is a 64th).
The six events are kept in a #DDRCSQEVENTS tag (StepMania ignores unknown tags) so smimport can
rebuild them exactly; #DDRCODE names the source song.

Roundtrip: export each shipped song, import it with smimport (template = the same song, so the
background chunks are the original ones), check it with smcheck, and compare with the original bytes.
"""
import os
import shutil
import sys
from fractions import Fraction

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import csq  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SOURCE = os.environ.get("DDRSHINE_SOURCE") or os.path.join(REPO, "Source")   # data folder (git-ignored)
DEFAULT_MDB = os.path.join(SOURCE, "workspace", "files", "data", "mdb")
DEFAULT_AUDIO = os.path.join(SOURCE, "workspace", "audio", "songs")
SM_DIFF = {"beginner": "Beginner", "basic": "Easy", "difficult": "Medium", "expert": "Hard", "challenge": "Challenge"}
STYLE = {"single": ("dance-single", 4), "double": ("dance-double", 8)}


def _num(x, digits=10):
    s = f"{x:.{digits}f}".rstrip("0").rstrip(".")
    return s if s not in ("", "-0") else "0"


def timing_tags(q: csq.Csq):
    bpms, stops = [], []
    pts = q.tempo
    i = 0
    while i + 1 < len(pts):
        (p0, t0), (p1, t1) = pts[i], pts[i + 1]
        if p1 == p0:
            stops.append((p0 / 1024, (t1 - t0) / q.tick_rate))
        else:
            beats = (p1 - p0) / 1024
            bpm = beats * 60 * q.tick_rate / (t1 - t0)
            bpms.append((p0 / 1024, bpm))
        i += 1
    # merge stops at the same beat (three or more points at one position)
    merged = {}
    for b, s in stops:
        merged[b] = merged.get(b, 0) + s
    return bpms, sorted(merged.items())


def chart_rows(ch: csq.Chart, cols):
    """{position: list(row chars)}, problems: list of str."""
    rows, problems = {}, []
    zi = 0
    head = None
    holds = {}
    for p, s in ch.notes:
        if s:
            head = p
            row = rows.setdefault(p, ["0"] * cols)
            for c in range(cols):
                if s >> c & 1:
                    if row[c] != "0":
                        problems.append(f"position {p} column {c}: note on top of a freeze tail")
                    row[c] = "1"
        else:
            bit = ch.freeze_ends[zi]
            zi += 1
            c = bit.bit_length() - 1
            rows[head][c] = "2"
            row = rows.setdefault(p, ["0"] * cols)
            if row[c] != "0":
                problems.append(f"position {p} column {c}: freeze tail on top of a note")
            row[c] = "3"
    return rows, problems


def notes_text(rows, cols):
    if not rows:
        return "0" * cols + "\n" * 1
    last_measure = max(rows) // csq.MEASURE
    out = []
    for m in range(last_measure + 1):
        here = {p - m * csq.MEASURE: r for p, r in rows.items() if m * csq.MEASURE <= p < (m + 1) * csq.MEASURE}
        n = next((n for n in (4, 8, 16, 32, 64, 192) if all(o % (csq.MEASURE // n) == 0 for o in here)), None)
        if n is None:       # finer than a 64th: not on any StepMania grid; nearest 192nd (never shipped)
            n = 192
        step = Fraction(csq.MEASURE, n)
        lines = [["0"] * cols for _ in range(n)]
        for o, r in here.items():
            lines[round(o / step)] = r
        out.append("\n".join("".join(r) for r in lines))
    return "\n,\n".join(out) + "\n"


def export_sm(q: csq.Csq, *, title, artist="", music="", banner="", background="", code=""):
    bpms, stops = timing_tags(q)
    problems = []
    head = [f"#TITLE:{title};", f"#ARTIST:{artist};", f"#BANNER:{banner};", f"#BACKGROUND:{background};",
            f"#MUSIC:{music};", "#OFFSET:0.000;", "#SAMPLESTART:0.000;", "#SAMPLELENGTH:8.650;",
            "#SELECTABLE:YES;",
            "#BPMS:" + ",".join(f"{_num(b, 6)}={_num(v)}" for b, v in bpms) + ";",
            "#STOPS:" + ",".join(f"{_num(b, 6)}={_num(s)}" for b, s in stops) + ";",
            "#DDRCSQEVENTS:" + ",".join(f"{p}=0x{e:04x}" for p, e in q.events) + ";"]
    if code:
        head.append(f"#DDRCODE:{code};")
    body = []
    for ch in q.charts:
        stype, cols = STYLE[ch.style]
        rows, pr = chart_rows(ch, cols)
        problems += [f"{ch.style}/{ch.difficulty}: {x}" for x in pr]
        body.append(f"//---------------{stype} - {SM_DIFF[ch.difficulty]}----------------\n#NOTES:\n"
                    f"     {stype}:\n     ddr {ch.difficulty}:\n     {SM_DIFF[ch.difficulty]}:\n     1:\n"
                    f"     0,0,0,0,0:\n{notes_text(rows, cols)};\n")
    return "\n".join(head) + "\n\n" + "\n".join(body), problems


def export_song(code, out_dir, mdb_dir=DEFAULT_MDB, audio_dir=DEFAULT_AUDIO, title=None, artist=""):
    src = os.path.join(mdb_dir, code)
    q = csq.parse(open(os.path.join(src, "all.csq"), "rb").read())
    os.makedirs(out_dir, exist_ok=True)
    for suffix, name in (("_th.tim.png", f"{code}-banner.png"), ("_bk.cmt.png", f"{code}-bg.png")):
        p = os.path.join(src, code + suffix)
        if os.path.isfile(p):
            shutil.copyfile(p, os.path.join(out_dir, name))
    music = ""
    full = os.path.join(audio_dir, code, "full.mp3")
    if os.path.isfile(full):
        music = os.path.relpath(full, out_dir).replace("\\", "/")
    text, problems = export_sm(q, title=title or code, artist=artist, music=music, banner=f"{code}-banner.png",
                               background=f"{code}-bg.png", code=code)
    path = os.path.join(out_dir, f"{code}.sm")
    open(path, "w", encoding="utf-8").write(text)
    return path, problems


def compare(a: csq.Csq, b: csq.Csq):
    """List of differences between two parsed charts files (empty = identical content)."""
    d = []
    if a.tempo != b.tempo:
        same_time = len(a.tempo) != len(b.tempo) and all(
            abs(csq.position_to_seconds(a, p) - csq.position_to_seconds(b, p)) < 1e-9
            for p in sorted({p for p, _ in a.tempo + b.tempo}))
        d.append("tempo map differs" + (" (same timing, different points)" if same_time else ""))
    if a.events != b.events:
        d.append("events differ")
    ka = [(c.style, c.difficulty) for c in a.charts]
    kb = [(c.style, c.difficulty) for c in b.charts]
    if ka != kb:
        d.append(f"chart list differs: {ka} vs {kb}")
    for ca, cb in zip(a.charts, b.charts):
        if ca.notes != cb.notes or ca.freeze_ends != cb.freeze_ends:
            d.append(f"{ca.style}/{ca.difficulty} notes differ")
    if a.raw != b.raw or a.order != b.order:
        d.append("raw chunks/order differ")
    return d


def roundtrip(mdb_dir=DEFAULT_MDB, audio_dir=DEFAULT_AUDIO, out_root=None, codes=None, verbose=False):
    import smimport
    import smcheck
    out_root = out_root or os.path.join(SOURCE, "agents", "smimport", "roundtrip")
    codes = codes or sorted(c for c in os.listdir(mdb_dir) if os.path.isfile(os.path.join(mdb_dir, c, "all.csq")))
    stats = {"songs": 0, "byte_identical": 0, "content_identical": 0, "check_pass": 0}
    reasons = {}
    for code in codes:
        stats["songs"] += 1
        orig_bytes = open(os.path.join(mdb_dir, code, "all.csq"), "rb").read()
        orig = csq.parse(orig_bytes)
        out_dir = os.path.join(out_root, code)
        sm_path, problems = export_song(code, out_dir, mdb_dir, audio_dir)
        try:
            res = smimport.convert(sm_path, os.path.join(mdb_dir, code), mdb_dir=mdb_dir, art=False,
                                   fill_missing=False)
        except smimport.ImportError_ as e:
            reasons.setdefault(f"import refused: {e}", []).append(code)
            continue
        new = csq.parse(res.csq_bytes)
        diffs = compare(orig, new) + [f"export: {p}" for p in problems]
        if res.csq_bytes == orig_bytes:
            stats["byte_identical"] += 1
        if not diffs:
            stats["content_identical"] += 1
        for x in diffs:
            reasons.setdefault(x if "notes differ" not in x else "chart notes differ", []).append(code)
        report = smcheck.check(sm_path, res.csq_bytes, pad=res.audio.pad, measure_shift=res.measure_shift,
                               audio_duration=res.audio.duration)
        if report.ok:
            stats["check_pass"] += 1
        else:
            reasons.setdefault("smcheck failed", []).append(code)
            if verbose:
                print(report.text())
        open(os.path.join(out_dir, "check.txt"), "w", encoding="utf-8").write(report.text())
    return stats, reasons


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("export")
    e.add_argument("code")
    e.add_argument("out")
    rt = sub.add_parser("roundtrip")
    rt.add_argument("--out")
    rt.add_argument("--codes")
    rt.add_argument("-v", action="store_true")
    for p in (e, rt):
        p.add_argument("--mdb", default=DEFAULT_MDB)
        p.add_argument("--audio", default=DEFAULT_AUDIO)
    a = ap.parse_args(argv)
    if a.cmd == "export":
        path, problems = export_song(a.code, a.out, a.mdb, a.audio)
        print(path)
        for p in problems:
            print("  not representable:", p)
        return 0
    stats, reasons = roundtrip(a.mdb, a.audio, a.out, a.codes.split(",") if a.codes else None, a.v)
    print(stats)
    for r, codes in sorted(reasons.items(), key=lambda kv: -len(kv[1])):
        print(f"  {len(codes):3d}  {r}: {' '.join(codes[:12])}{' ...' if len(codes) > 12 else ''}")
    return 0 if stats["content_identical"] == stats["songs"] else 1


if __name__ == "__main__":
    sys.exit(main())
