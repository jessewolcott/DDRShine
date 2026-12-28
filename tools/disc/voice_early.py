"""Voice and sound effects of the early Dancing Stage engine: Disney's Rave (dr), DREAMS COME TRUE (dct),
TRUE KiSS DESTiNATiON (tkd).

    python tools/disc/voice_early.py list MIX          # every clip: slot, VAB, tone, rate, length, kind
    python tools/disc/voice_early.py wav  MIX OUTDIR   # every clip as a mono WAV at the game's rate

Where the sound is (Source/agents/voice/early.md has the evidence):
- Not an SPU bank on a card: standard PlayStation VAB files (`pBAV`: header, 128 program
  attributes, tone attributes, VAG size table, SPU ADPCM) in the plain-name flash filesystem of
  the onboard image (tools/mixes/early_iffs.py): IN/DR and IN/DCT on the SuperDisc DVD, GN884JA.BIN
  on the TKD CD. Song music is k573 MP3 (dr, dct) or CD-DA (tkd); the menus' music too.
- The program loads a VAB into SPU RAM by its index in a name table and plays a sound by a
  16-bit code (0x2000 | n, 0x3000 | n for jingles): `play(code)` queues 0x7f000000 | code to a
  command queue that Konami's driver (`sd_tkd_lib`/`spu_tkd_lib`, built on libsnd) drains. Each
  VAB has a list of the codes it carries (u16, 0xffff-terminated), and code & 0xfff indexes a
  parameter table: program, tone, note, volume, flags.
- Rate: libsnd key-on (SsUtKeyOnV) turns (note, tone centre, tone fine) into the SPU pitch with the
  program's own note table (dr/dct: the old libsnd `_SsPitchFromNote` tables; tkd: the newer one).
  pitch 0x1000 = 44,100 Hz. Every voice VAB is keyed an octave below its centre: 22,050 Hz.

Slot = code & 0xfff, the game's own sound number (unique within a mix). VABs in the flash that no
name table entry loads (dr jochu_b, dct mode/system/system1/system2) get slots 0x400 + 16 x file
order + tone, rate as their twin in the other mix (`_ORPHAN_NOTE`).
"""
import os
import struct
import sys
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "..", "lib", "k573tools", "k573"))   # the shared k573 library (git submodule)
sys.path.insert(0, os.path.join(HERE, "..", "mixes"))

import early_iffs  # noqa: E402
from spubank import decode  # noqa: E402

MIXES = ("dr", "dct", "tkd")
LOAD = 0x80010000

# per mix: program text offset/size in the onboard image, VAB name table, code-list table,
# parameter table (stride, field width), the pitch routine's note tables, directory scan end.
CFG = {
    "dr": dict(exe=0x60800, size=0xBC800, names=0x800CA454, lists=0x800CA544, nvab=60,
               params=0x800166E0, stride=10, wide=False, pitch="old", ntab=0x800C9CF4,
               ftab=0x800C9D0C, live_end=early_iffs.LIVE_END),
    "dct": dict(exe=0x824, size=0xE3800, names=0x800EFC04, lists=0x800EFCD0, nvab=51,
                params=0x8001648C, stride=10, wide=False, pitch="old", ntab=0x800EF4A4,
                ftab=0x800EF4BC, live_end=None),
    "tkd": dict(exe=0x824, size=0xAB800, names=0x800BA680, lists=0x800BB108, nvab=42,
                params=0x80016D38, stride=0x1C, wide=True, pitch="new", ntab=0x800BA788,
                ftab=None, live_end=None),
}

