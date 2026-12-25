"""The SPU sound bank (announcer voice + sound effects) on a 573 DDR PC card.

The bank sits on the PC card outside the file table; each program registers it with a fixed
address (docs/sound.md). Layout:

    u32 count
    count x {u32 12*i, u32 offset, u32 size}      directory (offset from the data start)
    count x 12 bytes                              per-clip parameters (p[0] 0 = SPU-resident,
                                                  p[1] volume, p[3]/p[4] sound numbers,
                                                  p[5] 0x39 = EXTREME voice, p[8:12] ADSR)
    data                                          SPU ADPCM, 16-byte blocks, 16 kHz mono

Usage:
    python spubank.py list  MIX [CARD_IMAGE]          # clip table
    python spubank.py wav   MIX OUTDIR [CARD_IMAGE]   # every clip as 16 kHz mono WAV
    python spubank.py compare                         # identical clips between the five engines
CARD_IMAGE defaults to Source/refs/ws-<mix>/base/<card>. The CLI writes nothing but WAVs; the build
writes a bank with write() (tools/announcer.py, build --announcer).
"""
import hashlib
import os
import struct
import sys
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
SOURCE = os.environ.get("DDRSHINE_SOURCE") or os.path.join(HERE, "..", "..", "Source")

# mix: (card image name, card offset, clip count). The program passes 0x8000000 + window*0x400000
# + offset to the bank registration (EXTREME FUN_800b2894: 0x98c0000) and checks the count.
BANKS = {
    "extreme": ("8C", 0x18C0000, 151),
    "max2": ("7C", 0xC71800, 162),
    "max": ("6C", 0xC8A800, 158),
    "5th": ("5C", 0xD1C000, 120),
    "4thplus": ("4PC", 0xD1C000, 117),
}
RATE = 16000                      # observed: EXTREME clips match a MAME recording at 16 kHz
# Playback rate of each bank's program (observed in MAME: EXTREME 16 kHz, MAX2 22.05 kHz). The program
# plays every clip at its own rate, so a clip moved between engines must be resampled (convert()).
# 5th and 4th PLUS use an older driver that pitches each clip from its parameters (voices 22,050 Hz,
# some effects 18,000, loops 8,000): tools/disc/voice_newer.py gives their per-clip rates.
RATES = {"extreme": 16000, "max2": 22050, "max": 22050, "5th": 22050, "4thplus": 22050}
_F = [(0, 0), (60, 0), (115, -52), (98, -55), (122, -60)]


def card_path(mix):
    return os.path.join(SOURCE, "refs", f"ws-{mix}", "base", BANKS[mix][0])


def load(mix, card=None):
    img = open(card or card_path(mix), "rb").read()
    _, off, _ = BANKS[mix]
    n = struct.unpack_from("<I", img, off)[0]
    data0 = off + 4 + 24 * n
    clips = []
    for i in range(n):
        _, o, s = struct.unpack_from("<3I", img, off + 4 + 12 * i)
        p = img[off + 4 + 12 * n + 12 * i: off + 4 + 12 * n + 12 * i + 12]
        clips.append({"i": i, "offset": o, "size": s, "params": p, "data": img[data0 + o: data0 + o + s]})
    return clips


def kind(mix, clip):
    """'voice' or 'sfx' where the bank says so (EXTREME marks voices with p[5] = 0x39);
    otherwise '?' (MAX2/MAX/5th/4thPLUS don't mark them)."""
    if mix == "extreme":
        return "voice" if clip["params"][5] == 0x39 else "sfx"
    return "?"


RESIDENT_MAX = 100000            # FUN_800b295c: SPU-resident clips (params[0] == 0) total at most this
WINDOW = 0x400000                # the bank reader (FUN_80035904) never crosses a 4 MB card window


