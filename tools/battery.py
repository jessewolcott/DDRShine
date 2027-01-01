"""Test battery: build and MAME-test a matrix of engines, themes, song lists and options.

Each case starts from a copy of the engine's pristine workspace (Source/refs/ws-<mix>, made by
tools/stockcheck.py), resets its library to stock, applies the case's library commands, builds,
and (unless --no-mame) installs and boots the build in MAME with the song-select harness.

Results go to <root>/<case>/result.json and a summary table <root>/results.md / results.json;
docs/testing.md carries the latest table. A case that already has a result is skipped unless
--force. Data root: Source/agents/battery (override with --root).

    python tools/battery.py --list
    python tools/battery.py                       # every case
    python tools/battery.py --only stock-max2 omni-extreme
    python tools/battery.py --no-mame             # build checks only
    python tools/battery.py --report              # rewrite the table from saved results
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCE = os.environ.get("DDRSHINE_SOURCE", os.path.join(ROOT, "Source"))
EXPORTS = os.path.join(SOURCE, "exports")
TOOL = os.path.join(ROOT, "tools", "ddrshine.py")
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, "tools", "disc"))
sys.path.insert(0, os.path.join(ROOT, "lib", "k573tools", "k573"))   # the shared k573 library (git submodule)
sys.path.insert(0, os.path.join(ROOT, "tools", "mixes"))

# A big library makes EXTREME's install and boot outlast the harness's stock timings.
BIG = dict(DDRS_COIN_AT="260", DDRS_WAIT_SELECT="1", DDRS_START_UNTIL="1e9", DDRS_SELECT_DELAY="8")


def case(id, mix, what, lib=(), build=(), song=None, env=None, seconds=None, stock=False):
    return dict(id=id, mix=mix, what=what, lib=[list(c) for c in lib], build=list(build),
                song=song, env=env or {}, seconds=seconds, stock=stock)


CASES = [
    # ---- every engine, stock: byte check plus boot to Select Music and a play
    # EXTREME opens Select Music in its "new" sort, whose wheel is only the 84 songs new in EXTREME (flag
    # 0x100); the other sorts are folders the harness doesn't open. So EXTREME targets are new songs
    # (tayy, STAY), or a build opens on the target (--open-on, with --default-sort new).
    case("stock-extreme", "extreme", "EXTREME, stock", stock=True, song="tayy"),
    case("stock-max2", "max2", "MAX2, stock", stock=True, song="abso"),
    # MAX: cand (CANDY) and a dozen others are locked on the stock wheel, so the MAX cases play fire
    case("stock-max", "max", "MAX, stock", stock=True, song="fire"),
    case("stock-5th", "5th", "5thMIX, stock", stock=True, song="bril"),
    case("stock-4thplus", "4thplus", "4thMIX PLUS, stock", stock=True, song="afro"),
    # ---- themes across engines (stock songs)
    case("theme-extreme+max2", "extreme", "EXTREME engine, MAX2 theme", build=["--theme", "max2"], song="tayy"),
    case("theme-extreme+max", "extreme", "EXTREME engine, MAX theme", build=["--theme", "max"], song="tayy"),
    case("theme-extreme+5th", "extreme", "EXTREME engine, 5thMIX theme", build=["--theme", "5th"], song="tayy"),
    case("theme-extreme+megamix", "extreme", "EXTREME engine, MegaMIX (bootleg) theme", build=["--theme", "megamix"],
         song="tayy"),
    case("theme-extreme+extremeplus", "extreme", "EXTREME engine, EXTREME Plus (bootleg) theme",
         build=["--theme", "extremeplus"], song="tayy"),
    case("theme-max2+extremeplus", "max2", "MAX2 engine, EXTREME Plus (bootleg) theme",
         build=["--theme", "extremeplus"], song="abso"),
    case("theme-max2+extreme", "max2", "MAX2 engine, EXTREME theme", build=["--theme", "extreme"], song="abso"),
    case("theme-max+extreme", "max", "MAX engine, EXTREME theme", build=["--theme", "extreme"], song="fire"),
    case("theme-5th+extreme", "5th", "5thMIX engine, EXTREME theme", build=["--theme", "extreme"], song="bril"),
    case("theme-max2+max", "max2", "MAX2 engine, MAX theme", build=["--theme", "max"], song="abso"),
    case("theme-max+max2", "max", "MAX engine, MAX2 theme", build=["--theme", "max2"], song="fire"),
    case("theme-4thplus+extreme", "4thplus", "4thMIX PLUS engine, EXTREME theme", build=["--theme", "extreme"],
         song="afro"),
    case("theme-5th+max2", "5th", "5thMIX engine, MAX2 theme", build=["--theme", "max2"], song="bril"),
    case("theme-4thplus+max2", "4thplus", "4thMIX PLUS engine, MAX2 theme", build=["--theme", "max2"], song="afro"),
    # ---- song lists
    case("omni-extreme", "extreme", "EXTREME omnimix: stock + every exported song, songcap 505",
         lib=[["add-mix", EXPORTS, "--art-cd", "auto"]], build=["--songcap", "505", "--open-on", "zipa",
                                                                 "--default-sort", "new"],
         song="zipa", env=BIG, seconds=700),
    case("omni-max2", "max2", "MAX2 omnimix: filled to the 179-song cap",
         lib=[["add-mix", EXPORTS, "--max-songs", "179"]], build=["--songcap", "179"], song="abso", seconds=600),
    # MAX2 hung on the way into Select Music past 155 songs (flash file table, fixed in max2_idcap; docs/testing.md)
    case("omni-max2-155", "max2", "MAX2 omnimix: 155 songs",
         lib=[["add-mix", EXPORTS, "--max-songs", "179"], ["trim", "39"]], build=["--songcap", "179"], song="abso",
         seconds=600),
    case("omni-max", "max", "MAX filled to 119 songs",
         lib=[["add-mix", EXPORTS, "--max-songs", "119"]], song="fire", seconds=500),
    case("restore-extreme-from-max2", "extreme", "EXTREME engine with MAX2's stock song list",
         lib=[["restore", "--from", "max2"]], build=["--default-sort", "new", "--open-on", "abso"], song="abso",
         seconds=500, env=dict(DDRS_COIN_AT="200", DDRS_START_UNTIL="1e9",
                                                                    DDRS_WAIT_SELECT="1")),
    case("restore-max2-from-extreme", "max2", "MAX2 engine with EXTREME's stock song list (to its cap)",
         lib=[["restore", "--from", "extreme"]], build=["--songcap", "179"], song="abso", seconds=500,
         env=dict(DDRS_COIN_AT="200", DDRS_START_UNTIL="1e9")),
    case("restore-extreme-from-5th", "extreme", "EXTREME engine with 5thMIX's stock song list",
         lib=[["restore", "--from", "5th"]], build=["--default-sort", "new", "--open-on", "abso"], song="abso",
         seconds=500, env=dict(DDRS_COIN_AT="200", DDRS_START_UNTIL="1e9",
                                                                   DDRS_WAIT_SELECT="1")),
    case("swap-5th", "5th", "5thMIX song swap: one stock song out, one MAX song in",
         lib=[["swap"]], song="maxx"),
    # MAX 300's chart is too big for 4thMIX PLUS once couple and battle charts are added
    case("swap-4thplus", "4thplus", "4thMIX PLUS song swap: one stock song out, one MAX song in",
         lib=[["swap", "cand", "byeb", "drif"]], song="cand"),
    # ---- options
    # abc opens on letter folders, so no target song: the verdict is the build and boot
    case("opt-extreme-speed-sort", "extreme", "EXTREME, x0.25 speed menu + abc default sort",
         build=["--speed-menu", "--default-sort", "abc"]),
]


def lib_ok(r):
    """add-mix and restore report a song they couldn't convert as '  ! ...' and still exit 0."""
    return r.returncode == 0 and "\n  ! " not in "\n" + r.stdout


