"""Remaster stock songs: higher-quality audio, art and movies, same charts and sync.

Put sources in the workspace's remaster folder; `ddrshine.py build` applies them:

  remaster/<code>/audio.(flac|wav|ogg|mp3|m4a|aiff|opus)   full track; the preview is re-cut from it
  remaster/<code>/banner.png        song wheel banner (256x80 in game; any size, cropped to fit)
  remaster/<code>/banner_small.png  optional 128x40 banner (default: the banner, downscaled)
  remaster/<code>/title.png         title strip (192x32, 16 colours; transparent areas become black,
                                    as on the stock strips)
  remaster/<code>/background.png    stage background (320x240, 256 colours)
  remaster/movie/<CLIP>.(mp4|avi|mkv|mov|webm|mpg|sbs)    replaces a background clip by name
  remaster/<code>/movie/<CLIP>.*    same, kept with a song (a clip may only be given once)
  remaster/settings.json            optional, see DEFAULTS
  remaster/<code>/settings.json     optional per-song overrides (e.g. {"offset_ms": 12.5})

Audio is aligned to the stock track automatically (cross-correlation over the whole song, then
refined to the sample at several points); the build refuses a source that doesn't match well or
that drifts (a different edit or speed). The aligned audio is cut to the stock length, encoded so
the arcade's raw MPEG decode lines up sample-for-sample with the stock file (no LAME Info frame,
encoder delay compensated), and the preview is re-cut at the stock preview's position and length.

Bitrate: the full track gets the highest bitrate that keeps every preview preloaded (see
docs/remaster.md: the I/O board's 0x1300000-byte cache holds the system sounds, all previews and
the largest full track). Previews stay at the stock 112 kbps: there's no room for bigger ones.

Rendered output is cached in remaster/<code>/.built/ (keyed on the sources and settings).
"""
import hashlib
import json
import os
import subprocess
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "disc"))
sys.path.insert(0, os.path.join(HERE, "..", "lib", "k573tools", "k573"))   # the shared k573 library (git submodule)
import sbs  # noqa: E402
import tim  # noqa: E402

AUDIO_EXT = (".flac", ".wav", ".ogg", ".mp3", ".m4a", ".aiff", ".aif", ".opus")
VIDEO_EXT = (".mp4", ".avi", ".mkv", ".mov", ".webm", ".mpg", ".mpeg", ".wmv", ".m2ts", ".sbs")
SR = 44100
LAME_DELAY = 1105                 # samples from encoder input to raw decoder output
PRELOAD_CACHE = 0x1300000         # FUN_800b02a0
BITRATES = (320, 256, 224, 192, 160, 128, 112)
DEFAULTS = {
    "full_bitrate": "auto",       # kbps, or "auto": highest that keeps the previews preloaded
    "preview_bitrate": 112,       # stock previews are 112 kbps; preload has ~0.9 MB headroom
    "stereo": "joint",            # "joint" or "stereo"
    "loudness": "match",          # "match" (RMS of the stock track), "source", or a dB number
    "min_correlation": 0.5,       # refuse weaker matches
    "max_drift_ms": 1.0,          # refuse when probes disagree by more than this
    "dither": True,               # Floyd-Steinberg when reducing art to 16/256 colours
    "movie_codec": "v2",          # psxavenc -v; stock clips are BS v2
}
ART = {   # remaster name -> (flash file suffix, size)
    "banner": ("_th.tim", (256, 80)),
    "banner_small": ("_ta.tim", (128, 40)),
    "title": ("_nm.tim", (192, 32)),
    "background": ("_bk.cmt", (320, 240)),
}


class RemasterError(SystemExit):
    pass


# ---------------------------------------------------------------- helpers
def _find(folder, stem, exts):
    for e in exts:
        p = os.path.join(folder, stem + e)
        if os.path.isfile(p):
            return p
    return None


def _sha1_file(path):
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def pcm(path, rate=SR, start=None, dur=None):
    cmd = ["ffmpeg", "-v", "quiet"]
    if start is not None:
        cmd += ["-ss", f"{start:.6f}"]
    if dur is not None:
        cmd += ["-t", f"{dur:.6f}"]
    cmd += ["-i", path, "-ac", "1", "-ar", str(rate), "-f", "f32le", "-"]
    return np.frombuffer(subprocess.run(cmd, capture_output=True, check=True).stdout, np.float32).astype(np.float64)


