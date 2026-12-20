# Song backgrounds from the CD (EXTREME)

The PC card is what limits an EXTREME omnimix. Each added song stores about 75 KB of flash, and
its background (`data/mdb/<code>/<code>_bk.cmt`, about 37 KB stored, a 77 KB TIM when decoded)
is half of that. The 241 stock backgrounds alone take 8.9 MB.

`build --art-cd` (default `auto`) moves backgrounds out of flash onto the disc, as `/MOV/<CODE>_BK.CMT`,
and patches the program to read them from there (`tools/patch/artcd.py`).

| `--art-cd` | Backgrounds on the CD |
|---|---|
| `auto` (default) | EXTREME with a changed library (songs added or removed): `all`; a stock library or another engine: `off`, so stock builds stay byte-identical |
| `all` | every song's |
| `added` | only added songs' |
| `off` | none |

`library add-mix` applies the same rule (`auto` there means `all` on EXTREME, since it adds songs),
so the space it counts matches what the build does.

## How the game loads song art

| Step | Code |
|---|---|
| Path for a song's file kind (0 chart, 4 `_nm`, 5 `_ta`, 6 `_th`, 7 `_bk`) | `FUN_800a8bcc` |
| `_bk` is requested once per stage, in stage set-up | `FUN_80042fc0`, called from `FUN_800221e8` and `FUN_80075ccc` |
| Every song texture: read the file into `0x80238000`, then upload the TIM to VRAM | `FUN_8001dda0`; the read is `jal FUN_8002cf74` at `0x8001ddf0` |
| Flash read: table lookup (`FUN_8002abe4`, 0 = found), sectors, decompression | `FUN_8002cf74` |
| CD: directory search `(info, "/CARD.DAT")` → `{lba, size}` (0 = found) | `FUN_800d1dcc` (used at boot for CARD.DAT) |
| CD: queue a sector read, poll it, service the drive | `FUN_800b1f00(lba, n, dest)`, `FUN_800b1f90(req)` (0 = done, −1 = error), `FUN_800b1ed0` |

## The patch

`artcd.py` sends the call at `0x8001ddf0` to a 93-word routine. It overwrites `FUN_8001e79c`, a
592-byte VRAM recolour routine that nothing reaches: no `jal`, `j`, data word or `lui`/`addiu`
pair names it, and the word before it is a `jr ra` delay slot.

The routine:
1. Looks the name up in the flash table. If it's there, it does the stock flash read, so all
   stock behaviour is unchanged.
2. Otherwise builds `/MOV/` + the upper-cased file name (`data/mdb/cott/cott_bk.cmt` →
   `/MOV/COTT_BK.CMT`), searches the CD, reads `ceil(size / 2048)` sectors into the same
   buffer, and polls until the read is done.
3. If the search or the read queue fails, it falls back to the stock flash read.

The CD file is the decoded TIM, exactly what the flash reader would have produced.

`/MOV` grows past 12 sectors with all backgrounds in it (595 entries). The build then applies the
file-table patch's 32-sector directory read automatically (`docs/file-table.md`).

## What it frees

| Build | PC card free |
|---|---|
| Stock library, flash backgrounds | 6,512 KB |
| Stock library, `--art-cd all` | 15,926 KB |
| Stock + 134 omnimix songs, `--art-cd all --songcap 505` | 10,880 KB (37.6 KB per added song) |

`library add-mix --art-cd added|all` counts space the way the build will: no `_bk` on the card,
4 flash files per song, and with `all` the stock backgrounds' space and table entries come back.
For the full export set (203 songs not already in EXTREME), a dry run gives:

| add-mix | Songs added | Left out |
|---|---|---|
| `--art-cd off` | 85 | 118 (PC card space) |
| `--art-cd added` | 171 | 32 (PC card space) |
| `--art-cd all` | 203 | none: 16.3 MB of card and 1,671 table entries free beforehand |

With both left at `auto`, add-mix and the build agree.

## Compressing the title images doesn't work

`FUN_8002cf74` reads a file under 16 KB into a 16 KB stack buffer, then copies only the stored
size to the caller. A compressed `_th`/`_ta`/`_nm` would come back truncated, so they stay
uncompressed, as stock does.

## Verified in MAME

Under `Source/agents/bgcd/`:
- `b-all`: the stock library with `--art-cd all`. It installs, boots and scrolls Select Music,
  and plays 1998 to the end (`late_sheet.png`, `cd_bk_play_sheet.png`).
  - On BEGINNER the game doesn't load `_bk` at all: `FUN_80042fc0` skips it while
    `DAT_800f004e` is set (the beginner stage).
  - On LIGHT (`DDRS_HARDER=1`), the RAM dumps (`ram/ram_0009.bin` on) show the patch's name
    buffer holding `/MOV/ICHI_BK.CMT`.
  - The buffer at `0x80238000` holds the TIM (`10 00 00 00 09 00 …`), byte for byte the
    sectors on the disc.
  - Play went on with no hitch.
- `b-big`: stock + 134 omnimix songs, `--songcap 505 --art-cd all`, with 375 backgrounds on the CD.
  - It installs and boots. The attract demo loads `/MOV/IDOI_BK.CMT` from the CD (seen in a RAM dump
    from an earlier run, which the reruns overwrote) and shows its background.
  - Select Music opens with the big list and plays two stages to the result screen, then game
    over, with no hang (`sheet.png`; those were BEGINNER stages, which don't use `_bk`).
  - The harness needs `DDRS_COIN_AT=260 DDRS_WAIT_SELECT=1 DDRS_START_UNTIL=1e9`, because
    this install takes longer than the profile's fixed timings allow.

- `b-203`: the full omnimix (stock + 203 added songs, 444 backgrounds on the CD), built as a
  test with `--default-sort new --open-on zipa`. Zip-A Dee-Doo-Dah (id 476) played on LIGHT:
  the patch read `/MOV/ZIPA_BK.CMT`, the RAM buffer equals the built `zipa_bk.cmt` byte for
  byte (77,344 bytes), and the stage shows the song's own background (`zipa_play.png`).
  Harness: `DDRS_COIN_AT=330 DDRS_WAIT_SELECT=1 DDRS_SELECT_DELAY=8 DDRS_START_UNTIL=1e9
  DDRS_POKE=800f00b0=1@452`.

## Risks

- The read is synchronous, as the boot code's is, and runs at stage set-up. The stage starts a
  few frames later than it would from flash.
- Real hardware's drive is slower than MAME's, but it's the same path the game uses for movies
  and audio.
- No added song has been played on LIGHT or above in MAME: their `_bk` is checked only by the
  same code path, as stock songs and the demo were.
- `FUN_8001e79c` was judged unreachable by static checks plus MAME runs, not by a full trace.
