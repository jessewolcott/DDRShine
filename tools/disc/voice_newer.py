"""Announcer voice and sound effects of the SuperDisc's 4th/5th-era mixes and EuroMIX 2:
DDR 5thMIX (5th), DDR 4thMIX PLUS (4thplus), Dancing Stage EuroMIX 2 (euromix2).

    python tools/disc/voice_newer.py list MIX          # every clip: slot, kind, rate, length, params
    python tools/disc/voice_newer.py wav  MIX OUTDIR   # every clip as a mono WAV at the game's rate

Where the sound is (Source/agents/voice/newer.md has the evidence):

- All three keep one SPU bank on the PC card, outside the file table, in the layout tools/disc/spubank.py
  reads (u32 count, count x {12*i, offset, size}, count x 12-byte parameters, SPU ADPCM data):
      5th       IN/5C  card 0xD1C000 (registered as 0x8d1c000 at 0x800a5678), 120 clips
      4thplus   IN/4PC card 0xD1C000 (0x8d1c000 at 0x8009be58), 117 clips
      euromix2  IN/E2C card 0x1C40800 (0x9c40800 at 0x8009df74), 186 clips
  The slot is the bank index, which is the number the program passes to its clip player
  (5th FUN_800a5494, 4thplus FUN_8009bb24, euromix2 FUN_8009e32c).

Rate (the SPU pitch the game keys each clip at; 0x1000 = 44,100 Hz), read from the SPU voice
registers in MAME at every key-on and confirmed by correlating clips with the MAME recording:
- 5th, 4thplus: an older driver keys every clip at note 60 against the clip's own centre note
  (p[3]) and fine tune (p[5], 1/128 semitone), libspu's note-to-pitch: p[3] 0x48 -> pitch 0x800 =
  22,050 Hz (all voices), (0x4c, 0x3e) -> 0x688 = 18,000 Hz (5th's title call, menu effects),
  (0x5a, 0x39) -> 8,000 Hz, (0x66, 0x39) -> 4,000 Hz.
- euromix2: every clip at pitch 0x800 = 22,050 Hz (the MAX2/MAX driver; its parameters carry
  sound numbers, not notes).
"""
import os
import struct
import sys
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "..", "lib", "k573tools", "k573"))   # the shared k573 library (git submodule)
sys.path.insert(0, os.path.join(HERE, "..", "mixes"))

from spubank import decode  # noqa: E402

MIXES = ("5th", "4thplus", "euromix2")

# card image on the DVD, bank offset on the card, clip count (the program checks it at boot).
BANK = {
    "5th": dict(card="IN/5C", off=0xD1C000, count=120),
    "4thplus": dict(card="IN/4PC", off=0xD1C000, count=117),
    "euromix2": dict(card="IN/E2C", off=0x1C40800, count=186),
}

# Kind per slot (from the call sites; Source/agents/voice/newer.md). Everything else is "sfx".
VOICE = {
    # 0-81: the announcer (5th and 4th PLUS share these 82 clips byte for byte); 82: 5th's title call
    "5th": set(range(0, 83)),
    # 0-81 as 5th; 116: 4th PLUS's title call
    "4thplus": set(range(0, 82)) | {116},
    # 30-185 carry the voice ADSR (ff80e0df) like EXTREME's voices; 182 is the countdown-timer sound
    # (same recording as MAX2 158 / MAX 154), an effect in the voice range
    "euromix2": set(range(30, 186)) - {182},
}
# 5th 118/119, 4th PLUS 114/115: a pair of 16.5 s loops keyed together at 8 kHz (one panned each
# way, FUN_800a581c / FUN_800a58e8), like EXTREME's 148/149 (= euromix2 0/1): background loops.
MUSIC = {"5th": {118, 119}, "4thplus": {114, 115}, "euromix2": {0, 1}}


def _source():
    return os.environ.get("DDRSHINE_SOURCE") or os.path.join(HERE, "..", "..", "Source")


def _dvd_file(path):
    """A file from the SuperDisc DVD image, read-only."""
    import superdisc
    from iso9660 import Iso
    iso = Iso.__new__(Iso)                     # Iso() opens r+b; this reader only reads
    iso.path = superdisc.DVD
    iso.f = open(superdisc.DVD, "rb")
    try:
        pvd = iso._read(16, 1)
        if pvd[1:6] != b"CD001":
            raise ValueError(f"{superdisc.DVD}: not an ISO 9660 image")
        iso.root = pvd[156:156 + 34]
        return iso.read_file(path)
    finally:
        iso.f.close()


