-- Theme check (EXTREME engine): coin in, Start through to Select Difficulty, then screenshot
-- Select Difficulty as the cursor moves, then Select Music, then hold Start on a song to open
-- Select Option and screenshot it as the cursor moves. Used to check a theme's Select
-- Difficulty and Select Option pieces (docs/theme.md).
-- Run: python tools/ddrshine.py test --out <build> --seconds 330 --script tools/mame/lua/themeshots.lua
-- Env: DDRS_OUT (log of scenes and shots; `test` sets it), DDRS_COIN_AT (s, default 110),
--      DDRS_STOP (s; `test --seconds`).
local m = manager.machine
local P = m.ioport.ports
P[":IN1"].fields["Start Up Device"].user_value = 0           -- DIP 4: boot from flash
local test = P[":IN3"].fields["Service Mode"]
local coin = P[":IN1"].fields["Coin 1"]
local start = P[":IN2"].fields["1 Player Start"]
local b3 = P[":IN2"].fields["P1 Button 3"]
local pr = P[":STAGE"].fields["P1 Right"]
local mem = m.devices[":maincpu"].spaces["program"]
local SCENE = 0x800f0028                                      -- EXTREME's scene u16 (docs/testing.md)
local coin_at = tonumber(os.getenv("DDRS_COIN_AT") or "110")
local stopat = tonumber(os.getenv("DDRS_STOP") or "330")
local log = io.open(os.getenv("DDRS_OUT") or "themeshots.txt", "w")
local function W(s) log:write(string.format("%.1f %s\n", m.time:as_double(), s)); log:flush() end
local function done() log:close(); m:exit() end
local pulses, phase, nextact, lastscene, k = {}, "boot", 0, nil, 0
local function press(f, t, d) f:set_value(1); pulses[#pulses+1] = {f, t + (d or 0.3)} end
local function shot(s) m.video:snapshot(); W("shot " .. s) end
emu.register_frame_done(function()
  local t = m.time:as_double()
  for i = #pulses, 1, -1 do if t >= pulses[i][2] then pulses[i][1]:clear_value(); table.remove(pulses, i) end end
  if t < 8 then test:set_value(1) elseif phase == "boot" then test:clear_value(); phase = "wait" end
  local scene = mem:read_u16(SCENE)
  if scene ~= lastscene then W(string.format("scene %x", scene)); lastscene = scene end
  if phase == "wait" and t >= coin_at then press(coin, t, 0.4); phase = "coin2"; nextact = t + 1 end
  if phase == "coin2" and t >= nextact then press(coin, t, 0.4); phase = "start"; nextact = t + 2 end
  if phase == "start" and t >= nextact then
    if scene == 0xd then phase = "diff"; nextact = t + 1.5; k = 0           -- Select Difficulty
    else shot("pre"); press(start, t); nextact = t + 3 end
  end
  if phase == "diff" and t >= nextact then
    shot("diff " .. k)
    if k == 0 or k == 1 then press(b3, t, 0.15) elseif k == 2 or k == 3 then press(pr, t, 0.15)
    elseif k == 4 then press(start, t, 0.2); phase = "tosel" end
    k = k + 1; nextact = t + 1.2
  end
  if phase == "tosel" and scene == 0xc then phase = "sel"; nextact = t + 4 end  -- Select Music
  if phase == "sel" and t >= nextact then shot("select"); press(b3, t, 0.15); phase = "sel2"; nextact = t + 1.5 end
  -- holding Start on a song opens Select Option
  if phase == "sel2" and t >= nextact then shot("on song"); press(start, t, 3.5); phase = "opt"; nextact = t + 4.5; k = 0 end
  if phase == "opt" and t >= nextact then
    shot("opt " .. k)
    if k % 2 == 0 then press(b3, t, 0.15) else press(pr, t, 0.15) end
    k = k + 1; nextact = t + 0.8
    if k > 10 then done() end
  end
  if t > stopat then done() end
end, "themeshots")
