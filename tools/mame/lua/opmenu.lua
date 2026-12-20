-- Operator menu boot: like play.lua (DIP 4 = Flash ROM, TEST held for the first DDRS_TEST_HOLD s),
-- then a TEST press at DDRS_MENU_AT s (default 100) opens TEST MODE, and DDRS_MENU moves run one
-- every DDRS_MENU_EVERY s (default 1.0) with a snapshot after each:
--   < / > P1 Button 1 / 2 (cabinet menu left/right), L / R / U / D pad arrows, S 1P Start,
--   T TEST, W wait, N snapshot only.
-- Example (EXTREME: MAIN MENU -> MEMORY CARD OPTIONS): DDRS_MENU=">>>>>>>S" (see docs/memcard.md).
local P = manager.machine.ioport.ports
P[":IN1"].fields["Start Up Device"].user_value = 0
local test = P[":IN3"].fields["Service Mode"]
local keys = {
  ["<"] = P[":IN2"].fields["P1 Button 1"], [">"] = P[":IN2"].fields["P1 Button 2"],
  S = P[":IN2"].fields["1 Player Start"], T = test,
  L = P[":STAGE"].fields["P1 Left"], R = P[":STAGE"].fields["P1 Right"],
  U = P[":STAGE"].fields["P1 Up"], D = P[":STAGE"].fields["P1 Down"],
}
local hold_until = tonumber(os.getenv("DDRS_TEST_HOLD") or "8")
local menu_at = tonumber(os.getenv("DDRS_MENU_AT") or "100")
local every = tonumber(os.getenv("DDRS_MENU_EVERY") or "1.0")
local moves = os.getenv("DDRS_MENU") or ""
local stopat = tonumber(os.getenv("DDRS_STOP") or "200")
local held, opened, i, next_move = false, false, 1, menu_at + 4
local release = {}
local shot_at = nil
local done_at = nil
local function press(f, t) f:set_value(1); table.insert(release, {f, t + 0.25}) end
emu.register_frame_done(function()
  local t = manager.machine.time:as_double()
  if hold_until > 0 and t < hold_until and not held then test:set_value(1); held = true end
  if held and t >= hold_until then test:set_value(0); held = false end
  for k = #release, 1, -1 do
    if t >= release[k][2] then release[k][1]:set_value(0); table.remove(release, k) end
  end
  if not opened and t >= menu_at then press(test, t); opened = true; shot_at = t + 3 end
  if opened and t >= next_move then
    if i <= #moves then
      local c = moves:sub(i, i)
      if keys[c] then press(keys[c], t) end
      shot_at = t + every * 0.8
      i = i + 1
    elseif not done_at then done_at = t end
    next_move = t + every
  end
  if shot_at and t >= shot_at then manager.machine.video:snapshot(); shot_at = nil end
  if t >= stopat or (done_at and t >= done_at + 2) then manager.machine:exit() end
end, "ddrshine_opmenu")
