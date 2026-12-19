"""DDRShine build tool: unpack the SuperDisc into a working folder, rebuild it, test it in MAME.

  python tools/ddrshine.py extract [--iso ISO] [--workspace DIR]
  python tools/ddrshine.py build   [--workspace DIR] [--out DIR] [--no-chd]
  python tools/ddrshine.py test    [--out DIR] [--seconds N]

Defaults: ISO Source/clarity-with-stage2-cd.iso, workspace Source/workspace, out Source/build.
Edit files under <workspace>/files: replace a PNG (same size) to change an image, or replace
the decoded binary for anything else. Song audio is under <workspace>/audio/songs/<code>/
(preview.mp3, full.mp3): overwrite the MP3, or drop a .wav/.flac/.ogg/.m4a with the same
name next to it and the build converts it with ffmpeg. `build` repacks only what changed.
"""
import argparse
import csv
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(HERE, "disc"))

from ddrfs import FlashFS, khash, crypt, TABLE_START  # noqa: E402
from konami_lz import compress  # noqa: E402
from iso9660 import Iso  # noqa: E402
import checksum  # noqa: E402
from map_disc import SHARED_NAMES, SONG_FILES, song_codes, mp3_table  # noqa: E402
import k573mp3  # noqa: E402

DEFAULT_ISO = os.path.join(REPO, "Source", "clarity-with-stage2-cd.iso")
DEFAULT_WS = os.path.join(REPO, "Source", "workspace")
DEFAULT_OUT = os.path.join(REPO, "Source", "build")
MAME_DIR = os.environ.get("DDRSHINE_MAME", r"H:\Github\mame")
SECTOR = 0x800
ONBOARD_RESERVED_BELOW = 0x100      # boot area (sectors) - never allocate new files here
ONBOARD_RESERVED_FROM = 0x1FC0      # last 128 KB block: checksum.dat, file tables
CHECKSUM_NAME = "boot/checksum.dat"
AUDIO_SOURCES = (".wav", ".flac", ".ogg", ".m4a", ".aiff")
FFMPEG = shutil.which("ffmpeg")


def sha1(data: bytes) -> str:
    return hashlib.sha1(data).hexdigest()


def known_names(fs: FlashFS):
    mdb = fs.read("data/mdb/mdb.bin")
    records = song_codes(mdb)
    songs = [r for r in records if fs.entry(f"data/mdb/{r[1]}/all.csq")]
    names = {khash(n): n for n in SHARED_NAMES}
    for _, code, _ in songs:
        for f in SONG_FILES:
            n = f"data/mdb/{code}/" + f.format(c=code)
            names[khash(n)] = n
    return names, songs


