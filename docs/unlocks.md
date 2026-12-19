# Unlocks

Clarity unlocks everything at boot. Underneath, EXTREME's own unlock system is intact, and
`ddrshine.py build --unlocks stock` turns it back on.

## Clarity's override

`FUN_8003a7d0` (a boot hook Clarity added) stores `0xffffffff` into the unlock mask at
`0x8014ba9c` (instruction at `0x8003a7fc`, word `0xac24ba9c`, 8GP offset `0x0aaffc`) (observed).
The same hook also writes `0x8744` into record 141's rating field (see `mdb.md`).

`--unlocks stock` replaces the mask store with a NOP. Tested in MAME (2026-12-19): with fresh
NVRAM the mask boots as 0, Select Music works, and the 11 stage-locked songs plus the flag-gated
groups below are missing from the wheel. The Clarity build has all of them (observed).

## EXTREME's system

The mask is saved in RTC NVRAM (`DAT_8014ba50` block, written by `FUN_800ba670`) (observed).

| Mask bits | Opens | How it's set |
|---|---|---|
| 0–29 | Stage *n*+1: songs whose mdb `unlock_stage` is *n*+1 (`FUN_800a90ac`). Stock: 11 songs use stages 7–30. | Play counter: `FUN_800ba740(plays)` subtracts from `0x8014baa8`; at 0, `FUN_800b9e44` sets the next bit and reloads the counter from the table at `0x800173e0` |
| 27 (`0x08000000`) | Records with flag bits `0x60` (`FUN_800ba7cc`, checked in the song lists at lines ~84409–84489 of the decompile) | Part of the stage sequence |
| 28 (`0x10000000`) | Records with flags `0x20000000`/`0x40000000`/`0xe0000000`: the extra-stage songs such as The legend of MAX and the survivor remixes (`FUN_800ba7e0`) | Part of the stage sequence |
| 30 (`0x40000000`) | Set once all 30 stages are open and more than 6 early unlocks happened | `FUN_800b9e44` |

- **Counter table** at `0x800173e0` (30 × u32): 750 ×5, 700 ×5, 650 ×5, 600 ×5, 650 ×5, 700 ×5.
  These are plays per stage (observed values; the unit is inferred from the decrement call).
- **Clock rules** (`FUN_800b9e44`): the RTC date is turned into minutes. A stage opened less
  than 3 days (`0x10e0` minutes) after the last one counts as early (`0x8014baa0`). A gap of
  more than 7 days (`0x275f` minutes) halves the next counter (observed).
- **Codes:** `FUN_800ba0d0` ORs a mask read from a code (`FUN_800ba7f4`, not decoded) into the
  mask: Konami's operator unlock codes (inferred).

## Designing a different scheme

Available without new code:

- Choose which songs are locked and when, by setting `unlock_stage` (1–30) in the mdb records.
- Change the plays per stage by editing the 30 counter values at `0x800173e0`.
- Use flag bits 0x60 / 0x20000000 / 0x40000000 to put songs into the bit-27/28 groups.

Not done yet: a library option to set `unlock_stage` per song, and patching the counter table.
