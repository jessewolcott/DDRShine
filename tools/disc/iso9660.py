"""Minimal ISO 9660 reader/patcher: find a file's extent and replace its contents in place.

A file that still fits in its sectors is rewritten in place; a larger one is moved to new
sectors appended at the end of the image (the volume size in the PVD is updated). The
directory record's extent and size fields are updated either way.
"""
import struct

SECTOR = 2048


class Iso:
    def __init__(self, path: str):
        self.path = path
        self.f = open(path, "r+b")
        pvd = self._read(16, 1)
        assert pvd[1:6] == b"CD001", "not an ISO 9660 image"
        self.root = pvd[156:156 + 34]

    def _read(self, lba, count):
        self.f.seek(lba * SECTOR)
        return self.f.read(count * SECTOR)

    def _records(self, lba, size):
        data = self._read(lba, (size + SECTOR - 1) // SECTOR)
        pos = 0
        while pos < size:
            ln = data[pos]
            if ln == 0:  # records never span sectors; skip to next sector
                pos = (pos // SECTOR + 1) * SECTOR
                continue
            yield lba * SECTOR + pos, data[pos:pos + ln]
            pos += ln

    def find(self, path: str):
        """Return (record_file_offset, extent_lba, size) for a path like 'IN/8GP'."""
        lba, size = struct.unpack_from("<I", self.root, 2)[0], struct.unpack_from("<I", self.root, 10)[0]
        parts = path.upper().strip("/").split("/")
        for i, part in enumerate(parts):
            for off, rec in self._records(lba, size):
                name = rec[33:33 + rec[32]].decode("ascii", "replace").split(";")[0]
                if name.upper() == part:
                    lba, size = struct.unpack_from("<I", rec, 2)[0], struct.unpack_from("<I", rec, 10)[0]
                    if i == len(parts) - 1:
                        return off, lba, size
                    break
            else:
                raise FileNotFoundError(path)
        raise FileNotFoundError(path)

    def read_file(self, path: str) -> bytes:
        _, lba, size = self.find(path)
        return self._read(lba, (size + SECTOR - 1) // SECTOR)[:size]

    def replace(self, path: str, data: bytes):
        rec_off, lba, size = self.find(path)
        capacity = (size + SECTOR - 1) // SECTOR * SECTOR
        if len(data) > capacity:
            self.f.seek(0, 2)
            end = self.f.tell()
            lba = (end + SECTOR - 1) // SECTOR
            capacity = (len(data) + SECTOR - 1) // SECTOR * SECTOR
            self.f.write(b"\0" * (lba * SECTOR - end))
            self._set_volume_size(lba + capacity // SECTOR)
        self.f.seek(lba * SECTOR)
        self.f.write(data + b"\0" * (capacity - len(data)))
        self.f.seek(rec_off + 2)
        self.f.write(struct.pack("<I", lba) + struct.pack(">I", lba))
        self.f.write(struct.pack("<I", len(data)) + struct.pack(">I", len(data)))
        return lba

    def _set_volume_size(self, sectors):
        self.f.seek(16 * SECTOR + 80)
        self.f.write(struct.pack("<I", sectors) + struct.pack(">I", sectors))

    def close(self):
        self.f.close()
