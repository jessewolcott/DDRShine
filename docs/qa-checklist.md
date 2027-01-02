# QA checklist: new features on a real cabinet

Every item below passes in MAME. This list is for checking them on real System 573 hardware.
Tick each box, and open a GitHub issue for anything that fails. Say which disc, which menu entry
and which step it was, and add a photo or video if you can.

**You need:**
- a DDR cabinet with the CD drive, flash card and memory card slots in working order;
- a DVD burned from a current `ddrshine.py disc` build: the EXTREME omnimix, stock EXTREME PRO,
  DDR5thMixFix, DDR3rdMixFix, DDR SHINE Battle Mode and the test mode;
- a way to set DIP switches 1 and 4.

Sections 3a and 7 need a disc built from the `dev` branch, with the omnimix built using
`--folders` and `--speeds plus`, and a 5thMIX or 4thMIX PLUS build with a theme.

Write down the disc's build commit (`git log -1 --oneline`) before you start.

## 1. Installer menu (DDR SHINE look)

- [ ] With DIP 4 on, the disc boots to the DDR SHINE menu: logo, sunburst and scrolling background.
- [ ] Every entry shows its banner and an info panel (FROM, GAME, THEME, SONGS), and the values match the build.
- [ ] 1P Left/Right moves the highlight, and the highlight animates.
- [ ] Each front panel button registers once per press: no double moves, no missed presses.
- [ ] The 2P panel buttons play notes.
- [ ] 1P Start opens INSTALL MIX?. L/R backs out, and Start installs.
- [ ] Installing an entry ends on INSTALLATION COMPLETE, and the game it installed boots.
- [ ] Leave the menu idle for 5 minutes: it doesn't hang or reset.

## 2. BOOT INSTALLED