def pack(clips):
    """Bank bytes from clips ({"params": 12 bytes, "data": ADPCM}): the stock layout, each clip padded
    to 16 bytes. Packing the clips load() returns gives the stock bank back byte for byte."""
    n = len(clips)
    d1, d2, data = bytearray(), bytearray(), bytearray()
    for i, c in enumerate(clips):
        blob = c["data"] + b"\0" * (-len(c["data"]) % 16)
        d1 += struct.pack("<3I", 12 * i, len(data), len(blob))
        d2 += c["params"]
        data += blob
    return struct.pack("<I", n) + bytes(d1) + bytes(d2) + bytes(data)


def stock_size(mix, img):
    """Bytes the engine's stock bank spans in a card image (header + directory + data)."""
    off = BANKS[mix][1]
    n = struct.unpack_from("<I", img, off)[0]
    end = max(o + s for _, o, s in (struct.unpack_from("<3I", img, off + 4 + 12 * i) for i in range(n)))
    return 4 + 24 * n + end


def check(mix, clips):
    """Problems the program's boot check (FUN_800b295c) or the card window would turn into a silent
    game (all voice and effects off): count, empty clips, resident budget, window."""
    _, off, count = BANKS[mix]
    errs = []
    if len(clips) != count:
        errs.append(f"{len(clips)} clips; the {mix} program needs exactly {count}")
    if any(not c["data"] for c in clips):
        errs.append("empty clip(s): " + ", ".join(str(i) for i, c in enumerate(clips) if not c["data"]))
    res = sum(len(c["data"]) + (-len(c["data"]) % 16) for c in clips if c["params"][0] == 0)
    if res > RESIDENT_MAX:
        errs.append(f"SPU-resident clips total {res} bytes (at most {RESIDENT_MAX})")
    room = (off // WINDOW + 1) * WINDOW - off
    size = len(pack(clips))
    if size > room:
        errs.append(f"bank is {size:,} bytes; {room:,} fit before the 4 MB window ends at 0x{off + room:x}")
    return errs


def write(img, mix, clips):
    """Write a bank over the engine's own in a card image (bytearray). The stock extent past the new
    bank is blanked to 0xFF so the build can use it. Returns (start, end) card offsets."""
    errs = check(mix, clips)
    if errs:
        raise ValueError("; ".join(errs))
    off = BANKS[mix][1]
    old = stock_size(mix, img)
    blob = pack(clips)
    if len(blob) > old and img[off + old:off + len(blob)] != b"\xff" * (len(blob) - old):
        raise ValueError(f"the bank grows to 0x{off + len(blob):x} but the card isn't blank past 0x{off + old:x}")
    img[off:off + len(blob)] = blob
    if len(blob) < old:
        img[off + len(blob):off + old] = b"\xff" * (old - len(blob))
    return off, off + len(blob)


def _encode_block(x, s1, s2):
    """One 28-sample SPU ADPCM block: the filter/shift with the least error. Returns (16 bytes, s1, s2)."""
    best = None
    for fl, (f0, f1) in enumerate(_F):
        # shift from the largest residual against an unquantised prediction
        p1, p2, peak = s1, s2, 0
        for v in x:
            r = v - ((p1 * f0 + p2 * f1 + 32) >> 6)
            peak = max(peak, abs(r))
            p2, p1 = p1, v
        sh = 12
        while sh > 0 and peak > (7 << (12 - sh)):
            sh -= 1
        q1, q2, err, nibs = s1, s2, 0, []
        for v in x:
            pred = (q1 * f0 + q2 * f1 + 32) >> 6
            n = (v - pred) * (1 << sh)
            n = (n + (1 << 11)) >> 12 if n >= 0 else -((-n + (1 << 11)) >> 12)
            n = max(-8, min(7, n))
            d = max(-32768, min(32767, ((n << 12) >> sh) + pred))
            err += (v - d) ** 2
            nibs.append(n & 15)
            q2, q1 = q1, d
        if best is None or err < best[0]:
            best = (err, fl, sh, nibs, q1, q2)
    _, fl, sh, nibs, q1, q2 = best
    body = bytes(nibs[k] | nibs[k + 1] << 4 for k in range(0, 28, 2))
    return bytes([sh | fl << 4, 0]) + body, q1, q2


def encode(pcm, loop_start=True):
    """SPU ADPCM in the banks' clip layout: a silent block, the audio (flag 4 on its first block as in
    EXTREME's voices, flag 1 on its last), then the stock end block 00 07 77..."""
    pcm = list(pcm) + [0] * (-len(pcm) % 28)
    out = bytearray(16)
    s1 = s2 = 0
    for k in range(0, len(pcm), 28):
        blk, s1, s2 = _encode_block(pcm[k:k + 28], s1, s2)
        out += blk
    out[17] = 4 if loop_start else 0
    out[-15] |= 1
    return bytes(out) + bytes([0, 7]) + b"\x77" * 14


def resample(pcm, src, dst):
    """Band-limited resample (FFT) of a short clip."""
    import numpy as np
    x = np.asarray(pcm, dtype=np.float64)
    n = len(x)
    m = int(round(n * dst / src))
    pad = 1 << int(np.ceil(np.log2(n + 64)))
    big = int(round(pad * dst / src))
    X = np.fft.rfft(x, pad)
    Y = np.zeros(big // 2 + 1, dtype=complex)
    k = min(len(X), len(Y))
    Y[:k] = X[:k]
    y = np.fft.irfft(Y, big) * big / pad
    return [int(v) for v in np.clip(np.round(y[:m]), -32768, 32767)]


def convert(data, src_mix, dst_mix):
    """A clip's ADPCM from one bank, re-encoded at another bank's playback rate (same bytes if equal)."""
    if RATES[src_mix] == RATES[dst_mix]:
        return data
    pcm = decode(data)[28:]                     # the clip's own silent first block; encode() adds one
    return encode(resample(pcm, RATES[src_mix], RATES[dst_mix]), loop_start=dst_mix == "extreme")


def decode(adpcm):
    out, s1, s2 = [], 0, 0
    for k in range(0, len(adpcm) - 15, 16):
        blk = adpcm[k:k + 16]
        sh, fl = blk[0] & 15, min(blk[0] >> 4, 4)
        f0, f1 = _F[fl]
        for byte in blk[2:]:
            for nib in (byte & 15, byte >> 4):
                v = ((nib - 16 if nib >= 8 else nib) << 12) >> sh
                v = max(-32768, min(32767, v + ((s1 * f0 + s2 * f1 + 32) >> 6)))
                out.append(v)
                s2, s1 = s1, v
        if blk[1] & 1 and not blk[1] & 2:
            break
    return out


def main(argv):
    if not argv or argv[0] not in ("list", "wav", "compare"):
        raise SystemExit(__doc__)
    if argv[0] == "compare":
        sums = {m: {hashlib.sha1(c["data"]).hexdigest(): c["i"] for c in load(m)} for m in BANKS}
        for a in BANKS:
            print(a, ", ".join(f"{b} {len(set(sums[a]) & set(sums[b]))}" for b in BANKS if b != a))
        return
    mix = argv[1]
    card = argv[3] if argv[0] == "wav" and len(argv) > 3 else (argv[2] if argv[0] == "list" and len(argv) > 2 else None)
    clips = load(mix, card)
    if argv[0] == "list":
        total = sum(c["size"] for c in clips)
        print(f"{mix}: {len(clips)} clips, {total} bytes of ADPCM at card 0x{BANKS[mix][1]:x}")
        for c in clips:
            secs = len(c["data"]) // 16 * 28 / RATES[mix]
            print(f"{c['i']:4} {kind(mix, c):5} {c['size']:7} B {secs:6.2f} s  params {c['params'].hex()}")
        return
    out = argv[2]
    os.makedirs(out, exist_ok=True)
    for c in clips:
        pcm = decode(c["data"])
        w = wave.open(os.path.join(out, f"{mix}_{c['i']:03}.wav"), "wb")
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(RATES[mix])
        w.writeframes(struct.pack(f"<{len(pcm)}h", *pcm))
        w.close()
    print(f"{len(clips)} WAVs in {out}")


if __name__ == "__main__":
    main(sys.argv[1:])