# ---------------------------------------------------------------- extract
def cmd_extract(args):
    from tim import tim_to_image
    ws = args.workspace
    if os.path.exists(os.path.join(ws, "manifest.json")) and not args.force:
        sys.exit(f"{ws} already has a workspace; use --force to overwrite it")
    os.makedirs(os.path.join(ws, "base"), exist_ok=True)
    iso = Iso(args.iso)
    for name in ("8GP", "8C"):
        open(os.path.join(ws, "base", name), "wb").write(iso.read_file(f"IN/{name}"))
    iso.close()
    fs = FlashFS(os.path.join(ws, "base", "8GP"), os.path.join(ws, "base", "8C"))
    names, songs = known_names(fs)

    entries = []
    for h, (sec, dev, flags, size) in sorted(fs.table.items()):
        rel = names.get(h, f"_unnamed/{h:08x}.bin")
        path = os.path.join(ws, "files", rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        e = {"hash": f"{h:08x}", "name": names.get(h), "path": rel, "device": dev,
             "sector": sec, "flags": flags, "size": size}
        try:
            data = fs.read(h)
            e["editable"] = True
        except NotImplementedError:
            data = fs.raw(h)
            e["editable"] = False  # compression type 2 not supported yet
        open(path, "wb").write(data)
        e["sha1"] = sha1(data)
        if data[:4] == b"\x10\x00\x00\x00" and e["editable"]:
            try:
                im, bpp = tim_to_image(data)
                im.save(path + ".png")
                e["png_sha1"] = sha1(open(path + ".png", "rb").read())
                e["bpp"] = {0: 4, 1: 8, 2: 16}[bpp]
            except Exception:
                pass
        entries.append(e)

    manifest = {"iso": os.path.abspath(args.iso), "created": time.strftime("%Y-%m-%d %H:%M:%S"),
                "files": entries}
    json.dump(manifest, open(os.path.join(ws, "manifest.json"), "w"), indent=1)

    mp3 = mp3_table(fs.read("data/mp3/mp3_tab.bin"))
    manifest["audio"] = extract_audio(ws, args.iso, mp3, songs)
    json.dump(manifest, open(os.path.join(ws, "manifest.json"), "w"), indent=1)
    with open(os.path.join(ws, "songs.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["index", "code", "id", "preview_dat", "song_dat"])
        alpha = {code: k for k, (_, code, _) in enumerate(sorted(songs, key=lambda s: s[1]))}
        for i, code, sid in songs:
            k = alpha[code]
            prev = mp3[8 + k][0] if 8 + k < len(mp3) else ""
            full = mp3[8 + len(songs) + k][0] if 8 + len(songs) + k < len(mp3) else ""
            w.writerow([i, code, sid, prev, full])
    named = sum(1 for e in entries if e["name"])
    pngs = sum(1 for e in entries if "png_sha1" in e)
    print(f"workspace {ws}: {len(entries)} files ({named} named, {pngs} images as PNG), {len(songs)} songs, "
          f"{len(manifest['audio'])} audio files")


def audio_paths(mp3, songs):
    """mp3_tab index -> workspace path. Entries 0-7 are system sounds, then one preview per song,
    then one full track per song, both in alphabetical order of song code (verified in MAME:
    GRADUATION, code radu, plays preview 8 + 157). The table ends early, so the last song
    alphabetically has no full track."""
    paths = {}
    songs = sorted(songs, key=lambda s: s[1])
    n = len(songs)
    for idx, (name, _, src) in enumerate(mp3):
        if 8 <= idx < 8 + n:
            paths[idx] = f"songs/{songs[idx - 8][1]}/preview.mp3"
        elif 8 + n <= idx < 8 + 2 * n:
            paths[idx] = f"songs/{songs[idx - 8 - n][1]}/full.mp3"
        else:
            paths[idx] = f"other/{name}.mp3"
    return paths


def extract_audio(ws, iso_path, mp3, songs):
    iso = Iso(iso_path)
    out = []
    for idx, path in audio_paths(mp3, songs).items():
        name, key, src = mp3[idx]
        if src != 0:
            continue  # stored in flash (data/mp3/enc/), not on the CD
        try:
            enc = iso.read_file(f"DAT/{name}.DAT")
        except FileNotFoundError:
            continue
        dec = k573mp3.decrypt_fast(enc, *k573mp3.keys_from_entry(key))
        full = os.path.join(ws, "audio", path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        open(full, "wb").write(dec)
        out.append({"index": idx, "dat": name, "path": path, "key": key.hex(), "sha1": sha1(dec)})
    iso.close()
    return out


def _strip_id3(data: bytes) -> bytes:
    if data[:3] == b"ID3":
        size = (data[6] & 0x7F) << 21 | (data[7] & 0x7F) << 14 | (data[8] & 0x7F) << 7 | (data[9] & 0x7F)
        data = data[10 + size + (10 if data[5] & 0x10 else 0):]
    if data[-128:-125] == b"TAG":
        data = data[:-128]
    return data


def _ffmpeg_mp3(src: str) -> bytes:
    if not FFMPEG:
        raise SystemExit(f"{src}: converting audio needs ffmpeg on PATH (or supply an MP3)")
    cmd = [FFMPEG, "-v", "error", "-i", src, "-vn", "-ar", "44100", "-ac", "2",
           "-c:a", "libmp3lame", "-b:a", "160k", "-write_xing", "0",
           "-id3v2_version", "0", "-write_id3v1", "0", "-f", "mp3", "-"]
    return subprocess.run(cmd, check=True, capture_output=True).stdout


def changed_audio(ws, a):
    """New plain MP3 bytes if this track was replaced, else None."""
    full = os.path.join(ws, "audio", a["path"])
    stem = os.path.splitext(full)[0]
    for ext in AUDIO_SOURCES:
        if os.path.exists(stem + ext):
            return _ffmpeg_mp3(stem + ext)
    data = open(full, "rb").read()
    if sha1(data) == a["sha1"]:
        return None
    return _strip_id3(data)


# ---------------------------------------------------------------- build
def _changed_content(ws, e):
    """Return new decoded bytes if the user changed this file, else None."""
    from tim import png_to_tim
    from PIL import Image
    path = os.path.join(ws, "files", e["path"])
    data = open(path, "rb").read()
    bin_changed = sha1(data) != e["sha1"]
    png_changed = False
    if "png_sha1" in e and os.path.exists(path + ".png"):
        png_changed = sha1(open(path + ".png", "rb").read()) != e["png_sha1"]
    if bin_changed and png_changed:
        raise SystemExit(f"{e['path']}: both the PNG and the binary changed; keep only one edit")
    if png_changed:
        original_tim = data
        return png_to_tim(Image.open(path + ".png"), original_tim)
    if bin_changed:
        return data
    return None


def _free_runs(img: bytes, used: set, lo: int, hi: int):
    """Sectors in [lo, hi) that are all 0xFF and not used by any table entry."""
    ff = b"\xff" * SECTOR
    return [s for s in range(lo, hi) if s not in used and img[s * SECTOR:(s + 1) * SECTOR] == ff]


def _allocate(free_sorted, count):
    run_start, run_len = None, 0
    prev = None
    for s in free_sorted:
        if prev is not None and s == prev + 1:
            run_len += 1
        else:
            run_start, run_len = s, 1
        if run_len == count:
            return run_start
        prev = s
    return None


def cmd_build(args):
    ws, out = args.workspace, args.out
    manifest = json.load(open(os.path.join(ws, "manifest.json")))
    os.makedirs(out, exist_ok=True)
    imgs = {0: bytearray(open(os.path.join(ws, "base", "8GP"), "rb").read()),
            1: bytearray(open(os.path.join(ws, "base", "8C"), "rb").read())}
    by_hash = {int(e["hash"], 16): e for e in manifest["files"]}

    used = {0: set(), 1: set()}
    for e in manifest["files"]:
        n = (e["size"] + SECTOR - 1) // SECTOR
        used[e["device"]].update(range(e["sector"], e["sector"] + n))

    report = {"changed": [], "relocated": []}
    for e in manifest["files"]:
        if e["name"] == CHECKSUM_NAME:
            continue
        new = _changed_content(ws, e)
        if new is None:
            continue
        if not e["editable"]:
            raise SystemExit(f"{e['path']}: this file uses compression type 2, which the build can't write yet")
        stored = new
        if e["flags"] & 0xFF == 1:
            stored = compress(stored)
        if e["flags"] >> 8:
            stored = crypt(stored)
        dev, img = e["device"], imgs[e["device"]]
        old_n = (e["size"] + SECTOR - 1) // SECTOR
        new_n = (len(stored) + SECTOR - 1) // SECTOR
        img[e["sector"] * SECTOR:(e["sector"] + old_n) * SECTOR] = b"\xff" * (old_n * SECTOR)
        sector = e["sector"]
        if new_n > old_n:
            for s in range(e["sector"], e["sector"] + old_n):
                used[dev].discard(s)
            lo = ONBOARD_RESERVED_BELOW if dev == 0 else 0
            hi = ONBOARD_RESERVED_FROM if dev == 0 else len(img) // SECTOR
            sector = _allocate(_free_runs(img, used[dev], lo, hi), new_n)
            if sector is None:
                raise SystemExit(f"{e['path']}: no room for {len(stored)} bytes on the {'onboard flash' if dev == 0 else 'PC card'}")
            used[dev].update(range(sector, sector + new_n))
            report["relocated"].append({"path": e["path"], "from": e["sector"], "to": sector})
        img[sector * SECTOR:sector * SECTOR + len(stored)] = stored
        # rewrite this file's table entry (table order is by hash and does not change)
        h = int(e["hash"], 16)
        for o in range(TABLE_START, TABLE_START + 0x8000, 16):
            if int.from_bytes(imgs[0][o:o + 4], "little") == h:
                imgs[0][o + 4:o + 6] = sector.to_bytes(2, "little")
                imgs[0][o + 12:o + 16] = len(stored).to_bytes(4, "little")
                break
        report["changed"].append({"path": e["path"], "bytes": len(stored), "sector": sector})

    ck_entry = next(e for e in manifest["files"] if e["name"] == CHECKSUM_NAME)
    if _changed_content(ws, ck_entry) is not None:
        raise SystemExit("boot/checksum.dat is generated by the build; don't edit it")
    ck_off = ck_entry["sector"] * SECTOR
    old_ck = bytes(imgs[0][ck_off:ck_off + ck_entry["size"]])
    checksum.regenerate(imgs[0], bytes(imgs[1]), old_ck, ck_off)

    open(os.path.join(out, "8GP"), "wb").write(imgs[0])
    open(os.path.join(out, "8C"), "wb").write(imgs[1])
    iso_out = os.path.join(out, "ddrshine.iso")
    shutil.copyfile(manifest["iso"], iso_out)
    iso = Iso(iso_out)
    iso.replace("IN/8GP", bytes(imgs[0]))
    iso.replace("IN/8C", bytes(imgs[1]))
    for a in manifest.get("audio", []):
        new = changed_audio(ws, a)
        if new is None:
            continue
        enc = k573mp3.encrypt(new, *k573mp3.keys_from_entry(bytes.fromhex(a["key"])))
        lba = iso.replace(f"DAT/{a['dat']}.DAT", enc)
        report["changed"].append({"path": "audio/" + a["path"], "bytes": len(enc), "lba": lba})
    iso.close()
    if not args.no_chd:
        chd = os.path.join(out, "ddrshine.chd")
        if os.path.exists(chd):
            os.remove(chd)
        subprocess.run([os.path.join(MAME_DIR, "chdman.exe"), "createcd", "-i", iso_out, "-o", chd],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    json.dump(report, open(os.path.join(out, "build-report.json"), "w"), indent=1)
    print(f"built {out}: {len(report['changed'])} changed files, {len(report['relocated'])} relocated; checksums regenerated")
    for c in report["changed"]:
        print("  changed", c["path"])


# ---------------------------------------------------------------- test
def cmd_test(args):
    out = os.path.abspath(args.out)
    chd = os.path.join(out, "ddrshine.chd")
    mame = os.path.join(MAME_DIR, "ksys573.exe")
    lua = os.path.join(REPO, "tools", "mame", "lua")
    nv = os.path.join(out, "nvram")
    snaps = os.path.join(out, "snap")
    shutil.rmtree(nv, ignore_errors=True)
    shutil.rmtree(snaps, ignore_errors=True)
    common = [mame, "ddrshine", "-cdrom", chd, "-nvram_directory", nv, "-snapshot_directory", snaps,
              "-video", "none", "-nothrottle", "-sound", "none", "-skip_gameinfo"]
    env = dict(os.environ)
    print("installing EXTREME PRO from the build...")
    env.update(DDRS_STOP="900")
    subprocess.run(common + ["-snapname", "inst_%i", "-autoboot_script", os.path.join(lua, "install.lua")],
                   cwd=MAME_DIR, env=env, check=True, capture_output=True, timeout=1200)
    print("power cycling (DIP 4 on, test held)...")
    env.update(DDRS_TEST_HOLD="8", DDRS_STOP=str(args.seconds), DDRS_SHOT_EVERY=os.environ.get("DDRS_SHOT_EVERY", "15"))
    script = os.path.abspath(args.script) if args.script else os.path.join(lua, "play.lua")
    extra = ["-wavwrite", os.path.join(out, "play.wav")] if args.wav else []
    subprocess.run(common + extra + ["-snapname", "play_%i", "-autoboot_script", script],
                   cwd=MAME_DIR, env=env, check=True, capture_output=True, timeout=1200)
    from PIL import Image
    shots = sorted(f for f in os.listdir(snaps) if f.startswith("play_"))
    ims = [Image.open(os.path.join(snaps, f)).convert("RGB") for f in shots]
    w, h = ims[0].size
    cols = 4
    sheet = Image.new("RGB", (w * cols, h * ((len(ims) + cols - 1) // cols)))
    for i, im in enumerate(ims):
        sheet.paste(im.resize((w, h)), ((i % cols) * w, (i // cols) * h))
    sheet.save(os.path.join(out, "boot_sheet.png"))
    print("screenshots:", os.path.join(out, "boot_sheet.png"))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    x = sub.add_parser("extract")
    x.add_argument("--iso", default=DEFAULT_ISO)
    x.add_argument("--workspace", default=DEFAULT_WS)
    x.add_argument("--force", action="store_true")
    b = sub.add_parser("build")
    b.add_argument("--workspace", default=DEFAULT_WS)
    b.add_argument("--out", default=DEFAULT_OUT)
    b.add_argument("--no-chd", action="store_true")
    t = sub.add_parser("test")
    t.add_argument("--out", default=DEFAULT_OUT)
    t.add_argument("--seconds", type=int, default=240)
    t.add_argument("--wav", action="store_true", help="record the play boot's audio to <out>/play.wav")
    t.add_argument("--script", help="Lua script for the play boot (default tools/mame/lua/play.lua)")
    a = p.parse_args()
    {"extract": cmd_extract, "build": cmd_build, "test": cmd_test}[a.cmd](a)


if __name__ == "__main__":
    main()
