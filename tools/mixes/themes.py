"""Theme catalogue: every mix's UI textures, and mapping one mix's theme onto another engine.

Each mix binds its UI textures through a 48-byte-record table: data/tex/rembind.bin (4thMIX
PLUS and later) or data/all/texbind.bin (3rd-era mixes); every name N is the flash file
data/N.cmt (an LZ-compressed PlayStation TIM). Mixes of one engine family share names: MAX2
has 122 of Extreme's 151 (109 the same size), MAX 109, EuroMIX 2 88, 5th 60, 4th PLUS 35;
3rd-era mixes use their own names (pctpanim/..., pct256/...) and share none.

  python tools/mixes/themes.py export MIX [--out Source/themes]   a mix's textures as PNGs
  python tools/mixes/themes.py export-all                         every mix on the DVD
  python tools/mixes/themes.py map MIX|DIR --workspace WS --out DIR  a theme folder for WS's engine
  python tools/mixes/themes.py coverage MIX --workspace WS        what maps, per screen

`build --theme MIX` (or a folder made by `export`) maps the theme onto the workspace's engine at
build time: every engine texture with a counterpart in the source theme takes the source's
pixels, reduced to the engine texture's colour count if needed. A counterpart is the same name,
a HAND_MAP entry, or the same name with the other depth suffix (_16/_25). A picture of another
size is scaled to the engine's size; font and text atlases and multi-palette textures (fonts,
hold arrows) are never scaled, and multi-palette ones map only when the palette counts match.
Everything else stays the engine's own.
"""
import argparse
import json
import os
import shutil
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(HERE, "..", "disc"))

import mixprofile  # noqa: E402
import theme  # noqa: E402
import theme_rects  # noqa: E402

THEMES = os.environ.get("DDRSHINE_THEMES") or os.path.join(mixprofile.SOURCE, "themes")
BINDS = ("data/tex/rembind.bin", "data/all/texbind.bin")


def _png(t, path):
    from PIL import Image
    if t["bpp"] == 2:
        px = [theme.to_rgba(c) for c in struct.unpack_from(f"<{t['width'] * t['h']}H", t["pix"])]
    else:
        pal0 = theme.palettes(t)[0]
        px = [theme.to_rgba(pal0[i]) for i in theme.indices(t)]
    im = Image.new("RGBA", (t["width"], t["h"]))
    im.putdata(px)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    im.save(path)


def _stp_share(clut):
    cs = [c for c in clut if c & 0x7FFF]
    return sum(1 for c in cs if c & 0x8000) / len(cs) if cs else 0.0


def _restore_stp(t, orig, path):
    """A bootleg's redrawn texture with no STP bits where the original's colours mostly have them
    (their tool cleared STP everywhere: EXTREME Plus's arrows drew as solid boxes): give its opaque
    colours STP again, the rule theme.py uses for a rebuilt palette. True if changed."""
    if not t["clut"] or not orig.has(path) or _stp_share(t["clut"][4]):
        return False
    try:
        o = theme.parse_tim(orig.read(path))
    except Exception:  # noqa: BLE001
        return False
    if not o["clut"] or _stp_share(o["clut"][4]) <= 0.5:
        return False
    cx, cy, cw, ch, cl = t["clut"]
    t["clut"] = (cx, cy, cw, ch, [c | 0x8000 if c & 0x7FFF else c for c in cl])
    return True


