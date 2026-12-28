"""Background movies (MOV/*.SBS): inspect, decode to PNG, encode from any video, list per-song use.

  python tools/disc/sbs.py info    FILE.SBS
  python tools/disc/sbs.py decode  FILE.SBS OUT.png [--frame N | --sheet] [--frame-size 8192]
  python tools/disc/sbs.py encode  INPUT.mp4 OUT.SBS [--start S] [--speed X] [--frames 80] [--fit crop|pad|stretch]
  python tools/disc/sbs.py songs   [--workspace Source/workspace] [--code radu]
  python tools/disc/sbs.py replace IMAGE.iso NAME FILE.SBS        # e.g. NAME = JBGRAA
  python tools/disc/sbs.py clips   WORKSPACE/files/data/mdb/radu/all.csq [NAME ...]   # show / set a song's clips

Format (see docs/movies.md): a headerless run of fixed 8192-byte slots, one MDEC BS v2 frame
per slot (304x176, 19x11 macroblocks), zero-padded. Gameplay clips are 80 frames (655,360
bytes); the game loads at most 0xA0000 bytes of a clip. ZZENDA.SBS (ending) uses 16384-byte slots.

Decoding wraps the frames in fake CD-XA STR sectors and lets ffmpeg's MDEC decoder do the work.
Encoding preprocesses with ffmpeg (fit to 304x176, exactly N frames at 15 fps, y4m) and then
runs psxavenc (WonderfulToolchain, `-t sbs -v v2 -s 304x176 -a 8192`), which keeps every frame
within the slot by raising the quantizer. Find psxavenc with --psxavenc, $PSXAVENC, PATH, or
Source/tools/psxavenc/psxavenc.exe.
"""
import argparse
import os
import shutil
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
SOURCE = os.environ.get("DDRSHINE_SOURCE") or os.path.join(REPO, "Source")   # data folder (git-ignored)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "..", "lib", "k573tools", "k573"))   # the shared k573 library (git submodule)

WIDTH, HEIGHT = 304, 176
FRAME_SIZE = 8192            # 4 CD sectors per frame (FUN_800707a8(0x130, 0xb0, 4))
FRAMES = 80                  # 0xA0000 / 8192: the per-clip load limit (FUN_8007445c)
MAX_CLIP = 0xA0000
FPS = 15                     # psxavenc's fixed .sbs rate; the game sets its own playback speed
COMMON_SELECTOR = 0x14       # timeline selectors 0x14-0x1D = flash data/movie/common/<name>.sbs
CDDANA_SELECTOR = 0x28       # flash data/movie/common/cddana.sbs
COMMON = ["ccclca", "ccclma", "cccuba", "ccddra", "ccdrga", "ccheaa", "ccitaa", "ccltaa", "ccrgca", "ccsaca"]


