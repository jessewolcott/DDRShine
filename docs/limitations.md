# Limitations

What doesn't work, or hasn't been checked. Details in the linked docs.


- **Lights:** checked in MAME on the four cabinet lamps (EXTREME, MAX2, 5thMIX engines); the neon (lamp bit 0) isn't exposed by MAME, and a 5thMIX stock song wasn't followed to the end (the harness fails it early). [docs/lights.md](lights.md)
- **Song caps:**
  - EXTREME's patched cap is 505 songs; the 444-song omnimix is the largest build tested.
  - MAX2's patched cap is 179 (`--songcap 179`), verified in MAME with a 179-song omnimix ([docs/mix-max2.md](mix-max2.md)). Builds made before 2026-12-30 hang past 155 songs; rebuild them.
  - MAX, 5thMIX and 4thMIX PLUS keep only 1,024 flash file table entries in RAM (MAX2 too without `--songcap`). Their song caps bind first (MAX 119 songs = 733 files; 5thMIX and 4thMIX PLUS can only swap songs), and `build` refuses a library over 1,024 files. A future song-cap patch past about 177 MAX songs, or about 80 added on 5thMIX / 4thMIX PLUS, would need MAX2's table move too; past the limit MAME hangs at boot or on a song whose files fell out ([docs/file-table.md](file-table.md#the-older-engines-1024-entries-max2-max-5thmix-4thmix-plus)).
- **Courses (EXTREME only):**
  - EXTREME allows 31 courses per mode. Stock uses 30 Oni and 25 Nonstop.
  - Stock courses are never dropped or replaced.
  - A 31st Oni course blanked the Challenge course screen in MAME, and Nonstop slots 26–31 are untested. Adding past the stock count is a hard limit for now: the builder refuses every port, with a reason, until a slot is verified safe ([docs/courses.md](courses.md)).
  - Ported course names and banners aren't done: EXTREME draws them from textures tied to the course number.
  - MAX, 5th and 4th Plus have no course file the builder can read.
- **Long versions** (5thMIX's HOT LIMIT, B4U glorious style, DYNAMITE RAVE Long ver., OOPS!... Fired Up Mix) cost two stages on EXTREME, MAX2, MAX and 5thMIX (checked in MAME), except in event mode (read from the code, not tested). Known limits, not planned to change ([docs/mdb.md](mdb.md#long-versions-costs-two-stages-per-engine)):
  - **4thMIX PLUS** has no long-version flag, so there they cost one stage.
  - **EXTREME and MAX2** list long songs on every stage. Picked on the final stage, a long song costs only the one stage left. 5thMIX and MAX list them only when exactly two stages remain.
  - **MAX** can't take the four long versions: their charts are larger than MAX's chart limit (DYNAMITE RAVE Long ver. is 19,148 bytes against 15,532), so the library refuses them.
- **MARVELOUS on MAX2, MAX and 5thMIX** is display only: a sprite for the tightest window. Scoring, the result screen and rankings are unchanged ([docs/mods.md](mods.md)).
- **Themes:**
  - On 5th and 4th Plus engines a theme applies as recolouring plus shared sprites: their character portraits, genre names, Select Step badges, pads and some fonts stay the engine's own ([docs/theme.md](theme.md#older-engines-5thmix-and-4thmix-plus)).
  - Some screens keep the engine's own art inside a swapped theme (atlases with another layout, fonts, the result groove panel); see [docs/theme.md](theme.md#theme-swaps-fit).
- **Songs:**
  - MAX 300 is too big for 4th Plus: its chart with 4th Plus's couple and battle charts (23,588 bytes) is over the largest stock chart there, so the build refuses it ([docs/testing.md](testing.md)).
  - HYSTERIA, COW GIRL and MEMORIES have charts that run past the end of their audio.
  - Two 5thMIX banner files (iwas, seve) fail to decode; those songs get a text banner ([docs/mix-5th.md](mix-5th.md)).
- **Announcer swaps:**
  - EXTREME engine only.
  - Each mix's lines were matched to EXTREME's from the game code and are being checked by ear in the app's Voice tab; a line may still play in the wrong place.
  - Three sources (MAX2, 3rdMIX PLUS, DREAMS COME TRUE) were heard at the right speed in MAME builds; the others haven't been run.
  - The early spin-offs have no gameplay comments, so a swap from them keeps EXTREME's for those ([docs/sound.md](sound.md)).
- **Memory cards are off in any changed-library build** (`--memcard auto`; `--memcard stock` keeps the operator setting). There is no card save for omnimix scores; rankings stay on the cabinet. MAME has no card reader, so the card prompt itself was never seen there ([docs/memcard.md](memcard.md)).
- **Real hardware:** builds are tested in MAME first. On a cabinet, the installer disc with its graphical menu and the omnimix have run; the restored LAMP / DIP SWITCH CHECK, the menu's BOOT INSTALLED entry, its TEST MODE (sensor order, amp enable) and the DDR SHINE look haven't yet, nor load times for song backgrounds read from the CD ([workflow.md](workflow.md)).
- **Stock EXTREME PRO on a disc** keeps its own crash in LAMP CHECK and DIP SWITCH CHECK; only builds get the fix ([mods.md](mods.md)).
- **Screenshots** in this README and the docs show Konami's art from games running in MAME.
