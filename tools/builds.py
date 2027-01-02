"""Saved builds and multi-build SuperDisc discs (docs/superdisc.md, docs/workflow.md).

A saved build is a folder Source/builds/<NAME>/ holding what one build produced, minus what
the stock disc already has:
  recipe.json        engine, the build options, a copy of the library, when it was saved
  <G>, <C>           the onboard and PC card images (e.g. 8GP and 8C)
  build-report.json  the build's report (with "seal": where its checksum file is)
  cd.json            the build's CD folders: each file either "base" (unchanged, read from the
                     source disc at disc time) or "own" (a copy under cd/)
  cd/<FOLDER>/...    the files the build changed or added

`disc` bundles saved builds and stock mixes into one disc: the SuperDisc installer with a menu
of exactly those entries (tools/disc/installer.py), the images under IN/B01G, IN/B01C ..., each
build's CD folders under new names (EXTREME's DAT, MOV -> P01, Q01; MAX2's 7TH -> P02 ...) with
its program patched to read them (tools/patch/cdfolders.py) and its checksum resealed, and the
stock mixes' own folders as they are on the SuperDisc DVD.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
SOURCE = os.environ.get("DDRSHINE_SOURCE") or os.path.join(REPO, "Source")
BUILDS = os.environ.get("DDRSHINE_BUILDS") or os.path.join(SOURCE, "builds")
DVD = os.path.join(SOURCE, "clarity-with-stage2-dvd.iso")
for d in ("disc", "mixes", "patch"):
    sys.path.insert(0, os.path.join(HERE, d))
sys.path.insert(0, os.path.join(REPO, "lib", "k573tools", "k573"))   # the shared k573 library (git submodule)

import checksum  # noqa: E402
import installer  # noqa: E402
import isowrite  # noqa: E402
import cdfolders  # noqa: E402

NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 _.-]{0,39}$")
# build options a recipe keeps (argparse dest -> flag)
RECIPE_OPTS = {"theme": "--theme", "remaster": "--remaster", "unlocks": "--unlocks",
               "default_sort": "--default-sort", "default_name": "--default-name",
               "speed_menu": "--speed-menu", "art_cd": "--art-cd", "filetable": "--filetable",
               "songcap": "--songcap", "allow_streamed_previews": "--allow-streamed-previews",
               "loading_name": "--loading-name", "memcard": "--memcard", "marvelous": "--marvelous",
               "courses": "--courses", "menu_music": "--menu-music", "announcer": "--announcer",
               "title_strips": "--title-strips", "banners": "--banners", "folders": "--folders"}

# The SuperDisc DVD's mixes: id -> (menu title, onboard image, card image, CD folders, root files)
_DCT_ROOT = tuple([f"D{n:04d}.DAT" for n in range(32)] + [f"DATA{n:02d}JC.BIN" for n in range(33)])
STOCK = {
    "3rdkorea": ("DDR 3rdMIX Ver.KOREA2", "3KG", "3KC", ("3KV",), ()),
    "3rdplus": ("DDR 3rdMIX PLUS", "3PG", "3PC", ("3PL",), ()),
    "4thplus": ("DDR 4thMIX PLUS", "4PG", "4PC", ("4PL",), ()),
    "5th": ("DDR 5thMIX", "5G", "5C", ("5TH",), ()),
    "max": ("DDR MAX", "6G", "6C", ("6TH",), ()),
    "max2": ("DDR MAX 2", "7G", "7C", ("7TH",), ()),
    "extreme0": ("DDR EXTREME", "8G", "8C", ("DAT", "MOV"), ()),
    "extreme": ("EXTREME PRO", "8GP", "8C", ("DAT", "MOV"), ()),
    "euromix1": ("DS EuroMIX", "E1", None, ("E1",), ()),
    "euromix2": ("DS EuroMIX 2", "E2G", "E2C", ("E2",), ()),
    "dr": ("DS feat DISNEY'S RAVE", "DR", None, ("DR",), ()),
    "dct": ("DS feat DREAMS COME TRUE", "DCT", None, (), _DCT_ROOT),
    "solo2000": ("DDR SOLO 2000", "S2K", None, ("S2K",), ()),
}
# always on the disc: the installer under each boot name, its movie, the EXTREME CD's root files, and
# IN/8G: the installer's start-up opens /cdrom/IN/8G (its default image, string at 0x80300454) and
# stops at "ERROR 113 Disc device initialization failed" when it's missing (MAME, try/snap-a)
COMMON = ("PSX.EXE", "QSY.DXD", "SSW.BXF", "TSV.AXG", "INST.STR", "CARD.DAT", "GAME.DAT", "IN/8G")
BOOT_NAMES = ("PSX.EXE", "QSY.DXD", "SSW.BXF", "TSV.AXG")
FOLDER_LETTERS = "PQ"          # a build's 1st, 2nd CD folder: P01, Q01 (no SuperDisc folder starts so)


def _path(name):
    return os.path.join(BUILDS, name)


def _check_name(name):
    if not NAME_RE.match(name or ""):
        raise SystemExit(f"build names are 1-40 characters: letters, digits, space, _ . - ({name!r})")


def _sha1(path):
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def top_folders(P):
    return list(dict.fromkeys(d.split("/")[0] for d in (P.audio_dir, P.movie_dir)))


# ---------------------------------------------------------------- save / list / remove

def save(name, out, title=None):
    """Store the build in `out` as Source/builds/<name> (replacing one of that name)."""
    import mixprofile
    _check_name(name)
    report = json.load(open(os.path.join(out, "build-report.json")))
    if "seal" not in report or "recipe" not in report:
        raise SystemExit(f"{out} predates saved builds (its report has no seal/recipe); build it again")
    P = mixprofile.get(report.get("mix") or "extreme")
    rec = report["recipe"]
    base_iso, workspace, library_file = rec["iso"], rec["workspace"], rec["library"]
    dst = _path(name)
    tmp = dst + ".saving"
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(os.path.join(tmp, "cd"))
    for img in (P.onboard, P.card):
        shutil.copyfile(os.path.join(out, img), os.path.join(tmp, img))
    shutil.copyfile(os.path.join(out, "build-report.json"), os.path.join(tmp, "build-report.json"))
    built = isowrite.tree(os.path.join(out, "ddrshine.iso"))
    base = isowrite.tree(base_iso)
    built_f = open(os.path.join(out, "ddrshine.iso"), "rb")
    base_f = open(base_iso, "rb")

    def same(path):
        if path not in base or base[path][1] != built[path][1]:
            return False
        if base[path] == built[path]:
            return True        # the build copies the base disc and moves a file only if it changes size
        built_f.seek(built[path][0] * 2048)
        base_f.seek(base[path][0] * 2048)
        return built_f.read(built[path][1]) == base_f.read(base[path][1])

    cd = {"base": os.path.abspath(base_iso), "folders": {}}
    own_bytes = 0
    for top in top_folders(P):
        entries = {}
        for path in sorted(p for p in built if p.startswith(top + "/")):
            rel = path[len(top) + 1:]
            if same(path):
                entries[rel] = "base"
            else:
                d = os.path.join(tmp, "cd", top, *rel.split("/")[:-1])
                os.makedirs(d, exist_ok=True)
                built_f.seek(built[path][0] * 2048)
                with open(os.path.join(d, rel.split("/")[-1]), "wb") as g:
                    left = built[path][1]
                    while left:
                        b = built_f.read(min(1 << 20, left))
                        g.write(b)
                        left -= len(b)
                own_bytes += built[path][1]
                entries[rel] = "own"
        cd["folders"][top] = entries
    built_f.close()
    base_f.close()
    json.dump(cd, open(os.path.join(tmp, "cd.json"), "w"), indent=0)
    opts = {k: rec["options"].get(k) for k in RECIPE_OPTS}
    lib = json.load(open(library_file)) if library_file and os.path.exists(library_file) else None
    lib_songs = (len(lib.get("add", [])), len(lib.get("remove", []))) if isinstance(lib, dict) else (0, 0)
    recipe = {"name": name, "title": title or default_title(name), "engine": P.id, "engine_name": P.name,
              "saved": time.strftime("%Y-%m-%d %H:%M:%S"), "workspace": os.path.abspath(workspace),
              "options": opts, "library": lib, "added_songs": lib_songs[0], "removed_songs": lib_songs[1],
              "onboard": P.onboard, "card": P.card, "own_cd_bytes": own_bytes,
              "images": {P.onboard: _sha1(os.path.join(tmp, P.onboard)), P.card: _sha1(os.path.join(tmp, P.card))}}
    json.dump(recipe, open(os.path.join(tmp, "recipe.json"), "w"), indent=1)
    _swap_in(tmp, dst)
    return recipe


def default_title(name):
    t = re.sub(r"[^ -~]", "", name).upper()
    return t[:installer.TITLE_MAX] or "DDRSHINE"


def load(name):
    p = os.path.join(_path(name), "recipe.json")
    if not os.path.exists(p):
        raise SystemExit(f"no saved build {name!r} (python tools/ddrshine.py builds list)")
    return json.load(open(p))


def list_builds():
    if not os.path.isdir(BUILDS):
        return []
    out = []
    for n in sorted(os.listdir(BUILDS)):
        p = os.path.join(BUILDS, n, "recipe.json")
        if os.path.exists(p):
            r = json.load(open(p))
            r["size"] = sum(os.path.getsize(os.path.join(dp, f)) for dp, _, fs in os.walk(os.path.join(BUILDS, n))
                            for f in fs)
            out.append(r)
    return out


def remove(name):
    _check_name(name)
    if not os.path.exists(os.path.join(_path(name), "recipe.json")):
        raise SystemExit(f"no saved build {name!r}")
    shutil.rmtree(_path(name))


def set_title(name, title):
    r = load(name)
    if not title or len(title) > installer.TITLE_MAX or not all(0x20 <= ord(c) < 0x7F for c in title):
        raise SystemExit(f"menu titles are 1-{installer.TITLE_MAX} printable ASCII characters")
    r["title"] = title
    json.dump(r, open(os.path.join(_path(name), "recipe.json"), "w"), indent=1)


def _swap_in(tmp, dst, tries=20):
    """Replace folder dst with tmp. On Windows a just-deleted folder (or a scanner holding a
    handle) can refuse the rename for a moment, so retry before giving up."""
    import time
    for i in range(tries):
        shutil.rmtree(dst, ignore_errors=True)
        try:
            os.replace(tmp, dst)
            return
        except PermissionError:
            if i == tries - 1:
                raise
            time.sleep(0.5 * (i + 1))


def rebuild_argv(name, out):
    """The ddrshine.py build command line that remakes a saved build (and saves it again)."""
    r = load(name)
    lib = os.path.join(_path(name), "library.json")
    if r.get("library") is not None:
        json.dump(r["library"], open(lib, "w"), indent=1)
    argv = ["build", "--workspace", r["workspace"], "--out", out, "--save", name]
    if r.get("title"):
        argv += ["--title", r["title"]]
    if r.get("library") is not None:
        argv += ["--library", lib]
    for k, flag in RECIPE_OPTS.items():
        v = r["options"].get(k)
        if v is None or v is False:
            continue
        argv += [flag] if v is True else [flag, str(v)]
    return argv


# ---------------------------------------------------------------- disc

def _reseal(onboard: bytearray, card: bytes, seal: dict):
    off, size = seal["ck_off"], seal["ck_size"]
    comp = range(*seal["comp"])
    checksum.regenerate(onboard, card, bytes(onboard[off:off + size]), off, comp)
    assert not checksum.verify(onboard, card, bytes(onboard[off:off + size]))


# a Fix repo disc's game ids (its .json "games"[].game) -> SuperDisc mix ids, for the menu's info
# and title-screen banner, and for a nicer folder name when the disc's own one is taken
FIX_GAMES = {"5th": "5th", "k2": "3rdkorea", "plus": "3rdplus", "usa": "3rdkorea"}


def parse_disc_item(key):
    """'PATH.iso' or 'PATH.iso#N' -> (absolute iso path, N): game N (from 0) of a disc built by a
    Fix repo's makedisc (k573tools discbuild), whose .json sits next to the iso."""
    path, _, n = key.rpartition("#") if "#" in key else (key, "", "0")
    path = os.path.abspath(path)
    if not os.path.exists(path) or not os.path.exists(os.path.splitext(path)[0] + ".json"):
        raise SystemExit(f"disc: no iso with a .json report at {path}")
    return path, int(n)


