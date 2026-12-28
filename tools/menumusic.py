"""Menu music from another mix: build --menu-music MIX (docs/sound.md "Menu music").

The menu tracks are the CD's E files, one per system record in mdb.bin (scal attract, sele Select
Music, selc course select, inst how-to-play, staf/stae results and stage end, rank ranking, name
name entry, titl title jingle). A file's name is E?? + mdb.audio_key(code), so the tracks are matched
by record code, never by position (name is 4,3 in EXTREME and 4,2 in MAX).

For each code the target engine plays, the source mix's track replaces it; codes the source lacks
fall back (selc to the source's sele) or keep the engine's own. The new tracks get the bytes of the
ones they replace, no more (the menu tracks preload into the I/O board's cache with the previews,
docs/remaster.md): when the source is bigger, every track over its share is re-encoded at one
common bitrate, the highest that fits, keeping its timing. Re-encodes are cached in
Source/cache/menumusic. The file names stay the engine's, so mp3_tab.bin and mdb.bin
don't change.

Sources: the reference workspaces Source/refs/ws-<mix> (extreme, max2, max, 5th, 4thplus).

  python tools/menumusic.py list                 the tracks each source mix has
  python tools/menumusic.py plan MIX[:CODE,...] --workspace WS [--extra BYTES]

MIX:CODE,... swaps only those tracks (e.g. max:sele,staf): fewer tracks share the budget, so each
gets a higher bitrate.
"""
import argparse
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(HERE, "..", "lib", "k573tools", "k573"),   # + the shared k573 library
                os.path.join(HERE, "disc"), os.path.join(HERE, "mixes")]
SOURCE = os.environ.get("DDRSHINE_SOURCE") or os.path.join(REPO, "Source")
REFS = os.path.join(SOURCE, "refs")
CACHE = os.path.join(SOURCE, "cache", "menumusic")

import mdb as mdbmod  # noqa: E402
import mixprofile  # noqa: E402

MIXES = ("extreme", "max2", "max", "5th", "4thplus")
ROLES = {"scal": "attract / title loop", "titl": "title jingle", "sele": "Select Style to Select Music",
         "selc": "course select", "inst": "how to play", "staf": "results", "stae": "stage end",
         "rank": "ranking", "name": "name entry", "tosh": "4th PLUS extra (unknown)", "netp": "4th PLUS (no audio)"}
FALLBACK = {"selc": "sele"}
MARGIN = 64 * 1024                  # preload cache bytes left unspent          # a source without course-select music: its song-select music


def tracks(ws):
    """{code: manifest audio entry} for the workspace's system records that have an E file."""
    prev = mixprofile.CURRENT
    mixprofile.activate(mixprofile.for_workspace(ws))
    try:
        m = mdbmod.parse(open(os.path.join(ws, "files", "data", "mdb", "mdb.bin"), "rb").read())
        codes = [r.code for r in m.records if r.kind != mdbmod.KIND_SONG]
    finally:
        mixprofile.activate(prev)
    man = json.load(open(os.path.join(ws, "manifest.json"), encoding="utf-8"))
    e_files = {a["dat"][3:]: a for a in man.get("audio", []) if a["path"].startswith("other/")}
    return {c: e_files[mdbmod.audio_key(c)] for c in codes if mdbmod.audio_key(c) in e_files}


def source_ws(mix):
    ws = os.path.join(REFS, f"ws-{mix}")
    if mix not in MIXES or not os.path.isfile(os.path.join(ws, "manifest.json")):
        have = [m for m in MIXES if os.path.isfile(os.path.join(REFS, f"ws-{m}", "manifest.json"))]
        raise SystemExit(f"--menu-music {mix}: no reference workspace Source/refs/ws-{mix}; "
                         f"available: {', '.join(have) or 'none'}")
    return ws


def _duration(path):
    import subprocess
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                         capture_output=True, text=True).stdout.strip()
    return float(out)


BITRATES = (160, 128, 112, 96, 80, 64, 56, 48, 40, 32)


