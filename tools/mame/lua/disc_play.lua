-- Interactive SuperDisc session (docs/mame-keys.md). Run with -autoboot_script; starts in the
-- disc installer (DIP 4 OFF). Hotkeys:
--   J: DIP 4 ON (boot from flash), reset, hold TEST for 8 s (RTC reset) -> play the installed mix
--   K: DIP 4 OFF, reset -> back to the disc installer
-- Env DDRS_START=flash starts with DIP 4 ON instead (the installed mix, no TEST hold).
-- In the installer the arrow keys also move the cursor (up/left previous, down/right next),
-- and Left Ctrl (P1 Button 1, which the installer ignores) is next.
local m = manager.machine
local dip = m.ioport.ports[":IN1"].fields["Start Up Device"]
local test = m.ioport.ports[":IN3"].fields["Service Mode"]
local inp = m.input
local KJ = inp:code_from_token("KEYCODE_J")
local KK = inp:code_from_token("KEYCODE_K")
local CD = dip.mask                     -- DIP 4: CD-ROM Drive = 0x08, Flash ROM = 0 (the default)
dip.user_value = (os.getenv("DDRS_START") == "flash") and 0 or CD
local b_prev = m.ioport.ports[":IN2"].fields["P1 Button 2"]
local b_next = m.ioport.ports[":IN2"].fields["P1 Button 3"]
local UP, DOWN = inp:code_from_token("KEYCODE_UP"), inp:code_from_token("KEYCODE_DOWN")
local LEFT, RIGHT = inp:code_from_token("KEYCODE_LEFT"), inp:code_from_token("KEYCODE_RIGHT")
local LCTRL = inp:code_from_token("KEYCODE_LCONTROL")
local hold_until, wasj, wask = nil, false, false
local held_prev, held_next = false, false
emu.register_frame_done(function()
  local t = m.time:as_double()
  local installer = dip.user_value == CD
  local pj, pk = inp:code_pressed(KJ), inp:code_pressed(KK)
  if pj and not wasj then
    dip.user_value = 0
    m:soft_reset()
    hold_until = t + 8
    test:set_value(1)
  elseif pk and not wask then
    dip.user_value = CD
    m:soft_reset()
  end
  wasj, wask = pj, pk
  -- installer only: arrows and Left Ctrl also work as the menu buttons (it reads no pad, no Button 1).
  -- P1 Button 2 (Alt) = previous entry, P1 Button 3 (Space) = next entry.
  local prev = installer and (inp:code_pressed(UP) or inp:code_pressed(LEFT))
  local nxt = installer and (inp:code_pressed(DOWN) or inp:code_pressed(RIGHT) or inp:code_pressed(LCTRL))
  if prev ~= held_prev then if prev then b_prev:set_value(1) else b_prev:clear_value() end; held_prev = prev end
  if nxt ~= held_next then if nxt then b_next:set_value(1) else b_next:clear_value() end; held_next = nxt end
  if hold_until and t >= hold_until then test:clear_value(); hold_until = nil end
end, "ddrshine_disc_play")
