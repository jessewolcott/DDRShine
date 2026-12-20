"""Read the DDR Extreme flash file system (onboard 16 MB image + 32 MB PC card image).

Layout found in IN/8GP (EXTREME PRO onboard image) on the SuperDisc:
- 0x000000: boot header + boot PS-X EXE (identical in 8G, 8GP and GAME.DAT)
- 0x080000: main game PS-X EXE (load 0x80010000, 0xde800 bytes)
- 0xfe4000: file table, 1641 x 16 bytes, sorted by hash:
      u32 hash, u16 sector (0x800 units), u16 device (0 onboard, 1 PC card),
      u32 flags, u32 size
  flags & 0xff: 0 stored, 1 Konami LZ, 2 a second compressor (unused so far)
  flags >> 8 != 0: encrypted with key string "EXTREME" before decompression
- 0xff0000: a second 16-byte table (557 entries) whose purpose is not known yet.

Names hash with khash(); the game's lookup is FUN_8002abe4, the reader FUN_8002ae58,
the cipher FUN_8002ef94 and the LZ decoder FUN_8002aa60.
"""
import struct

from konami_lz import decompress

TABLE_START = 0xFE4000
TABLE_END = 0xFEA690      # end of the stock table; the game reads up to the all-zero entry
TABLE_MAX = 0x800         # FUN_8002b0c0 stops after 0x7ff entries (stock program)
TABLE_MAX_PATCHED = 0xC00   # with tools/patch/filetable.py: the table may run to 0xFF0000
M32 = 0xFFFFFFFF


def khash(name: str) -> int:
    """Konami file-name hash: CRC-style, low 6 bits of each byte, poly 0x04C11DB7."""
    v = 0
    for ch in name.encode():
        for i in range(6):
            top = v >> 31
            v = ((v << 1) | ((ch >> i) & 1)) & M32
            if top:
                v ^= 0x04C11DB7
    return v


def key_from_string(s: str) -> int:
    k = 0
    for ch in s:
        o = ord(ch)
        if 0x41 <= o <= 0x5A:
            k += o - 0x37
        elif 0x61 <= o <= 0x7A:
            k += o - 0x57
        elif 0x30 <= o <= 0x39:
            k += o - 0x30
        else:
            k += o
    return k


DEFAULT_KEY = 153   # key_from_string("EXTREME"); each mix has its own (tools/mixes/profile.py)


def crypt(data: bytes, keystr: str = None, key: int = None) -> bytes:
    """XOR stream cipher (symmetric: the same call encrypts and decrypts)."""
    k = key if key is not None else key_from_string(keystr) if keystr is not None else DEFAULT_KEY
    return bytes(((((k * 0x4E6D + i * 0x3039) & M32) >> 5) & 0xFF) ^ b for i, b in enumerate(data))


class FlashFS:
    def __init__(self, onboard, card):
        """onboard/card: file paths or the image bytes."""
        self.onboard = onboard if isinstance(onboard, (bytes, bytearray)) else open(onboard, "rb").read()
        self.card = card if isinstance(card, (bytes, bytearray)) else open(card, "rb").read()
        self.table = {}
        for i in range(TABLE_MAX_PATCHED - 1):
            entry = self.onboard[TABLE_START + 16 * i:TABLE_START + 16 * i + 16]
            if entry == b"\0" * 16:
                break
            h, sec, dev, flags, size = struct.unpack("<IHHII", entry)
            self.table[h] = (sec, dev, flags, size)

    def entry(self, name_or_hash):
        h = khash(name_or_hash) if isinstance(name_or_hash, str) else name_or_hash
        return self.table.get(h)

    def raw(self, name_or_hash) -> bytes:
        sec, dev, flags, size = self.entry(name_or_hash)
        src = self.onboard if dev == 0 else self.card
        return src[sec * 0x800: sec * 0x800 + size]

    def read(self, name_or_hash) -> bytes:
        sec, dev, flags, size = self.entry(name_or_hash)
        data = self.raw(name_or_hash)
        if flags >> 8:
            data = crypt(data)
        if flags & 0xFF == 1:
            data = decompress(data)
        elif flags & 0xFF == 2:
            raise NotImplementedError("compression type 2 (FUN_8002faac) is not ported yet")
        return data
