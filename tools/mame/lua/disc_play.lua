-- Interactive SuperDisc session (docs/mame-keys.md). Run with -autoboot_script; starts in the
-- disc installer (DIP 4 OFF). Hotkeys:
--   J: DIP 4 ON (boot from flash), reset, hold TEST for 8 s (RTC reset) -> play the installed mix
--   K: DIP 4 OFF, reset -> back to the disc installer
-- Env DDRS_START=flash starts with DIP 4 ON instead (the installed mix, no TEST hold).
-- Env DDRS_KEYLOG=<file>: log presses of Ctrl/Alt/Space/,/. and P1's input bits 12-15.
--
-- Keys. The installer reads only P1 Button 2 (previous), P1 Button 3 (next) and Start, so while
-- it runs the key assignments are swapped so left-hand keys go back and right-hand keys go on:
--   previous: Left Ctrl, Left, Up, `,`         next: Left Alt, Right, Down, `.`, Space
-- In the game the stock assignments are back (Ctrl = P1 Button 1, Alt = P1 Button 2), plus
-- `,` and `.` as extra P1 Button 1 / Button 2 keys. Only the fields' *default* assignments are
-- changed, which MAME doesn't save, so a key you assigned yourself in Tab -> Input wins and
-- nothing of this reaches the cfg file. (MAME does save the DIP setting: run with its own
-- -cfg_directory.)
--
-- MAME runs an autoboot script again after every soft reset (in the same Lua state), so the
-- chosen DIP setting, a pending TEST hold and the stock key assignments live in the global
-- DDRS_DISC_PLAY, set up once.
local m = manager.machine
local dip = m.ioport.ports[":IN1"].fields["Start Up Device"]
local test = m.ioport.ports[":IN3"].fields["Service Mode"]
local inp = m.input
local CD = dip.mask                     -- DIP 4: CD-ROM Drive = 0x08, Flash ROM = 0 (the default)
local IN2 = m.ioport.ports[":IN2"]
local B = {IN2.fields["P1 Button 1"], IN2.fields["P1 Button 2"], IN2.fields["P1 Button 3"]}

if not DDRS_DISC_PLAY then
  local stock = {}
  for i, f in ipairs(B) do stock[i] = inp:seq_to_tokens(f:default_input_seq("standard")) end
  DDRS_DISC_PLAY = {dip = (os.getenv("DDRS_START") == "flash") and 0 or CD, hold_until = nil,
                    stock = stock, mode = nil}
end
local S = DDRS_DISC_PLAY
dip.user_value = S.dip
if S.hold_until then test:set_value(1) end

local function apply_keys(installer)
  local mode = installer and "installer" or "game"
  if S.mode == mode then return end
  S.mode = mode
  local seq = installer and {
    "",                                                                        -- Button 1: unused there
    "KEYCODE_LCONTROL OR KEYCODE_LEFT OR KEYCODE_UP OR KEYCODE_COMMA",          -- Button 2 = previous
    "KEYCODE_LALT OR KEYCODE_RIGHT OR KEYCODE_DOWN OR KEYCODE_STOP OR KEYCODE_SPACE",  -- Button 3 = next
  } or {
    S.stock[1] .. " OR KEYCODE_COMMA",                                         -- menu left, plus `,`
    S.stock[2] .. " OR KEYCODE_STOP",                                          -- menu right, plus `.`
    S.stock[3],
  }
  for i, f in ipairs(B) do f:set_default_input_seq("standard", inp:seq_from_tokens(seq[i])) end
end
S.mode = nil                            -- re-apply after a reset
apply_keys(S.dip == CD)

local KJ = inp:code_from_token("KEYCODE_J")
local KK = inp:code_from_token("KEYCODE_K")
-- a key still held from before the reset must not fire again
local wasj, wask = inp:code_pressed(KJ), inp:code_pressed(KK)

local keylog = os.getenv("DDRS_KEYLOG") and io.open(os.getenv("DDRS_KEYLOG"), "a")
local logged = {}
local LOGKEYS = {}
for _, k in ipairs({{"LCtrl", "KEYCODE_LCONTROL"}, {"LAlt", "KEYCODE_LALT"}, {"Space", "KEYCODE_SPACE"},
                    {",", "KEYCODE_COMMA"}, {".", "KEYCODE_STOP"}}) do
  LOGKEYS[#LOGKEYS + 1] = {k[1], inp:code_from_token(k[2])}
end

local function reset_to(value, hold)
  S.dip = value
  dip.user_value = value
  S.hold_until = hold and (m.time:as_double() + 8) or nil
  if hold then test:set_value(1) end
  apply_keys(value == CD)
  m:soft_reset()
end

emu.register_frame_done(function()
  local t = m.time:as_double()
  local pj, pk = inp:code_pressed(KJ), inp:code_pressed(KK)
  if pj and not wasj then
    reset_to(0, true)                     -- flash, hold TEST 8 s
  elseif pk and not wask then
    reset_to(CD, false)                   -- disc installer
  end
  wasj, wask = pj, pk
  if keylog then
    for _, k in ipairs(LOGKEYS) do
      local now = inp:code_pressed(k[2])
      if now ~= (logged[k[1]] or false) then
        logged[k[1]] = now
        keylog:write(string.format("%.2f %s %s  IN2 P1 bits 12-15 (active low)=%x mode=%s\n", t, k[1],
          now and "down" or "up", (IN2:read() >> 12) & 0xf, S.mode))
        keylog:flush()
      end
    end
  end
  if S.hold_until and t >= S.hold_until then test:clear_value(); S.hold_until = nil end
end, "ddrshine_disc_play")
