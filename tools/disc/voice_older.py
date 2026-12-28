"""Announcer voice and sound effects of the SuperDisc's 3rd-era mixes: DDR 3rdMIX PLUS (3rdplus),
3rdMIX Ver.KOREA2 (3rdkorea), Dancing Stage EuroMIX (euromix1), DDR Solo 2000 (solo2000).

    python tools/disc/voice_older.py list MIX          # every clip: slot, kind, rate, length, source
    python tools/disc/voice_older.py wav  MIX OUTDIR   # every clip as a mono WAV at the game's rate

Where the sound is (Source/agents/voice/older.md has the evidence):

- 3rdplus, 3rdkorea: one bank on the PC card (IN/3PC, IN/3KC), outside the file table, in two parts
  the program registers by address (3rdplus FUN_80090420, 3rdkorea FUN_80090900; 0xe4 = 228 clips):
      card 0x7F8000 (0x87f8000): 228 x {u32 12*i, u32 offset, u32 size}       the "lst"
      card 0x400000 (0x8400000): 228 x 12-byte parameters, then SPU ADPCM data  the "vas"
  Same clips in both mixes (Korea lowers the volume byte p[1] of most clips).
- euromix1: the same two parts as flash files data/vab/ddr3.lst and data/vab/ddr3.vas (104 clips,
  FUN_8008c964), every clip a byte-identical copy of a 3rdMIX PLUS clip.
- solo2000: standard VAB files sd/data/*.vab in the onboard flash, loaded by index from a name table
  (0x800adef4, 36 names); each VAB lists the sound codes it carries (u16 lists at 0x8001452c,
  0x40 bytes a VAB), and a code indexes a parameter table (0x80013bc4, 5 x i32: program, tone,
  note, volume, flags). The driver keys on with libsnd's note-to-pitch (_SsPitchFromNote).

Rate (the game's SPU pitch, 0x1000 = 44,100 Hz):
- 3rd-era banks: the player sets SpuVoiceAttr note = p[4] << 8 and sample_note = p[3] << 8 | p[5]
  (FUN_80093570, mask 0x600ef); libspu's _spu_note2pitch (FUN_80096254) turns (76, 62) vs note 60
  into pitch 0x688 = 18,002 Hz (nominal 18,000; a VAB tool's centre/fine for an 18 kHz sample)
  and (90, 57) into 0x2e7 = 8,000 Hz. Checked in MAME: 8 clips of a 3rdplus attract + stage run
  cross-correlate with the -wavwrite recording at 0.44-0.97 at 18,000 Hz and <= 0.27 at 17,000,
  17,640, 18,500, 19,000, 20,000 or 22,050 Hz.
- Solo 2000: most tones are keyed an octave below their centre: pitch 0x800 = 22,050 Hz; game2
  tones 5-10 and end.vab are centred a semitone higher in their VABs: pitch 0x78d = 20,812 Hz.
  MAME (a Solo run's recording) matches dj_* at 22,050 and game2 0x34/0x36 and end 0x47 at 20,812 Hz.

Slot: the bank index (3rd-era: the clip number the program passes to its player), or for Solo the
sound code (the program's own number, 0x00-0x50).
"""
import hashlib
import os
import struct
import sys
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "..", "lib", "k573tools", "k573"))   # the shared k573 library (git submodule)
sys.path.insert(0, os.path.join(HERE, "..", "mixes"))

from spubank import decode  # noqa: E402

MIXES = ("3rdplus", "3rdkorea", "euromix1", "solo2000")
LOAD = 0x80010000

# 3rd-era SPU banks: card image, lst address, vas address, clip count (from the program).
BANK = {
    "3rdplus": dict(card="IN/3PC", lst=0x7F8000, vas=0x400000, count=228),
    "3rdkorea": dict(card="IN/3KC", lst=0x7F8000, vas=0x400000, count=228),
    "euromix1": dict(flash=("data/vab/ddr3.lst", "data/vab/ddr3.vas"), count=104),
}

# Kind per 3rd-era slot. Voices are everything the player sends in its voice group (flag byte
# 0x02, FUN_80090534); effects are the slots it sends without (0xcb-0xd8, 0xdf-0xe1), the crowd
# loops the gameplay code plays by gauge (0xd9-0xde) and the two channels of the test menu's
# stereo sound check (0xe2 at pan 0, 0xe3 at pan 0x7f, both keyed at once by 3rdplus FUN_80031864).
SFX_3RD = set(range(0xCB, 0xD9)) | set(range(0xD9, 0xDF)) | set(range(0xDF, 0xE2))
MUSIC_3RD = {0xE2, 0xE3}

