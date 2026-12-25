-- RANDOM / ROULETTE check (EXTREME engine): coin in, Start into Select Music, screenshot the
-- wheel, step once with P1 Button 2, Start, stop the spin with Start, pick, and screenshot the
-- result. RANDOM and ROULETTE are only on the wheel in the new sort, so build with
-- `--default-sort new`: it opens on the song below ROULETTE, and Button 2 steps back onto it.
-- The log lists every highlighted song id, so you can see what the spin landed on.
-- Run: python tools/ddrshine.py test --out <build> --seconds 420 --script tools/mame/lua/roulette.lua
-- Env: DDRS_OUT (log; `test` sets it), DDRS_COIN_AT (s, default 110), DDRS_STOP (s; `test --seconds`).
local m = manager.machine
local P = m.ioport.ports
P[":IN1"].fields["Start Up Device"].user_value = 0           -- DIP 4: boot from flash
local test = P[":IN3"].fields["Service Mode"]
local coin = P[":IN1"].fields["Coin 1"]
local start = P[":IN2"].fields["1 Player Start"]
local btn = P[":IN2"].fields["P1 Button 2"]
local mem = m.devices[":maincpu"].spaces["program"]
local SCENE, SEL = 0x800f0028, 0x800ebf44                     -- EXTREME's scene u16, highlighted id u32
local coin_at = tonumber(os.getenv("DDRS_COIN_AT") or "110")
local stopat = tonumber(os.getenv("DDRS_STOP") or "420")
local log = io.open(os.getenv("DDRS_OUT") or "roulette.txt", "w")
local function W(s) log:write(string.format("%.1f %s\n", m.time:as_double(), s)); log:flush() end
local pulses, phase, nextact, lastsel, lastscene, shot5 = {}, "boot", 0, nil, nil, nil
local function press(f, t, d) f:set_value(1); pulses[#pulses+1] = {f, t + (d or 0.3)} end
emu.register_frame_done(function()
  local t = m.time:as_double()
  for i = #pulses, 1, -1 do if t >= pulses[i][2] then pulses[i][1]:clear_value(); table.remove(pulses, i) end end
  if t < 8 then test:set_value(1) elseif phase == "boot" then test:clear_value(); phase = "wait" end
  local scene, sel = mem:read_u16(SCENE), mem:read_u32(SEL)
  if scene ~= lastscene then W(string.format("scene %x sel %d", scene, sel)); lastscene = scene end
  if sel ~= lastsel then W("sel " .. sel); lastsel = sel end
  if phase == "wait" and t >= coin_at then press(coin, t, 0.4); phase = "coin2"; nextact = t + 1 end
  if phase == "coin2" and t >= nextact then press(coin, t, 0.4); phase = "start"; nextact = t + 2 end
  if phase == "start" and t >= nextact then
    if scene == 0xc then phase = "scroll"; nextact = t + 2 else press(start, t); nextact = t + 3 end
  end
  if phase == "scroll" and t >= nextact then
    m.video:snapshot(); W("shot open sel " .. sel); phase = "step"; nextact = t + 1
  end
  if phase == "step" and t >= nextact then press(btn, t, 0.15); phase = "shot"; nextact = t + 2.5 end
  if phase == "shot" and t >= nextact then m.video:snapshot(); press(start, t); W("start on ROULETTE"); phase = "after"; nextact = t + 12 end
  if phase == "after" and t >= nextact then press(start, t, 0.2); W("start to stop the spin"); phase = "stopped"; nextact = t + 1.5 end
  if phase == "stopped" and t >= nextact then m.video:snapshot(); W("shot stopped sel " .. sel); press(start, t, 0.2); W("start to pick"); phase = "play" end
  if phase == "play" and scene == 5 and not shot5 then shot5 = t + 3 end   -- CLEARED/FAILED
  if shot5 and t >= shot5 then m.video:snapshot(); W("shot result"); shot5 = 1e9 end
  if t >= stopat then log:close(); m:exit() end
end, "roulette")