# Kind of each VAB's sounds (from the call sites and the audio: early.md). Anything not listed: sfx.
VOICE_VABS = {
    "dr": {"voice_1a.vab", "voice_1b.vab", "voice_2.vab", "voice_3a.vab", "voice_3b.vab", "voice_3c.vab"},
    "dct": {"info.vab", "select.vab", "over1.vab", "over2.vab", "mode2.vab",
            "dance1_a.vab", "dance1_b.vab", "dance1_c.vab", "dance1_f.vab",
            "dance2_a.vab", "dance2_b.vab", "dance2_c.vab", "dance2_f.vab", "game1.vab", "game2.vab",
            "finis1_a.vab", "finis1bc.vab", "finis1_d.vab", "finis1_e.vab", "finis1_f.vab", "finis1_g.vab",
            "finis1_h.vab", "finis1_i.vab", "finis1_j.vab", "finis2_a.vab", "finis2bc.vab", "finis2_d.vab",
            "finis2_e.vab", "finis2_f.vab", "finis2_g.vab", "finis2_h.vab", "finis2_i.vab", "finis2_j.vab",
            "mode.vab"},
}
VOICE_VABS["tkd"] = (VOICE_VABS["dct"] - {"mode2.vab"}) | {"tk.vab"}
# Jingles: result fanfares (result*.vab, 0x3000 codes), the beat loops and the how-to-play
# background (sousa = 操作, "controls"). Everything else not a voice is an effect: the resident
# menu banks (jochu = 常駐 "resident", system*.vab), the logo sounds (dr konami.vab, dct/tkd
# demo.vab: unvoiced, played on the Konami logo), fireworks, thunder, the scale, the timer.
MUSIC_VABS = {"result.vab", "result2.vab", "result3.vab", "result4.vab", "result5.vab", "beat1.vab",
              "beat2.vab", "beat3.vab", "beat4.vab", "beat5-2+.vab", "beat6.vab", "beat7.vab", "sousa.vab"}
# single tones of a voice VAB that are effects: select.vab tone 0 (44.1 kHz, the Select Music
# wheel's move sound: tkd FUN_8003ae14 plays it on menu left/right)
SFX_TONES = {("select.vab", 0)}
# Orphan VABs (in flash, in no name table): the note their tone t is keyed at, from the twin VAB
# the other mix does load (dct mode.vab = tkd mode.vab; system*.vab = system3/tkd system.vab).
_ORPHAN_NOTE = {"mode.vab": lambda t: 24 + t, "system.vab": lambda t: 24 + t,
                "system1.vab": lambda t: 24 + t, "system2.vab": lambda t: 24 + t,
                "jochu_b.vab": lambda t: 60}


def _source():
    return os.environ.get("DDRSHINE_SOURCE") or os.path.join(HERE, "..", "..", "Source")


def image(mix):
    """The 16 MB onboard flash image (cached under Source/cache/voice/<mix>/onboard.bin)."""
    cache = os.path.join(_source(), "cache", "voice", mix, "onboard.bin")
    if os.path.exists(cache):
        return open(cache, "rb").read()
    if mix == "tkd":
        import tkd
        img = tkd.Tkd().image
    else:
        from superdisc import DVD
        from iso9660 import Iso
        img = Iso(DVD).read_file({"dr": "IN/DR", "dct": "IN/DCT"}[mix])
    os.makedirs(os.path.dirname(cache), exist_ok=True)
    open(cache, "wb").write(img)
    return img


def parse_vab(b):
    """{'tones': [{prog, tone, vag, center, shift, min, max}], 'vags': [ADPCM bytes, index 0 empty]}"""
    if b[:4] != b"pBAV":
        raise ValueError("not a VAB")
    ps, ts, vs = struct.unpack_from("<HHH", b, 0x12)
    progs = [i for i in range(128) if b[32 + 16 * i]]       # programs with tones
    tones = []
    for k, p in enumerate(progs):
        for t in range(b[32 + 16 * p]):
            o = 32 + 2048 + (k * 16 + t) * 32
            center, shift, mn, mx = b[o + 4], b[o + 5], b[o + 6], b[o + 7]
            vag = struct.unpack_from("<h", b, o + 22)[0]
            tones.append(dict(prog=p, tone=t, vag=vag, center=center, shift=shift, min=mn, max=mx))
    so = 32 + 2048 + ps * 16 * 32
    sizes = [x * 8 for x in struct.unpack_from("<256H", b, so)]
    vags, o = [], so + 512
    for i in range(vs + 1):
        vags.append(b[o:o + sizes[i]])
        o += sizes[i]
    return dict(tones=tones, vags=vags)