# ------------------------------------------------------------------ format
def frames(data: bytes, frame_size: int = FRAME_SIZE):
    """Yield (index, frame bytes without padding) for each non-empty slot."""
    for i in range(len(data) // frame_size):
        f = data[i * frame_size:(i + 1) * frame_size]
        if f[2:4] != b"\x00\x38":
            continue
        yield i, f.rstrip(b"\0")


def frame_header(f: bytes):
    """BS header: (mdec code count / 2, qscale, version)."""
    n, magic, q, ver = struct.unpack_from("<HHHH", f, 0)
    assert magic == 0x3800, "not an MDEC BS frame"
    return n, q, ver


def to_str(data: bytes, frame_size: int = FRAME_SIZE, width: int = WIDTH, height: int = HEIGHT) -> bytes:
    """Wrap SBS frames in raw 2352-byte CD-XA video sectors that ffmpeg's psxstr demuxer reads."""
    out = bytearray()
    for i, f in frames(data, frame_size):
        count = (len(f) + 2015) // 2016
        for s in range(count):
            sec = bytearray(2352)
            sec[0:12] = b"\x00" + b"\xff" * 10 + b"\x00"
            sec[15] = 2
            sec[0x10:0x18] = bytes([1, 0, 0x48, 0, 1, 0, 0x48, 0])
            struct.pack_into("<IHHIIHH", sec, 0x18, 0x80010160, s, count, i + 1, len(f), width, height)
            sec[0x2C:0x34] = f[:8]
            chunk = f[s * 2016:(s + 1) * 2016]
            sec[0x38:0x38 + len(chunk)] = chunk
            out += sec
    return bytes(out)


def _ffmpeg():
    exe = shutil.which("ffmpeg")
    if not exe:
        raise SystemExit("ffmpeg not found on PATH")
    return exe


def _psxavenc(explicit=None):
    for cand in (explicit, os.environ.get("PSXAVENC"), shutil.which("psxavenc"),
                 os.path.join(SOURCE, "tools", "psxavenc", "psxavenc.exe"),
                 os.path.join(SOURCE, "agents", "movies", "tools", "psxavenc-dl", "x", "bin", "psxavenc.exe")):
        if cand and os.path.exists(cand):
            return cand
    raise SystemExit("psxavenc not found: download psxavenc-windows.zip from "
                     "https://github.com/WonderfulToolchain/psxavenc/releases and pass --psxavenc or set PSXAVENC")


# ------------------------------------------------------------------ decode
def decode(data: bytes, out_png: str, frame=None, sheet=False, frame_size=FRAME_SIZE, cols=8):
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "v.str")
        open(src, "wb").write(to_str(data, frame_size))
        if sheet:
            n = sum(1 for _ in frames(data, frame_size))
            vf = f"tile={cols}x{(n + cols - 1) // cols}"
        else:
            vf = f"select=eq(n\\,{frame or 0})"
        subprocess.run([_ffmpeg(), "-v", "error", "-y", "-f", "psxstr", "-i", src, "-vf", vf,
                        "-frames:v", "1", "-update", "1", out_png], check=True)


