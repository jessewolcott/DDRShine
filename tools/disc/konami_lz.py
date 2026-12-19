def decompress(data):
    """Port of the game's LZ decoder (FUN_8002aa60 in the DDR Extreme main program)."""
    out = bytearray(); i = 0; n = len(data)
    while i < n:
        ctrl = data[i]; i += 1
        for _ in range(8):
            if not (ctrl & 1):
                out.append(data[i]); i += 1
            else:
                b = data[i]; i += 1
                if not (b & 0x80):
                    dist = ((b & 3) << 8) | data[i]; i += 1
                    length = (b >> 2) + 3
                elif not (b & 0x40):
                    dist = (b & 0x0F) + 1
                    length = ((b >> 4) & 3) + 2
                else:
                    if b == 0xFF:
                        return bytes(out)
                    length = (b & 0x3F) + 8
                    out += data[i:i + length]; i += length
                    ctrl >>= 1
                    continue
                for _ in range(length):
                    p = len(out) - dist
                    out.append(out[p] if p >= 0 else 0)
            ctrl >>= 1
    return bytes(out)
