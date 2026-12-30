-- The graphical menu's hardware test mode (k573tools fancymenu/test.c), scripted: boots the
-- disc installer with DIP switch 1 on (the menu starts in the test mode), walks the three pages
-- with the 1P/2P menu buttons, snapshots each, then holds 1P Start to go back to the menu.
-- DDRS_EXTRA_LUA: another script to load first (e.g. lamplog.lua, watchdog.lua).
-- DDRS_SW1=0: leave DIP switch 1 off (then pick TEST MODE in the menu: DDRS_TEST_PRESSES =
-- presses of 1P menu-left to reach it, default 1, since it is the last entry).
local P = manager.machine.ioport.ports
if os.getenv("DDRS_EXTRA_LUA") then dofile(os.getenv("DDRS_EXTRA_LUA")) end
local IN1, IN2, ST = P[":IN1"], P[":IN2"], P[":STAGE"]
local sw1 = os.getenv("DDRS_SW1") ~= "0"
local f = {
  p1l = IN2.fields["P1 Button 2"], p1r = IN2.fields["P1 Button 3"], p1s = IN2.fields["1 Player Start"],
  p2l = IN2.fields["P2 Button 2"], p2r = IN2.fields["P2 Button 3"], p2s = IN2.fields["2 Players Start"],
  up1 = ST.fields["P1 Up"], left2 = ST.fields["P2 Left"], right1 = ST.fields["P1 Right"],
}
local A = {}
local function at(t, k, v) A[#A + 1] = {t = t, k = k, v = v} end
local function press(t, k, len) at(t, k, 1); at(t + (len or 0.3), k, 0) end
local function snap(t) A[#A + 1] = {t = t, snap = true} end

local t = 62
if sw1 then
  IN1.fields["Unused 1"].user_value = 0    -- DIP switch 1 on (active low)
else
  t = 66
  for i = 1, tonumber(os.getenv("DDRS_TEST_PRESSES") or "1") do press(t, "p1l"); t = t + 1 end
  press(t, "p1s"); t = t + 1
end
snap(t + 4)                                -- SOUND, idle
at(t + 5, "p2l", 1); snap(t + 6.5); at(t + 7, "p2l", 0)            -- left channel, BOTH
press(t + 8, "p2s")                        -- -> HIGH
at(t + 9, "p2l", 1); at(t + 9, "p2r", 1); snap(t + 10.5); at(t + 11, "p2l", 0); at(t + 11, "p2r", 0)
press(t + 12, "p2s")                       -- -> LOW
at(t + 13, "p2r", 1); snap(t + 14.5); at(t + 15, "p2r", 0)
press(t + 17, "p1r")                       -- INPUT
at(t + 19, "up1", 1); at(t + 19, "left2", 1); press(t + 19, "p2r", 3)
snap(t + 21); at(t + 22, "up1", 0); at(t + 22, "left2", 0)
snap(t + 23)
press(t + 25, "p1r")                       -- LIGHTS: 1P UP
snap(t + 27)
for i = 1, 10 do press(t + 27 + i * 0.8, "p2r") end                 -- BODY LEFT HIGH
snap(t + 36.5)
for i = 1, 5 do press(t + 36.5 + i * 0.8, "p2r") end                -- ALL ON
snap(t + 41.5)
at(t + 43, "p1s", 1); snap(t + 43.6); at(t + 45, "p1s", 0)          -- hold START: back to the menu
snap(t + 48)
local stop = t + 50
emu.register_frame_done(function()
  local now = manager.machine.time:as_double()
  while #A > 0 and now >= A[1].t do
    local a = table.remove(A, 1)
    if a.snap then manager.machine.video:snapshot() else f[a.k]:set_value(a.v) end
  end
  if now >= stop then
    if sw1 then IN1.fields["Unused 1"].user_value = 1 end   -- MAME saves DIP settings in its cfg
    manager.machine:exit()
  end
end, "ddrshine_testmode")