def _disc_game(key):
    path, n = parse_disc_item(key)
    meta = json.load(open(os.path.splitext(path)[0] + ".json"))
    if not 0 <= n < len(meta["menu"]):
        raise SystemExit(f"disc: {path} has {len(meta['menu'])} games, not a #{n}")
    return path, meta["menu"][n], meta["games"][n]


def _claimed_folders(items):
    """The CD folders the stock and build items of a disc use (a disc item yields to them)."""
    out = {"IN"}
    for item in items:
        kind, _, key = item.partition(":")
        if kind == "stock" and key in STOCK:
            out.update(STOCK[key][3])
    return out


def plan(items):
    """items: ["build:NAME" | "stock:ID" | "disc:PATH.iso#N", ...] in menu order -> the disc plan
    (no writing). disc: takes game N of a Fix repo's installer disc (its images and CD folders);
    a folder another item uses is renamed in that game's program, and checksum.dat resealed."""
    import mixprofile
    if not items:
        raise SystemExit("disc: give at least one build or stock mix")
    menu, files, notes = [], {}, []
    claimed = _claimed_folders(items)
    dvd = isowrite.tree(DVD)
    for f in COMMON:
        files[f] = ("iso", DVD) + dvd[f]
    slot = 0
    used_titles = set()
    for item in items:
        kind, _, key = item.partition(":")
        if kind == "stock":
            if key not in STOCK:
                raise SystemExit(f"disc: no stock mix {key!r} (one of {', '.join(STOCK)})")
            title, g, c, folders, root = STOCK[key]
            for img in (g, c):
                if img:
                    files["IN/" + img] = ("iso", DVD) + dvd["IN/" + img]
            for top in folders:
                for p, v in dvd.items():
                    if p.startswith(top + "/"):
                        files[p] = ("iso", DVD) + v
            for r in root:
                files[r] = ("iso", DVD) + dvd[r]
            menu.append((title, "/cdrom/IN/" + g, "/cdrom/IN/" + c if c else None))
            notes.append(f"{title}: stock {key}")
        elif kind == "build":
            slot += 1
            r = load(key)
            P = mixprofile.get(r["engine"])
            bdir = _path(key)
            cd = json.load(open(os.path.join(bdir, "cd.json")))
            seal = json.load(open(os.path.join(bdir, "build-report.json")))["seal"]
            mapping = {top: FOLDER_LETTERS[i] + f"{slot:02d}" for i, top in enumerate(cdfolders.folders(P.id))}
            base_tree = isowrite.tree(cd["base"])
            for top, entries in cd["folders"].items():
                new = mapping[top]
                for rel, how in entries.items():
                    if how == "base":
                        files[f"{new}/{rel}"] = ("iso", cd["base"]) + base_tree[f"{top}/{rel}"]
                    else:
                        files[f"{new}/{rel}"] = ("file", os.path.join(bdir, "cd", top, *rel.split("/")))
            g, c = f"B{slot:02d}G", f"B{slot:02d}C"
            files["IN/" + g] = ("patch", os.path.join(bdir, r["onboard"]), os.path.join(bdir, r["card"]),
                                P.id, mapping, seal)
            files["IN/" + c] = ("file", os.path.join(bdir, r["card"]))
            # The game itself opens its own default image on the disc at boot (MAX: "/cdrom/IN/6G")
            # and stops at "ERROR 114 You are using an incorrect CD-ROM" without it. Ship the
            # stock image under every such name the program mentions.
            prog = open(os.path.join(bdir, r["onboard"]), "rb").read(0x200000)
            for m in re.finditer(rb"/cdrom/IN/([A-Z0-9]{1,8})\0", prog):
                name = "IN/" + m.group(1).decode()
                if name not in files and name in dvd:
                    files[name] = ("iso", DVD) + dvd[name]
            title = r.get("title") or default_title(key)
            menu.append((title, "/cdrom/IN/" + g, "/cdrom/IN/" + c))
            notes.append(f"{title}: saved build {key} ({P.name}), folders " +
                         ", ".join(f"{a}->{b}" for a, b in mapping.items()))
        elif kind == "disc":
            import cdpaths
            from iso9660 import Iso
            path, m, g = _disc_game(key)
            tree = isowrite.tree(path)
            img_g, img_c = m["onboard"].replace("/cdrom/", ""), (m["card"] or "").replace("/cdrom/", "") or None
            for img in (img_g, img_c):
                if img and img in files:
                    raise SystemExit(f"disc: {img} of {path} is already on the disc (from an earlier item)")
            iso = Iso(path)
            try:
                G = bytearray(iso.read_file(img_g))
            finally:
                iso.close()
            renames = []
            for top in g["folders"]:
                new = top
                taken = lambda f: f in claimed or any(p.startswith(f + "/") for p in files)
                if taken(top):
                    nice = STOCK.get(FIX_GAMES.get(g.get("game"), ""), (None,) * 4)[3]
                    cands = [f for f in nice if len(f) == len(top)] + [f"R{i:02d}" for i in range(1, 100)]
                    new = next(f for f in cands if not taken(f))
                    if cdpaths.rename_folder(G, top, new) == 0:
                        raise SystemExit(f"disc: no '/{top}/' in {path}'s {img_g}")
                    renames.append(f"{top}->{new}")
                claimed.add(new)
                for p, (lba, size) in tree.items():
                    if p.startswith(top + "/"):
                        files[new + p[len(top):]] = ("iso", path, lba, size)
            for p in g.get("files", []):   # files a game reads from the disc's root (Battle Mode's data)
                if p in files:
                    raise SystemExit(f"disc: {p} of {path} is already on the disc (from an earlier item)")
                files[p] = ("iso", path) + tuple(tree[p])
            if renames and cdpaths.has_checksum(G) and not cdpaths.onboard_sealed(G):
                cdpaths.reseal_onboard(G)
            missing = sorted(p for p in cdpaths.literal_paths(bytes(G))
                             if p.split("/")[0] in claimed and p not in files and p.split("/")[0] != "IN")
            mine = {f for f in (r.split("->")[-1] for r in renames)} | {t for t in g["folders"]}
            missing = [p for p in missing if p.split("/")[0] in mine]
            if missing:
                raise SystemExit(f"disc: {path} game {m['title']} reads files not on the disc: {missing[:8]}")
            files[img_g] = ("bytes", bytes(G))
            if img_c:
                files[img_c] = ("iso", path) + tuple(tree[img_c])
            title = m["title"]
            menu.append((title, "/cdrom/" + img_g, "/cdrom/" + img_c if img_c else None))
            notes.append(f"{title}: from {os.path.basename(path)}, folders " +
                         ", ".join(renames or g["folders"]) + (" (checksum resealed)" if renames else ""))
        else:
            raise SystemExit(f"disc: entries are build:NAME, stock:ID or disc:PATH.iso#N, not {item!r}")
        if menu[-1][0] in used_titles:
            raise SystemExit(f"disc: two menu entries are titled {menu[-1][0]!r}; retitle one")
        used_titles.add(menu[-1][0])
    if len(menu) > installer.MAX_ENTRIES:
        raise SystemExit(f"disc: the installer menu holds {installer.MAX_ENTRIES} entries, not {len(menu)}")
    return menu, files, notes