def export_mix(mix, out_root=THEMES, log=print):
    """PNGs of a mix's UI textures straight from the DVD's flash images (no workspace needed)."""
    import superdisc
    m = superdisc.Mix(mix)
    bind = next((b for b in BINDS if m.has(b)), None)
    if bind is None:
        raise SystemExit(f"{mix}: no texture bind table (rembind/texbind)")
    out = os.path.join(out_root, mix)
    os.makedirs(out, exist_ok=True)
    index, missing, stp, orig = {}, [], [], None
    for tid, x, y, w, h, depth, name in theme.bind_table(m.read(bind)):
        path = next((p for p in (f"data/{name}.cmt", f"data/{name}.tim") if m.has(p)), None)
        if path is None:
            missing.append(name)
            continue
        try:
            t = theme.parse_tim(m.read(path))
        except Exception as e:  # noqa: BLE001
            missing.append(f"{name} ({type(e).__name__})")
            continue
        if m.info.get("iso"):
            orig = orig or superdisc.Mix(superdisc.layout(mix))
            if _restore_stp(t, orig, path):
                stp.append(name)
        _png(t, os.path.join(out, name + ".png"))
        size = [t["width"], t["h"]]
        if m.info.get("iso") and t["width"] == w and t["h"] > h:
            # bootleg art a row or so taller than its bind slot (arrow_16 65 vs 64, dsl*_25 177 vs
            # 176): the game samples only the slot's rows, so keep those instead of rescaling later
            from PIL import Image
            p = os.path.join(out, name + ".png")
            Image.open(p).crop((0, 0, w, h)).save(p)
            size = [w, h]
        rec = {"file": name + ".png", "id": tid, "vram": [x, y, w, h], "bpp": [4, 8, 16][t["bpp"]],
               "size": size}
        if t["clut"] and len(theme.palettes(t)) > 1:
            from PIL import Image
            pals = theme.palettes(t)
            sw = Image.new("RGBA", (len(pals[0]), len(pals)))
            sw.putdata([theme.to_rgba(c) for p in pals for c in p])
            sw.save(os.path.join(out, name + ".palettes.png"))
            rec["palettes"] = len(pals)
        index[name] = rec
    json.dump({"source": "mix", "mix": mix, "mix_name": superdisc.MIXES[mix]["name"], "bind": bind,
               "layout": superdisc.layout(mix), "textures": index, "unreadable": missing},
              open(os.path.join(out, "theme.json"), "w"), indent=1)
    log(f"{mix}: {len(index)} textures -> {out}" + (f" ({len(missing)} unreadable)" if missing else "")
        + (f", STP restored on {len(stp)}" if stp else ""))
    return out


def source_dir(arg):
    """A theme argument (mix id or folder) as a folder with a mix theme.json."""
    if os.path.isdir(arg):
        return arg
    d = os.path.join(THEMES, arg)
    if not os.path.isfile(os.path.join(d, "theme.json")):
        export_mix(arg)
    return d


def is_engine_theme(d):
    """A folder from `theme.py export` (edited PNGs over the engine's own stock export)."""
    p = os.path.join(d, "theme.json")
    return os.path.isfile(p) and json.load(open(p)).get("source") == "stock"


def screen(name):
    parts = name.split("/")
    return "/".join(parts[:2]) if len(parts) > 2 else parts[0]


