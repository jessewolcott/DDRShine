"""MP3 encryption used by the System 573 digital I/O board (DAT/*.DAT on the disc).

Ported from MAME's k573fpga_device::decrypt_default (src/mame/konami/k573fpga.cpp,
BSD-3-Clause, copyright-holders: windyfairy and the MAME project).

Keys come from data/mp3/mp3_tab.bin: 24-byte entries, bytes 0-1 key1 (LE),
2-3 key2 (LE), 4 key3, 5.. file name, byte 15 source (0 = CD /DAT/, 1 = flash data/mp3/enc/).
"""


def _bit(v, n):
    return (v >> n) & 1


def _bitswap16(v, *bits):
    r = 0
    for b in bits:
        r = (r << 1) | ((v >> b) & 1)
    return r


def _common(data, key):
    data = _bitswap16(
        data,
        15 - _bit(key, 15), 14 + _bit(key, 15), 13 - _bit(key, 13), 12 + _bit(key, 13),
        11 - _bit(key, 11), 10 + _bit(key, 11), 9 - _bit(key, 9), 8 + _bit(key, 9),
        7 - _bit(key, 7), 6 + _bit(key, 7), 5 - _bit(key, 5), 4 + _bit(key, 5),
        3 - _bit(key, 3), 2 + _bit(key, 3), 1 - _bit(key, 1), 0 + _bit(key, 1))
    return data ^ (key & 0x5555)


def decrypt(buf: bytes, k1: int, k2: int, k3: int) -> bytes:
    out = bytearray()
    for i in range(len(buf) // 2):
        w = buf[2 * i] | (buf[2 * i + 1] << 8)
        dk = _bitswap16(k1 ^ k2, 15, 13, 14, 12, 11, 10, 9, 7, 8, 6, 5, 4, 3, 1, 2, 0)
        w = _common(w, dk)
        w ^= _bitswap16(k3 & 0xFF, 7, 0, 6, 1, 5, 2, 4, 3, 3, 4, 2, 5, 1, 6, 0, 7)
        if _bit(k1, 14) ^ _bit(k1, 15):
            k2 = ((k2 << 1) | (k2 >> 15)) & 0xFFFF
        k1 = (k1 & 0x8000) | ((k1 << 1) & 0x7FFE) | ((k1 >> 14) & 1)
        k3 = (k3 + 1) & 0xFF
        out += bytes(((w >> 8) & 0xFF, w & 0xFF))
    return bytes(out)


def keys_from_entry(entry: bytes):
    return entry[0] | entry[1] << 8, entry[2] | entry[3] << 8, entry[4]