def banner_path(name):
    return os.path.join(_path(name), "banner.png")


def set_banner(name, image):
    """A saved build's own menu banner (any picture; cropped and scaled at disc time).
    image None removes it (the banner then comes from the build's title screen)."""
    load(name)
    if image is None:
        if os.path.exists(banner_path(name)):
            os.remove(banner_path(name))
        return None
    from PIL import Image
    Image.open(image).convert("RGB").save(banner_path(name))
    return banner_path(name)


# a mix's version as the installer menu's info panel shows it (11 characters fit)
VERSION_NAMES = {"extreme": "EXTREME", "extreme0": "EXTREME", "extremeplus": "EXTREME PLS",
                 "megamix": "MEGAMIX", "max2": "MAX2", "max": "MAX", "5th": "5THMIX",
                 "4thplus": "4TH PLUS", "3rdplus": "3RD PLUS", "3rdkorea": "3RD KOREA",
                 "euromix1": "EUROMIX", "euromix2": "EUROMIX 2", "solo2000": "SOLO 2000",
                 "dr": "DISNEY RAVE", "dct": "DCT"}


def version_name(mix):
    """The info panel's version for a mix id (VERSION_NAMES), or the id itself."""
    return VERSION_NAMES.get(mix, str(mix).upper())


def menu_entries(items, menu):
    """The graphical menu's entries for a plan: title, banner picture, info lines."""
    import fancymenu
    import superdisc
    from PIL import Image
    out = []
    for item, (title, _, _) in zip(items, menu):
        kind, _, key = item.partition(":")
        info, reader, own = [], None, None
        try:
            if kind == "stock":
                reader = superdisc.Mix(key) if key in superdisc.MIXES else None
                info = [("from", "SuperDisc"), ("game", superdisc.MIXES.get(key, {}).get("name", title)),
                        ("theme", version_name(key))]
            elif kind == "disc":
                from iso9660 import Iso
                path, m, g = _disc_game(key)
                mix = FIX_GAMES.get(g.get("game"))
                info = [("from", os.path.splitext(os.path.basename(path))[0]),
                        ("theme", version_name(mix) if mix else str(g.get("game", "")).upper())]
                if mix in superdisc.MIXES:
                    iso = Iso(path)
                    try:
                        reader = superdisc.Mix.__new__(superdisc.Mix)
                        reader.id, reader.info = mix, superdisc.MIXES[mix]
                        reader.onboard = iso.read_file(m["onboard"].replace("/cdrom/", ""))
                        reader.card = iso.read_file(m["card"].replace("/cdrom/", "")) if m["card"] else b""
                        reader.fs = superdisc.ddrfs.FlashFS(reader.onboard, reader.card)
                    finally:
                        iso.close()
            else:
                r = load(key)
                bdir = _path(key)
                reader = superdisc.Mix.__new__(superdisc.Mix)
                reader.id, reader.info = r["engine"], superdisc.MIXES[r["engine"]]
                reader.onboard = open(os.path.join(bdir, r["onboard"]), "rb").read()
                reader.card = open(os.path.join(bdir, r["card"]), "rb").read()
                reader.fs = superdisc.ddrfs.FlashFS(reader.onboard, reader.card)
                # the theme's version; a build without one looks like its engine's own mix
                theme = (r.get("options") or {}).get("theme") or r["engine"]
                theme = version_name(theme) if theme in superdisc.MIXES else os.path.basename(str(theme))
                info = [("engine", version_name(r["engine"])), ("theme", theme)]
                if os.path.exists(banner_path(key)):
                    own = Image.open(banner_path(key))
            if reader is not None and reader.info.get("record"):
                codes = reader.song_codes()
                # records with a chart file are songs; the rest are system records (titl, sele...)
                n = sum(1 for c in codes if reader.fs.entry(f"data/mdb/{c}/all.csq"))
                info.append(("songs", n or len(codes)))
        except Exception as e:  # noqa: BLE001 - a banner is never worth failing a disc for
            info.append(("note", type(e).__name__))
        pic = own
        if pic is None and reader is not None:
            try:
                pic = fancymenu.title_screen(reader)
            except Exception:  # noqa: BLE001
                pic = None
        banner = fancymenu.banner_from(pic, title) if pic is not None else fancymenu.plain_banner(title)
        out.append({"title": title, "banner": banner, "info": info})
    return out