# Solo 2000: VAB name table, per-VAB code lists, parameter table, pitch tables.
SOLO = dict(names=0x800ADEF4, nvab=36, lists=0x8001452C, list_stride=0x40, params=0x80013BC4,
            pstride=0x14, ntab=0x800AE340, ftab=0x800AE358, exe_name="solo2000")
# Kind by VAB (from the call sites, Source/agents/voice/older.md). dj_* are the DJ's lines,
# game1/game2 the in-game comment sets, end the closing voice; jochu, monitor, close and scale are
# system effects; multi is the waiting-for-players jingle. in_demo/out_demo are the menu sounds:
# the program keys them on cursor moves, option +/-, toggles and list scrolls (FUN_80045f50,
# FUN_80046388, FUN_80047ae4, FUN_800481dc) and 0x0c on entering attract state 0x14, so they are
# sfx even though the names suggest demo voice.
SOLO_VOICE = {"game1.vab", "game2.vab", "end.vab"} | {
    f"dj_{k}.vab" for k in ("slct1", "slct2", "slct3", "slct4", "slct5", "slct6", "slct7", "st_c1", "st_c2",
                            "st_c3", "st_c4", "st_c5", "clr1", "clr2", "clr3", "clr4", "chr1", "chr2", "chr3",
                            "chr4", "chr5", "fail1", "fail2", "fail3", "fail4", "fail5")}
SOLO_MUSIC = {"multi.vab"}


def _source():
    return os.environ.get("DDRSHINE_SOURCE") or os.path.join(HERE, "..", "..", "Source")


def _cache(mix, name, make):
    path = os.path.join(_source(), "cache", "voice", mix, name)
    if os.path.exists(path):
        return open(path, "rb").read()
    data = make()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, "wb").write(data)
    return data


def _iso():
    import superdisc
    from iso9660 import Iso
    return Iso(superdisc.DVD)


def _flashfs(mix):
    import ddrfs
    import superdisc
    g = _cache(mix, "onboard.bin", lambda: _iso().read_file("IN/" + superdisc.MIXES[mix]["g"]))
    c = superdisc.MIXES[mix]["c"]
    card = _cache(mix, "card.bin", lambda: _iso().read_file("IN/" + c)) if c else b"\0" * 16
    return ddrfs.FlashFS(g, card)


def _read(fs, name):
    import konami_lz
    sec, dev, flags, size = fs.entry(name)
    data = fs.raw(name)
    return konami_lz.decompress(data) if flags & 0xFF == 1 else data


def _program(fs):
    """The game program (the flash file that starts 'PS-X EXE'), without its 0x800 header."""
    return next(r for r in (fs.raw(h) for h in fs.table) if r[:8] == b"PS-X EXE")[0x800:]


def note2pitch(center, fine, note, note_fine=0, ntab=None, ftab=None):
    """libspu/libsnd note-to-pitch (3rdplus FUN_80096254, Solo FUN_80056e..): the SPU pitch for a
    sample whose centre is (center, fine/128) keyed at note. Tables are the program's own (the
    standard 12 semitone and 128 fine steps); 0x1000 = 44,100 Hz."""
    f = fine + note_fine
    semi = note + f // 128 - center
    f %= 128
    octv, n = semi // 12 - 2, semi % 12
    if octv >= 0:
        return 0x3FFF
    k = -octv
    return (((ntab[n] * ftab[f]) >> 16) + (1 << (k - 1))) >> k


def _tables(prog, ntab, ftab):
    return (struct.unpack_from("<12H", prog, ntab - LOAD), struct.unpack_from("<128H", prog, ftab - LOAD))


def nominal(pitch):
    """A pitch's rate in Hz, snapped to the round rate the clip was made at when within 0.1 %."""
    hz = 44100 * pitch / 0x1000
    for r in (8000, 11025, 16000, 18000, 22050, 32000, 44100):
        if abs(hz - r) / r < 0.001:
            return r
    return round(hz)


# ---------------------------------------------------------------- 3rd-era SPU banks

