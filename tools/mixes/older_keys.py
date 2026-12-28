"""Recover the 573 digital-audio keys (k1, k2, k3) of an encrypted MP3 by known plaintext.

3rd-era mixes keep their audio as /<folder>/Dnnnn.DAT, encrypted with the same cipher as
Extreme (MAME k573fpga decrypt_default, ported in tools/disc/k573mp3.py), but the program
writes the keys itself instead of reading data/mp3/mp3_tab.bin. These files were encoded
with GOGO, whose first frames are padded with the text "GOGOGOGO...", so a run of known
plaintext words sits within the first ~100 bytes.

Search: for a window of words assumed to be "GOGO", word 0 of the window fixes the derived
key dk = bitswap(k1 ^ k2) and k3 to ~256 pairs; each pair and each of the 65536 k1 values fixes
k2, and the following words weed out the rest. Then the state is stepped back to word 0.

    python tools/mixes/older_keys.py <file.DAT> [...]
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "disc"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "lib", "k573tools", "k573"))   # the shared k573 library (git submodule)
import k573mp3  # noqa: E402

PERM_DK = (15, 13, 14, 12, 11, 10, 9, 7, 8, 6, 5, 4, 3, 1, 2, 0)
PERM_K3 = (7, 0, 6, 1, 5, 2, 4, 3, 3, 4, 2, 5, 1, 6, 0, 7)


def _bitswap_np(v, perm):
    r = np.zeros_like(v)
    for b in perm:
        r = (r << 1) | ((v >> b) & 1)
    return r


def _common_np(data, key):
    # swap bit pairs where key bit (2j+1) is set, then invert even bits per key & 0x5555
    m = key & 0xAAAA
    m = m | (m >> 1)
    s = ((data >> 1) & 0x5555) | ((data << 1) & 0xAAAA)
    data = (data & ~m & 0xFFFF) | (s & m)
    return data ^ (key & 0x5555)


_INV = [0] * 16
for _i, _b in enumerate(PERM_DK):
    _INV[_b] = 15 - _i


def _unswap_dk(dk):
    """inverse of bitswap(x, PERM_DK): returns x with bitswap(x) == dk"""
    x = 0
    for b in range(16):
        if (dk >> _INV[b]) & 1:
            x |= 1 << b
    return x


G3 = np.array([k573mp3._bitswap16(k, *PERM_K3) for k in range(256)], dtype=np.int64)
ALL16 = np.arange(65536, dtype=np.int64)


def _word(buf, i):
    return buf[2 * i] | (buf[2 * i + 1] << 8)


def _step(k1, k2):
    rot = ((k1 >> 14) ^ (k1 >> 15)) & 1
    k2 = np.where(rot == 1, ((k2 << 1) | (k2 >> 15)) & 0xFFFF, k2)
    k1 = (k1 & 0x8000) | ((k1 << 1) & 0x7FFE) | ((k1 >> 14) & 1)
    return k1, k2


def _back(k1, k2):
    """inverse of one key step (scalar)"""
    k1p = (k1 & 0x8000) | ((k1 >> 1) & 0x3FFF) | ((k1 & 1) << 14)
    if ((k1p >> 14) ^ (k1p >> 15)) & 1:
        k2 = ((k2 >> 1) | ((k2 & 1) << 15)) & 0xFFFF
    return k1p, k2


def search_window(buf, start, plain_words, check=12):
    """Keys at word `start` assuming plaintext words `plain_words` from there."""
    c0, p0 = _word(buf, start), plain_words[0]
    found = []
    dec = _common_np(np.full(65536, c0, dtype=np.int64), ALL16)  # for each dk
    for k3 in range(256):
        dks = ALL16[(dec ^ G3[k3]) == p0]
        for dk in dks:
            k1 = ALL16.copy()
            k2 = k1 ^ _unswap_dk(int(dk))
            ok = np.ones(65536, dtype=bool)
            a, b = k1, k2
            for j in range(1, check):
                a, b = _step(a, b)
                d = _bitswap_np(a ^ b, PERM_DK)
                w = _common_np(np.full(65536, _word(buf, start + j), dtype=np.int64), d) ^ G3[(k3 + j) & 0xFF]
                ok &= (w == plain_words[j % len(plain_words)])
                if not ok.any():
                    break
            for idx in np.nonzero(ok)[0]:
                found.append((int(k1[idx]), int(k2[idx]), k3))
    return found


def keys_at_zero(k1, k2, k3, start):
    for _ in range(start):
        k1, k2 = _back(k1, k2)
    return k1, k2, (k3 - start) & 0xFF


def find_keys(buf, max_start=80):
    """Try each word offset as the start of a GOGO run; return (k1, k2, k3) for word 0."""
    for start in range(4, max_start):
        for pat in ((0x474F, 0x474F), (0x4F47, 0x4F47)):
            # quick filter needs the window to really be GOGO; search a short window first
            cands = search_window(buf, start, pat, check=10)
            for k1, k2, k3 in cands:
                z = keys_at_zero(k1, k2, k3, start)
                head = k573mp3.decrypt(buf[:256], *z)
                if b"GOGOGOGO" in head and b"\xff\xfb" in head[:64] or b"\xff\xf3" in head[:64]:
                    return z
    return None


def main(argv):
    for p in argv:
        buf = open(p, "rb").read(4096)
        print(p, find_keys(buf))


if __name__ == "__main__":
    main(sys.argv[1:])
