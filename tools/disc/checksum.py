"""boot/checksum.dat: per-128 KB-block flash checksums. Only the test menu's FLASH ROM CHECK
(FUN_80039a6c) compares them; nothing enforces them at boot or install (the shipped PRO image
already fails 12 blocks). The flash boot shell reads the file from the fixed address 0xFE0000
and starts the same check, but its result code is unreachable and the check is dropped after
one frame. Details and MAME evidence: docs/disc-map.md, "boot/checksum.dat".

File (8 KB): 16-byte header ("C1", onboard block count 0x80, card block count 0xe0),
then 4 bytes per block at 0x10 + index*4: [sum_lo lane0, sum_lo lane1, sum_hi lane0, sum_hi lane1].
index = block for onboard blocks 0..0x7f; (block - 0x380) for card blocks 0x400..0x4df.
A block sum is the 16-bit end-around-carry sum of every other byte (lane 0 = even offsets,
lane 1 = odd) over 0x20000 bytes; block 0 skips its first 0x20 bytes.
The file checks itself: the folded sums of its even and of its odd bytes must both be 1.
"""

BLOCK = 0x20000
ONBOARD_BLOCKS = range(0x00, 0x80)
CARD_BLOCKS = range(0x400, 0x4E0)
SELF_COMP = range(0x1C00, 0x2000)          # spare bytes balancing the file's own check
BLOCK127_COMP = range(0xFEF000, 0xFF0000)  # unused 0xFF padding after the file table


def card_blocks(ck) -> range:
    """Card blocks the file covers: the header's card block count (EXTREME 0xe0, MAX2 0x80)."""
    n = ck[6] | ck[7] << 8
    return range(0x400, 0x400 + (n or 0xE0))


def fold(v: int) -> int:
    while v > 0xFFFF:
        v = (v & 0xFFFF) + (v >> 16)
    return v


def block_sum(img, offset: int, lane: int, skip: int = 0) -> int:
    return fold(sum(img[offset + lane + skip:offset + BLOCK:2]))


def index_of(block: int) -> int:
    return block * 4 if block < 0x400 else (block - 0x380) * 4


def _set_entry(ck: bytearray, block: int, lane: int, value: int):
    i = 0x10 + index_of(block)
    ck[i + lane] = value & 0xFF
    ck[i + 2 + lane] = value >> 8


def _get_entry(ck, block, lane):
    i = 0x10 + index_of(block)
    return ck[i + 2 + lane] << 8 | ck[i + lane]


def _balance(buf: bytearray, positions, target_fold: int, base_others: int):
    """Set bytes at `positions` (same lane) so fold(base_others + sum(those)) == target_fold."""
    positions = list(positions)
    for p in positions:
        buf[p] = 0
    need = (target_fold - base_others) % 0xFFFF
    if need == 0 and target_fold != 0:
        need = 0xFFFF if fold(base_others) != target_fold else 0
    for p in positions:
        take = min(255, need)
        buf[p] = take
        need -= take
        if need == 0:
            break
    if need:
        raise ValueError("not enough compensation bytes")


def verify(onboard, card, ck) -> list:
    """Return the blocks whose stored checksum does not match (empty list = all good)."""
    bad = []
    for b in ONBOARD_BLOCKS:
        for lane in (0, 1):
            if block_sum(onboard, b * BLOCK, lane, 0x20 if b == 0 else 0) != _get_entry(ck, b, lane):
                bad.append(b)
    for b in card_blocks(ck):
        for lane in (0, 1):
            if block_sum(card, (b - 0x400) * BLOCK, lane) != _get_entry(ck, b, lane):
                bad.append(b)
    return sorted(set(bad))


def self_check(ck) -> bool:
    return fold(sum(ck[0::2])) == 1 and fold(sum(ck[1::2])) == 1


def regenerate(onboard: bytearray, card: bytes, ck_old: bytes, ck_offset: int, comp=BLOCK127_COMP) -> bytes:
    """Rebuild checksum.dat for the given images, write it into `onboard` at ck_offset
    (the file must be stored uncompressed there), and balance block 0x7f. Returns the file."""
    ck = bytearray(ck_old)
    last = ONBOARD_BLOCKS[-1]
    assert last * BLOCK <= ck_offset < (last + 1) * BLOCK, "checksum.dat must be in the last onboard block"
    for b in ONBOARD_BLOCKS:
        if b == last:
            continue
        for lane in (0, 1):
            _set_entry(ck, b, lane, block_sum(onboard, b * BLOCK, lane, 0x20 if b == 0 else 0))
    for b in card_blocks(ck):
        for lane in (0, 1):
            _set_entry(ck, b, lane, block_sum(card, (b - 0x400) * BLOCK, lane))
    # Keep the last block's stored value; we balance the block to it instead.
    targets = [_get_entry(ck, last, lane) for lane in (0, 1)]
    for lane in (0, 1):
        pos = [p for p in SELF_COMP if p % 2 == lane]
        others = sum(ck[p] for p in range(lane, len(ck), 2) if p not in SELF_COMP)
        _balance(ck, pos, 1, others)
    assert self_check(ck)
    onboard[ck_offset:ck_offset + len(ck)] = ck
    for lane in (0, 1):
        base = last * BLOCK
        pos = [p for p in comp if (p - base) % 2 == lane]
        others = sum(onboard[p] for p in range(base + lane, base + BLOCK, 2) if p not in set(pos))
        _balance(onboard, pos, targets[lane], others)
    assert not verify(onboard, card, ck), "checksum regeneration did not verify"
    return bytes(ck)