def card(mix):
    """The mix's PC card image (cached as Source/cache/voice/<mix>/card.bin)."""
    path = os.path.join(_source(), "cache", "voice", mix, "card.bin")
    if not os.path.exists(path):
        data = _dvd_file(BANK[mix]["card"])
        os.makedirs(os.path.dirname(path), exist_ok=True)
        open(path, "wb").write(data)
        return data
    return open(path, "rb").read()


def bank(mix):
    """[{slot, params (12 bytes), adpcm}] of a mix's bank."""
    cfg = BANK[mix]
    img, off = card(mix), cfg["off"]
    n = struct.unpack_from("<I", img, off)[0]
    if n != cfg["count"]:
        raise ValueError(f"{mix}: bank at 0x{off:x} has {n} clips, expected {cfg['count']}")
    d0 = off + 4 + 24 * n
    out = []
    for i in range(n):
        k, o, s = struct.unpack_from("<3I", img, off + 4 + 12 * i)
        if k != 12 * i:
            raise ValueError(f"{mix}: directory entry {i} reads {k}")
        p = img[off + 4 + 12 * n + 12 * i:off + 4 + 12 * n + 12 * i + 12]
        out.append(dict(slot=i, params=p, adpcm=img[d0 + o:d0 + o + s]))
    return out


# libspu's note-to-pitch tables (the standard ones, as in the 5th and 4th PLUS programs)
_NT = [0x8000, 0x879C, 0x8FAC, 0x9837, 0xA145, 0xAADC, 0xB504, 0xBFC8, 0xCB2F, 0xD744, 0xE411, 0xF1A1]
_FT = [int(0x8000 * 2 ** (k / (128 * 12))) for k in range(128)]  # truncated, as in the programs


def note2pitch(center, fine, note=60):
    """SPU pitch of a clip with centre note `center` (+ fine/128 semitone) keyed at `note`."""
    semi = note + fine // 128 - center
    f = fine % 128
    octv, n = semi // 12 - 2, semi % 12
    if octv >= 0:
        return 0x3FFF
    k = -octv
    return (((_NT[n] * _FT[f]) >> 16) + (1 << (k - 1))) >> k


def nominal(pitch):
    """A pitch's rate in Hz, snapped to the round rate the clip was made at when within 0.1 %."""
    hz = 44100 * pitch / 0x1000
    for r in (4000, 8000, 11025, 16000, 18000, 22050, 32000, 44100):
        if abs(hz - r) / r < 0.001:
            return r
    return round(hz)


def pitch_of(mix, params):
    if mix in ("5th", "4thplus"):
        return note2pitch(params[3], params[5])
    return 0x800


def kind(mix, slot):
    if slot in VOICE[mix]:
        return "voice"
    return "music" if slot in MUSIC[mix] else "sfx"


def clips(mix, with_meta=False):
    """[{slot, pcm (s16le mono), rate (Hz, as the game plays it), kind}] for every clip of a mix."""
    if mix not in MIXES:
        raise ValueError(f"{mix}: not one of {', '.join(MIXES)}")
    out = []
    for b in bank(mix):
        pcm = decode(b["adpcm"])
        pitch = pitch_of(mix, b["params"])
        c = dict(slot=b["slot"], pcm=struct.pack(f"<{len(pcm)}h", *pcm), rate=nominal(pitch),
                 kind=kind(mix, b["slot"]))
        if with_meta:
            c.update(params=b["params"].hex(), pitch=pitch, size=len(b["adpcm"]))
        out.append(c)
    return out


def main(argv):
    if len(argv) < 2 or argv[0] not in ("list", "wav"):
        raise SystemExit(__doc__)
    mix = argv[1]
    cs = clips(mix, with_meta=True)
    if argv[0] == "list":
        kinds = {k: sum(c["kind"] == k for c in cs) for k in ("voice", "sfx", "music")}
        print(f"{mix}: {len(cs)} clips ({', '.join(f'{v} {k}' for k, v in kinds.items())}) "
              f"at card 0x{BANK[mix]['off']:x} of {BANK[mix]['card']}")
        for c in cs:
            secs = len(c["pcm"]) / 2 / c["rate"]
            print(f"{c['slot']:4} {c['kind']:5} {c['rate']:6} Hz {secs:6.2f} s  pitch {c['pitch']:#06x}  "
                  f"params {c['params']}")
        return
    out = argv[2]
    os.makedirs(out, exist_ok=True)
    for c in cs:
        w = wave.open(os.path.join(out, f"{mix}_{c['slot']:03}.wav"), "wb")
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(c["rate"])
        w.writeframes(c["pcm"])
        w.close()
    print(f"{len(cs)} WAVs in {out}")


if __name__ == "__main__":
    main(sys.argv[1:])