def sh(args, log, cwd=ROOT, timeout=7200):
    t = time.time()
    r = subprocess.run([sys.executable, TOOL] + args, cwd=cwd, capture_output=True, text=True,
                       timeout=timeout, env=dict(os.environ, PYTHONIOENCODING="utf-8"))
    with open(log, "a", encoding="utf-8") as f:
        f.write(f"$ ddrshine.py {' '.join(args)}\n{r.stdout}{r.stderr}\n[exit {r.returncode}, "
                f"{time.time() - t:.0f} s]\n\n")
    return r


def workspace(root, mix):
    # shared by every --root unless BATTERY_WS names another folder (runs in parallel must not share one)
    ws = os.path.join(os.environ.get("BATTERY_WS") or os.path.join(SOURCE, "agents", "battery"), f"ws-{mix}")
    if os.path.isdir(ws) and not os.path.isdir(os.path.join(ws, "base")):
        # an incomplete copy (no flash images): only this battery's own copy, never Source/refs
        assert os.path.abspath(ws) != os.path.abspath(os.path.join(SOURCE, "refs", f"ws-{mix}"))
        print(f"  {ws} has no base/: copying it again from Source/refs")
        shutil.rmtree(ws)
    if not os.path.isdir(ws):
        ref = os.path.join(SOURCE, "refs", f"ws-{mix}")
        if not os.path.isdir(ref):
            raise SystemExit(f"{ref} is missing: run tools/stockcheck.py {mix} first")
        shutil.copytree(ref, ws)
    # a pristine workspace has no library.json: no file means the stock song list
    lib = os.path.join(ws, "library.json")
    if os.path.exists(lib):
        os.remove(lib)
    return ws


