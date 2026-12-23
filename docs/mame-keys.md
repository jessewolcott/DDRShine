# MAME keys for the `ddrshine` machine

These are the keys for playing a DDRShine build or SuperDisc in our MAME build
(`H:\Github\mame\ksys573.exe ddrshine`). The game inputs were read from MAME's port list on
2026-12-22. `mame/cfg/ddrshine.cfg` remaps nothing, so they are MAME's defaults. To change one,
open **Tab → Input Settings → Input Assignments (this system)**. MAME saves the change to
`mame/cfg/ddrshine.cfg`.

## Cabinet

Stock MAME keys (no launcher script):

| Input | Player 1 | Player 2 |
|---|---|---|
| Pad left / down / up / right | ← ↓ ↑ → | D / F / R / G |
| Button 1 | Left Ctrl | A |
| Button 2: menu button **left** | Left Alt | S |
| Button 3: menu button **right** | Space | Q |
| Start | 1 | 2 |
| Button 4 | Left Shift | W |
| Button 5 | Z | E |
| Button 6 | X | (none) |

The cabinet's 1P menu buttons are Button 2 (left / previous) and Button 3 (right / next): the
installer reads exactly those two (its footer says "1P L/R = SELECT"), and in EXTREME a
Button 2 press moved Select Option's choice left ([mods.md](mods.md)). So with stock keys
Alt is left, Space is right, and Left Ctrl (Button 1) does nothing in the menus; Buttons 4–6
haven't been seen read either. `disc_play.lua` (below) moves the menu buttons to Ctrl / Alt.

| Operator | Key |
|---|---|
| Coin 1 / Coin 2 | 5 / 6 |
| Service (free credit) | 9 |
| TEST (test mode; hold it while the game boots to reset the RTC settings) | F2 |

Player 1's pad, menu buttons and Buttons 3–6 also work on joystick 1. The first two buttons
also work on the mouse.

DIP switches have no keys. Set them in **Tab → DIP Switches** ("Start Up Device" is DIP 4:
CD-ROM boots the disc installer, Flash ROM boots the installed mix), or use the launcher
below.

## SuperDisc installer

The installer's pad routine (`0x80323210` in PSX.EXE) reads player 1's bits 13–15 of
`0x1f400008`, which MAME's IN2 maps as follows (see [superdisc.md](superdisc.md)):

| Stock key | Input | What it does |
|---|---|---|
| Left Alt | P1 Button 2 | Previous entry (up) |
| Space | P1 Button 3 | Next entry (down) |
| 1 | 1P Start | Selects the highlighted mix, then confirms "INSTALL THIS MIX?" |

The installer reads neither P1 Button 1 (Left Ctrl) nor the pad, so with stock keys Left Ctrl
does nothing and the right-hand Alt goes back. `disc_play.lua` reassigns the two buttons while
the installer runs:

| Keys under `disc_play.lua` | What they do |
|---|---|
| Left Ctrl, `,`, ←, ↑ | Previous entry |
| Left Alt, `.`, Space, →, ↓ | Next entry |
| 1 | Select / confirm |

## Launcher script: `tools/mame/lua/disc_play.lua`

```
ksys573.exe ddrshine -cdrom <disc>.chd -nvram_directory <folder>\nvram -cfg_directory <folder>\cfg ^
    -window -autoboot_script <repo>\tools\mame\lua\disc_play.lua
```

It starts in the disc installer with the keys above. In the game P1's menu buttons are
**Left Ctrl or `,` = left** (Button 2) and **Left Alt, `.` or Space = right** (Button 3); the
arrow keys are the dance pad again, and Button 1 has no key. It changes only MAME's *default* key
assignments, which MAME doesn't save, so a key you assigned yourself (Tab → Input) still wins.
MAME does save the DIP setting on exit, so give the session its own `-cfg_directory`: otherwise
plain MAME runs and `ddrshine.py test` start with whatever DIP 4 was last set to.

It adds two keys:

| Key | What it does |
|---|---|
| J | Sets DIP 4 on (Flash ROM), resets, and holds TEST for 8 s: the cabinet's "boot the installed mix" step. Use it after an install finishes. |
| K | Sets DIP 4 off (CD-ROM) and resets into the disc installer. |

Keep the disc in the drive (`-cdrom`), because the installed mix reads its songs and movies from it.
Give each session its own `-nvram_directory`: it holds the install. Set `DDRS_START=flash` in the
environment to start with DIP 4 ON (the installed mix, without holding TEST).

## MAME's own keys

These are standard MAME defaults; not each one has been checked in this build.

| Key | What it does |
|---|---|
| Tab | MAME menu (DIP switches, input remapping, and so on) |
| P | Pause |
| Esc | Quit |
| F3 / Shift+F3 | Soft reset / hard reset |
| Shift+F7, then a key | Save a state in that slot |
| F7, then a key | Load the state in that slot |
| Page Down (hold) | Fast-forward, useful through long loads |
| F10 | Speed throttling on or off |
| F11 | Show the frame rate |
| F12 | Screenshot |
| Shift+F12 | Start or stop recording video |
| F8 / F9 | Frameskip down / up |
| `~` | Volume and other sliders |
| Alt+Enter | Fullscreen or windowed |

F7 loads a saved state, so don't press it unless you mean to.
