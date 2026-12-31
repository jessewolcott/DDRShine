-- Custom-folder check (EXTREME engine, build --folders): coin in, Start into Select Music (which
-- must open in the version sort), log every folder's group key and songs, then open one folder,
-- pick its first song and play it through Select Difficulty to the stage and its end.
-- Output (DDRS_OUT; `test` sets it):
--   G <n> key=0x<key> start=<i> count=<songs>    one per folder header (wheel object +0x954/+0x9cc/+0xa44)
--   F <header id> <id>,<id>,...                  one per folder, in wheel order
--   P folder <header id> song <id>                the song picked
--   scene 0x<v> at <t>                           every scene change; 4 = stage, 5 = CLEARED/FAILED
-- Run: python tools/ddrshine.py test --out <build> --seconds 600 --script tools/mame/lua/foldercheck.lua
-- Env: DDRS_COIN_AT (s, default 120), DDRS_STOP (s), DDRS_PLAY_FOLDER (header index from 0, default 0),
--      DDRS_FOLDER_LO (first header id: 540 with --songcap, 251 without).
-- Every wait is bounded by DDRS_STOP and a step count.
local m = manager.machine
local P = m.ioport.ports
P[":IN1"].fields["Start Up Device"].user_value = 0           -- DIP 4: boot from flash
local test = P[":IN3"].fields["Service Mode"]
local coin = P[":IN1"].fields["Coin 1"]
local start = P[":IN2"].fields["1 Player Start"]
local b3 = P[":IN2"].fields["P1 Button 3"]
local mem = m.devices[":maincpu"].spaces["program"]
local SCENE = 0x800f0028                 -- EXTREME's scene u16
local LIGHT = 0x800f00b0                 -- Select Difficulty: 1 = LIGHT (the emulated pad is ignored there)
local WHEEL = tonumber(os.getenv("DDRS_WHEEL") or "0x80230000")   -- wheel object (idcap); stock differs
local FOLDER_LO = tonumber(os.getenv("DDRS_FOLDER_LO") or "540")
local PLAY = tonumber(os.getenv("DDRS_PLAY_FOLDER") or "0")
local coin_at = tonumber(os.getenv("DDRS_COIN_AT") or "120")
local stopat = tonumber(os.getenv("DDRS_STOP") or "600")
local out = io.open(os.getenv("DDRS_OUT") or "foldercheck.txt", "w")
local function log(s) out:write(s .. "\n"); out:flush() end
local function done() log("end at " .. string.format("%.1f", m.time:as_double())); out:close(); m:exit() end
local pulses, phase, nextact, steps, seen, nheads = {}, "boot", 0, 0, {}, 0
local lastscene, target, picked, shot_at = -1, nil, nil, 0
local function press(f, t, d) f:set_value(1); pulses[#pulses+1] = {f, t + (d or 0.3)} end
local function wheel()
  local n, c = mem:read_u16(WHEEL + 4), mem:read_u16(WHEEL)
  local L = {}
  for k = 0, math.min(n, 700) - 1 do L[k] = mem:read_u16(WHEEL + 0x18 + 2 * k) end
  return L, n, c
end
emu.register_frame_done(function()
  local t = m.time:as_double()
  for i = #pulses, 1, -1 do if t >= pulses[i][2] then pulses[i][1]:clear_value(); table.remove(pulses, i) end end
  if t < 8 then test:set_value(1) elseif phase == "boot" then test:clear_value(); phase = "wait" end
  local scene = mem:read_u16(SCENE)
  if scene ~= lastscene then log(string.format("scene 0x%x at %.1f", scene, t)); lastscene = scene end
  if phase == "wait" and t >= coin_at then press(coin, t, 0.4); phase = "coin2"; nextact = t + 1 end
  if phase == "coin2" and t >= nextact then press(coin, t, 0.4); phase = "start"; nextact = t + 2 end
  if phase == "start" and t >= nextact then
    if scene == 0xc then phase = "keys"; nextact = t + 4 else press(start, t); nextact = t + 3 end
  end
  if phase == "keys" and t >= nextact then
    m.video:snapshot()
    for k = 0, 40 do
      local g = mem:read_u16(WHEEL + 0x954 + 2 * k)
      if g == 0 then break end
      nheads = k + 1
      log(string.format("G %d key=0x%x start=%d count=%d", k, g, mem:read_u16(WHEEL + 0x9cc + 2 * k),
        mem:read_u16(WHEEL + 0xa44 + 2 * k)))
    end
    target = FOLDER_LO + PLAY
    phase = "walk"; nextact = t + 1
  end
  if phase == "walk" and t >= nextact then             -- open and close every folder once
    local L, n, c = wheel()
    local h = L[c]
    if h and h >= FOLDER_LO then
      if L[c + 1] and L[c + 1] < FOLDER_LO then
        if not seen[h] then
          local ids = {}
          for k = c + 1, n - 1 do if L[k] >= FOLDER_LO then break end; ids[#ids+1] = tostring(L[k]) end
          log(string.format("F %d %s", h, table.concat(ids, ","))); seen[h] = true
          m.video:snapshot(); log(string.format("S folder %d", h))
        end
        press(start, t, 0.12)                              -- close it
      elseif not seen[h] then press(start, t, 0.12)        -- open it
      else
        local all = true
        for k = 0, nheads - 1 do if not seen[FOLDER_LO + k] then all = false end end
        if all then phase = "goto" else press(b3, t, 0.12) end
      end
    else press(b3, t, 0.12) end
    nextact = t + 0.9; steps = steps + 1
    if steps > 400 then log("walk: too many steps"); done() end
  end
  if phase == "goto" and t >= nextact then             -- to the folder to play, open it, first song
    local L, n, c = wheel()
    local h = L[c]
    if h == target and L[c + 1] and L[c + 1] < FOLDER_LO then
      press(b3, t, 0.12); phase = "pick"
    elseif h == target then press(start, t, 0.12)
    else press(b3, t, 0.12) end
    nextact = t + 0.9; steps = steps + 1
    if steps > 600 then log("goto: folder not reached"); done() end
  end
  if phase == "pick" and t >= nextact then
    local L, n, c = wheel()
    if L[c] and L[c] < FOLDER_LO then
      picked = L[c]; log(string.format("P folder %d song %d", target, picked))
      m.video:snapshot(); press(start, t, 0.3); phase = "play"; nextact = t + 3
    else press(b3, t, 0.12); nextact = t + 0.9 end
  end
  if phase == "play" then
    if scene == 0xd then mem:write_u8(LIGHT, 1) end
    if t >= nextact and (scene == 0xc or scene == 0xd or scene == 0xe) then press(start, t, 0.3); nextact = t + 2 end
    if scene == 4 and t >= shot_at then m.video:snapshot(); shot_at = t + 20 end
    if scene == 5 then m.video:snapshot(); log("stage end"); phase = "end"; nextact = t + 6 end
  end
  if phase == "end" and t >= nextact then m.video:snapshot(); done() end
  if t >= stopat then done() end
end, "foldercheck")
