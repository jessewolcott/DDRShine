-- Interactive SuperDisc session (docs/mame-keys.md). Run with -autoboot_script; starts in the
-- disc installer (DIP 4 OFF). Hotkeys:
--   J: DIP 4 ON (boot from flash), reset, hold TEST for 8 s (RTC reset) -> play the installed mix
--   K: DIP 4 OFF, reset -> back to the disc installer
-- Env DDRS_START=flash starts with DIP 4 ON instead (the installed mix, no TEST hold).
-- In the installer the arrow keys also move the cursor (up/left previous, down/right next),
-- and Left Ctrl (P1 Button 1, which the installer ignores) is next.
--
-- MAME runs an autoboot script again after every soft reset (in the same Lua state), so the
-- chosen DIP setting and a pending TEST hold live in the global DDRS_DISC_PLAY, set up once.
local m = manager.machine
local dip = m.ioport.ports[":IN1"].fields["Start Up Device"]
local test = m.ioport.ports[":IN3"].fields["Service Mode"]
local inp = m.input
local CD = dip.mask                     -- DIP 4: CD-ROM Drive = 0x08, Flash ROM = 0 (the default)

if not DDRS_DISC_PLAY then
  DDRS_DISC_PLAY = {dip = (os.getenv("DDRS_START") == "flash") and 0 or CD, hold_until = nil}
end
local S = DDRS_DISC_PLAY
dip.user_value = S.dip
if S.hold_until then test:set_value(1) end

local KJ = inp:code_from_token("KEYCODE_J")
local KK = inp:code_from_token("KEYCODE_K")
local b_prev = m.ioport.ports[":IN2"].fields["P1 Button 2"]
local b_next = m.ioport.ports[":IN2"].fields["P1 Button 3"]
local UP, DOWN = inp:code_from_token("KEYCODE_UP"), inp:code_from_token("KEYCODE_DOWN")
local LEFT, RIGHT = inp:code_from_token("KEYCODE_LEFT"), inp:code_from_token("KEYCODE_RIGHT")
local LCTRL = inp:code_from_token("KEYCODE_LCONTROL")
-- a key still held from before the reset must not fire again
local wasj, wask = inp:code_pressed(KJ), inp:code_pressed(KK)
local held_prev, held_next = false, false

local function reset_to(value, hold)
  S.dip = value
  dip.user_value = value
  S.hold_until = hold and (m.time:as_double() + 8) or nil
  if hold then test:set_value(1) end
  m:soft_reset()
end

emu.register_frame_done(function()
  local t = m.time:as_double()
  local installer = S.dip == CD
  local pj, pk = inp:code_pressed(KJ), inp:code_pressed(KK)
  if pj and not wasj then
    reset_to(0, true)                     -- flash, hold TEST 8 s
  elseif pk and not wask then
    reset_to(CD, false)                   -- disc installer
  end
  wasj, wask = pj, pk
  -- installer only: arrows and Left Ctrl also work as the menu buttons (it reads no pad, no Button 1).
  -- P1 Button 2 (Alt) = previous entry, P1 Button 3 (Space) = next entry.
  local prev = installer and (inp:code_pressed(UP) or inp:code_pressed(LEFT))
  local nxt = installer and (inp:code_pressed(DOWN) or inp:code_pressed(RIGHT) or inp:code_pressed(LCTRL))
  if prev ~= held_prev then if prev then b_prev:set_value(1) else b_prev:clear_value() end; held_prev = prev end
  if nxt ~= held_next then if nxt then b_next:set_value(1) else b_next:clear_value() end; held_next = nxt end
  if S.hold_until and t >= S.hold_until then test:clear_value(); S.hold_until = nil end
end, "ddrshine_disc_play")
