"""Minimal ISO 9660 reader/patcher: find a file's extent and replace its contents in place.

Only in-place replacement is supported: the new data must fit in the sectors the file
already occupies. The directory record's size fields are updated to the new length.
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
            raise ValueError(f"{path}: {len(data)} bytes does not fit in {capacity} (in-place only)")
        self.f.seek(lba * SECTOR)
        self.f.write(data + b"\0" * (capacity - len(data)))
        self.f.seek(rec_off + 10)
        self.f.write(struct.pack("<I", len(data)) + struct.pack(">I", len(data)))

    def close(self):
        self.f.close()