def map_theme(src, ws, out, log=print):
    """Make `out` an engine theme folder for ws (theme.py format) carrying src's textures where
    they fit. Returns the coverage report (also written to out/coverage.json)."""
    src = source_dir(src)
    sj = json.load(open(os.path.join(src, "theme.json")))
    if sj.get("source") == "stock":
        raise SystemExit(f"{src} is already an engine theme folder: give it to build --theme directly")
    if os.path.isdir(out):
        shutil.rmtree(out)
    eng = theme.export(ws, out)
    keep = {}                                       # theme_rects.KEEP_RECTS: the engine's own sprites
    if (sj.get("layout") or sj.get("mix")) != mixprofile.CURRENT.id:
        from PIL import Image
        for (eng_id, name), rects in theme_rects.KEEP_RECTS.items():
            if eng_id == mixprofile.CURRENT.id and name in eng:
                im = Image.open(os.path.join(out, eng[name]["file"])).convert("RGBA")
                keep[name] = [(r, im.crop(r)) for r in rects]
    stex = sj["textures"]
    lay = sj.get("layout") or sj.get("mix")         # a bootleg maps with its original's sprite rules
    cov, mapped, skipped, resized, renamed = {}, [], [], [], []
    for name, rec in eng.items():
        sc = cov.setdefault(screen(name), {"textures": 0, "mapped": 0})
        sc["textures"] += 1
        if theme_rects.keep_own(mixprofile.CURRENT.id, name, sj.get("mix"), lay):
            skipped.append(f"{name}: " + ("bootleg-only content (theme_rects.KEEP_OWN_BOOTLEG)"
                                          if name in theme_rects.KEEP_OWN_BOOTLEG.get((mixprofile.CURRENT.id, sj.get("mix")), ())
                                          else "laid out differently (theme_rects.KEEP_OWN)"))
            continue
        pairs = theme_rects.lookup(mixprofile.CURRENT.id, name, lay)
        if pairs is not None:                       # an atlas laid out differently: sprite by sprite
            png = os.path.join(out, rec["file"])
            theme_rects.compose(png, src, name, pairs).save(png)
            if _encode_or_restore(ws, out, name, rec, skipped):
                mapped.append(name)
                renamed.append(f"{name}: {len(pairs)} sprite rectangles")
                sc["mapped"] += 1
            continue
        sname = counterpart(name, stex)
        s = stex.get(sname) if sname else None
        if s is None:
            if name in BLANK_UNMAPPED and _blank(ws, out, name, rec):
                mapped.append(name)
                sc["mapped"] += 1
            elif (mixprofile.CURRENT.id, name) in theme_rects.NEUTRAL:
                png = os.path.join(out, rec["file"])
                theme_rects.neutral(png).save(png)
                if _encode_or_restore(ws, out, name, rec, skipped):
                    mapped.append(name)
                    sc["mapped"] += 1
            continue
        scale = tuple(s["size"]) != tuple(rec["size"])
        if scale and not resizable(name, s, rec):
            skipped.append(f"{name}: size {s['size']} vs {rec['size']}")
            continue
        if rec.get("palettes") or s.get("palettes"):
            if rec.get("palettes") != s.get("palettes"):
                skipped.append(f"{name}: palettes {s.get('palettes')} vs {rec.get('palettes')}")
                continue
        png = os.path.join(out, rec["file"])
        stock_tim = open(os.path.join(ws, "files", rec["flash"]), "rb").read()
        if scale:
            fit_size(os.path.join(src, s["file"]), tuple(rec["size"]),
                     like=png if name in BBOX_FIT else None).save(png)
        else:
            shutil.copyfile(os.path.join(src, s["file"]), png)
        if rec.get("palettes"):
            shutil.copyfile(os.path.join(src, sname + ".palettes.png"), os.path.join(out, name + ".palettes.png"))
        try:
            try:
                theme.encode(png, stock_tim, os.path.join(out, name + ".palettes.png") if rec.get("palettes") else None)
            except theme.ThemeError:
                if rec.get("palettes"):
                    raise
                theme.fit(png, stock_tim)          # too many colours for the engine's texture
                theme.encode(png, stock_tim)
        except Exception as e:  # noqa: BLE001
            skipped.append(f"{name}: {e}")
            _restore(ws, out, name, rec)               # put the engine's own back
            continue
        mapped.append(name)
        if scale:
            resized.append(f"{sname} {s['size']} -> {rec['size']}")
        if sname != name:
            renamed.append(f"{sname} -> {name}")
        sc["mapped"] += 1
    for (eng_id, name), rects in theme_rects.BLANK_RECTS.items():
        rec = eng.get(name)
        if eng_id != mixprofile.CURRENT.id or rec is None:
            continue
        from PIL import Image
        png = os.path.join(out, rec["file"])
        im = Image.open(png).convert("RGBA")
        for r in rects:
            im.paste((0, 0, 0, 0), r)
        im.save(png)
        if _encode_or_restore(ws, out, name, rec, skipped) and name not in mapped:
            mapped.append(name)
            cov[screen(name)]["mapped"] += 1
    # theme_rects.TINT: the older engines' own frames and backgrounds recoloured to the theme's colours
    tints = theme_rects.TINT.get(mixprofile.CURRENT.id, {}) if lay != mixprofile.CURRENT.id else {}
    tones = theme_rects.theme_tones(src) if tints else None
    for name, rects in (tints.items() if tones else ()):
        rec = eng.get(name)
        if rec is None or (rects is None and name in mapped):
            continue
        png = os.path.join(out, rec["file"])
        theme_rects.tint(png, tones, rects).save(png)
        if _encode_or_restore(ws, out, name, rec, skipped):
            if name not in mapped:
                mapped.append(name)
                cov[screen(name)]["mapped"] += 1
            renamed.append(f"{name}: tinted to the theme's colours")
        elif name in mapped:
            mapped.remove(name)
            cov[screen(name)]["mapped"] -= 1
    # theme_rects.PALETTE / RECOLOR: engine-only pieces (EXTREME's lime Select Option panel, the Select
    # Difficulty frame) put into the theme's colours, over whatever the passes above left there
    for table, fn in ((theme_rects.PALETTE, theme_rects.palette_swap), (theme_rects.RECOLOR, None)):
        for (eng_id, name), per_src in table.items():
            rec = eng.get(name)
            spec = per_src.get(lay)
            if eng_id != mixprofile.CURRENT.id or rec is None or spec is None:
                continue
            png = os.path.join(out, rec["file"])
            im = fn(png, spec) if fn else theme_rects.recolor(png, spec, theme_rects.THEME_COLOURS[lay])
            im.save(png)
            if _encode_or_restore(ws, out, name, rec, skipped):
                if name not in mapped:
                    mapped.append(name)
                    cov[screen(name)]["mapped"] += 1
                renamed.append(f"{name}: recoloured to the {sj.get('mix')} theme")
            elif name in mapped:
                mapped.remove(name)
                cov[screen(name)]["mapped"] -= 1
    for name, sprites in keep.items():
        if name not in mapped:                      # the engine's own picture is still there
            continue
        from PIL import Image
        rec = eng[name]
        png = os.path.join(out, rec["file"])
        im = Image.open(png).convert("RGBA")
        for r, sprite in sprites:
            im.paste(sprite, r[:2])                 # replaces the theme's pixels, transparency included
        im.save(png)
        if _encode_or_restore(ws, out, name, rec, skipped):
            renamed.append(f"{name}: kept the engine's own sprite at {', '.join(str(r) for r, _ in sprites)}")
        else:
            mapped.remove(name)
            cov[screen(name)]["mapped"] -= 1
    # theme_rects.ART: original pieces for what neither the theme nor the passes above fill, last of
    # all; a texture they don't encode into goes back to what the passes above made of it
    for name, pieces in theme_rects.art_pieces(mixprofile.CURRENT.id, sj.get("mix")).items():
        rec = eng.get(name)
        if rec is None:
            continue
        png = os.path.join(out, rec["file"])
        before = open(png, "rb").read()
        theme_rects.paste_art(png, pieces).save(png)
        try:
            stock_tim = open(os.path.join(ws, "files", rec["flash"]), "rb").read()
            try:
                theme.encode(png, stock_tim)
            except theme.ThemeError:
                theme.fit(png, stock_tim)
                theme.encode(png, stock_tim)
        except Exception as e:  # noqa: BLE001
            open(png, "wb").write(before)
            skipped.append(f"{name}: original art not used ({e})")
            continue
        if name not in mapped:
            mapped.append(name)
            cov[screen(name)]["mapped"] += 1
        renamed.append(f"{name}: {len(pieces)} original art piece(s) (art/themes/{sj.get('mix')})")
    report = {"source": src, "mix": sj.get("mix"), "layout": lay, "engine": mixprofile.CURRENT.id,
              "engine_textures": len(eng), "source_textures": len(stex), "mapped": len(mapped),
              "screens": cov, "skipped": skipped, "mapped_names": mapped, "resized": resized,
              "renamed": renamed}
    json.dump(report, open(os.path.join(out, "coverage.json"), "w"), indent=1)
    log(f"theme {sj.get('mix') or src} on {mixprofile.CURRENT.id}: {len(mapped)}/{len(eng)} textures mapped, "
        f"{len(resized)} resized, {len(renamed)} by counterpart name, {len(skipped)} skipped")
    return report


