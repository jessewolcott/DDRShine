"""DDRShine build tool: unpack the SuperDisc into a working folder, rebuild it, test it in MAME.

  python tools/ddrshine.py extract [--mix MIX] [--iso ISO] [--workspace DIR]
  python tools/ddrshine.py build   [--mix MIX] [--workspace DIR] [--out DIR] [--no-chd]
  python tools/ddrshine.py test    [--mix MIX] [--out DIR] [--seconds N] [--chd DISC.chd --entry N]
  python tools/ddrshine.py builds  list | save | show | title | banner | rebuild | remove   (saved builds)
  python tools/ddrshine.py disc    --out X.iso --build NAME ... --stock MIX ...    (a SuperDisc of them)

MIX is extreme (default), max2, 5th or 4thplus (tools/mixes/mixprofile.py; docs/mix-*.md). Defaults: ISO
Source/clarity-with-stage2-cd.iso (extreme) or Source/clarity-with-stage2-dvd.iso (other mixes),
workspace Source/workspace[-MIX], out Source/build[-MIX]. A workspace remembers its mix.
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
import struct
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
SOURCE = os.environ.get("DDRSHINE_SOURCE") or os.path.join(REPO, "Source")   # data folder (git-ignored)
sys.path.insert(0, os.path.join(HERE, "disc"))
sys.path.insert(0, os.path.join(HERE, "..", "lib", "k573tools", "k573"))   # the shared k573 library (git submodule)
sys.path.insert(0, os.path.join(HERE, "mixes"))

from ddrfs import FlashFS, khash, crypt, TABLE_START  # noqa: E402
from konami_lz import compress  # noqa: E402
from iso9660 import Iso  # noqa: E402
import iso9660  # noqa: E402
import checksum  # noqa: E402
from map_disc import SHARED_NAMES, SONG_FILES, song_codes, mp3_table, song_audio  # noqa: E402
import k573mp3  # noqa: E402
import mixprofile  # noqa: E402

P = mixprofile.PROFILES["extreme"]   # the mix being worked on; main() sets it

DEFAULT_ISO = os.path.join(SOURCE, "clarity-with-stage2-cd.iso")
DEFAULT_WS = os.path.join(SOURCE, "workspace")
DEFAULT_OUT = os.path.join(SOURCE, "build")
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
    import mdb as mdbmod
    records = [(i, r.code, r.id) for i, r in enumerate(mdbmod.parse(fs.read("data/mdb/mdb.bin")).records)]
    songs = [r for r in records if fs.entry(f"data/mdb/{r[1]}/all.csq")]
    names = {khash(n): n for n in SHARED_NAMES}
    for _, code, _ in songs:
        for f in set(SONG_FILES) | {f for f, *_ in P.song_files}:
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
    for name in (P.onboard, P.card):
        open(os.path.join(ws, "base", name), "wb").write(iso.read_file(f"IN/{name}"))
    iso.close()
    fs = FlashFS(os.path.join(ws, "base", P.onboard), os.path.join(ws, "base", P.card))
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
        except IndexError:
            data = fs.raw(h)       # 5thMIX: two stock banners our LZ decoder can't read (iwas, seve)
            e["editable"] = False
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
    if P.id != "extreme":
        manifest["mix"] = P.id
    json.dump(manifest, open(os.path.join(ws, "manifest.json"), "w"), indent=1)

    mp3 = mp3_table(fs.read("data/mp3/mp3_tab.bin"))
    manifest["audio"] = extract_audio(ws, args.iso, mp3, songs)
    json.dump(manifest, open(os.path.join(ws, "manifest.json"), "w"), indent=1)
    with open(os.path.join(ws, "songs.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["index", "code", "id", "preview_dat", "song_dat"])
        for i, code, sid in songs:
            p, f = song_audio(mp3, code)
            w.writerow([i, code, sid, mp3[p][0] if p is not None else "", mp3[f][0] if f is not None else ""])
    named = sum(1 for e in entries if e["name"])
    pngs = sum(1 for e in entries if "png_sha1" in e)
    print(f"workspace {ws}: {len(entries)} files ({named} named, {pngs} images as PNG), {len(songs)} songs, "
          f"{len(manifest['audio'])} audio files")


def audio_paths(mp3, songs):
    """mp3_tab index -> workspace path. A song's preview and full track are found by the key the
    game derives from its code (see map_disc.song_audio); everything else goes to other/."""
    paths = {}
    for _, code, _ in songs:
        p, f = song_audio(mp3, code)
        if p is not None:
            paths[p] = f"songs/{code}/preview.mp3"
        if f is not None:
            paths[f] = f"songs/{code}/full.mp3"
    for idx, (name, _, _) in enumerate(mp3):
        paths.setdefault(idx, f"other/{name}.mp3")
    return dict(sorted(paths.items()))


def extract_audio(ws, iso_path, mp3, songs):
    iso = Iso(iso_path)
    out = []
    for idx, path in audio_paths(mp3, songs).items():
        name, key, src = mp3[idx]
        if src == 1:
            continue  # stored in flash (data/mp3/enc/), not on the CD (4thMIX PLUS full tracks: 0xff = CD)
        try:
            enc = iso.read_file(f"{P.audio_dir}/{name}.DAT")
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


WINDOW_SECTORS = 0x400000 // SECTOR   # the program reads flash through a 4 MB window (FUN_8002ae58)


def _crosses_window(sec, count):
    """True if sectors [sec, sec+count) span two 4 MB windows. The reader decrypts and
    decompresses a file straight out of one window, so a compressed or encrypted file that
    crosses a window boundary reads garbage past it (no stock file crosses one)."""
    return 0 < count <= WINDOW_SECTORS and sec // WINDOW_SECTORS != (sec + count - 1) // WINDOW_SECTORS


def _allocate(free_sorted, count):
    run_start, run_len = None, 0
    prev = None
    for s in free_sorted:
        if prev is not None and s == prev + 1 and (s % WINDOW_SECTORS != 0 or count > WINDOW_SECTORS):
            run_len += 1
        else:
            run_start, run_len = s, 1
        if run_len == count:
            return run_start
        prev = s
    return None


SONG_FILE_KINDS = (("_bk", "bk"), ("_th", "th"), ("_ta", "ta"), ("_nm", "nm"), ("all.csq", "csq"))


def flash_report(files, imgs, used, add_files):
    """Free space left on each flash device, and what each added song costs there (stored bytes,
    sector-rounded, by file kind). Written to build-report.json "flash"."""
    card_hi = min(len(imgs[1]), int(os.environ.get("DDRS_CARD_LIMIT", "0"), 0) or len(imgs[1])) // SECTOR
    free = {"onboard": len(_free_runs(imgs[0], used[0], ONBOARD_RESERVED_BELOW, ONBOARD_RESERVED_FROM)) * SECTOR,
            "card": len(_free_runs(imgs[1], used[1], 0, card_hi)) * SECTOR}
    songs = {}
    for name in add_files:
        parts = name.split("/")
        if len(parts) != 4 or parts[:2] != ["data", "mdb"]:
            continue
        f = files.get(khash(name))
        if not f or f["stored"] is None:
            continue
        kind = next((k for suf, k in SONG_FILE_KINDS if suf in parts[3]), "other")
        n = (len(f["stored"]) + SECTOR - 1) // SECTOR * SECTOR
        d = songs.setdefault(parts[2], {"total": 0})
        d[kind] = d.get(kind, 0) + n
        d["total"] += n
    avg = {}
    for d in songs.values():
        for k, v in d.items():
            avg[k] = avg.get(k, 0) + v
    avg = {k: round(v / len(songs)) for k, v in avg.items()} if songs else {}
    return {"free": free, "added_songs": len(songs), "per_song_avg": avg, "per_song": songs}


def _strip_tim(remaster, src, template):
    """A 192x32 strip PNG as a TIM like the song's own one, padded with black when that one is
    taller (three stock EXTREME strips are 192x33)."""
    import tempfile
    from PIL import Image
    sys.path.insert(0, os.path.join(HERE, "disc"))
    sys.path.insert(0, os.path.join(HERE, "..", "lib", "k573tools", "k573"))   # the shared k573 library (git submodule)
    import tim
    size = tim.tim_to_image(template)[0].size
    img = Image.open(src).convert("RGBA")
    if img.size != size:
        canvas = Image.new("RGBA", size, (0, 0, 0, 255))
        canvas.paste(img, (0, 0))
        fd, tmp = tempfile.mkstemp(suffix=".png")
        os.close(fd)
        try:
            canvas.save(tmp)
            return remaster.art_tim(tmp, template, size, 16, False, fit="contain")
        finally:
            os.remove(tmp)
    return remaster.art_tim(src, template, size, 16, False, fit="contain")


def _title_strips(args, P, ws, files, add_files, report):
    """--title-strips DIR|theme: every song in the build with DIR/<code>.png gets that title strip
    (192x32, reduced to 16 colours). 'theme' is Source/wheelart/generated/<--theme>/title_strip,
    the folder for Claude Design strips (tools/wheelart.py design)."""
    import remaster
    d = args.title_strips
    if d == "theme":
        if not args.theme:
            raise SystemExit("--title-strips theme: needs --theme")
        d = os.path.join(SOURCE, "wheelart", "generated", args.theme, "title_strip")
    if P.id != "extreme":
        raise SystemExit(f"--title-strips: only EXTREME's title strips (TIM) are supported, not {P.name}")
    if not os.path.isdir(d):
        raise SystemExit(f"--title-strips: no folder {d}")
    pngs = {os.path.splitext(f)[0]: os.path.join(d, f) for f in os.listdir(d) if f.lower().endswith(".png")}
    stock = {}
    for h, f in files.items():
        n = f.get("path") or f.get("name") or ""
        parts = n.split("/")
        if len(parts) == 4 and parts[:2] == ["data", "mdb"] and parts[3] == parts[2] + "_nm.tim":
            stock[parts[2]] = h
    added = {n.split("/")[2]: n for n in add_files if n.endswith("_nm.tim") and n.startswith("data/mdb/")}
    done, keep = [], []
    for code in sorted(set(stock) | set(added)):
        src = pngs.get(code)
        if src is None:
            keep.append(code)
            continue
        from PIL import Image
        if Image.open(src).size != (192, 32):
            raise SystemExit(f"--title-strips: {src} is {Image.open(src).size}, not 192x32")
        if code in added:
            name = added[code]
            data, flags, dev = add_files[name]
            add_files[name] = (_strip_tim(remaster, src, data), flags, dev)
        else:
            f = files[stock[code]]
            name = f.get("path") or f["name"]
            if f["stored"] is not None:
                raise SystemExit(f"{name}: changed in the workspace, theme or remaster and by --title-strips; keep one")
            template = open(os.path.join(ws, "files", name), "rb").read()
            f["stored"] = _store(_strip_tim(remaster, src, template), f["flags"])
            report["changed"].append(name)
        done.append(code)
    unused = sorted(set(pngs) - set(stock) - set(added))
    print(f"title strips: {len(done)} from {d}"
          + (f"; {len(keep)} keep their own ({' '.join(keep[:12])}{' ...' if len(keep) > 12 else ''})" if keep else "")
          + (f"; {len(unused)} PNGs match no song in this build" if unused else ""))


def _banners(args, P, ws, files, add_files, report):
    """--banners DIR|generated: every song in the build with DIR/banner/<code>.png gets that banner
    (256x80, _th.tim) and DIR/banner_small/<code>.png (128x40, _ta.tim; else the banner scaled).
    'generated' is Source/wheelart/generated/banners, written by tools/banners.py."""
    import remaster
    d = args.banners
    if d == "generated":
        d = os.path.join(SOURCE, "wheelart", "generated", "banners")
    if P.id != "extreme":
        raise SystemExit(f"--banners: only EXTREME's banners (TIM) are supported, not {P.name}")
    if not os.path.isdir(os.path.join(d, "banner")):
        raise SystemExit(f"--banners: no folder {os.path.join(d, 'banner')}")
    big = {os.path.splitext(f)[0] for f in os.listdir(os.path.join(d, "banner")) if f.lower().endswith(".png")}
    stock = {}
    for h, f in files.items():
        parts = (f.get("path") or f.get("name") or "").split("/")
        if len(parts) == 4 and parts[:2] == ["data", "mdb"] and parts[3] in (parts[2] + "_th.tim", parts[2] + "_ta.tim"):
            stock[parts[3]] = h
    added = {n.split("/")[3]: n for n in add_files if n.startswith("data/mdb/") and n.endswith(("_th.tim", "_ta.tim"))}
    done = set()
    for fname in sorted(set(stock) | set(added)):
        code, suf = fname[:-7], fname[-7:]
        if code not in big:
            continue
        src = os.path.join(d, "banner", code + ".png")
        size = (256, 80)
        if suf == "_ta.tim":
            size = (128, 40)
            small = os.path.join(d, "banner_small", code + ".png")
            src = small if os.path.isfile(small) else src
        if fname in added:
            name = added[fname]
            data, flags, dev = add_files[name]
            add_files[name] = (remaster.art_tim(src, data, size, 256, False), flags, dev)
        else:
            f = files[stock[fname]]
            name = f.get("path") or f["name"]
            if f["stored"] is not None:
                raise SystemExit(f"{name}: changed in the workspace, theme or remaster and by --banners; keep one")
            template = open(os.path.join(ws, "files", name), "rb").read()
            f["stored"] = _store(remaster.art_tim(src, template, size, 256, False), f["flags"])
            report["changed"].append(name)
        done.add(code)
    print(f"banners: {len(done)} songs from {d}")


def _store(data: bytes, flags: int) -> bytes:
    if flags & 0xFF == 1:
        data = compress(data)
    elif flags & 0xFF:
        raise SystemExit("compression type 2 can't be written yet")
    if flags >> 8:
        data = crypt(data)
    return data


def _custom_folders(args, ws, p, files, themed, prog, report):
    """build --folders FILE: every song's Select Music folder (record +0x1a) and the custom folders'
    labels in gpct/select/msla2_16. Returns the tools/folders.py plan; the program patch
    (tools/patch/folderwheel.py) is applied with the other EXTREME patches."""
    if P.id != "extreme":
        raise SystemExit(f"--folders patches EXTREME's Select Music; not available for {P.name}")
    import library
    import folders
    import folderwheel
    import theme
    from ddrfs import khash
    try:
        spec = folders.load(args.folders)
        if p.mdb is not None:
            m = library.mdbmod.parse(p.mdb)
        else:                                       # stock song list: rank it as library.plan would
            import wheelsort
            m = library.stock_mdb(ws)
            wheelsort.set_ranks(m)
        added = {a["code"]: a for a in library.load(ws)["add"]}
        plan = folders.plan(list(m.songs()), added, folderwheel.stock_entries(prog), spec)
    except (folders.FolderError, OSError, ValueError) as e:
        raise SystemExit(f"--folders: {e}")
    folders.set_records(m, plan)
    p.mdb = m.build()
    tx = next(t for t in theme.textures(ws) if t["name"] == folders.LABEL_TEX)
    path = tx["entry"]["path"]
    f = files[int(tx["entry"]["hash"], 16)]
    if f["stored"] is not None and path not in themed:
        raise SystemExit(f"--folders draws {folders.LABEL_TEX} ({path}); undo the workspace edit")
    base = themed.get(path) or open(os.path.join(ws, "files", path), "rb").read()
    if plan.labels:
        new = folders.draw_labels(base, plan.labels)
        f["stored"] = _store(new, f["flags"])
        if path not in report["changed"]:
            report["changed"].append(path)
        folders.label_png(new, os.path.join(args.out, "folder-labels.png"))
    for line in plan.report:
        print(line)
    report["folders"] = [{"name": n, "kind": k, "songs": c} for n, k, c in plan.folders]
    return plan


def _sound_mix(args, opt):
    """--menu-music / --announcer value with 'theme' resolved to the --theme mix (None: the engine's own)."""
    val = getattr(args, opt, None)
    if val != "theme":
        return val
    if opt == "menu_music":
        import menumusic
        have = menumusic.MIXES
    else:
        import announcer
        have = announcer.mixes()
    mix = args.theme if args.theme and not os.path.isdir(args.theme) and args.theme != "edited" else None
    if mix not in have and mix:
        sys.path.insert(0, os.path.join(HERE, "mixes"))
        import superdisc
        mix = superdisc.layout(mix)                  # a bootleg theme: its original's sounds
    if mix not in have:
        print(f"{opt.replace('_', ' ')}: nothing for theme {args.theme!r} (have {', '.join(have)}); keeping the engine's own")
        return None
    return mix


def cmd_build(args):
    import library
    from ddrfs import khash
    ws, out = args.workspace, args.out
    if getattr(args, "library", None):
        library.LIBRARY_FILE = os.path.abspath(args.library)
    library.OPEN_ON = getattr(args, "open_on", None)
    if not P.clarity:
        for opt, val in (("--songcap", args.songcap is not None and P.id != "max2"),
                         ("--unlocks stock", args.unlocks == "stock"), ("--speed-menu", args.speed_menu),
                         ("--speeds", getattr(args, "speeds", None) is not None),
                         ("--filetable", args.filetable),
                         ("--loading-name", getattr(args, "loading_name", None) is not None)):
            if val:
                raise SystemExit(f"{opt} patches the EXTREME (Clarity) program; not available for {P.name}")
    sys.path.insert(0, os.path.join(REPO, "tools", "patch"))
    import filetable
    import artcd
    if args.songcap is not None:
        sys.path.insert(0, os.path.join(REPO, "tools", "patch"))
        if P.id == "max2":
            import max2_idcap as idcap                      # MAX2: 120..179 songs
        else:
            import idcap
        nid = idcap.songs_to_nid(args.songcap)
        try:
            idcap.Layout(nid)                               # fails early if it doesn't fit
        except ValueError as e:
            raise SystemExit(str(e))
        library.mdbmod.configure(args.songcap)
    manifest = json.load(open(os.path.join(ws, "manifest.json")))
    os.makedirs(out, exist_ok=True)
    imgs = {0: bytearray(open(os.path.join(ws, "base", P.onboard), "rb").read()),
            1: bytearray(open(os.path.join(ws, "base", P.card), "rb").read())}
    report = {"changed": [], "relocated": [], "added": [], "removed": []}

    # 0. remastered stock songs (workspace/remaster/; empty or missing = nothing changes)
    import remaster
    rp = remaster.plan(ws, {r.code for r in library.stock_mdb(ws).songs()}, None,
                       removed=set(library.load(ws)["remove"]), root=args.remaster)
    if rp.report:
        print("remaster:\n" + "\n".join(rp.report))
    if P.id != "extreme" and (rp.files or rp.movies or rp.audio):
        raise SystemExit(f"remaster: only EXTREME is supported so far (not {P.name})")
    re_files = {khash(path): data for path, data in rp.files.items()}
    re_files.update({khash(path): data for path, data in rp.movies.items() if not path.startswith("MOV/")})

    # 1. the file set: every flash file, with new stored bytes where something changed
    themed = {}
    if args.theme:
        import theme
        sys.path.insert(0, os.path.join(HERE, "mixes"))
        import themes
        theme_dir = themes.for_build(args.theme, ws, args.out)   # a mix id or mix theme: mapped onto this engine
        try:
            themed = theme.changes(ws, theme_dir)
        except theme.ThemeError as err:
            raise SystemExit(str(err))
    marv_width = None
    if getattr(args, "marvelous", False):
        sys.path.insert(0, os.path.join(REPO, "tools", "patch"))
        import marvelous
        if P.id not in marvelous.ENGINES:
            raise SystemExit(f"--marvelous: supported on {', '.join(marvelous.ENGINES)}, not {P.name}"
                             + (" (EXTREME has MARVELOUS already)" if P.id == "extreme" else ""))
        mpath, mdata, marv_width = marvelous.atlas(ws, P.id, themed.get(marvelous._gmob(ws)[0]))
        themed[mpath] = mdata
    files = {}
    for e in manifest["files"]:
        f = dict(e)
        f["stored"] = None
        if e["name"] != CHECKSUM_NAME:
            new = _changed_content(ws, e)
            if e["path"] in themed:
                if new is not None:
                    raise SystemExit(f"{e['path']}: edited both in the workspace and in the theme folder")
                new = themed[e["path"]]
            h = int(e["hash"], 16)
            if h in re_files:
                if new is not None:
                    raise SystemExit(f"{e['path']}: edited in files/ and remastered; keep only one")
                new = re_files.pop(h)
            if new is not None:
                if not e["editable"]:
                    raise SystemExit(f"{e['path']}: compression type 2 can't be written yet")
                f["stored"] = _store(new, e["flags"])
                report["changed"].append(e["path"])
        files[int(e["hash"], 16)] = f
    if re_files:
        raise SystemExit(f"remaster: {len(re_files)} target file(s) not found in the flash file set")
    ck_entry = next(e for e in manifest["files"] if e["name"] == CHECKSUM_NAME)
    if files[int(ck_entry["hash"], 16)]["stored"] is not None:
        raise SystemExit("boot/checksum.dat is generated by the build; don't edit it")

    # 2. the song library
    from ddrfs import FlashFS
    base_fs = FlashFS(os.path.join(ws, "base", P.onboard), os.path.join(ws, "base", P.card))
    p = library.plan(ws, base_fs.read("data/mp3/mp3_tab.bin"))
    if p.problems:
        raise SystemExit("library problems:\n  " + "\n  ".join(p.problems))
    fold = None
    if getattr(args, "folders", None):   # custom Select Music folders (tools/folders.py, docs/builder.md)
        fold = _custom_folders(args, ws, p, files, themed, imgs[0], report)
    # Older mixes' own movie clips for their imported songs (tools/mixes/mixmovies.py, docs/movies.md):
    # original clip names back in the charts, the files into MOV/, the names into the program
    mixmov = None
    if P.clarity and getattr(args, "mix_movies", "on") != "off":
        sys.path.insert(0, os.path.join(HERE, "mixes"))
        import mixmovies
        import movienames
        mixmov = mixmovies.plan(ws, library.load(ws), p.add_files, movienames.names(imgs[0]))
        if mixmov.notes:
            print("mix movies:\n  " + "\n  ".join(mixmov.notes))
        if not mixmov.names:
            mixmov = None
    for name, content in (("data/mdb/mdb.bin", p.mdb), ("data/mp3/mp3_tab.bin", p.mp3_tab)):
        if content is None:
            continue
        f = files[khash(name)]
        if f["stored"] is not None:
            raise SystemExit(f"{name} is generated from library.json; undo the manual edit")
        f["stored"] = _store(content, f["flags"])
        report["changed"].append(name)
    for name in p.remove_files:
        if files.pop(khash(name), None) is not None:
            report["removed"].append(name)
    # Courses from other mixes (tools/mixes/coursemerge.py, docs/courses.md)
    if getattr(args, "courses", "stock") not in (None, "stock"):
        if P.id != "extreme":
            raise SystemExit("--courses: only EXTREME's course file is supported")
        sys.path.insert(0, os.path.join(HERE, "mixes"))
        import coursemerge
        cname = "data/course/onimode.bin"
        lib_codes = {r.code for r in library.mdbmod.parse(p.mdb or base_fs.read("data/mdb/mdb.bin")).records}
        data, creport = coursemerge.onimode_for(base_fs.read(cname), args.courses, lib_codes)
        print("courses:\n  " + "\n  ".join(creport))
        if data is not None:
            f = files[khash(cname)]
            if f["stored"] is not None:
                raise SystemExit(f"{cname}: edited in the workspace and generated by --courses")
            f["stored"] = _store(data, f["flags"])
            report["changed"].append(cname)
    if getattr(args, "title_strips", None):           # Claude Design strips etc. (docs/builder.md)
        _title_strips(args, P, ws, files, p.add_files, report)
    if getattr(args, "banners", None):                # tools/banners.py (docs/builder.md)
        _banners(args, P, ws, files, p.add_files, report)
    for name, (data, flags, dev) in p.add_files.items():
        h = khash(name)
        if h in files:
            raise SystemExit(f"{name}: hash {h:08x} collides with an existing file")
        files[h] = {"hash": f"{h:08x}", "name": name, "path": name, "device": dev, "sector": None,
                    "flags": flags, "size": 0, "stored": _store(data, flags)}
        report["added"].append(name)
    # Song backgrounds on the CD (tools/patch/artcd.py, docs/art-from-cd.md): the chosen songs'
    # data/mdb/<code>/<code>_bk.cmt leave flash and go to /MOV/<CODE>_BK.CMT as decoded TIMs.
    cd_art = {}
    if args.art_cd == "auto":
        args.art_cd = library.art_cd_auto(ws)
    if args.art_cd != "off":
        if not P.clarity:
            raise SystemExit("--art-cd: only EXTREME's program has the CD art patch")
        added = {n.split("/")[2] for n in p.add_files if n.startswith("data/mdb/")}
        for h, f in list(files.items()):
            n = f.get("path") or f.get("name") or ""
            if not (n.startswith("data/mdb/") and n.endswith("_bk.cmt")):
                continue
            if args.art_cd == "added" and n.split("/")[2] not in added:
                continue
            data = p.add_files[n][0] if n in p.add_files else base_fs.read(n)
            cd_art[artcd.cd_name(n)] = data
            del files[h]
        report["changed"].append(f"art: {len(cd_art)} song backgrounds moved from flash to "
                                 f"{P.movie_dir}/ ({sum(map(len, cd_art.values())) // 1024} KB on the CD)")
    # EXTREME's program reads 2,047 entries; tools/patch/filetable.py raises that to 3,071
    # (applied automatically for EXTREME when the library needs it, or with --filetable).
    # MAX2, MAX, 5thMIX and 4thMIX PLUS keep only 1,024 entries in RAM (P.file_table); files past
    # that aren't found and the reader runs through RAM. MAX2's --songcap (max2_idcap) raises it to 2,048.
    big_table = P.clarity and (args.filetable or len(files) >= 0x800)
    if args.filetable and not P.clarity:
        raise SystemExit("--filetable: the file-table patch exists only for EXTREME")
    limit = (filetable.MAX_FILES if big_table else 0x7FF) if P.clarity else P.file_table
    if P.id == "max2" and args.songcap is not None:
        import max2_idcap
        limit = max2_idcap.FTAB_MAX
    if len(files) > limit:
        raise SystemExit(f"{len(files)} flash files; {P.name}'s file table holds {limit}"
                         + (" even with the file-table patch" if big_table else
                            "" if P.clarity or limit > P.file_table else
                            f" (its program keeps only that many entries in RAM; stock uses "
                            f"{len(manifest['files']):,}" + ("; --songcap raises it to 2,048" if P.id == "max2" else "")
                            + ")")
                         + ". Remove songs or add fewer (docs/file-table.md)")

    # 2b. announcer from another mix (tools/announcer.py): the SPU bank sits on the PC card outside the
    # file table, so it is written before the layout and its sectors are kept from new files
    bank_used = set()
    voice_mix = _sound_mix(args, "announcer")
    if voice_mix and voice_mix != P.id:
        import announcer
        sys.path.insert(0, os.path.join(HERE, "disc"))
        sys.path.insert(0, os.path.join(HERE, "..", "lib", "k573tools", "k573"))   # the shared k573 library (git submodule)
        import spubank
        clips, lines = announcer.plan(P.id, voice_mix, card=os.path.join(ws, "base", P.card))
        print("\n".join(lines))
        try:
            start, end = spubank.write(imgs[1], P.id, clips)
        except ValueError as e:
            raise SystemExit(f"announcer: {e}")
        bank_used = set(range(start // SECTOR, (end + SECTOR - 1) // SECTOR))
        report["changed"].append(f"announcer from {voice_mix}: {lines[0].split(': ', 1)[1]}")
        report["announcer"] = {"mix": voice_mix, "lines": lines, "bank": [start, end]}

    # 3. layout: unchanged files stay put; changed/new files go in place if they fit, else to free space
    pages = lambda n: (n + SECTOR - 1) // SECTOR
    used = {0: set(), 1: set(bank_used)}
    for e in manifest["files"]:
        h = int(e["hash"], 16)
        f = files.get(h)
        if f is None or f["stored"] is not None:      # removed or rewritten: wipe the old copy
            img = imgs[e["device"]]
            img[e["sector"] * SECTOR:(e["sector"] + pages(e["size"])) * SECTOR] = b"\xff" * (pages(e["size"]) * SECTOR)
        else:
            used[e["device"]].update(range(e["sector"], e["sector"] + pages(e["size"])))
    for h, f in sorted(files.items(), key=lambda kv: -len(kv[1]["stored"] or b"")):
        if f["stored"] is None:
            continue
        dev, img, n = f["device"], imgs[f["device"]], pages(len(f["stored"]))
        sec = f["sector"]
        if sec is None or f["path"] in os.environ.get("DDRS_FORCE_RELOCATE", "").split(",") or \
                _crosses_window(sec, n) or \
                any(s in used[dev] for s in range(sec, sec + n)) or \
                (sec + n) * SECTOR > len(img) or (dev == 0 and sec + n > ONBOARD_RESERVED_FROM) or \
                (dev == 1 and (sec + n) * SECTOR > (int(os.environ.get("DDRS_CARD_LIMIT", "0"), 0) or len(img))):
            lo = ONBOARD_RESERVED_BELOW if dev == 0 else 0
            hi = ONBOARD_RESERVED_FROM if dev == 0 else \
                min(len(img), int(os.environ.get("DDRS_CARD_LIMIT", "0"), 0) or len(img)) // SECTOR
            new_sec = _allocate(_free_runs(img, used[dev], lo, hi), n)
            if new_sec is None and dev == 0:
                # onboard full (e.g. a mapped theme's textures compress worse than stock): every
                # file-table entry names its device, so the file can live on the PC card instead
                dev, img = 1, imgs[1]
                hi = min(len(img), int(os.environ.get("DDRS_CARD_LIMIT", "0"), 0) or len(img)) // SECTOR
                new_sec = _allocate(_free_runs(img, used[1], 0, hi), n)
                if new_sec is not None:
                    report.setdefault("to_card", []).append(f["path"])
                    f["device"] = 1
            if new_sec is None:
                raise SystemExit(f"{f['path']}: no room for {len(f['stored'])} bytes on the "
                                 f"{'onboard flash' if dev == 0 else 'PC card'}")
            if sec is not None:
                report["relocated"].append({"path": f["path"], "from": sec, "to": new_sec})
            sec = new_sec
        used[dev].update(range(sec, sec + n))
        img[sec * SECTOR:sec * SECTOR + len(f["stored"])] = f["stored"]
        f["sector"], f["size"] = sec, len(f["stored"])

    report["flash"] = flash_report(files, imgs, used, p.add_files)

    # 4. the file table, sorted by hash, ended by an all-zero entry
    table = b"".join(struct.pack("<IHHII", h, f["sector"], f["device"], f["flags"], f["size"])
                     for h, f in sorted(files.items()))
    old_end = TABLE_START + 16 * (len(manifest["files"]) + 1)
    assert TABLE_START + len(table) + 16 <= filetable.TABLE_LIMIT
    imgs[0][TABLE_START:TABLE_START + len(table) + 16] = table + b"\0" * 16
    if TABLE_START + len(table) + 16 < old_end:
        imgs[0][TABLE_START + len(table) + 16:old_end] = b"\0" * (old_end - TABLE_START - len(table) - 16)

    # 5. program patch, checksums
    if p.patch_suns:
        library.patch_program(imgs[0])
        report["changed"].append("program: Clarity's record-141 write disabled")
    if P.clarity:
        # stock EXTREME PRO crashes on LAMP CHECK / DIP SWITCH CHECK; put 8G's routines back
        sys.path.insert(0, os.path.join(REPO, "tools", "patch"))
        import testmenu
        n = testmenu.apply(imgs[0], Iso(manifest["iso"]).read_file("IN/8G"))
        if n:
            report["changed"].append(f"program: LAMP CHECK and DIP SWITCH CHECK restored from the 8G program "
                                     f"(testmenu {n} words)")
    if p.demo_codes:
        library.patch_demo(imgs[0], p.demo_codes, p.demo_table, p.demo_count)
        report["changed"].append("program: attract demo songs " + ", ".join(f"{a} -> {b}" for a, b in p.demo_codes.items()))
    if args.unlocks == "stock":
        library.patch_unlocks(imgs[0])
        report["changed"].append("program: Clarity's unlock-all disabled (Extreme's unlock progression)")
    if big_table:
        n = filetable.apply(imgs[0])
        report["changed"].append(f"program: big-library patch, file table raised to {filetable.MAX_FILES} "
                                 f"entries ({len(files)} used; filetable {n} words)")
    if args.songcap is not None and P.id == "max2":
        n = idcap.apply(imgs[0], nid)
        report["changed"].append(f"program: song cap {idcap.nid_to_songs(nid)} (max2_idcap {n} words)")
    elif args.songcap is not None:
        n, m = idcap.apply(imgs[0], nid)
        report["changed"].append(f"program: song cap {idcap.nid_to_songs(nid)} (idcap {n} words, mp3 table {m})")
    if cd_art:
        n = artcd.apply(imgs[0])
        report["changed"].append(f"program: song art from the CD when not in flash (artcd {n} words)")
    if mixmov:
        try:
            full = movienames.apply(imgs[0], mixmov.names)
        except ValueError as e:
            raise SystemExit(str(e))
        report["changed"].append(f"program: {len(full)} movie clip names, {len(mixmov.names)} from older mixes "
                                 f"for {len(mixmov.songs)} imported songs (tools/patch/movienames.py)")
        report["mix_movies"] = {"names": mixmov.names, "songs": mixmov.songs, "notes": mixmov.notes}
    if args.speed_menu:
        sys.path.insert(0, os.path.join(REPO, "tools", "patch"))
        import speed
        speed.apply(imgs[0])
        report["changed"].append("program: Select Option speed x0.25 (TRICK course's code 0; tools/patch/speed.py)")
    if getattr(args, "speeds", None) is not None:
        if args.speed_menu:
            raise SystemExit("--speeds and --speed-menu both rewrite the speed row; use --speeds x0.25,... instead")
        sys.path.insert(0, os.path.join(REPO, "tools", "patch"))
        import speedset
        try:
            names = speedset.apply(imgs[0], args.speeds)
        except ValueError as e:
            raise SystemExit(str(e))
        report["changed"].append(f"program: Select Option speeds {' '.join(names)} (tools/patch/speedset.py)")
    if marv_width is not None:
        mix = marvelous.apply(imgs[0], marv_width)
        report["changed"].append(f"program: MARVELOUS judgment display ({mix}; tools/patch/marvelous.py)")
    sort = args.default_sort
    if sort == "auto":
        lib0 = library.load(ws)
        sort = "version" if P.clarity and (lib0["add"] or lib0["remove"] or fold) else "new"
    if sort != "new":
        if not P.clarity:
            raise SystemExit(f"--default-sort patches the EXTREME (Clarity) program; not available for {P.name}")
        import sortdefault
        sortdefault.apply(imgs[0], sort)
        report["changed"].append(f"program: Select Music opens in the {sort} sort (tools/patch/sortdefault.py)")
    name = args.default_name
    if name is not None and name.lower() == "stock":   # keep the game's own (DDR), even for a changed library
        name = False
    if name is None:
        lib_now = library.load(ws)
        if lib_now["add"] or lib_now["remove"]:
            name = "OMNI"                                   # changed libraries get OMNI, stock stays DDR
    if name:
        sys.path.insert(0, os.path.join(REPO, "tools", "patch"))
        import defname
        if defname.find(imgs[0]) >= 0:
            defname.apply(imgs[0], name)
            report["changed"].append(f"program: default score name {defname.normalise(name).decode().rstrip()!r} "
                                     "(tools/patch/defname.py)")
        elif args.default_name is not None and name:
            raise SystemExit(f"--default-name: {P.name} keeps its default name elsewhere (tools/patch/defname.py)")
    memcard = getattr(args, "memcard", "auto") or "auto"
    if memcard == "auto":
        lib_mc = library.load(ws)
        memcard = "off" if (lib_mc["add"] or lib_mc["remove"]) else "stock"
    if memcard == "off":
        sys.path.insert(0, os.path.join(REPO, "tools", "patch"))
        import nocard
        engine = nocard.apply(imgs[0], P.id)
        report["changed"].append(f"program: memory cards and edit flash card forced off ({engine}; "
                                 "tools/patch/nocard.py)")
    if P.clarity:
        sys.path.insert(0, os.path.join(REPO, "tools", "patch"))
        import fastlookup
        if fastlookup.apply(imgs[0]):
            report["changed"].append("program: boot-time audio lookup made linear, shorter white screen "
                                     "after BOOT CHECK (tools/patch/fastlookup.py)")
        import wheelsort
        if wheelsort.apply(imgs[0]):
            report["changed"].append("program: ABC and version sorts in title order (record +0x1a rank; "
                                     "tools/patch/wheelsort.py)")
        if fold:
            import folderwheel
            folderwheel.apply(imgs[0], fold.entries)
            report["changed"].append(f"program: {len(fold.entries)} Select Music folders from --folders "
                                     "(tools/patch/folderwheel.py)")
        lname = args.loading_name
        if lname is None:
            lib_ln = library.load(ws)
            lname = "OMNI" if (lib_ln["add"] or lib_ln["remove"]) else "stock"   # like --default-name
        if lname.lower() != "stock":
            import loadname
            shown = loadname.apply(imgs[0], lname)
            report["changed"].append(f"program: loading screen reads {shown} instead of EXTREME PRO "
                                     "(tools/patch/loadname.py)")
        cov = os.path.join(args.out, "theme-mapped", "coverage.json")
        theme_mix = None
        if args.theme and os.path.exists(cov):
            cj = json.load(open(cov))
            theme_mix = cj.get("layout") or cj.get("mix")
        if theme_mix:
            import opttint
            if opttint.apply(imgs[0], theme_mix):
                report["changed"].append(f"program: Select Option row labels tinted like {theme_mix}'s "
                                         "(tools/patch/opttint.py)")
    ck_off = ck_entry["sector"] * SECTOR
    old_ck = bytes(imgs[0][ck_off:ck_off + ck_entry["size"]])
    table_end = TABLE_START + len(table) + 16
    comp = filetable.COMP_MOVED if table_end > checksum.BLOCK127_COMP.start else checksum.BLOCK127_COMP
    checksum.regenerate(imgs[0], bytes(imgs[1]), old_ck, ck_off, comp)

    # 6. verify: every file in the new table decodes to what we meant to store
    fs = FlashFS(bytes(imgs[0]), bytes(imgs[1]))
    for name, (data, flags, dev) in p.add_files.items():
        if artcd.cd_name(name) in cd_art and name.endswith("_bk.cmt"):
            continue
        if fs.read(name) != data:
            raise SystemExit(f"verify failed: {name} doesn't read back")
    for name, content in (("data/mdb/mdb.bin", p.mdb), ("data/mp3/mp3_tab.bin", p.mp3_tab)):
        if content is not None and fs.read(name) != content:
            raise SystemExit(f"verify failed: {name} doesn't read back")

    open(os.path.join(out, P.onboard), "wb").write(imgs[0])
    open(os.path.join(out, P.card), "wb").write(imgs[1])
    iso_out = os.path.join(out, "ddrshine.iso")
    shutil.copyfile(manifest["iso"], iso_out)
    iso = Iso(iso_out)
    iso.replace(f"IN/{P.onboard}", bytes(imgs[0]))
    iso.replace(f"IN/{P.card}", bytes(imgs[1]))
    removed_codes = set(library.load(ws)["remove"])
    for a in manifest.get("audio", []):
        if a["path"].startswith("songs/") and a["path"].split("/")[1] in removed_codes:
            continue
        new = changed_audio(ws, a)
        if a["path"] in rp.audio:
            if new is not None:
                raise SystemExit(f"audio/{a['path']}: replaced in audio/ and remastered; keep only one")
            new = rp.audio[a["path"]]
        if new is None:
            continue
        enc = k573mp3.encrypt(new, *k573mp3.keys_from_entry(bytes.fromhex(a["key"])))
        iso.replace(f"{P.audio_dir}/{a['dat']}.DAT", enc)
        report["changed"].append("audio/" + a["path"])
    for name, clip in rp.movies.items():
        if not name.startswith("MOV/"):
            continue
        try:
            iso.find(name)
        except Exception:
            raise SystemExit(f"remaster: {name} isn't on the disc")
        if name in p.movies:
            raise SystemExit(f"remaster: {name} is also used by an imported song's video")
        iso.replace(name, clip)
        report["changed"].append(name)
    for name, clip in p.movies.items():
        iso.replace(f"{P.movie_dir}/{name}", clip)
        report["changed"].append(f"{P.movie_dir}/{name}")
    if p.add_dats:
        iso9660.add_files(iso, P.audio_dir, {n: k573mp3.encrypt(d, *keys) for n, (d, keys) in p.add_dats.items()})
        report["added"] += [f"{P.audio_dir}/{n}" for n in p.add_dats]
    if cd_art:
        iso9660.add_files(iso, P.movie_dir, cd_art)
    if mixmov:
        iso9660.add_files(iso, P.movie_dir, mixmov.clips)
        report["added"] += [f"{P.movie_dir}/{n}" for n in mixmov.clips]
    # CD directories: the stock program reads only 12 sectors of each one, so a bigger directory
    # needs the big-library patch, which reads 32 (tools/patch/filetable.py, docs/file-table.md)
    # (EXTREME's reader only; other mixes have their own disc and program)
    big_dirs = {d: s for d, _, s in iso9660.directories(iso) if s > filetable.STOCK_DIR_BYTES} if P.clarity else {}
    if big_dirs:
        over = {d: s for d, s in big_dirs.items() if s > filetable.DIR_BYTES}
        if over:
            iso.close()
            raise SystemExit(f"CD directories over {filetable.DIR_SECTORS} sectors even with the patch: {over}")
        if filetable.state(imgs[0]) != "patched":
            n = filetable.apply(imgs[0])
            report["changed"].append(f"program: big-library patch for CD directories {sorted(big_dirs)} "
                                     f"(filetable {n} words)")
            checksum.regenerate(imgs[0], bytes(imgs[1]), bytes(imgs[0][ck_off:ck_off + ck_entry["size"]]),
                                ck_off, comp)
            open(os.path.join(out, P.onboard), "wb").write(imgs[0])
            iso.replace(f"IN/{P.onboard}", bytes(imgs[0]))
    if P.clarity and filetable.state(imgs[0]) == "patched":
        pad = iso9660.pad_for_directory_reads(iso, filetable.DIR_SECTORS)
        if pad:
            report["changed"].append(f"disc: {pad} padding sectors so 32-sector directory reads stay on the disc")
    # the I/O board's preload cache (FUN_800b02a0): every preview must still fit
    tab = p.mp3_tab if p.mp3_tab is not None else base_fs.read("data/mp3/mp3_tab.bin")
    ents = library.parse_mp3_tab(tab)

    def preload_sizes():
        sized = []
        for e in ents:
            try:
                r = iso.find(f"{P.audio_dir}/{library._mp3_name(e)}.DAT")
            except FileNotFoundError:          # one stock entry has no file on the disc
                continue
            sized.append((e[14] if e[14] < 0x80 else -1, r[2]))
        return sized

    # menu music from another mix (tools/menumusic.py): last, so it can spend what the cache has left
    menu_mix = _sound_mix(args, "menu_music")
    if menu_mix and menu_mix.split(":")[0] != P.id:
        import menumusic
        lv, free, _, pr = remaster.preload_check(preload_sizes())
        spare = max(0, free - menumusic.MARGIN) if pr and lv == max(pr) else 0
        menu, lines = menumusic.plan(ws, menu_mix, extra=spare)
        print("menu music:\n  " + "\n  ".join(lines))
        by_path = {a["path"]: a for a in manifest.get("audio", [])}
        for path, data in menu.items():
            a = by_path[path]
            if changed_audio(ws, a) is not None or path in rp.audio:
                iso.close()
                raise SystemExit(f"audio/{path}: replaced in audio/ (or remastered) and by --menu-music; keep one")
            iso.replace(f"{P.audio_dir}/{a['dat']}.DAT",
                        k573mp3.encrypt(data, *k573mp3.keys_from_entry(bytes.fromhex(a["key"]))))
        report["changed"].append(f"menu music from {menu_mix}: {len(menu)} tracks")
        report["menu_music"] = {"mix": menu_mix, "tracks": lines}
    sized = preload_sizes()
    level, left, budget, prios = remaster.preload_check(sized)
    report["preload"] = {"levels_loaded": level, "levels": prios, "free_bytes": left, "budget": budget}
    if prios and level < max(prios) and P.id != "extreme":
        # The budget was measured on EXTREME. Older mixes' stock discs can exceed it (5thMIX's
        # previews already do), so only a build that preloads less than its own stock disc is refused.
        stock_iso = Iso(manifest["iso"])
        stock_sized = []
        for e in library.parse_mp3_tab(base_fs.read("data/mp3/mp3_tab.bin")):
            try:
                stock_sized.append((e[14] if e[14] < 0x80 else -1,
                                    stock_iso.find(f"{P.audio_dir}/{library._mp3_name(e)}.DAT")[2]))
            except FileNotFoundError:
                continue
        stock_iso.close()
        stock_level = remaster.preload_check(stock_sized)[0]
        report["preload"]["stock_levels_loaded"] = stock_level
        if level >= stock_level:
            prios = [x for x in prios if x <= level]      # as stock: nothing to refuse
    if prios and level < max(prios):
        msg = (f"preload: only priority levels up to {level} fit the I/O board cache ({budget} bytes after the "
               f"largest track); the previews would stream from disc instead of preloading. Use smaller "
               f"previews or full tracks (remaster settings full_bitrate / preview_bitrate)")
        if not getattr(args, "allow_streamed_previews", False):
            iso.close()
            raise SystemExit(msg)
        print("warning: " + msg)
    iso.close()
    if not args.no_chd:
        chd = os.path.join(out, "ddrshine.chd")
        if os.path.exists(chd):
            os.remove(chd)
        subprocess.run([os.path.join(MAME_DIR, "chdman.exe"), "createcd", "-i", iso_out, "-o", chd],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if P.id != "extreme":
        report["mix"] = P.id
    # where checksum.dat sits, so a saved build can be resealed after its CD folders are renamed
    report["seal"] = {"ck_off": ck_off, "ck_size": ck_entry["size"], "comp": [comp.start, comp.stop]}
    import builds
    report["recipe"] = {"workspace": os.path.abspath(ws), "iso": os.path.abspath(manifest["iso"]),
                        "library": os.path.abspath(library.LIBRARY_FILE or os.path.join(ws, "library.json")),
                        "options": {k: getattr(args, k, None) for k in builds.RECIPE_OPTS}}
    json.dump(report, open(os.path.join(out, "build-report.json"), "w"), indent=1)
    print(f"built {out}: {len(report['changed'])} changed, {len(report['added'])} added, "
          f"{len(report['removed'])} removed, {len(report['relocated'])} relocated; checksums regenerated")
    fl = report["flash"]
    print(f"flash free: onboard {fl['free']['onboard'] / 1024:,.0f} KB, PC card {fl['free']['card'] / 1024:,.0f} KB"
          + (f"; {fl['added_songs']} added songs cost {fl['per_song_avg']['total'] / 1024:,.1f} KB each on average ("
             + ", ".join(f"{k} {v / 1024:.1f}" for k, v in fl['per_song_avg'].items() if k != "total") + " KB)"
             if fl["added_songs"] else ""))
    for line in p.summary:
        print("  " + line)
    if getattr(args, "save", None):
        import builds
        r = builds.save(args.save, out, title=args.title)
        print(f"saved build {args.save!r} ({r['title']}): {builds._path(args.save)}; "
              f"{r['own_cd_bytes'] / 1e6:,.1f} MB of its own CD files")


# ---------------------------------------------------------------- saved builds and discs

def cmd_builds(args):
    import builds
    if args.action == "list":
        rows = builds.list_builds()
        if args.json:
            print(json.dumps(rows, indent=1))
            return
        for r in rows:
            print(f"{r['name']:24} {r['engine']:8} {r['title']:28} +{r['added_songs']}/-{r['removed_songs']} songs  "
                  f"{r['size'] / 1e6:,.0f} MB  {r['saved']}")
        if not rows:
            print("no saved builds (build --save NAME)")
    elif args.action == "save":
        if not args.out:
            raise SystemExit("builds save NAME --out BUILD_FOLDER [--title TITLE]")
        r = builds.save(args.name, args.out, title=args.title)
        print(f"saved build {args.name!r} ({r['title']}): {builds._path(args.name)}; "
              f"{r['own_cd_bytes'] / 1e6:,.1f} MB of its own CD files")
    elif args.action == "show":
        print(json.dumps(builds.load(args.name), indent=1))
    elif args.action == "remove":
        builds.remove(args.name)
        print(f"removed {args.name}")
    elif args.action == "title":
        builds.set_title(args.name, args.title)
        print(f"{args.name}: menu title {args.title!r}")
    elif args.action == "banner" and args.out:   # a preview of the banner the disc would show
        e = builds.menu_entries([f"build:{args.name}"], [(builds.load(args.name).get("title") or args.name, 0, 0)])[0]
        e["banner"].convert("RGB").save(args.out)
        print(args.out)
    elif args.action == "banner":
        p = builds.set_banner(args.name, None if args.title in (None, "none") else args.title)
        print(f"{args.name}: menu banner " + (p or "from its title screen"))
    elif args.action == "rebuild":
        out = args.out or os.path.join(SOURCE, "build-rebuild")
        argv = builds.rebuild_argv(args.name, out)
        print("python tools/ddrshine.py " + " ".join(argv))
        subprocess.run([sys.executable, os.path.abspath(__file__)] + argv, check=True)


def cmd_disc(args):
    import builds
    items = [f"build:{b}" for b in (args.build or [])]
    if args.order:
        items = args.order
    else:
        items += [f"stock:{s}" for s in (args.stock or [])]
        items += [f"disc:{d}" for d in (args.disc or [])]
    last = [0]

    def progress(done, total):
        pct = int(100 * done / max(total, 1))
        if pct >= last[0] + 5:
            last[0] = pct
            print(f"progress {pct}%", flush=True)
    r = builds.make_disc(items, args.out, chd=not args.no_chd, mame_dir=MAME_DIR, progress=progress,
                         menu_style="text" if args.text_menu else "graphical", video=args.video,
                         verify=not args.no_verify)
    print("menu:")
    for i, m in enumerate(r["menu"]):
        print(f"  {i:2} {m['title']:28} {m['onboard']} {m['card'] or '-'}")
    for n in r["notes"]:
        print("  " + n)
    print(f"wrote {r['iso']} ({r['bytes'] / 1e9:.2f} GB)" + (f" and {r['chd']}" if r.get("chd") else ""))


# ---------------------------------------------------------------- test
# wall-clock limit per MAME run; a busy machine (several emulators at once) runs well under real time
MAME_TIMEOUT = int(os.environ.get("DDRS_MAME_TIMEOUT", "3600"))


def cmd_test(args):
    out = os.path.abspath(args.out)
    chd = os.path.abspath(args.chd) if args.chd else os.path.join(out, "ddrshine.chd")
    os.makedirs(out, exist_ok=True)
    mame = os.path.join(MAME_DIR, "ksys573.exe")
    lua = os.path.join(REPO, "tools", "mame", "lua")
    nv = os.path.join(out, "nvram")
    snaps = os.path.join(out, "snap")
    shutil.rmtree(nv, ignore_errors=True)
    shutil.rmtree(snaps, ignore_errors=True)
    common = [mame, "ddrshine", "-cdrom", chd, "-nvram_directory", nv, "-snapshot_directory", snaps,
              "-video", "none", "-nothrottle", "-sound", "none", "-skip_gameinfo"]
    env = dict(os.environ)
    print(f"installing {P.name} from the build...")
    presses = P.menu_presses
    if getattr(args, "entry", None) is not None:
        # a disc from `disc`: its .json next to the image lists the installer menu
        meta = os.path.splitext(chd)[0] + ".json"
        if not os.path.exists(meta):
            raise SystemExit(f"--entry needs {meta} (written by the disc command)")
        import installer
        disc_meta = json.load(open(meta))
        presses = installer.disc_presses(disc_meta, args.entry)
        if disc_meta.get("menu_style", "text") == "graphical":
            env["DDRS_CONFIRM"] = "1"
    env.update(DDRS_STOP="900", DDRS_MIX_PRESSES=str(presses))
    import footage   # DDRS_RECORD=install,play records those passes (tools/footage.py)
    inst = os.path.join(lua, "install.lua")
    if footage.wants("install"):
        inst = footage.record_env(env, inst, snaps, "install")
    subprocess.run(common + (footage.MAME_ARGS if footage.wants("install") else [])
                   + ["-snapname", "inst_%i", "-autoboot_script", inst],
                   cwd=MAME_DIR, env=env, check=True, capture_output=True, timeout=MAME_TIMEOUT)
    if footage.wants("install"):
        footage.encode(snaps, "install", os.path.join(out, "footage"))
    for k in ("DDRS_RECORD_SCRIPT", "DDRS_RECORD_NAME", "DDRS_RECORD_LOG"):
        env.pop(k, None)
    print("power cycling (DIP 4 on, test held)...")
    env.update(DDRS_TEST_HOLD="8", DDRS_STOP=str(args.seconds), DDRS_SHOT_EVERY=os.environ.get("DDRS_SHOT_EVERY", "15"))
    script = os.path.abspath(args.script) if args.script else os.path.join(lua, "play.lua")
    env.setdefault("DDRS_OUT", os.path.join(out, "script_out.txt"))   # log for themeshots/roulette/versionwheel
    extra = ["-wavwrite", os.path.join(out, "play.wav")] if args.wav else []
    extra += os.environ.get("DDRS_MAME_ARGS", "").split()   # e.g. "-debug -debugger none" for Lua watchpoints
    if args.song or getattr(args, "song_id", None):
        import mdb as mdbmod
        from ddrfs import FlashFS
        m = mdbmod.parse(FlashFS(os.path.join(out, P.onboard), os.path.join(out, P.card)).read("data/mdb/mdb.bin"))
        if args.song:
            rec = m.find(args.song)
        else:
            rec = next((r for r in m.songs() if r.id == args.song_id), None)
        if rec is None:
            raise SystemExit(f"{args.song or args.song_id} isn't in this build")
        env.update(DDRS_TARGET_ID=str(rec.id))
        script = os.path.join(lua, "navigate.lua") if not args.script else script
        for k, v in P.nav.items():
            env.setdefault(k, v)
    if footage.wants("play"):
        script = footage.record_env(env, script, snaps, "play")
        extra += footage.MAME_ARGS
    r = subprocess.run(common + extra + ["-snapname", "play_%i", "-autoboot_script", script],
                       cwd=MAME_DIR, env=env, check=True, capture_output=True, timeout=MAME_TIMEOUT, text=True)
    open(os.path.join(out, "mame_play.log"), "w").write(r.stdout + r.stderr)
    if footage.wants("play"):
        print("footage:", footage.encode(snaps, "play", os.path.join(out, "footage")))
    from PIL import Image
    shots = sorted(f for f in os.listdir(snaps) if f.startswith("play_") and f.endswith(".png"))
    ims = [Image.open(os.path.join(snaps, f)).convert("RGB") for f in shots]
    w, h = ims[0].size
    cols = 4
    sheet = Image.new("RGB", (w * cols, h * ((len(ims) + cols - 1) // cols)))
    for i, im in enumerate(ims):
        sheet.paste(im.resize((w, h)), ((i % cols) * w, (i // cols) * h))
    sheet.save(os.path.join(out, "boot_sheet.png"))
    print("screenshots:", os.path.join(out, "boot_sheet.png"))


# ---------------------------------------------------------------- library
def cmd_library(args):
    import library
    ws = args.workspace
    if args.action == "list":
        lib = library.load(ws)
        m = library.stock_mdb(ws)
        stock = [r for r in m.songs() if r.code not in lib["remove"]]
        extra = [r for r in stock if r.id in library.mdbmod.EXTRA_IDS]
        stock = [r for r in stock if r.id not in library.mdbmod.EXTRA_IDS]
        print(f"{len(stock)} stock songs kept, {len(lib['remove'])} removed, {len(lib['add'])} added "
              f"({len(stock) + len(lib['add'])} songs; the game allows {library.mdbmod.MAX_SONG_ID})"
              + (f"; plus {len(extra)} Nonstop/Oni-only records" if extra else ""))
        for code in lib["remove"]:
            r = m.find(code)
            print(f"  - {code:6} {r.title if r else ''}")
        for a in lib["add"]:
            meta_p = os.path.join(library.song_dir(ws, a["code"]), "built", "import.json")
            meta = json.load(open(meta_p, encoding="utf-8")) if os.path.exists(meta_p) else {}
            print(f"  + {a['code']:6} {meta.get('title', '?')} / {meta.get('artist', '?')}  "
                  f"check {meta.get('check', '?')}, {len(meta.get('warnings', []))} warnings")
        if args.all:
            for r in stock:
                print(f"    {r.code:6} {r.title}")
    elif args.action == "add":
        for src in args.items:
            meta = library.import_song(ws, src, code=args.code, template=args.template)
            print(f"added {meta['code']}: {meta['title']} / {meta['artist']}  check {meta['check']}")
            for w in meta["warnings"]:
                print("   warning:", w)
    elif args.action == "remove":
        for code in args.items:
            library.remove_song(ws, code)
            print("removed", code)
    elif args.action == "keep":
        for code in args.items:
            library.keep_song(ws, code)
            print("kept", code)
    elif args.action == "refresh":
        for code in args.items:
            meta = library.refresh(ws, code)
            print(f"re-imported {code}: check {meta['check']}")
    elif args.action == "add-mix":
        sys.path.insert(0, os.path.join(HERE, "mixes"))
        import mix_import
        import songs
        mix_import.ART_CD = library.art_cd_auto(ws, adding=True) if args.art_cd == "auto" else args.art_cd
        roots = args.items or songs.roots()  # no roots given: every known export folder
        rep = mix_import.add_mix(ws, roots, mixes=args.from_mix, prefer=args.prefer,
                                 include_stock=args.include_stock, dry_run=args.dry_run, limit=args.limit,
                                 codes=args.only, exclude=args.exclude_from_mix,
                                 max_songs=args.max_songs if args.max_songs is not None else 505)
        n_add = sum(1 for x in rep["decisions"] if x["action"].startswith("add"))
        print(f"{rep['exports']} exported versions, {rep['songs']} distinct songs, {n_add} to add, "
              f"{len(rep['left_out'])} left out by the limits"
              + (" (dry run)" if args.dry_run else f", {len(rep['added'])} imported")
              + f"; report: {os.path.join(ws, 'mix-import-report.txt')}")
    elif args.action == "select":
        sys.path.insert(0, os.path.join(HERE, "mixes"))
        import mix_import
        import picks
        if args.art_cd != "auto":
            mix_import.ART_CD = args.art_cd
        if args.save_picks is not None:
            picks.save_picks(ws, args.save_picks or None)
        else:
            picks.select(ws, args.picks, prefer=args.prefer, dry_run=args.dry_run, max_songs=args.max_songs)
    elif args.action == "restore":
        if args.from_list:
            sys.path.insert(0, os.path.join(HERE, "mixes"))
            import version
            version.restore_from(ws, args.from_list, prefer=args.prefer, dry_run=args.dry_run,
                                 max_songs=args.max_songs)
        else:
            library.restore(ws)
            print("library restored to the stock song list")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    x = sub.add_parser("extract")
    x.add_argument("--iso")
    x.add_argument("--workspace")
    x.add_argument("--force", action="store_true")
    b = sub.add_parser("build")
    b.add_argument("--workspace")
    b.add_argument("--out")
    b.add_argument("--no-chd", action="store_true")
    b.add_argument("--theme", help="a mix id (extreme, max2, max, 5th, 4thplus, euromix2, megamix, extremeplus, ...: its UI theme mapped onto "
                                    "this engine, tools/mixes/themes.py), a mix theme folder, or an engine theme folder "
                                    "from tools/theme.py export whose edited PNGs replace UI textures")
    b.add_argument("--remaster", help="remaster folder (default: <workspace>/remaster)")
    b.add_argument("--title-strips", metavar="DIR|theme",
                   help="title strips (192x32 PNG per song code, any colours; reduced to 16) for every song "
                        "that has one, stock or imported. 'theme': Source/wheelart/generated/<--theme>/title_strip")
    b.add_argument("--banners", metavar="DIR|generated",
                   help="song banners (DIR/banner/<code>.png 256x80, DIR/banner_small/<code>.png 128x40) for every "
                        "song that has one. 'generated': Source/wheelart/generated/banners (tools/banners.py)")
    b.add_argument("--menu-music", metavar="MIX",
                   help="menu music (title, Select Music, results, name entry, ...) from another mix: extreme, max2, "
                        "max, 5th, 4thplus, or 'theme' for the --theme mix's; MIX:sele,staf,... swaps only those tracks. Fits the I/O board's preload cache; "
                        "tracks the mix lacks keep the engine's own (tools/menumusic.py, docs/sound.md)")
    b.add_argument("--announcer", metavar="MIX",
                   help="announcer voice from another mix: max2, max, extreme, or 'theme' for the --theme mix's. Matched "
                        "slot by slot by role (tools/mixes/announcer_roles.json); effects stay (tools/announcer.py, docs/sound.md)")
    b.add_argument("--allow-streamed-previews", action="store_true",
                   help="build even if the previews no longer fit the preload cache (for measurements)")
    b.add_argument("--unlocks", choices=("all", "stock"), default="all",
                   help="all: Clarity's everything-unlocked (default); stock: Extreme's play-count unlocks")
    b.add_argument("--default-sort", choices=["auto", "new", "version", "abc", "bpm", "popular"],
                   default="auto",
                   help="the sort Select Music opens in (EXTREME). auto: version when the library adds or "
                        "removes songs, else the stock 'new songs first' (tools/patch/sortdefault.py)")
    b.add_argument("--folders", metavar="FILE",
                   help="EXTREME: custom Select Music folders next to the version folders, from a JSON or "
                        "TSV list (folder name -> song codes or rules; tools/folders.py, docs/builder.md)")
    b.add_argument("--default-name", metavar="NAME",
                   help="score name given to players who enter none (1-4 characters; EXTREME, MAX, MAX2). "
                        "'stock' keeps DDR. Default: OMNI when the library differs from stock, otherwise the game's DDR")
    b.add_argument("--loading-name", metavar="NAME",
                   help="EXTREME: the mix name under NOW LOADING at boot (1-11 characters, shown in capitals; "
                        "'stock' keeps EXTREME PRO). Default: OMNI when the library differs from stock "
                        "(tools/patch/loadname.py)")
    b.add_argument("--memcard", choices=("auto", "off", "stock"), default="auto",
                   help="PlayStation memory cards and the edit-data flash card (all engines). auto: forced off "
                        "when the library adds or removes songs (card saves are indexed by song id), else stock; "
                        "off: always forced off; stock: the operator setting (tools/patch/nocard.py, docs/memcard.md)")
    b.add_argument("--marvelous", action="store_true",
                   help="MAX2, MAX, 5th: show steps within EXTREME's MARVELOUS window (+-2 ticks) as MARVELOUS "
                        "(tools/patch/marvelous.py)")
    b.add_argument("--courses", default="stock", metavar="stock|omni|FILE",
                   help="EXTREME: add MAX2/EuroMIX2 courses in verified-safe free slots; stock courses are never "
                        "replaced, so with none verified every port is refused (omni = all; FILE = a JSON "
                        "{\"add\": [...]}). docs/courses.md")
    b.add_argument("--speed-menu", action="store_true",
                   help="add x0.25 (the TRICK course's speed) to Select Option's speed row (tools/patch/speed.py)")
    b.add_argument("--speeds", nargs="?", const="plus", metavar="plus|wide|LIST",
                   help="EXTREME: Select Option speed row with up to 10 speeds, quarter steps included "
                        "(plus = x0.5 x1 x1.25 x1.5 x1.75 x2 x2.5 x3 x8; wide = x0.25 ... x4 x6 x8; or a "
                        "comma list; tools/patch/speedset.py)")
    b.add_argument("--library", metavar="FILE",
                   help="build from this library file instead of <workspace>/library.json (read only)")
    b.add_argument("--mix-movies", choices=["on", "off"], default="on",
                   help="EXTREME: songs imported from MAX, MAX2 and EuroMIX 2 play their own background clips "
                        "(copied from the SuperDisc DVD; tools/mixes/mixmovies.py, tools/patch/movienames.py); "
                        "off: stock stand-in clips")
    b.add_argument("--open-on", metavar="CODE", help="EXTREME: Select Music opens on this song alone "
                   "(the \"new\" opening list holds only it; for tests). CODE,CODE,...: those songs")
    b.add_argument("--art-cd", choices=["auto", "off", "added", "all"], default="auto",
                   help="EXTREME: load song backgrounds (_bk) from the CD instead of flash, for added "
                        "songs or every song; frees about 37 KB of flash per song (tools/patch/artcd.py)")
    b.add_argument("--filetable", action="store_true",
                   help="patch the program for up to 3,071 flash files (EXTREME; applied automatically "
                        "when the library needs more than 2,047; tools/patch/filetable.py)")
    b.add_argument("--songcap", type=int, metavar="N",
                   help="patch the program for up to N songs (Extreme 248..505, tools/patch/idcap.py; "
                        "MAX2 120..179, tools/patch/max2_idcap.py)")
    b.add_argument("--save", metavar="NAME",
                   help="keep this build as Source/builds/NAME for discs (tools/builds.py, docs/workflow.md)")
    b.add_argument("--title", help="with --save: its SuperDisc menu title (default: NAME in capitals)")
    bs = sub.add_parser("builds", help="saved builds: list / save / show / remove / title / rebuild")
    bs.add_argument("action", choices=["list", "save", "show", "remove", "title", "banner", "rebuild"])
    bs.add_argument("name", nargs="?")
    bs.add_argument("title", nargs="?", help="title: the menu title; banner: a picture, or none")
    bs.add_argument("--json", action="store_true")
    bs.add_argument("--out", help="save: the build folder to keep; rebuild: where to build (default Source/build-rebuild); "
                         "banner: write a preview PNG of the menu banner here")
    dc = sub.add_parser("disc", help="bundle saved builds and stock mixes into one SuperDisc")
    dc.add_argument("--out", required=True, help="the .iso to write (a .chd and a .json are written next to it)")
    dc.add_argument("--build", action="append", help="a saved build (repeatable; menu order)")
    dc.add_argument("--stock", action="append", help="a SuperDisc mix: " + ", ".join(
        ["3rdkorea", "3rdplus", "4thplus", "5th", "max", "max2", "extreme0", "extreme", "euromix1", "euromix2",
         "dr", "dct", "solo2000"]) + " (repeatable; after the builds)")
    dc.add_argument("--order", nargs="+", metavar="ITEM",
                    help="the whole menu in order instead: build:NAME, stock:ID and disc:PATH.iso#N items")
    dc.add_argument("--no-chd", action="store_true")
    dc.add_argument("--text-menu", action="store_true", help="the installer's plain text menu instead of the graphical one")
    dc.add_argument("--no-verify", action="store_true",
                    help="leave VERIFY INSTALLED out of the graphical menu (frees a slot: 14 mixes instead of 13)")
    dc.add_argument("--disc", action="append", help="a game from a Fix repo's installer disc: PATH.iso or "
                                                   "PATH.iso#N (game N from 0; repeatable; after the stock mixes)")
    dc.add_argument("--video", help="the graphical menu's background: a video file (ffmpeg) or a folder of PNGs, "
                                    "'chevrons' (the older generated one), or 'none'/'default' (the DDR SHINE sunburst)")
    lb = sub.add_parser("library", help="list / add / remove / keep (undo a stock removal) / refresh / restore / select songs")
    lb.add_argument("action", choices=["list", "add", "add-mix", "remove", "keep", "refresh", "restore", "select"])
    lb.add_argument("items", nargs="*", help="StepMania song folders (add) or song codes")
    lb.add_argument("--workspace")
    lb.add_argument("--code", help="song code for a single added song (default: from the title)")
    lb.add_argument("--template", help="stock song whose background animation to reuse")
    lb.add_argument("--all", action="store_true", help="list every kept stock song too")
    lb.add_argument("--from-mix", action="extend", nargs="+",
                    help="add-mix: only songs from these mixes (ids from tools/mixes/superdisc.py; repeatable). "
                         "Default: every mix except dct, tkd and Solo")
    lb.add_argument("--exclude-from-mix", action="extend", nargs="+",
                    help="add-mix: leave these mixes out")
    lb.add_argument("--max-songs", type=int,
                    help="add-mix / restore --from / select: stop at this many songs in all (the build's --songcap; "
                         "default 505 for add-mix, the engine's stock cap for restore --from)")
    lb.add_argument("--prefer", choices=("newest", "oldest"), default="newest",
                    help="add-mix / select: which mix's version of a song to keep")
    lb.add_argument("--include-stock", action="store_true", help="add-mix: also add songs Extreme already has")
    lb.add_argument("--dry-run", action="store_true", help="add-mix / select: only report, change nothing")
    lb.add_argument("--art-cd", choices=["auto", "off", "added", "all"], default="auto",
                    help="add-mix / select: count space as build --art-cd will (song backgrounds on the CD, not the card)")
    lb.add_argument("--limit", type=int, help="add-mix: import at most N songs")
    lb.add_argument("--only", nargs="*", help="add-mix: only these songs (code or mix/code)")
    lb.add_argument("--from", dest="from_list", action="extend", nargs="+", metavar="MIX",
                    help="restore: the song list of these mixes instead of the engine's own (version selector; "
                         "repeatable, e.g. --from 3rdplus --from max2). Songs come from the export roots "
                         "(tools/mixes/songs.py)")
    lb.add_argument("--picks", metavar="FILE",
                    help="select: the songs to build, one per line (catalogue key, code, mix/code or title). "
                         "Default: the pick column of Source/catalogue.csv (tools/mixes/picks.py)")
    lb.add_argument("--save-picks", nargs="?", const="", metavar="FILE",
                    help="select: write the current library as picks (into the catalogue's pick column, or FILE)")
    t = sub.add_parser("test")
    t.add_argument("--out")
    t.add_argument("--seconds", type=int, default=240)
    t.add_argument("--song", help="select and play this song code (uses navigate.lua)")
    t.add_argument("--song-id", type=int, help="like --song, by song id (e.g. a duplicate record)")
    t.add_argument("--wav", action="store_true", help="record the play boot's audio to <out>/play.wav")
    t.add_argument("--script", help="Lua script for the play boot (default tools/mame/lua/play.lua)")
    t.add_argument("--entry", type=int, help="with --chd of a disc from `disc`: install this menu entry (0 = first)")
    t.add_argument("--chd", help="disc to boot instead of <out>/ddrshine.chd (e.g. a stock disc; give --mix)")
    for sp in (x, b, lb, t):
        sp.add_argument("--mix", choices=sorted(mixprofile.PROFILES),
                        help="extract: the mix to unpack (default extreme); otherwise only picks the default "
                             "workspace/out folder (a workspace remembers its mix)")
    a = p.parse_args()
    global P
    if a.cmd in ("builds", "disc"):
        if a.cmd == "builds" and a.action != "list" and not a.name:
            raise SystemExit(f"builds {a.action}: give a build name")
        if a.cmd == "builds" and a.action == "title" and not a.title:
            raise SystemExit("builds title NAME TITLE")
        {"builds": cmd_builds, "disc": cmd_disc}[a.cmd](a)
        return
    suffix = "" if a.mix in (None, "extreme") else f"-{a.mix}"
    if getattr(a, "workspace", None) is None:
        a.workspace = DEFAULT_WS + suffix
    if getattr(a, "out", None) is None:
        a.out = DEFAULT_OUT + suffix
    if a.cmd == "extract":
        P = mixprofile.get(a.mix)
        if a.iso is None:
            a.iso = P.disc
    elif a.cmd == "test":
        rp = os.path.join(a.out, "build-report.json")
        P = mixprofile.get(json.load(open(rp)).get("mix") if os.path.exists(rp) else a.mix)
    else:
        P = mixprofile.for_workspace(a.workspace)
        if a.mix and a.mix != P.id:
            raise SystemExit(f"{a.workspace} is a {P.id} workspace, not {a.mix}")
    mixprofile.activate(P)
    {"extract": cmd_extract, "build": cmd_build, "test": cmd_test, "library": cmd_library}[a.cmd](a)


if __name__ == "__main__":
    main()