def swap(ws, mix, log, prefer=("maxx", "cand", "drif", "byeb")):
    """Replace the engine's highest-id stock song with one MAX song it lacks."""
    import mixprofile
    import mdb as mdbmod
    mixprofile.activate(mixprofile.get(mix))
    m = mdbmod.parse(open(os.path.join(ws, "files", "data", "mdb", "mdb.bin"), "rb").read())
    codes = {r.code for r in m.songs() if r.is_song}
    victim = max((r for r in m.songs() if r.is_song and r.id), key=lambda r: r.id).code
    pick = next(c for c in prefer if c not in codes
                and os.path.isdir(os.path.join(EXPORTS, "max", c)))
    r1 = sh(["library", "--workspace", ws, "remove", victim], log)
    r2 = sh(["library", "--workspace", ws, "add-mix", os.path.join(EXPORTS, "max"), "--only", pick,
             "--include-stock"], log)
    return r1.returncode == 0 and lib_ok(r2), f"{victim} out, {pick} in"


def stock_bytes(mix, out):
    import stockcheck
    g, c, expect = stockcheck.ENGINES[mix]
    og, oc = stockcheck.originals(mix) if mix != "extreme" else (
        open(os.path.join(SOURCE, "refs", "ws-extreme", "base", "8GP"), "rb").read(),
        open(os.path.join(SOURCE, "refs", "ws-extreme", "base", "8C"), "rb").read())
    bg = open(os.path.join(out, g), "rb").read()
    bc = open(os.path.join(out, c), "rb").read()
    dg = sum(1 for x, y in zip(og, bg) if x != y)
    return dg == expect and bc == oc, f"{g} {dg} bytes (checksum block {expect}), {c} {'same' if bc == oc else 'DIFFERS'}"


def song_count(mix, out):
    import mixprofile
    import mdb as mdbmod
    from ddrfs import FlashFS
    p = mixprofile.get(mix)
    mixprofile.activate(p)
    rep = json.load(open(os.path.join(out, "build-report.json")))
    cap = rep.get("recipe", {}).get("options", {}).get("songcap")
    mdbmod.configure(cap)
    m = mdbmod.parse(FlashFS(os.path.join(out, p.onboard), os.path.join(out, p.card)).read("data/mdb/mdb.bin"))
    return sum(1 for r in m.songs() if r.is_song and r.id and r.id not in mdbmod.EXTRA_IDS)