# Screens that exist under another name in another mix: engine name -> source names tried in order.
# The depth suffix (_16/_25) differs between mixes for the same picture (counterpart() handles that);
# these are the renames found by comparing the exported PNGs (docs/builder.md "Themes").
HAND_MAP = {
    "gpct/select/sslop_25": ("gpct/select/sslop_16",),
}


# Engine-only decorations with no counterpart in other mixes that clash with any other theme: drawn
# fully transparent (the themed background shows through) when a theme is mapped. EXTREME's lime
# header stripe under the Select Music title bar (slashes and all) is one.
BLANK_UNMAPPED = {"gpct/select/selb2_16"}


def _encode_or_restore(ws, out, name, rec, skipped):
    """Check a composed single-palette picture encodes (fitting its colours if needed); on failure
    put the engine's own back."""
    png = os.path.join(out, rec["file"])
    stock_tim = open(os.path.join(ws, "files", rec["flash"]), "rb").read()
    try:
        try:
            theme.encode(png, stock_tim)
        except theme.ThemeError:
            theme.fit(png, stock_tim)
            theme.encode(png, stock_tim)
        return True
    except Exception as e:  # noqa: BLE001
        skipped.append(f"{name}: {e}")
        _restore(ws, out, name, rec)
        return False


def _blank(ws, out, name, rec):
    from PIL import Image
    png = os.path.join(out, rec["file"])
    Image.new("RGBA", tuple(rec["size"]), (0, 0, 0, 0)).save(png)
    try:
        theme.encode(png, open(os.path.join(ws, "files", rec["flash"]), "rb").read())
        return True
    except Exception:  # noqa: BLE001
        _restore(ws, out, name, rec)
        return False


def counterpart(name, stex):
    """The source texture standing for engine texture `name`: the same name, a hand mapping, or the
    same picture under the other depth suffix (_16 <-> _25)."""
    if name in stex:
        return name
    for alt in HAND_MAP.get(name, ()):
        if alt in stex:
            return alt
    base, _, depth = name.rpartition("_")
    for d in ("16", "25", "24"):
        if d != depth and f"{base}_{d}" in stex:
            return f"{base}_{d}"
    return None