- [ ] BOOT INSTALLED is the first entry and is selected when the menu starts.
- [ ] With DIP 4 on, 1P Start boots the installed game without reinstalling it.
- [ ] With flash empty or corrupt, BOOT INSTALLED fails safely and the menu still works.
- [ ] Repeat after installing a different mix: the newly installed one boots.
- [ ] The omnimix gets past BOOT CHECK and plays a song (issue #2). Try it straight away, after a few
  minutes idle in the menu, and after pressing the 2P buttons (the menu's note sounds).
- [ ] The progress screen shows GAME FOUND IN THE FLASH, SOUND OFF, CD DRIVE: RESET... then READY,
  STARTING THE GAME, then five coloured squares along the bottom (white, cyan, yellow, green,
  magenta). If it stops, note the last line and the last square.

## 3. TEST MODE

Enter it from the menu entry, then again by booting with DIP 1 on.

- [ ] **Sound:** the high chord plays from the top speakers and the 40 Hz tone from the woofers, on left, right and both.
- [ ] **Input:** each sensor on both pads lights its arrow on screen, and only that arrow.
- [ ] **Input:** every panel button registers.
- [ ] **Lights:** each lamp lights in turn and matches the drawn cabinet: top lamps, bass neons, both pads, panel buttons.
- [ ] **Lights:** ALL ON lights everything, and leaving the page turns everything off.
- [ ] Leaving the test mode returns to the menu, or reboots with DIP 1 off.

## 3a. VERIFY INSTALLED

- [ ] VERIFY INSTALLED sits just above TEST MODE.
- [ ] After installing a mix: the scan finishes and shows MATCH with that mix's name. Write down how long the scan took.
- [ ] Watch the whole scan: no reset, the progress bar moves, the screen keeps redrawing.
- [ ] 1P Start during the scan cancels it and returns to the menu.
- [ ] Any 1P button on the result screen returns to the menu.
- [ ] With the PC card removed, the result says the card is missing (NONE IN SLOT 2?), and with the card in it doesn't.
- [ ] With a game on flash that isn't on this disc, the result is NOT A MIX ON THIS DISC.
- [ ] Afterwards, BOOT INSTALLED still boots the game (the check writes nothing).

## 4. EXTREME omnimix

- [ ] It boots to the title screen in the chosen theme.
- [ ] Select Music opens in the version sort, and every mix has its folder.
- [ ] The song count matches the menu's SONGS. Scroll to the last song in each folder.
- [ ] **New banners:** added songs show their banner, and the game's version badge doesn't cover a drawn title.
- [ ] **New title strips:** added songs show a strip in the theme's style, readable and not cut off.
- [ ] Play an added song from at least three mixes, including a console song (SANDSTORM or BUSY CHILD): audio, timing, background and lamps all work.
- [ ] Play the highest song id (Zip-A-Dee-Doo-Dah): it loads and plays.
- [ ] The score name defaults to OMNI, and the ranking saves on the cabinet.
- [ ] With a memory card inserted, the game doesn't write scores to it.
- [ ] Courses play (stock courses only).
- [ ] Two players, and DOUBLE, start and finish a song.
- [ ] Leave the attract loop running for 15 minutes: no hang.

## 5. Other engines (if they are on the disc)

- [ ] **MAX2 / MAX / 5thMIX:** MARVELOUS!! shows on well-timed steps, and x0.25 speed is selectable.
- [ ] **MAX2:** a build over 119 songs loads (verified in MAME up to 179).
- [ ] **Theme swap:** title, Select Music and results show the chosen theme, with no corrupt graphics.
- [ ] **EXTREME PRO:** in the operator menu, LAMP CHECK and DIP SWITCH CHECK open without crashing.

## 6. Fix games on the same disc

- [ ] **DDR5thMixFix:** installs from the menu. The song wheel timer is 60 s, and the 1st PASS songs are unlocked.
- [ ] **DDR3rdMixFix (Korea2 and PLUS):** installs. SSR is the default, VIVID arrows can be chosen, and every 3rd-era song is on one wheel.
- [ ] **DDR SHINE Battle Mode:** installs with every chip OK and INSTALLATION COMPLETE (no ERROR 153). With the disc in the drive it boots with DIP 4 on and from BOOT INSTALLED, and a full 5-stage game plays for both players.
- [ ] **Battle Mode, VERIFY INSTALLED:** says MATCH after installing it.
- [ ] **Battle Mode's own installer** (TEST on its title): says CAN'T READ THE DISC, and Battle Mode still boots afterwards.
- [ ] **Battle Mode over the omnimix, and the omnimix over it:** each install completes and the new game boots.

## 7. New in `dev`

- [ ] **Custom folders (`--folders`):** Select Music shows the custom folders with readable labels next to the version folders. A song in each custom folder plays; the version folders still open.
- [ ] **More speeds (`--speeds plus`):** the speed row on Select Option lists x0.5 x1 x1.25 x1.5 x1.75 x2 x2.5 x3 x8 and every choice fits on screen. Play at x1.25 and x1.75: arrows scroll at that speed and timing feels the same as x1.
- [ ] **MAX2 at 179 songs:** the build boots, Select Music scrolls to the last song, it plays, and a second stage plays.
- [ ] **5thMIX / 4thMIX PLUS with a theme:** title, Select Style, Select Music, gameplay words (READY, judgments, CLEARED/FAILED), DANGER and GAME OVER show the theme's art or colours, with no garbled sprites. Check the Result screen and, on 5thMIX, Select Character (not reached in MAME).
- [ ] **Logo banners:** on the omnimix, songs with a logo banner (e.g. (Mucho Mambo)Sway) are not covered by the version badge.

## Results

| Section | Pass/Fail | Notes or issue link |
|---|---|---|
| 1. Installer menu | | |
| 2. BOOT INSTALLED | | |
| 3. TEST MODE | | |
| 3a. VERIFY INSTALLED | | |
| 4. EXTREME omnimix | | |
| 5. Other engines | | |
| 6. Fix games | | |
| 7. New in `dev` | | |