class Program:
    """The mix's program: VAB name table, code lists, parameter table and pitch routine."""

    def __init__(self, mix, img):
        c = self.c = CFG[mix]
        self.mix = mix
        self.b = img[c["exe"]:c["exe"] + c["size"]]

    def u32(self, a):
        return struct.unpack_from("<I", self.b, a - LOAD)[0]

    def cstr(self, a):
        o = a - LOAD
        return self.b[o:self.b.index(b"\0", o)].decode("latin1")

    def vab_names(self):
        return [self.cstr(self.u32(self.c["names"] + 4 * i)) for i in range(self.c["nvab"])]

    def codes(self, i):
        """The codes VAB i registers. The lists run on into the next VAB's list where the programmer
        left out a terminator (dr voice_1a..voice_3c); own_codes() cuts them back."""
        a, out = self.u32(self.c["lists"] + 4 * i) - LOAD, []
        while True:
            v = struct.unpack_from("<H", self.b, a + 2 * len(out))[0]
            if v == 0xFFFF:
                return out
            out.append(v)

    def params(self, code):
        """(program, tone, note, volume, flags) of a sound code."""
        a = self.c["params"] + (code & 0xFFF) * self.c["stride"] - LOAD
        return struct.unpack_from("<5i" if self.c["wide"] else "<5h", self.b, a)

    def pitch(self, note, center, shift, fine=0):
        """SPU pitch the driver computes for key-on (0x1000 = 44,100 Hz)."""
        c = self.c
        if c["pitch"] == "old":            # dr/dct FUN_800886a0: _SsPitchFromNote
            f = shift + fine
            semi = note + f // 128 - center
            f %= 128
            octv, n = semi // 12 - 2, semi % 12
            nt = struct.unpack_from("<H", self.b, c["ntab"] - LOAD + 2 * n)[0]
            ft = struct.unpack_from("<H", self.b, c["ftab"] - LOAD + 2 * f)[0]
            if octv >= 0:
                return 0x3FFF
            k = -octv
            return (((nt * ft) >> 16) + (1 << (k - 1))) >> k
        # tkd FUN_8008db0c: newer libsnd, 16 steps a semitone
        u = (fine + shift) >> 3
        carry = 1 if u > 15 else 0
        u -= 16 * carry
        s = note + 60 - center + carry
        octv, n = s // 12 - 5, s % 12
        v = struct.unpack_from("<H", self.b, c["ntab"] - LOAD + 2 * (n * 16 + u))[0]
        return (v << octv if octv > 0 else v >> -octv) & 0xFFFF


def rate_of(pitch):
    return round(44100 * pitch / 0x1000)


def own_codes(prog, names):
    """{vab index: [codes]}: each VAB's codes. Some lists run on into the next VAB's (dr voice_1a..3c,
    where the terminator was left out); a list ends where a (tone, note) pair repeats."""
    out = {}
    for i in range(len(names)):
        own, keys = [], set()
        for c in prog.codes(i):
            p = prog.params(c)
            if (p[0], p[1], p[2]) in keys:
                break
            keys.add((p[0], p[1], p[2]))
            own.append(c)
        out[i] = own
    return out


def _kind(mix, vab, tone=None):
    if (vab, tone) in SFX_TONES:
        return "sfx"
    if vab in VOICE_VABS[mix]:
        return "voice"
    return "music" if vab in MUSIC_VABS else "sfx"


