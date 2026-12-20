# Memory cards and the edit-data flash card (`build --memcard`)

**Short answer:** yes, memory-card use is an operator setting on every engine DDRShine builds,
and builds that add or remove songs now force it off. (There is no JVS here: the 573 DDR mixes
use PlayStation memory cards in the cabinet's front-panel card readers, plus an optional PCMCIA
flash card for edit data.)

## The setting

All five engines (EXTREME, MAX2, MAX, 5thMIX, 4thMIX PLUS) have the same TEST MODE page,
**MEMORY CARD OPTIONS**, between GAME OPTIONS/SOUND OPTIONS and the checks:

| Item | Values | What it does |
|---|---|---|
| MEMORY CARD CHECK | - | tests the card readers |
| FLASH CARD CHECK | - | tests the PCMCIA edit-data card |
| USE MEMORY CARD | OFF / ON | PlayStation memory cards: saved scores, options and edit data. Only changeable when a card reader unit answered at boot; otherwise greyed and OFF. |
| USE FLASH CARD | OFF / ON | edit data on a PCMCIA flash card (STORE / DELETE / CLEAR EDIT DATA) |

Both switches live in the settings block the game keeps in the M48T58 RTC RAM (0x1f620000,
mirrored in RAM at 0x8014ba50; EXTREME: USE MEMORY CARD at 0x8014ba8c, USE FLASH CARD at
0x8014ba8e). The TEST MODE page edits copies at +0x20/+0x22 of its work area and writes them back
on SAVE AND EXIT (FUN_80033fb4 case 5). *Inferred* from the code; the stock default could not be
seen in MAME because MAME's `ddrshine` machine has no memory-card reader, so the switch is always
greyed OFF there.

## What reads it

EXTREME addresses (the other engines have the same functions; `tools/patch/nocard.py` lists them):

| Function | What it returns | Used by |
|---|---|---|
| 0x800c6640 | card reader present: 0 if input bit 0x1f400006 & 8 says none, else the flag the reader handshake left at boot (0x801f7434) | boot-time reader init (0x8001c188), the TEST MODE page, the card and card-network checks, and the next getter |
| 0x800abbe0 | use memory card = present && (setting != 0) (forced on in one game state) | 22 call sites in the game: card insert prompts, loading and saving scores, edit data |
| 0x800abc30 | use flash card = an edit flash card is present && setting != 0 | edit data load/save |

| Engine | program | reader present | use memory card | use flash card | setting (RAM) |
|---|---|---|---|---|---|
| EXTREME | 8GP 0x80800 | 0x800c6640 | 0x800abbe0 | 0x800abc30 | 0x8014ba8c / 8e |
| MAX2 | 7G 0x80800 | 0x800bd128 | 0x800a2c40 | 0x800a2c90 | 0x8013e0dc / de |
| MAX | 6G 0x80800 | 0x800b1a70 | 0x80097ac0 | 0x80097b10 | 0x80130ef4 / f6 |
| 5thMIX | 5G 0x60800 | 0x800bda6c | 0x8009d994 | 0x8009d9e4 | 0x8012139c / 9e |
| 4thMIX PLUS | 4PG 0x60800 | 0x800b2088 | 0x80092fe8 | 0x80093038 | 0x80111ad4 / d6 |

## Why it must be off with a changed library

Card saves are indexed by song id: EXTREME's card score save stores ids 1..248, MAX2 and MAX
1..119 ([song-cap.md](song-cap.md), `tools/patch/idcap.py`). Once songs are added, removed or
renumbered, a player's card (or the edit flash card) would load scores and edit data for the wrong
songs, and the game would write ours back onto cards used in stock cabinets.

## The patch: `tools/patch/nocard.py`

Both "present" and "use flash card" getters return 0 from their first instruction
(`jr ra; move v0, zero`, 2 words each, every engine). That is what a cabinet without card readers
and with the flash card switched off does: no reader init, no card insert prompt, no card reads or
writes, and TEST MODE shows USE MEMORY CARD greyed OFF. The MEMORY CARD OPTIONS page also asks
"edit flash card present?" (EXTREME 0x800abe3c) itself before it lets USE FLASH CARD and
STORE/DELETE/CLEAR EDIT DATA be chosen, and when it draws the switch; those four calls become
`move v0, zero`, so USE FLASH CARD shows greyed OFF as well. (MAME's `ddrshine` machine has a
flash card the game accepts as an edit card, and stock shows USE FLASH CARD **ON** there.) The
page's read-only scan of that card and FLASH CARD CHECK are unchanged. 12 words per engine; the
patch checks the stock bytes first and finds the engine itself.

```sh
python tools/patch/nocard.py check <onboard image>    # extreme: stock / patched
python tools/ddrshine.py build ... --memcard auto     # default: off when the library adds or removes songs
python tools/ddrshine.py build ... --memcard off      # always off
python tools/ddrshine.py build ... --memcard stock    # leave the operator setting alone
```

`auto` keeps stock builds byte-identical (`tools/stockcheck.py`).

## Verified (MAME, 2026-12-20)

Every engine built with a changed song list (so `--memcard auto` applied the patch), installed and
booted in MAME:

| Engine | Song list | Played | TEST MODE → MEMORY CARD OPTIONS |
|---|---|---|---|
| EXTREME | 5thMIX's stock list (`restore --from 5th`) | BUTTERFLY, two stages | both switches greyed OFF |
| MAX2 | one swap (wild3 out, BYE BYE BABY BALLOON in) | ABSOLUTE | both greyed OFF |
| MAX | filled to 119 (`omni-max`) | CANDY☆ | both greyed OFF |
| 5thMIX | one swap (youn out, MAX 300 in) | MAX 300 (`swap-5th`) | both greyed OFF |
| 4thMIX PLUS | one swap (youn out, CANDY☆ in) | CANDY☆ (`swap-4thplus`) | both greyed OFF |

No card prompt was seen on any of them. Because MAME has no card reader, the stock game doesn't show
the prompt there either. These runs show the patched programs boot and play normally. That the
prompt is gone on a cabinet comes from the code: every card path goes through the patched getter.
Before the menu calls were patched, MAME showed USE FLASH CARD **ON**, because its slot-2 card counts
as an edit card. `tools/stockcheck.py` passes: stock builds are unchanged.

The menu shots come from `tools/mame/lua/opmenu.lua` (TEST pressed after boot, then seven presses of
P1 Button 2 and Start). EXTREME, MAX and MAX2 are ready to press TEST at about 90 s; 5th and 4th Plus
need about 200 s:

```sh
DDRS_MENU_AT=90 DDRS_MENU="N>>>>>>>NSNN" python tools/ddrshine.py test --out <build> --seconds 220 \
  --script tools/mame/lua/opmenu.lua
```

<img src="images/nocard-extreme-menu.png" width="19%"> <img src="images/nocard-max2-menu.png" width="19%"> <img src="images/nocard-max-menu.png" width="19%"> <img src="images/nocard-5th-menu.png" width="19%"> <img src="images/nocard-4thplus-menu.png" width="19%">

Play sheets: [EXTREME](images/nocard-extreme-play.png), [MAX2](images/nocard-max2-play.png),
[MAX](images/nocard-max-play.png), [5th](images/nocard-5th-play.png), [4th Plus](images/nocard-4thplus-play.png).