def menu_video(spec, budget):
    """spec: None/"default"/"none" (no video: the menu draws the DDR SHINE sunburst itself),
    "chevrons" (the older generated arrow background), or a video file / PNG folder."""
    import mdecvid
    if spec in (None, "default", "none"):
        return None
    if spec == "chevrons":
        cache = os.path.join(SOURCE, "cache", f"menu-video-default-{budget}.bin")
        if os.path.exists(cache):
            return open(cache, "rb").read()
        blob = mdecvid.encode_frames(mdecvid.default_frames(32), budget)
        os.makedirs(os.path.dirname(cache), exist_ok=True)
        open(cache, "wb").write(blob)
        return blob
    return mdecvid.encode_frames(mdecvid.frames_from(spec), budget)


def _fpga_bitstream(files):
    """The digital I/O board's FPGA bitstream for the menu's test mode, from the first onboard
    image going on the disc that has it (fancymenu.fpga_bitstream), or None."""
    import fancymenu

    def images():
        for path, src in files.items():
            if not (path.startswith("IN/") and path.endswith("G")):
                continue
            if src[0] == "patch":
                yield src[1]
            elif src[0] == "iso":
                with open(src[1], "rb") as f:
                    f.seek(src[2] * 2048)
                    yield f.read(src[3])
            elif src[0] == "file":
                yield src[1]
            elif src[0] == "bytes":
                yield src[1]
    return fancymenu.fpga_bitstream(images())