def read_states(text, want_song=True):
    """Steps from navigate.lua's log: Select Music, the target highlighted, the target played (the
    scene variable entered "play" with it selected) and its Result screen. Without a scene variable
    (DDRS_STATE_ADDR) only the first two can be told."""
    steps, info = {}, {}
    if not want_song:
        return dict(steps={"select music": None})
    hi = re.search(r"song (\d+) highlighted at ([\d.]+) s", text)
    steps["select music"] = bool(re.search(r"song select open at|state select at", text))
    steps["song reached"] = bool(hi)
    scenes = re.findall(r"state (\w+) at ([\d.]+) s", text)
    if scenes:
        played = [(int(m.group(1)), float(m.group(2))) for m in re.finditer(r"playing song (\d+) at ([\d.]+) s", text)]
        first = next(((sid, t) for sid, t in played if hi and sid == int(hi.group(1))), None)
        steps["played"] = first is not None
        after = [n for n, t in scenes if first and float(t) > first[1]]
        steps["stage end"] = "stageend" in after
        # a failed first stage goes to GAME OVER instead of Result: shown, not required
        info["result screen"] = "result" in after
        info["scenes"] = " > ".join(dict.fromkeys(n for n, _ in scenes))
        info["played ids"] = [sid for sid, _ in played]
    return dict(steps=steps, **info)


def run_case(c, root, mame=True):
    d = os.path.join(root, c["id"])
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    log = os.path.join(d, "log.txt")
    res = dict(id=c["id"], mix=c["mix"], what=c["what"], steps={}, notes=[])
    t0 = time.time()
    ws = workspace(root, c["mix"])
    ok = True
    for cmd in c["lib"]:
        if cmd[0] == "trim":          # keep the first N added songs (fill order)
            lp = os.path.join(ws, "library.json")
            lib = json.load(open(lp))
            lib["add"] = lib["add"][:int(cmd[1])]
            json.dump(lib, open(lp, "w"), indent=1)
            good = True
        elif cmd[0] == "swap":
            good, note = swap(ws, c["mix"], log, *([tuple(cmd[1:])] if cmd[1:] else []))
            res["notes"].append(note)
        else:
            good = lib_ok(sh(["library", "--workspace", ws] + cmd, log))
        ok &= good
    res["steps"]["library"] = ok
    if os.path.exists(os.path.join(ws, "library.json")):
        shutil.copy(os.path.join(ws, "library.json"), os.path.join(d, "library.json"))
    out = os.path.join(d, "build")
    b = sh(["build", "--mix", c["mix"], "--workspace", ws, "--out", out] + c["build"], log)
    res["steps"]["build"] = ok = ok and b.returncode == 0
    if not ok:
        res["notes"].append((b.stdout + b.stderr).strip().splitlines()[-1:] or ["build failed"])
    if ok:
        try:
            res["songs"] = song_count(c["mix"], out)
        except Exception as e:  # noqa: BLE001
            res["notes"].append(f"song count: {e}")
        if c["stock"]:
            good, note = stock_bytes(c["mix"], out)
            res["steps"]["stock bytes"] = good
            res["notes"].append(note)
    if ok and mame:
        args = ["test", "--out", out, "--seconds", str(c["seconds"] or 420)]
        if c["song"]:
            args += ["--song", c["song"]]
        env_keys = c["env"]
        os.environ.update(env_keys)
        try:
            t = sh(args, log, timeout=7200)
        finally:
            for k in env_keys:
                os.environ.pop(k, None)
        res["steps"]["install+boot"] = t.returncode == 0
        mlog = os.path.join(out, "mame_play.log")
        text = open(mlog, encoding="utf-8", errors="replace").read() if os.path.exists(mlog) else ""
        st = read_states(text, c["song"])
        res["steps"].update(st.pop("steps"))
        res.update(st)
        sheet = os.path.join(out, "boot_sheet.png")
        if os.path.exists(sheet):
            shutil.copy(sheet, os.path.join(d, "sheet.png"))
            res["sheet"] = os.path.relpath(os.path.join(d, "sheet.png"), root)
    # keep only what the report needs; builds are large
    for f in ("ddrshine.chd", "ddrshine.iso"):
        p = os.path.join(out, f)
        if os.path.exists(p):
            os.remove(p)
    res["seconds"] = round(time.time() - t0)
    res["pass"] = verdict(res["steps"])
    json.dump(res, open(os.path.join(d, "result.json"), "w"), indent=1)
    return res