def pcm_stereo(path):
    raw = subprocess.run(["ffmpeg", "-v", "quiet", "-i", path, "-ac", "2", "-ar", str(SR), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).reshape(-1, 2).astype(np.float64)


def _xcorr(a, b):
    """c[k] = sum a[n + k] * b[n] for all k (a longer or equal), via FFT."""
    n = 1 << int(np.ceil(np.log2(len(a) + len(b))))
    return np.fft.irfft(np.fft.rfft(a, n) * np.conj(np.fft.rfft(b, n)), n)


def _bandlimit(x, rate):
    # gentle high-pass (drop DC / rumble that mastering changes) by subtracting a moving average
    k = max(1, rate // 100)
    return x - np.convolve(x, np.ones(k) / k, "same")


# ---------------------------------------------------------------- alignment
def align(stock_path, source_path, settings=DEFAULTS):
    """Shift s (samples at 44.1 kHz) such that source[k + s] ~ stock[k], with quality figures.
    Raises RemasterError when the match is weak or the probes disagree."""
    lo = 4000
    a = _bandlimit(pcm(stock_path, lo), lo)
    b = _bandlimit(pcm(source_path, lo), lo)
    # c[k] = sum source[n + k] * stock[n]; the zero padding makes negative k (wrapped) linear
    c = _xcorr(np.concatenate([b, np.zeros(len(a))]), a)
    n = len(c)
    lags = np.concatenate([np.arange(0, len(b) + 1), np.arange(-len(a) + 1, 0)])
    vals = np.concatenate([c[:len(b) + 1], c[n - len(a) + 1:]])
    coarse = int(lags[int(np.argmax(vals))]) * SR / lo
    A = pcm(stock_path, SR)
    B = pcm(source_path, SR)
    probes = []
    win, pad = 2 * SR, SR // 20                      # 2 s windows, searched +-50 ms
    for frac in (0.15, 0.35, 0.55, 0.75, 0.9):
        i = int(len(A) * frac)
        sa = A[i:i + win]
        j0 = int(round(i + coarse)) - pad
        if len(sa) < win or j0 < 0 or j0 + win + 2 * pad > len(B):
            continue
        sb = B[j0:j0 + win + 2 * pad]
        sa = sa - sa.mean()
        cc = _xcorr(sb, sa)[:len(sb) - len(sa) + 1]
        k = int(np.argmax(cc))
        seg = sb[k:k + len(sa)] - sb[k:k + len(sa)].mean()
        r = float(np.dot(seg, sa) / (np.linalg.norm(seg) * np.linalg.norm(sa) + 1e-12))
        frac_k = 0.0
        if 0 < k < len(cc) - 1:                       # sub-sample peak (parabolic)
            y0, y1, y2 = cc[k - 1], cc[k], cc[k + 1]
            d = y0 - 2 * y1 + y2
            frac_k = 0.5 * (y0 - y2) / d if d else 0.0
        probes.append({"at_s": round(i / SR, 2), "shift": float(j0 + k + frac_k - i), "r": round(r, 4)})
    if not probes:
        raise RemasterError(f"{source_path}: couldn't line it up with the stock track at all")
    shifts = np.array([q["shift"] for q in probes])
    rs = np.array([q["r"] for q in probes])
    good = rs >= settings["min_correlation"]
    if good.sum() < max(2, len(probes) - 1):
        if rs[0] >= 0.9 and rs[-1] < settings["min_correlation"]:
            raise RemasterError(f"{source_path}: matches the stock track at the start but not later "
                                f"(correlation {', '.join(str(q['r']) for q in probes)}): a different speed or edit; "
                                "the charts would go out of sync")
        raise RemasterError(f"{source_path}: doesn't match the stock track well enough "
                            f"(correlation {', '.join(str(q['r']) for q in probes)}; need {settings['min_correlation']}). "
                            "Is it the same mix? Set offset_ms in settings.json to force an offset.")
    drift = float((shifts[good].max() - shifts[good].min()) / SR * 1000)
    if drift > settings["max_drift_ms"]:
        raise RemasterError(f"{source_path}: the match drifts by {drift:.1f} ms across the song "
                            "(a different edit, or a different speed); the charts would go out of sync")
    return {"shift": float(np.median(shifts[good])), "probes": probes, "min_r": float(rs.min()),
            "median_r": float(np.median(rs)), "drift_ms": drift}


def preview_window(stock_full, stock_preview):
    """(start seconds in the stock full track's raw decode, duration) of the stock preview."""
    lo = 4000
    a = _bandlimit(pcm(stock_full, lo), lo)
    p = _bandlimit(pcm(stock_preview, lo), lo)
    # skip the fade-in: match from 1 s into the preview
    q = p[lo:lo * 6]
    c = _xcorr(a, q)[:len(a) - len(q) + 1]
    k = int(np.argmax(c))
    seg = a[k:k + len(q)]
    r = float(np.corrcoef(seg, q)[0, 1]) if len(seg) == len(q) else 0.0
    start = k / lo - 1.0
    dur = len(pcm(stock_preview, lo)) / lo
    if r < 0.5:       # not cut from the full track (different mix or edit): keep the stock preview
        return None, dur
    return max(0.0, start), dur


# ---------------------------------------------------------------- encoding
def _mp3(source, out, trim, length, bitrate, stereo, gain_db, fades=None):
    """Encode `source` from sample `trim` (negative = pad) for `length` samples, written so the
    raw MPEG decode starts exactly at that sample (no Info frame, encoder delay compensated)."""
    t = trim + LAME_DELAY
    af = ["aresample=44100"]
    if t >= 0:
        af.append(f"atrim=start_sample={t}")
    else:
        af.append(f"adelay=delays={-t}S:all=1")
    af += ["asetpts=N/SR/TB", f"atrim=end_sample={length}", "asetpts=N/SR/TB", f"volume={gain_db:.3f}dB"]
    if fades:
        fin, fout = fades
        L = length / SR
        af += [f"afade=t=in:d={fin}", f"afade=t=out:st={max(0.0, L - fout):.3f}:d={fout}"]
    cmd = ["ffmpeg", "-y", "-v", "error", "-i", source, "-vn", "-ac", "2", "-af", ",".join(af),
           "-c:a", "libmp3lame", "-b:a", f"{bitrate}k", "-joint_stereo", "1" if stereo == "joint" else "0",
           "-write_xing", "0", "-id3v2_version", "0", "-write_id3v1", "0", "-f", "mp3", out]
    subprocess.run(cmd, check=True)
    return open(out, "rb").read()


def _rms(x):
    return float(np.sqrt(np.mean(x * x)) + 1e-12)


def loudness_gain(stock_path, source_path, shift, settings):
    mode = settings["loudness"]
    if mode == "source":
        return 0.0
    if isinstance(mode, (int, float)):
        return float(mode)
    a = pcm(stock_path, 11025)
    b = pcm(source_path, 11025)
    s = int(round(shift * 11025 / SR))
    if s >= 0:
        b = b[s:s + len(a)]
        a = a[:len(b)]
    else:
        a = a[-s:]
        b = b[:len(a)]
    g = 20 * np.log10(_rms(a) / _rms(b))
    # keep peaks under full scale
    peak = float(np.abs(pcm_stereo(source_path)).max()) + 1e-9
    g = min(g, -20 * np.log10(peak) - 0.1)
    return float(g)


def full_bitrate_for(seconds, max_bytes):
    for kb in BITRATES:
        if seconds * kb * 1000 / 8 + 4096 <= max_bytes:
            return kb
    return BITRATES[-1]


# ---------------------------------------------------------------- art
def _quantize(img, colors, dither):
    from PIL import Image
    rgba = img.convert("RGBA")
    alpha = rgba.getchannel("A")
    has_alpha = alpha.getextrema()[0] < 128
    n = colors - (1 if has_alpha else 0)
    rgb = rgba.convert("RGB")
    # reduce to the PlayStation's 15-bit colour first, so the palette is chosen in that space
    rgb = rgb.point(lambda v: (v >> 3) * 255 // 31)
    try:
        q = rgb.quantize(colors=n, method=Image.Quantize.LIBIMAGEQUANT,
                         dither=Image.Dither.FLOYDSTEINBERG if dither else Image.Dither.NONE)
    except (ValueError, OSError):
        q = rgb.quantize(colors=n, method=Image.Quantize.MEDIANCUT, kmeans=4,
                         dither=Image.Dither.FLOYDSTEINBERG if dither else Image.Dither.NONE)
    out = q.convert("RGBA")
    if has_alpha:
        out.putalpha(alpha.point(lambda a: 255 if a >= 128 else 0))
    return out


def art_tim(src_png, template, size, colors, dither=True, fit="cover"):
    from PIL import Image
    import smimport
    img = Image.open(src_png).convert("RGBA")
    if img.size != size:
        if fit == "cover":
            img = smimport.fit_cover(img, size)
        else:   # whole image on a transparent canvas (title strips sit over the screen)
            sc = min(size[0] / img.width, size[1] / img.height)
            fg = img.resize((max(1, round(img.width * sc)), max(1, round(img.height * sc))), Image.LANCZOS)
            canvas = Image.new("RGBA", size, (0, 0, 0, 0))
            canvas.alpha_composite(fg, ((size[0] - fg.width) // 2, (size[1] - fg.height) // 2))
            img = canvas
    if fit != "cover":
        # stock title strips are opaque: coloured text on black (drawn additively, so black vanishes)
        black = Image.new("RGBA", size, (0, 0, 0, 255))
        black.alpha_composite(img)
        img = black
    if colors == 65536:      # experimental: 16-bit direct colour at the template's VRAM position
        import struct
        flags = struct.unpack_from("<I", template, 4)[0]
        o = 8 + (struct.unpack_from("<I", template, 8)[0] if flags & 8 else 0)
        _, x, y, _, _ = struct.unpack_from("<IHHHH", template, o)
        px = [tim._to15(*q) for q in img.convert("RGBA").getdata()]
        body = struct.pack(f"<{len(px)}H", *px)
        return struct.pack("<II", 0x10, 2) + struct.pack("<IHHHH", 12 + len(body), x, y, size[0], size[1]) + body
    return tim.png_to_tim(_quantize(img, colors, dither), template)


# ---------------------------------------------------------------- plan
class Plan:
    def __init__(self):
        self.files = {}      # flash path -> decoded bytes (stock song art)
        self.audio = {}      # audio manifest path ("songs/<code>/full.mp3") -> plain MP3 bytes
        self.movies = {}     # "MOV/<NAME>.SBS" or flash path "data/movie/common/<name>.sbs" -> bytes
        self.report = []     # human-readable lines
        self.details = {}    # per song: alignment etc. (build-report)

    def empty(self):
        return not (self.files or self.audio or self.movies)


def _settings(folder, base):
    s = dict(base)
    p = os.path.join(folder, "settings.json")
    if os.path.isfile(p):
        s.update(json.load(open(p)))
    return s


def _cache_key(*parts):
    return hashlib.sha1(json.dumps(parts, sort_keys=True, default=str).encode()).hexdigest()[:16]


def plan(ws, stock_codes, movie_names=None, removed=(), root=None):
    """stock_codes: song codes in the stock mdb; movie_names: the program's disc clip names (None:
    the build checks the disc instead); root: the remaster folder (default <ws>/remaster)."""
    root = root or os.path.join(ws, "remaster")
    p = Plan()
    if not os.path.isdir(root):
        return p
    base = _settings(root, DEFAULTS)
    man = json.load(open(os.path.join(ws, "manifest.json")))
    audio_paths = {a["path"] for a in man["audio"]}
    common = {n: f"data/movie/common/{n}.sbs" for n in list(sbs.COMMON) + ["cddana"]}

    # the preload budget: system sounds + previews (stock sizes) + the largest full track
    def size(path):
        return os.path.getsize(os.path.join(ws, "audio", path))
    sizes = {a["path"]: size(a["path"]) for a in man["audio"]}
    movie_src = {}

    for code in sorted(os.listdir(root)):
        folder = os.path.join(root, code)
        if code == "movie" or not os.path.isdir(folder):
            continue
        if code.startswith(".") or code.startswith("_"):
            continue
        if code not in stock_codes:
            raise RemasterError(f"remaster/{code}: not a stock song code")
        if code in removed:
            p.report.append(f"  {code}: removed from the library; remaster ignored")
            continue
        s = _settings(folder, base)
        det = p.details.setdefault(code, {})
        # art
        for name, (suffix, sz) in ART.items():
            src = _find(folder, name, (".png", ".jpg", ".jpeg", ".webp", ".bmp"))
            if name == "banner_small" and src is None:
                src = _find(folder, "banner", (".png", ".jpg", ".jpeg", ".webp", ".bmp"))
            if src is None:
                continue
            path = f"data/mdb/{code}/{code}{suffix}"
            template = open(os.path.join(ws, "files", path), "rb").read()
            colors = 16 if suffix == "_nm.tim" else 256
            if s.get("experimental_16bit", {}).get(name):
                colors = 65536
            p.files[path] = art_tim(src, template, sz, colors, s["dither"],
                                    fit="contain" if name == "title" else "cover")
            p.report.append(f"  {code}: {name} from {os.path.basename(src)}")
        # movies kept with the song
        mdir = os.path.join(folder, "movie")
        if os.path.isdir(mdir):
            for f in sorted(os.listdir(mdir)):
                movie_src.setdefault(os.path.splitext(f)[0].lower(), []).append((os.path.join(mdir, f), s))
        # audio
        src = _find(folder, "audio", AUDIO_EXT)
        if src:
            full_p, prev_p = f"songs/{code}/full.mp3", f"songs/{code}/preview.mp3"
            if full_p not in audio_paths:
                raise RemasterError(f"remaster/{code}: the stock song has no full track to replace")
            stock_full = os.path.join(ws, "audio", full_p)
            stock_prev = os.path.join(ws, "audio", prev_p)
            built = os.path.join(folder, ".built")
            os.makedirs(built, exist_ok=True)
            key = _cache_key(_sha1_file(src), _sha1_file(stock_full), s, 3)
            meta_p = os.path.join(built, "audio.json")
            meta = json.load(open(meta_p)) if os.path.isfile(meta_p) else {}
            if meta.get("key") != key:
                if "offset_ms" in s:
                    al = {"shift": s["offset_ms"] / 1000 * SR, "forced": True}
                else:
                    al = align(stock_full, src, s)
                gain = loudness_gain(stock_full, src, al["shift"], s)
                length = len(pcm(stock_full, SR))
                pstart, pdur = preview_window(stock_full, stock_prev)
                meta = {"key": key, "source": os.path.basename(src), "align": al, "gain_db": round(gain, 2),
                        "length": length, "preview": [pstart, pdur]}
                json.dump(meta, open(meta_p, "w"), indent=1)
            det["audio"] = meta
            p.audio[full_p] = (src, meta, s)
            if meta["preview"][0] is not None:
                p.audio[prev_p] = (src, meta, s)
            else:
                p.report.append(f"  {code}: stock preview not found in the full track; keeping the stock preview")
    # movies at the top level
    mdir = os.path.join(root, "movie")
    if os.path.isdir(mdir):
        for f in sorted(os.listdir(mdir)):
            movie_src.setdefault(os.path.splitext(f)[0].lower(), []).append((os.path.join(mdir, f), base))
    for name, srcs in movie_src.items():
        srcs = [x for x in srcs if x[0].lower().endswith(VIDEO_EXT)]
        if not srcs:
            continue
        if len(srcs) > 1:
            raise RemasterError(f"movie clip {name} is given more than once: {[x[0] for x in srcs]}")
        path, s = srcs[0]
        if name in common:
            target = common[name]
        elif movie_names is None or name in movie_names:
            target = f"MOV/{name.upper()}.SBS"
        else:
            raise RemasterError(f"{path}: {name} isn't one of the game's clip names (see docs/movies.md)")
        p.movies[target] = _movie(path, name, s)
        p.report.append(f"  movie {name} from {os.path.relpath(path, root)}")

    # audio: render with the bitrate the budget allows
    if p.audio:
        _render_audio(root, p, sizes)
    return p


def _movie(path, name, s):
    if path.lower().endswith(".sbs"):
        data = open(path, "rb").read()
        if len(data) > sbs.MAX_CLIP or len(data) % sbs.FRAME_SIZE:
            raise RemasterError(f"{path}: an .sbs clip is whole 8,192-byte frames, at most {sbs.MAX_CLIP} bytes")
        return data
    folder = os.path.join(os.path.dirname(path), ".built")
    os.makedirs(folder, exist_ok=True)
    out = os.path.join(folder, f"{name}.sbs")
    opts = s.get("movies", {}).get(name, {})
    key = _cache_key(_sha1_file(path), opts, s.get("movie_codec"), 2)
    kp = out + ".key"
    if os.path.isfile(out) and os.path.isfile(kp) and open(kp).read() == key:
        return open(out, "rb").read()
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                               capture_output=True, text=True).stdout.strip() or 0)
    start = float(opts.get("start", 0.0))
    # default: the whole source maps onto the clip's 80 frames (the game sets the playback speed)
    speed = float(opts.get("speed", max(1e-3, (dur - start) / (sbs.FRAMES / sbs.FPS)) if dur else 1.0))
    data = sbs.encode(path, out, start=start, speed=speed, fit=opts.get("fit", "crop"),
                      codec=s.get("movie_codec", "v2"))
    open(kp, "w").write(key)
    return data


def _cached(out, key, make):
    kp = out + ".key"
    if not (os.path.isfile(out) and os.path.isfile(kp) and open(kp).read() == key):
        make()
        open(kp, "w").write(key)
    return open(out, "rb").read()


def _render_audio(root, p, sizes):
    songs = sorted({k.split("/")[1] for k in p.audio})
    # previews first (fixed bitrate), then the budget left for the largest full track
    for code in songs:
        if f"songs/{code}/preview.mp3" not in p.audio:
            continue
        src, meta, s = p.audio[f"songs/{code}/preview.mp3"]
        built = os.path.join(root, code, ".built")
        pstart, pdur = meta["preview"]
        out = os.path.join(built, f"preview_{s['preview_bitrate']}.mp3")
        trim = int(round(meta["align"]["shift"] + pstart * SR))
        data = _cached(out, _cache_key(meta["key"], s["preview_bitrate"], s["stereo"], "preview"),
                       lambda: _mp3(src, out, trim, int(round(pdur * SR)), s["preview_bitrate"], s["stereo"],
                                    meta["gain_db"], fades=(0.3, 1.5)))
        p.audio[f"songs/{code}/preview.mp3"] = data
        sizes[f"songs/{code}/preview.mp3"] = len(data)
    preload = sum(v for k, v in sizes.items() if not k.endswith("full.mp3"))
    max_full = PRELOAD_CACHE - preload - 4096
    p.details["_budget"] = {"preload_bytes": preload, "max_full_bytes": max_full}
    for code in songs:
        src, meta, s = p.audio[f"songs/{code}/full.mp3"]
        built = os.path.join(root, code, ".built")
        kb = full_bitrate_for(meta["length"] / SR, max_full) if s["full_bitrate"] == "auto" else int(s["full_bitrate"])
        out = os.path.join(built, f"full_{kb}_{s['stereo']}.mp3")
        data = _cached(out, _cache_key(meta["key"], kb, s["stereo"], "full"),
                       lambda: _mp3(src, out, int(round(meta["align"]["shift"])), meta["length"], kb, s["stereo"],
                                    meta["gain_db"]))
        p.audio[f"songs/{code}/full.mp3"] = data
        sizes[f"songs/{code}/full.mp3"] = len(data)
        al = meta["align"]
        p.report.append(f"  {code}: audio {meta['source']} -> {kb} kbps {s['stereo']}, "
                        f"offset {al['shift'] / SR * 1000:+.2f} ms"
                        + (" (forced)" if al.get("forced") else
                           f" (match r={al['median_r']:.3f}, drift {al['drift_ms']:.2f} ms)")
                        + f", gain {meta['gain_db']:+.1f} dB")


def preload_check(sizes_by_entry):
    """sizes_by_entry: [(priority byte, size)] for every mp3_tab entry, as the game sees them.
    Returns (levels loaded, free bytes, total cache budget) using FUN_800b02a0's rule."""
    largest = max(sz for _, sz in sizes_by_entry)
    budget = PRELOAD_CACHE - largest
    level, left = -1, budget
    prios = sorted({pr for pr, _ in sizes_by_entry if 0 <= pr < 0x80})
    for lv in prios:
        need = sum((sz + 1) & ~1 for pr, sz in sizes_by_entry if pr == lv)
        if need > left:
            break
        left -= need
        level = lv
    return level, left, budget, prios