def make_disc(items, out_iso, chd=True, mame_dir=None, progress=None, menu_style="graphical", video=None,
              verify=True):
    """verify: add VERIFY INSTALLED to the graphical menu (if there's a slot for it)."""
    menu, files, notes = plan(items)
    from iso9660 import Iso
    iso = Iso(DVD)
    exe = installer.write_menu(bytearray(iso.read_file("PSX.EXE")), menu)
    iso.close()
    # the images in their final form first: VERIFY INSTALLED's sums are made from them
    for path, src in list(files.items()):
        if src[0] == "patch":
            _, g, c, engine, mapping, seal = src
            img = bytearray(open(g, "rb").read())
            n = cdfolders.apply(img, engine, mapping)
            _reseal(img, open(c, "rb").read(), seal)
            files[path] = ("bytes", bytes(img))
            notes.append(f"{path}: {n} folder names patched, checksum resealed")
    sums = None
    if menu_style == "graphical":
        import fancymenu
        ents = menu_entries(items, menu)
        table = fancymenu.table_address(exe)
        test = {"fpga": _fpga_bitstream(files)}
        # VERIFY INSTALLED takes a menu slot (16 at most, BOOT INSTALLED and TEST MODE included)
        if verify and len(ents) + 3 <= 16:
            sums = fancymenu.verify_records(menu, files)
        room = fancymenu.DATA_MAX - len(fancymenu.data_block(table, ents, None, test, boot=True, verify=sums)) - 4096
        vid = menu_video(video, min(room, 600 * 1024))
        exe, menu_file = fancymenu.install(bytes(exe), fancymenu.data_block(table, ents, vid, test, boot=True,
                                                                            verify=sums))
        # PSX.EXE keeps the SuperDisc's size and load address; its stub reads the menu file
        files[fancymenu.MENU_FILE] = ("bytes", menu_file)
        notes.append("graphical menu, " + (f"background video {len(vid) // 1024} KB" if vid else "no video")
                     + (", VERIFY INSTALLED" if sums else ""))
    for n in BOOT_NAMES:
        files[n] = ("bytes", bytes(exe))
    # order: root files, the builds' folders, the stock folders, the IN images last
    def key(p):
        top = p.split("/")[0] if "/" in p else ""
        return (0 if not top else 3 if top == "IN" else 1 if top[0] in FOLDER_LETTERS and top[1:].isdigit() else 2, p)
    ordered = {p: files[p] for p in sorted(files, key=key)}
    os.makedirs(os.path.dirname(os.path.abspath(out_iso)), exist_ok=True)
    tmp = out_iso + ".part"
    sectors = isowrite.write(tmp, ordered, volume_id="DDRSHINE", progress=progress)
    os.replace(tmp, out_iso)
    result = {"iso": os.path.abspath(out_iso), "sectors": sectors, "bytes": sectors * 2048,
              "menu": [{"title": t, "onboard": g, "card": c} for t, g, c in menu], "notes": notes,
              "items": items, "menu_style": menu_style,
              **({"menu_first": 1, "menu_extra": 3 if sums else 2, "menu_verify": bool(sums)}
                 if menu_style == "graphical" else {}), "made": time.strftime("%Y-%m-%d %H:%M:%S")}
    if chd:
        mame_dir = mame_dir or os.environ.get("DDRSHINE_MAME", r"H:\Github\mame")
        out_chd = os.path.splitext(out_iso)[0] + ".chd"
        if os.path.exists(out_chd):
            os.remove(out_chd)
        subprocess.run([os.path.join(mame_dir, "chdman.exe"), "createcd", "-i", out_iso, "-o", out_chd],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        result["chd"] = os.path.abspath(out_chd)
    json.dump(result, open(os.path.splitext(out_iso)[0] + ".json", "w"), indent=1)
    return result
