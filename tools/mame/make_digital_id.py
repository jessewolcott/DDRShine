"""Write a self-made DS2401 serial ID for the System 573 digital I/O board.

MAME's k573_dio device needs an 8-byte digital-id.bin. The chip only holds a
factory serial number (family code 0x01, 6 serial bytes, CRC-8), so any
well-formed value works for development. MAME warns about the checksum because
it differs from its reference dump; that warning is expected.

MAME's ds2401 sends m_data[7] first, so the file stores the bytes reversed:
byte 0 = CRC, bytes 1-6 = serial (most significant first), byte 7 = family.

Usage: python make_digital_id.py [MAME_DIR]   (default H:/Github/mame)
"""

import pathlib
import sys

FAMILY = 0x01
SERIAL = bytes([0x53, 0x48, 0x49, 0x4E, 0x45, 0x01])  # arbitrary dev serial, LSB first


def crc8_maxim(data: bytes) -> int:
    crc = 0
    for byte in data:
        for _ in range(8):
            mix = (crc ^ byte) & 1
            crc >>= 1
            if mix:
                crc ^= 0x8C
            byte >>= 1
    return crc


def main() -> None:
    mame_dir = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "H:/Github/mame")
    transmitted = bytes([FAMILY]) + SERIAL
    crc = crc8_maxim(transmitted)
    assert crc8_maxim(transmitted + bytes([crc])) == 0
    data = bytes([crc]) + bytes(reversed(transmitted))
    out = mame_dir / "roms" / "k573_dio" / "digital-id.bin"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(data)
    print(f"wrote {out}: {data.hex()}")


if __name__ == "__main__":
    main()