def report(root):
    # optional notes on what a person saw on each contact sheet: <root>/review.json {case: "..."};
    # they are shown but no longer decide the verdict
    rv = os.path.join(root, "review.json")
    review = json.load(open(rv, encoding="utf-8")) if os.path.exists(rv) else {}
    rows = []
    for c in CASES:
        p = os.path.join(root, c["id"], "result.json")
        if os.path.exists(p):
            r = json.load(open(p))
            mlog = os.path.join(root, c["id"], "build", "mame_play.log")
            if c["song"] and os.path.exists(mlog):   # re-read the log, so --report follows rule changes
                st = read_states(open(mlog, encoding="utf-8", errors="replace").read(), True)
                r["steps"].pop("result", None)
                r["steps"].update(st.pop("steps"))
                r.update(st)
            rows.append(r)
    cols = ["library", "build", "stock bytes", "install+boot", "select music", "song reached", "played", "stage end"]
    mark = {True: "yes", False: "**NO**", None: "-"}
    md = ["| Case | What | Songs | " + " | ".join(cols) + " | Result | Scenes seen | Notes |",
          "|---|---|---|" + "---|" * len(cols) + "---|---|---|"]
    for r in rows:
        r["pass"] = verdict(r["steps"])
        cells = [mark.get(r["steps"].get(k), "-") if k in r["steps"] else "-" for k in cols]
        notes = [str(n) for n in r["notes"]] + ([review[r["id"]]] if r["id"] in review else [])
        md.append(f"| `{r['id']}` | {r['what']} | {r.get('songs', '-')} | " + " | ".join(cells) +
                  f" | {'PASS' if r['pass'] else '**FAIL**'} | {r.get('scenes', '')}{' (Result shown)' if r.get('result screen') else ''} | {'; '.join(notes)} |")
    open(os.path.join(root, "results.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
    json.dump(rows, open(os.path.join(root, "results.json"), "w"), indent=1)
    return "\n".join(md)


def verdict(steps):
    """PASS: no step failed, and when a song was asked for, the harness saw it highlighted, played
    (scene "play" with it selected) and the stage ending (CLEARED or FAILED). Read from RAM; no contact-sheet review."""
    if any(v is False for v in steps.values()):
        return False
    if "song reached" in steps:
        return all(steps.get(k) is True for k in ("song reached", "played", "stage end"))
    return True


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=os.path.join(SOURCE, "agents", "battery"))
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--no-mame", action="store_true")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--report", action="store_true")
    a = ap.parse_args(argv)
    if a.list:
        for c in CASES:
            print(f"{c['id']:28} {c['what']}")
        return
    os.makedirs(a.root, exist_ok=True)
    if not a.report:
        for c in CASES:
            if a.only and c["id"] not in a.only:
                continue
            if not a.force and os.path.exists(os.path.join(a.root, c["id"], "result.json")):
                continue
            r = run_case(c, a.root, mame=not a.no_mame)
            print(f"{r['id']:28} {'PASS' if r['pass'] else 'FAIL'} {r['steps']} {r['notes']} ({r['seconds']} s)",
                  flush=True)
    print(report(a.root))


if __name__ == "__main__":
    main(sys.argv[1:])
