-- Interactive SuperDisc session (docs/mame-keys.md). Run with -autoboot_script; starts in the
-- disc installer (DIP 4 OFF). Hotkeys:
--   J: DIP 4 ON (boot from flash), reset, hold TEST for 8 s (RTC reset) -> play the installed mix
--   K: DIP 4 OFF, reset -> back to the disc installer
-- Env DDRS_START=flash starts with DIP 4 ON instead (the installed mix, no TEST hold).
-- Env DDRS_KEYLOG=<file>: log presses of Ctrl/Alt/Space/,/. and P1's input bits 12-15.
--
-- Keys. The cabinet's 1P menu buttons are P1 Button 2 (left / previous) and P1 Button 3
-- (right / next): the installer reads only those two and Start, and in game a Button 2 press
-- moves Select Option's choice left (docs/mods.md). MAME's stock keys make those Alt and Space
-- and give Left Ctrl to Button 1, which neither uses. So this script assigns:
--   Button 2 (left):  Left Ctrl, `,`               (+ Left, Up in the installer)
--   Button 3 (right): Left Alt, `.`, Space          (+ Right, Down in the installer)
--   Button 1:         no key (joystick/mouse kept)
-- The arrow keys stay on the dance pad in game. Only the fields' *default* assignments change,
-- which MAME doesn't save, so a key you assigned yourself in Tab -> Input wins and none of this
-- reaches the cfg file. (MAME does save the DIP setting: run with its own -cfg_directory.)
--
-- MAME runs an autoboot script again after every soft reset (in the same Lua state, keeping
-- frame callbacks), so the state lives in the global DDRS_DISC_PLAY and the frame callback is
-- registered only on the first run.
local m = manager.machine
local dip = m.ioport.ports[":IN1"].fields["Start Up Device"]
local test = m.ioport.ports[":IN3"].fields["Service Mode"]
local inp = m.input
local CD = dip.mask                     -- DIP 4: CD-ROM Drive = 0x08, Flash ROM = 0 (the default)
local IN2 = m.ioport.ports[":IN2"]
local B = {IN2.fields["P1 Button 1"], IN2.fields["P1 Button 2"], IN2.fields["P1 Button 3"]}

local function non_keyboard(tokens)     -- the stock sequence's joystick/mouse/gun alternatives
  local out = {}
  for part in (tokens .. " OR "):gmatch("(.-) OR ") do
    if part ~= "" and not part:find("^KEYCODE_") then out[#out + 1] = part end
  end
  return out
end

local function join(list) return table.concat(list, " OR ") end

local first = not DDRS_DISC_PLAY
if first then
  local extra = {}
  for i, f in ipairs(B) do extra[i] = non_keyboard(inp:seq_to_tokens(f:default_input_seq("standard"))) end
  DDRS_DISC_PLAY = {dip = (os.getenv("DDRS_START") == "flash") and 0 or CD, hold_until = nil, extra = extra}
end
local S = DDRS_DISC_PLAY

local function apply_keys(installer)
  local b2 = {"KEYCODE_LCONTROL", "KEYCODE_COMMA"}
  local b3 = {"KEYCODE_LALT", "KEYCODE_STOP", "KEYCODE_SPACE"}
  if installer then                     -- the installer reads no pad
    b2[#b2 + 1] = "KEYCODE_LEFT"; b2[#b2 + 1] = "KEYCODE_UP"
    b3[#b3 + 1] = "KEYCODE_RIGHT"; b3[#b3 + 1] = "KEYCODE_DOWN"
  end
  local seq = {{}, b2, b3}
  for i, f in ipairs(B) do
    for _, t in ipairs(S.extra[i]) do seq[i][#seq[i] + 1] = t end
    f:set_default_input_seq("standard", inp:seq_from_tokens(join(seq[i])))
  end
end

local function reset_to(value, hold)
  S.dip = value
  dip.user_value = value
  S.hold_until = hold and (m.time:as_double() + 8) or nil
  if hold then test:set_value(1) end
  apply_keys(value == CD)
  m:soft_reset()
end

-- every run (first start and after each reset): put the chosen state back
dip.user_value = S.dip
if S.hold_until then test:set_value(1) end
apply_keys(S.dip == CD)

if first then
  local KJ = inp:code_from_token("KEYCODE_J")
  local KK = inp:code_from_token("KEYCODE_K")
  local wasj, wask = inp:code_pressed(KJ), inp:code_pressed(KK)
  local keylog = os.getenv("DDRS_KEYLOG") and io.open(os.getenv("DDRS_KEYLOG"), "a")
  local logged = {}
  local LOGKEYS = {}
  for _, k in ipairs({{"LCtrl", "KEYCODE_LCONTROL"}, {"LAlt", "KEYCODE_LALT"}, {"Space", "KEYCODE_SPACE"},
                      {",", "KEYCODE_COMMA"}, {".", "KEYCODE_STOP"}}) do
    LOGKEYS[#LOGKEYS + 1] = {k[1], inp:code_from_token(k[2])}
  end
  emu.register_frame_done(function()
    local t = m.time:as_double()
    local pj, pk = inp:code_pressed(KJ), inp:code_pressed(KK)
    if pj and not wasj then
      reset_to(0, true)                   -- flash, hold TEST 8 s
    elseif pk and not wask then
      reset_to(CD, false)                 -- disc installer
    end
    wasj, wask = pj, pk
    if keylog then
      for _, k in ipairs(LOGKEYS) do
        local now = inp:code_pressed(k[2])
        if now ~= (logged[k[1]] or false) then
          logged[k[1]] = now
          keylog:write(string.format("%.2f %s %s  IN2 P1 bits 12-15 (active low)=%x mode=%s\n", t, k[1],
            now and "down" or "up", (IN2:read() >> 12) & 0xf, S.dip == CD and "installer" or "game"))
          keylog:flush()
        end
      end
    end
    if S.hold_until and t >= S.hold_until then test:clear_value(); S.hold_until = nil end
  end, "ddrshine_disc_play")
end