# ------------------------------------------------------------------ encode
def encode(src: str, out: str, start=0.0, speed=1.0, nframes=FRAMES, fit="crop", psxavenc=None,
           frame_size=FRAME_SIZE, codec="v2") -> bytes:
    """Encode `nframes` frames of `src`, starting at `start` seconds, sampled at 15 fps of
    source time x `speed`, fitted to the 4:3 screen (crop / pad / stretch) and stored as 304x176. Returns the .sbs bytes (exactly nframes slots)."""
    # The game stretches the 304x176 frame over the full 4:3 screen, so fit the source to 4:3
    # first and then squash it to 304x176 (non-square pixels).
    if fit == "crop":
        geo = "crop='min(iw,ih*4/3)':'min(ih,iw*3/4)'"
    elif fit == "pad":
        geo = "pad='max(iw,ih*4/3)':'max(ih,iw*3/4)':(ow-iw)/2:(oh-ih)/2"
    else:
        geo = "null"
    geo += f",scale={WIDTH}:{HEIGHT}"
    vf = (f"setpts=(PTS-STARTPTS)/{speed},fps={FPS},{geo},setsar=1,"
          f"tpad=stop_mode=clone:stop={nframes}")
    with tempfile.TemporaryDirectory() as tmp:
        y4m = os.path.join(tmp, "in.y4m")
        sbs = os.path.join(tmp, "out.sbs")
        subprocess.run([_ffmpeg(), "-v", "error", "-y", "-ss", str(start), "-i", src, "-an", "-vf", vf,
                        "-frames:v", str(nframes), "-pix_fmt", "yuv420p", y4m], check=True)
        subprocess.run([_psxavenc(psxavenc), "-q", "-t", "sbs", "-v", codec, "-s", f"{WIDTH}x{HEIGHT}", "-I",
                        "-a", str(frame_size), y4m, sbs], check=True)
        data = open(sbs, "rb").read()
    want = nframes * frame_size
    if len(data) < want:   # psxavenc can come out a frame short: repeat the last frame
        last = data[-frame_size:]
        data += last * ((want - len(data)) // frame_size)
    data = data[:want]
    if len(data) > MAX_CLIP and frame_size == FRAME_SIZE:
        print(f"warning: {len(data)} bytes; the game only loads the first {MAX_CLIP} ({MAX_CLIP // FRAME_SIZE} frames)")
    open(out, "wb").write(data)
    return data


# ------------------------------------------------------------------ per-song timeline (all.csq chunk type 5)
def _name(v: int) -> str:
    s = ""
    for k in range(6):
        c = (v >> (5 * k)) & 31
        if c >= 27:
            break
        s += chr(97 + c)
    return s


def pack_name(name: str) -> int:
    """Inverse of the chunk's 5-bit name packing (first letter in the low bits)."""
    v = 0
    for k, ch in enumerate(name.lower()[:6]):
        v |= (ord(ch) - 97) << (5 * k)
    return v


def timeline(body: bytes):
    """Parse a type-5 chunk body (after `u32 length, u16 type`): returns (positions, commands, names).
    positions are in measure/4096 units; commands are u32: byte0 = op (high nibble) and flags,
    byte1 = clip selector (0-9 song list, 0x14-0x1D common flash clip, 0x28 cddana), byte2 = argument."""
    flag, n = struct.unpack_from("<HI", body, 0)
    pos = list(struct.unpack_from(f"<{n}i", body, 6))
    cmd = list(struct.unpack_from(f"<{n}I", body, 6 + 4 * n))
    o = 6 + 8 * n
    m = struct.unpack_from("<I", body, o)[0]
    names = [_name(v) for v in struct.unpack_from(f"<{m}I", body, o + 4)]
    return pos, cmd, names


def song_movies(csq_bytes: bytes):
    import csq
    c = csq.parse(csq_bytes)
    for typ, body in c.raw:
        if typ == 5:
            return timeline(body)
    return [], [], []


def set_song_clips(csq_bytes: bytes, names) -> bytes:
    """Return the chart file with its type-5 clip list replaced by `names` (disc movie names such as
    JMTDOA). This is the only thing that picks a song's MOV/ clips (docs/movies.md): the timeline's
    selector k plays names[k]. The timeline itself is kept, so give at least as many names as the
    highest song selector it uses + 1. At most 11 names (FUN_80067d88's loop); 8 are cached at once."""
    import csq
    c = csq.parse(csq_bytes)
    for i, (typ, body) in enumerate(c.raw):
        if typ != 5:
            continue
        pos, cmd, old = timeline(body)
        need = max([(x >> 8) & 0xFF for x in cmd if ((x >> 8) & 0xFF) < 10] + [-1]) + 1
        if len(names) < need:
            raise ValueError(f"the timeline uses song clips 0..{need - 1}: give at least {need} names")
        if len(names) > 11:
            raise ValueError("at most 11 clip names (FUN_80067d88)")
        for n in names:
            if len(n) != 6 or not n.isalpha():
                raise ValueError(f"{n!r}: disc movie names are 6 letters")
        o = 6 + 8 * len(pos)
        new = body[:o] + struct.pack(f"<I{len(names)}I", len(names), *[pack_name(n) for n in names])
        c.raw[i] = (typ, new)
        return csq.build(c)
    raise ValueError("no type-5 (movie timeline) chunk in this chart file")


def selector_name(sel: int, names):
    if sel < 10:
        return names[sel] if sel < len(names) else f"song#{sel}(missing)"
    if COMMON_SELECTOR <= sel < COMMON_SELECTOR + 10:
        return "flash:" + COMMON[sel - COMMON_SELECTOR]
    if sel == CDDANA_SELECTOR:
        return "flash:cddana"
    return f"?{sel:#x}"


# ------------------------------------------------------------------ CLI
def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("info"); a.add_argument("file"); a.add_argument("--frame-size", type=int, default=FRAME_SIZE)
    a = sub.add_parser("decode"); a.add_argument("file"); a.add_argument("out")
    a.add_argument("--frame", type=int, default=0); a.add_argument("--sheet", action="store_true")
    a.add_argument("--frame-size", type=int, default=FRAME_SIZE)
    a = sub.add_parser("encode"); a.add_argument("input"); a.add_argument("out")
    a.add_argument("--start", type=float, default=0.0); a.add_argument("--speed", type=float, default=1.0)
    a.add_argument("--frames", type=int, default=FRAMES); a.add_argument("--fit", choices=["crop", "pad", "stretch"], default="crop")
    a.add_argument("--psxavenc")
    a = sub.add_parser("songs"); a.add_argument("--workspace", default=os.path.join(SOURCE, "workspace"))
    a.add_argument("--code")
    a = sub.add_parser("replace"); a.add_argument("iso"); a.add_argument("name"); a.add_argument("file")
    a = sub.add_parser("clips"); a.add_argument("csq"); a.add_argument("names", nargs="*")
    a.add_argument("--iso", default=os.path.join(SOURCE, "clarity-with-stage2-cd.iso"),
                   help="check the names against MOV/ on this disc (skipped if missing)")
    args = p.parse_args()

    if args.cmd == "info":
        d = open(args.file, "rb").read()
        fr = list(frames(d, args.frame_size))
        print(f"{args.file}: {len(d)} bytes, {len(d) // args.frame_size} slots of {args.frame_size}, {len(fr)} frames")
        for i, f in fr:
            n, q, v = frame_header(f)
            print(f"  frame {i:3d}: {len(f):5d} bytes  codes/2={n}  q={q}  BS v{v}")
    elif args.cmd == "decode":
        decode(open(args.file, "rb").read(), args.out, args.frame, args.sheet, args.frame_size)
        print("wrote", args.out)
    elif args.cmd == "encode":
        d = encode(args.input, args.out, args.start, args.speed, args.frames, args.fit, args.psxavenc)
        qs = [frame_header(f)[1] for _, f in frames(d)]
        print(f"wrote {args.out}: {len(d)} bytes, {len(qs)} frames, qscale {min(qs)}-{max(qs)}")
    elif args.cmd == "songs":
        root = os.path.join(args.workspace, "files", "data", "mdb")
        for code in sorted(os.listdir(root)):
            if args.code and code != args.code:
                continue
            path = os.path.join(root, code, "all.csq")
            if not os.path.exists(path):
                continue
            pos, cmd, names = song_movies(open(path, "rb").read())
            print(f"{code}: {' '.join(n.upper() for n in names)}")
            if args.code:
                for p_, c in zip(pos, cmd):
                    b = c.to_bytes(4, "little")
                    print(f"  measure {p_ / 4096:7.2f}  op {b[0]:#04x}  {selector_name(b[1], names):16s} arg {b[2]}")
    elif args.cmd == "clips":
        data = open(args.csq, "rb").read()
        if args.names:
            if os.path.exists(args.iso):
                from iso9660 import Iso
                iso = Iso(args.iso)
                missing = []
                for n in args.names:
                    try:
                        iso.find(f"MOV/{n.upper()}.SBS")
                    except FileNotFoundError:
                        missing.append(n)
                iso.close()
                if missing:
                    raise SystemExit(f"not on the disc (the game would play JBAACF instead): {' '.join(missing)}")
            try:
                data = set_song_clips(data, [n.lower() for n in args.names])
            except ValueError as e:
                raise SystemExit(str(e))
            open(args.csq, "wb").write(data)
        print(" ".join(n.upper() for n in song_movies(data)[2]))
    elif args.cmd == "replace":
        from iso9660 import Iso
        iso = Iso(args.iso)
        data = open(args.file, "rb").read()
        lba = iso.replace(f"MOV/{args.name.upper()}.SBS", data)
        iso.close()
        print(f"MOV/{args.name.upper()}.SBS -> LBA {lba}, {len(data)} bytes")


if __name__ == "__main__":
    main()