def _encoded(src, kb, tag):
    """A cached re-encode of `src` at `kb` kbit/s that keeps its timing (mix_import.encode_aligned)."""
    import mix_import
    os.makedirs(CACHE, exist_ok=True)
    out = os.path.join(CACHE, f"{tag}-{kb}k.mp3")
    if not (os.path.isfile(out) and os.path.getmtime(out) >= os.path.getmtime(src)):
        tmp = os.path.join(tempfile.mkdtemp(prefix="menumusic-"), "x.mp3")
        try:
            mix_import.encode_aligned(src, tmp, kb)
            shutil.copyfile(tmp, out)
        finally:
            shutil.rmtree(os.path.dirname(tmp), ignore_errors=True)
    return open(out, "rb").read()


def parse(spec):
    """'max' or 'max:sele,staf' -> (mix, set of codes or None for every track)."""
    mix, _, codes = spec.partition(":")
    codes = {c.strip() for c in codes.split(",") if c.strip()} or None
    bad = sorted((codes or set()) - set(ROLES))
    if bad:
        raise SystemExit(f"--menu-music {spec}: unknown track {', '.join(bad)}; tracks: {', '.join(ROLES)}")
    return mix, codes


def plan(ws, spec, extra=0, log=print):
    """{audio path in ws's manifest: new plain MP3 bytes} and report lines.

    The replaced tracks share one budget: the bytes of the tracks they replace plus `extra` (the build
    passes the preload cache's free bytes, less a margin). Every source track bigger than its share
    is re-encoded at one common bitrate, the highest that fits the budget."""
    mix, only = parse(spec)
    src_ws = source_ws(mix)
    have, want = tracks(src_ws), tracks(ws)
    pick, report = [], []
    for code, a in sorted(want.items()):
        if only is not None and code not in only:
            continue
        use = code if code in have else FALLBACK.get(code) if FALLBACK.get(code) in have else None
        if use is None:
            report.append(f"{code} ({ROLES.get(code, '?')}): {mix} has none, keeps the engine's own")
            continue
        src = os.path.join(src_ws, "audio", have[use]["path"])
        pick.append((code, use, a, src, os.path.getsize(src), _duration(src)))
    budget = sum(os.path.getsize(os.path.join(ws, "audio", a["path"])) for _, _, a, *_ in pick) + max(0, extra)
    est = lambda kb: sum(min(size, dur * kb * 125 + 4096) for *_, size, dur in pick)  # noqa: E731
    out = {}
    for kb in BITRATES:
        if est(kb) > budget:
            continue
        data = {code: (open(src, "rb").read() if size <= dur * kb * 125 + 4096 else
                       _encoded(src, kb, f"{mix}-{use}")) for code, use, a, src, size, dur in pick}
        if sum(len(d) for d in data.values()) <= budget:
            break
    else:
        return {}, report + [f"{mix}'s menu music doesn't fit {budget} bytes even at {BITRATES[-1]} kbit/s; "
                             "the engine keeps its own"]
    for code, use, a, src, size, dur in pick:
        out[a["path"]] = data[code]
        re_enc = len(data[code]) != size
        report.append(f"{code} ({ROLES.get(code, '?')}): {mix}'s {use}, {dur:.0f} s, {len(data[code]) // 1024} KB"
                      + (f" (re-encoded at {kb} kbit/s)" if re_enc else ""))
    report.append(f"menu music: {sum(len(d) for d in out.values()) // 1024} KB of a {budget // 1024} KB budget "
                  f"(the replaced tracks' {(budget - max(0, extra)) // 1024} KB + {max(0, extra) // 1024} KB "
                  f"of free preload cache)")
    return out, report


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=("list", "plan"))
    ap.add_argument("mix", nargs="?")
    ap.add_argument("--workspace", default=os.path.join(SOURCE, "workspace"))
    ap.add_argument("--extra", type=int, default=0, help="plan: bytes of preload cache to spend on top")
    a = ap.parse_args()
    if a.cmd == "list":
        for mix in MIXES:
            ws = os.path.join(REFS, f"ws-{mix}")
            if not os.path.isfile(os.path.join(ws, "manifest.json")):
                print(f"{mix:8} (no Source/refs/ws-{mix})")
                continue
            t = tracks(ws)
            print(f"{mix:8} " + ", ".join(f"{c} {os.path.getsize(os.path.join(ws, 'audio', e['path'])) // 1024} KB"
                                           for c, e in sorted(t.items())))
    else:
        mixprofile.activate(mixprofile.for_workspace(a.workspace))
        _, rep = plan(a.workspace, a.mix, a.extra)
        print("\n".join(rep))


if __name__ == "__main__":
    main()