def resizable(name, s, rec):
    """A picture can be scaled to the engine's size; font and text atlases can't (their glyph cells
    are laid out for one size), nor multi-palette textures (palette rows index pixel regions)."""
    if name.startswith(("tim/", "lang/")) and not name.split("/")[-1].startswith(("blogo", "showt")):
        return False
    if rec.get("palettes") or s.get("palettes"):
        return False
    (sw, sh), (ew, eh) = s["size"], rec["size"]
    if abs(sw - ew) <= PAD and abs(sh - eh) <= PAD:
        return True                                     # a few pixels off: cropped/padded, not scaled
    # anything else is only scaled when the aspect ratio holds: a texture whose shape changed is an
    # atlas laid out differently (sprite UVs are the engine's), and squashing it misplaces every sprite
    return 0.9 <= (sw / sh) / (ew / eh) <= 1.1


PAD = 4

# Pictures the engine draws over at its own fixed geometry (the groove radar: the engine plots its
# polygon at its own radius): the source's drawn area is scaled onto the engine's drawn area.
BBOX_FIT = {"gpct/select/mslgr_16", "gpct/select/mslgr_25"}


def fit_size(path, size, like=None):
    """The source picture at the engine's size. A few pixels off: cropped or padded (transparent)
    at the top-left, keeping the pixels where the engine's UVs expect them. Otherwise scaled with
    alpha kept binary (0 / STP / opaque) so no half-transparent fringe turns into STP colour."""
    from PIL import Image
    im = Image.open(path).convert("RGBA")
    (sw, sh), (ew, eh) = im.size, size
    if like:
        eb = Image.open(like).convert("RGBA").getchannel("A").getbbox()
        sb = im.getchannel("A").getbbox()
        if eb and sb:
            part = fit_size_plain(im.crop(sb), (eb[2] - eb[0], eb[3] - eb[1]))
            out = Image.new("RGBA", size, (0, 0, 0, 0))
            out.paste(part, eb[:2])
            return out
    return fit_size_plain(im, size)


def fit_size_plain(im, size):
    from PIL import Image
    (sw, sh), (ew, eh) = im.size, size
    if abs(sw - ew) <= PAD and abs(sh - eh) <= PAD:
        out = Image.new("RGBA", size, (0, 0, 0, 0))
        out.paste(im.crop((0, 0, min(sw, ew), min(sh, eh))), (0, 0))
        return out
    rgb = im.convert("RGB").resize(size, Image.LANCZOS)
    a = im.getchannel("A").resize(size, Image.NEAREST)
    out = rgb.convert("RGBA")
    out.putalpha(a)
    return out


def _restore(ws, out, name, rec):
    t = theme.parse_tim(open(os.path.join(ws, "files", rec["flash"]), "rb").read())
    _png(t, os.path.join(out, rec["file"]))
    if rec.get("palettes"):
        from PIL import Image
        pals = theme.palettes(t)
        sw = Image.new("RGBA", (len(pals[0]), len(pals)))
        sw.putdata([theme.to_rgba(c) for p in pals for c in p])
        sw.save(os.path.join(out, name + ".palettes.png"))


def for_build(arg, ws, build_out, log=print):
    """build --theme ARG: an engine theme folder as is, or a mix id / mix theme folder mapped
    onto the workspace's engine into <build_out>/theme-mapped."""
    if os.path.isdir(arg) and is_engine_theme(arg):
        return arg
    out = os.path.join(build_out, "theme-mapped")
    map_theme(arg, ws, out, log)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("export")
    e.add_argument("mix")
    e.add_argument("--out", default=THEMES)
    ea = sub.add_parser("export-all")
    ea.add_argument("--out", default=THEMES)
    for name in ("map", "coverage"):
        sp = sub.add_parser(name)
        sp.add_argument("theme")
        sp.add_argument("--workspace", required=True)
        sp.add_argument("--out")
    a = ap.parse_args()
    if a.cmd == "export":
        export_mix(a.mix, a.out)
    elif a.cmd == "export-all":
        import superdisc
        for mix, info in superdisc.MIXES.items():
            if mix in ("extreme0",):
                continue
            try:
                export_mix(mix, a.out)
            except (SystemExit, Exception) as err:  # noqa: BLE001
                print(f"{mix}: {err}")
    else:
        mixprofile.activate(mixprofile.for_workspace(a.workspace))
        out = a.out or os.path.join(THEMES, ".mapped", f"{os.path.basename(a.theme.rstrip('/'))}-on-"
                                                       f"{mixprofile.CURRENT.id}")
        rep = map_theme(a.theme, a.workspace, out)
        if a.cmd == "coverage":
            for sc, v in sorted(rep["screens"].items()):
                print(f"  {sc:24} {v['mapped']:3}/{v['textures']}")


if __name__ == "__main__":
    main()