def bank(mix):
    """[{slot, params (12 bytes), adpcm, pitch}] of a 3rd-era mix's bank."""
    cfg = BANK[mix]
    fs = _flashfs(mix)
    prog = _program(fs)
    if "flash" in cfg:
        lst, vas = (_read(fs, n) for n in cfg["flash"])
    else:
        card = fs.card
        lst = card[cfg["lst"]:cfg["lst"] + 12 * cfg["count"]]
        n = cfg["count"]
        end = max(struct.unpack_from("<I", lst, 12 * i + 4)[0] + struct.unpack_from("<I", lst, 12 * i + 8)[0]
                  for i in range(n))
        vas = card[cfg["vas"]:cfg["vas"] + 12 * n + end]
    n = cfg["count"]
    # the pitch tables: the standard note table is in every program; find it
    ntab_at = prog.find(struct.pack("<4H", 0x8000, 0x879C, 0x8FAC, 0x9837))
    nt = struct.unpack_from("<12H", prog, ntab_at)
    ft = struct.unpack_from("<128H", prog, ntab_at + 24)
    out = []
    for i in range(n):
        k, off, size = struct.unpack_from("<3I", lst, 12 * i)
        if k != 12 * i:
            raise ValueError(f"{mix}: lst entry {i} reads {k}")
        p = vas[12 * i:12 * i + 12]
        data = vas[12 * n + off:12 * n + off + size]
        pitch = note2pitch(p[3], p[5], p[4], 0, nt, ft)
        out.append(dict(slot=i, params=p, adpcm=data, pitch=pitch))
    return out


def _kind_3rd(mix, slot, sha=None):
    if mix == "euromix1":
        slot = euro_to_3rd().get(slot, slot)
    if slot in MUSIC_3RD:
        return "music"
    return "sfx" if slot in SFX_3RD else "voice"


_E2T = None


def euro_to_3rd():
    """{euromix1 slot: 3rdplus slot} by identical ADPCM (every Euro Mix clip is a 3rd PLUS clip)."""
    global _E2T
    if _E2T is None:
        third = {hashlib.sha1(c["adpcm"]).digest(): c["slot"] for c in bank("3rdplus")}
        _E2T = {c["slot"]: third.get(hashlib.sha1(c["adpcm"]).digest()) for c in bank("euromix1")}
    return _E2T


# ---------------------------------------------------------------- Solo 2000 VABs

def parse_vab(b):
    """{'tones': [{prog, tone, vag, center, shift, min, max}], 'vags': [ADPCM, index 0 empty]}"""
    if b[:4] != b"pBAV":
        raise ValueError("not a VAB")
    ps, ts, vs = struct.unpack_from("<HHH", b, 0x12)
    progs = [i for i in range(128) if b[32 + 16 * i]]
    tones = []
    for k, p in enumerate(progs):
        for t in range(b[32 + 16 * p]):
            o = 32 + 2048 + (k * 16 + t) * 32
            tones.append(dict(prog=p, tone=t, vag=struct.unpack_from("<h", b, o + 22)[0], center=b[o + 4],
                              shift=b[o + 5], min=b[o + 6], max=b[o + 7]))
    so = 32 + 2048 + ps * 16 * 32
    sizes = [x * 8 for x in struct.unpack_from("<256H", b, so)]
    vags, o = [], so + 512
    for i in range(vs + 1):
        vags.append(b[o:o + sizes[i]])
        o += sizes[i]
    return dict(tones=tones, vags=vags)