def clips(mix, with_meta=False):
    if mix not in MIXES:
        raise ValueError(f"{mix}: not an early-engine mix ({', '.join(MIXES)})")
    img = image(mix)
    prog = Program(mix, img)
    table = early_iffs.directory(img, CFG[mix]["live_end"] or len(img))
    names = prog.vab_names()
    present = {n: parse_vab(early_iffs.read(img, n, table)) for n in table if n.endswith(".vab")}
    out = []
    used = set()
    for i, codes in own_codes(prog, names).items():
        nm = names[i]
        if nm not in present:
            continue                        # named by the shared engine code, not in this mix's flash
        v = present[nm]
        for code in codes:
            p, t, note, vol, flags = prog.params(code)
            tone = next((x for x in v["tones"] if x["prog"] == p and x["tone"] == t), None)
            if tone is None:
                continue
            pitch = prog.pitch(note, tone["center"], tone["shift"])
            pcm = decode(v["vags"][tone["vag"]])
            slot = code & 0xFFF if code & 0xFFF not in used else 0x200 + (code & 0xFFF)
            used.add(slot)
            c = {"slot": slot, "pcm": struct.pack(f"<{len(pcm)}h", *pcm), "rate": rate_of(pitch),
                 "kind": _kind(mix, nm, t)}
            if with_meta:
                c.update(vab=nm, vab_index=i, code=code, tone=t, vag=tone["vag"], note=note,
                         center=tone["center"], shift=tone["shift"], pitch=pitch, volume=vol, flags=flags,
                         sha=__import__("hashlib").sha1(v["vags"][tone["vag"]]).hexdigest()[:12])
            out.append(c)
    # orphans: VABs in the flash that no name table entry loads
    for k, nm in enumerate(sorted(n for n in present if n not in names)):
        v = present[nm]
        for tone in v["tones"]:
            note = _ORPHAN_NOTE.get(nm, lambda t: tone["center"] - 12)(tone["tone"])
            pitch = prog.pitch(note, tone["center"], tone["shift"])
            pcm = decode(v["vags"][tone["vag"]])
            c = {"slot": 0x400 + 16 * k + tone["tone"], "pcm": struct.pack(f"<{len(pcm)}h", *pcm),
                 "rate": rate_of(pitch), "kind": _kind(mix, nm, tone["tone"])}
            if with_meta:
                c.update(vab=nm, vab_index=None, code=None, tone=tone["tone"], vag=tone["vag"], note=note,
                         center=tone["center"], shift=tone["shift"], pitch=pitch, volume=None, flags=None,
                         sha=__import__("hashlib").sha1(v["vags"][tone["vag"]]).hexdigest()[:12])
            out.append(c)
    return sorted(out, key=lambda c: c["slot"])


def main(argv):
    if len(argv) < 2 or argv[0] not in ("list", "wav"):
        raise SystemExit(__doc__)
    mix = argv[1]
    cs = clips(mix, with_meta=True)
    if argv[0] == "list":
        nv = sum(c["kind"] == "voice" for c in cs)
        print(f"{mix}: {len(cs)} clips ({nv} voice)")
        for c in cs:
            secs = len(c["pcm"]) / 2 / c["rate"]
            code = f"{c['code']:#06x}" if c["code"] is not None else "  --  "
            print(f"{c['slot']:#05x} {code} {c['kind']:5} {c['vab']:14} t{c['tone']:<2} note {c['note']:3} "
                  f"centre {c['center']:3}+{c['shift']:<3} pitch {c['pitch']:#06x} {c['rate']:6} Hz {secs:6.2f} s")
        return
    out = argv[2]
    os.makedirs(out, exist_ok=True)
    for c in cs:
        w = wave.open(os.path.join(out, f"{mix}_{c['slot']:03x}_{c['vab'][:-4]}_{c['tone']}.wav"), "wb")
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(c["rate"])
        w.writeframes(c["pcm"])
        w.close()
    print(f"{len(cs)} WAVs in {out}")


if __name__ == "__main__":
    main(sys.argv[1:])