def solo_sounds():
    """[{slot (code), vab, vab_index, tone, note, volume, center, shift, pitch, adpcm}] for Solo 2000."""
    fs = _flashfs("solo2000")
    prog = _program(fs)
    u32 = lambda a: struct.unpack_from("<I", prog, a - LOAD)[0]  # noqa: E731
    cstr = lambda a: prog[a - LOAD:prog.index(b"\0", a - LOAD)].decode("latin1")  # noqa: E731
    nt, ft = _tables(prog, SOLO["ntab"], SOLO["ftab"])
    out = []
    for i in range(SOLO["nvab"]):
        path = cstr(u32(SOLO["names"] + 4 * i))
        vab = parse_vab(_read(fs, path))
        a = SOLO["lists"] + SOLO["list_stride"] * i - LOAD
        codes = []
        while True:
            c = struct.unpack_from("<H", prog, a + 2 * len(codes))[0]
            if c == 0xFFFF:
                break
            codes.append(c)
        for code in codes:
            pg, tone, note, vol, flags = struct.unpack_from("<5i", prog, SOLO["params"] + SOLO["pstride"] * code - LOAD)
            # the driver keys on by tone index (SsUtKeyOn-style, FUN_80055e2c), pitch from that tone's
            # centre: end.vab's tones are centred a semitone above the notes the program keys them
            # at (it plays them at 20,812 Hz); scale.vab codes 0x4a-0x50 name tones it doesn't have
            # (no VAG: the driver refuses them), so they are left out.
            t = next((x for x in vab["tones"] if x["tone"] == tone and x["prog"] == pg), None)
            if t is None or not t["vag"]:
                continue
            pitch = note2pitch(t["center"], t["shift"], note, 0, nt, ft)
            out.append(dict(slot=code, vab=path.split("/")[-1], vab_index=i, tone=t["tone"], note=note,
                            volume=vol, flags=flags, center=t["center"], shift=t["shift"], pitch=pitch,
                            adpcm=vab["vags"][t["vag"]]))
    return out


def _kind_solo(vab):
    if vab in SOLO_VOICE:
        return "voice"
    return "music" if vab in SOLO_MUSIC else "sfx"


# ---------------------------------------------------------------- the module interface

def clips(mix, with_meta=False):
    """[{slot, pcm (s16le mono), rate (Hz, as the game plays it), kind}] for every clip of a mix."""
    if mix not in MIXES:
        raise ValueError(f"{mix}: not a 3rd-era mix ({', '.join(MIXES)})")
    out = []
    if mix == "solo2000":
        for s in solo_sounds():
            pcm = decode(s["adpcm"])
            c = dict(slot=s["slot"], pcm=struct.pack(f"<{len(pcm)}h", *pcm), rate=nominal(s["pitch"]),
                     kind=_kind_solo(s["vab"]))
            if with_meta:
                c.update({k: s[k] for k in ("vab", "tone", "note", "volume", "center", "shift", "pitch")})
                c["sha"] = hashlib.sha1(s["adpcm"]).hexdigest()[:12]
            out.append(c)
        return out
    e2t = euro_to_3rd() if mix == "euromix1" else {}
    for b in bank(mix):
        pcm = decode(b["adpcm"])
        c = dict(slot=b["slot"], pcm=struct.pack(f"<{len(pcm)}h", *pcm), rate=nominal(b["pitch"]),
                 kind=_kind_3rd(mix, b["slot"]))
        if with_meta:
            c.update(params=b["params"].hex(), pitch=b["pitch"], sha=hashlib.sha1(b["adpcm"]).hexdigest()[:12])
            if mix == "euromix1":
                c["third"] = e2t.get(b["slot"])
        out.append(c)
    return out


def main(argv):
    if len(argv) < 2 or argv[0] not in ("list", "wav"):
        raise SystemExit(__doc__)
    mix = argv[1]
    cs = clips(mix, with_meta=True)
    if argv[0] == "list":
        kinds = {k: sum(c["kind"] == k for c in cs) for k in ("voice", "sfx", "music")}
        print(f"{mix}: {len(cs)} clips ({', '.join(f'{v} {k}' for k, v in kinds.items())})")
        for c in cs:
            secs = len(c["pcm"]) / 2 / c["rate"]
            extra = (f"{c['vab']:14} t{c['tone']:<2} note {c['note']:3} centre {c['center']:3}+{c['shift']:<3}"
                     if mix == "solo2000" else f"params {c['params']}" + (
                         f"  = 3rdplus {c['third']}" if mix == "euromix1" else ""))
            print(f"{c['slot']:4} {c['kind']:5} {c['rate']:6} Hz {secs:6.2f} s  pitch {c['pitch']:#06x}  {extra}")
        return
    out = argv[2]
    os.makedirs(out, exist_ok=True)
    for c in cs:
        tag = f"_{c['vab'][:-4]}_{c['tone']}" if mix == "solo2000" else ""
        w = wave.open(os.path.join(out, f"{mix}_{c['slot']:03}{tag}.wav"), "wb")
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(c["rate"])
        w.writeframes(c["pcm"])
        w.close()
    print(f"{len(cs)} WAVs in {out}")


if __name__ == "__main__":
    main(sys.argv[1:])
