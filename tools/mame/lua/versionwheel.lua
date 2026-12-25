-- Version-sort check (EXTREME engine): coin in, Start into Select Music (which must open in the
-- version sort, the omnimix default), then dump every song record's title and title rank, and
-- open each version folder in turn to log the song ids it lists, in wheel order.
-- Output (DDRS_OUT; `test` sets it):
--   T <id> <title rank at record +0x1a> <title>   one per song record
--   F <folder id> <id>,<id>,...                    one per version folder (ids 540-559)
-- Check that each F line's ids are in title order (tools/patch/wheelsort.py).
-- Run: python tools/ddrshine.py test --out <build> --seconds 400 --script tools/mame/lua/versionwheel.lua
-- Env: DDRS_COIN_AT (s, default 110), DDRS_STOP (s; `test --seconds`).
local m = manager.machine
local P = m.ioport.ports
P[":IN1"].fields["Start Up Device"].user_value = 0           -- DIP 4: boot from flash
local test = P[":IN3"].fields["Service Mode"]
local coin = P[":IN1"].fields["Coin 1"]
local start = P[":IN2"].fields["1 Player Start"]
local b3 = P[":IN2"].fields["P1 Button 3"]
local mem = m.devices[":maincpu"].spaces["program"]
local SCENE = 0x800f0028                 -- EXTREME's scene u16
local RECS = 0x801b3000                  -- song id -> record pointer table
local WHEEL = 0x80230000                 -- u16 cursor; +4 u16 entry count; +0x18 u16 entries
local FOLDER_LO, FOLDER_LAST = 540, 559  -- version-folder ids on the wheel
local coin_at = tonumber(os.getenv("DDRS_COIN_AT") or "110")
local stopat = tonumber(os.getenv("DDRS_STOP") or "400")
local out = io.open(os.getenv("DDRS_OUT") or "versionwheel.txt", "w")
local function done() out:close(); m:exit() end
local pulses, phase, nextact, steps, seen = {}, "boot", 0, 0, {}
local function press(f, t, d) f:set_value(1); pulses[#pulses+1] = {f, t + (d or 0.3)} end
local function dump_titles()
  -- the title strings follow the records: find the lowest record, skip to the end of the 0x80-byte
  -- records, and read each title at its offset (record +0x78)
  local lo = 0xffffffff
  for id = 0, 600 do local p = mem:read_u32(RECS + 4 * id); if p >= 0x80010000 and p < 0x80400000 and p < lo then lo = p end end
  local e = lo; while mem:read_u8(e) ~= 0 do e = e + 0x80 end
  local strtab = e + 0x80
  for id = 0, 600 do
    local p = mem:read_u32(RECS + 4 * id)
    if p >= 0x80010000 and p < 0x80400000 then
      local a, s = strtab + mem:read_u32(p + 0x78), {}
      for k = 0, 80 do local c = mem:read_u8(a + k); if c == 0 then break end; s[#s+1] = string.char(c) end
      out:write(string.format("T %d %d %s\n", id, mem:read_u16(p + 0x1a), table.concat(s)))
    end
  end
  out:flush()
end
emu.register_frame_done(function()
  local t = m.time:as_double()
  for i = #pulses, 1, -1 do if t >= pulses[i][2] then pulses[i][1]:clear_value(); table.remove(pulses, i) end end
  if t < 8 then test:set_value(1) elseif phase == "boot" then test:clear_value(); phase = "wait" end
  local scene = mem:read_u16(SCENE)
  if phase == "wait" and t >= coin_at then press(coin, t, 0.4); phase = "coin2"; nextact = t + 1 end
  if phase == "coin2" and t >= nextact then press(coin, t, 0.4); phase = "start"; nextact = t + 2 end
  if phase == "start" and t >= nextact then
    if scene == 0xc then phase = "dump"; nextact = t + 4 else press(start, t); nextact = t + 3 end
  end
  if phase == "dump" and t >= nextact then
    m.video:snapshot(); dump_titles(); phase = "walk"; nextact = t + 1
  end
  if phase == "walk" and t >= nextact then
    local n, c = mem:read_u16(WHEEL + 4), mem:read_u16(WHEEL)
    local L = {}
    for k = 0, n - 1 do L[k] = mem:read_u16(WHEEL + 0x18 + 2 * k) end
    local h = L[c]
    if h and h >= FOLDER_LO then
      if L[c + 1] and L[c + 1] < FOLDER_LO then            -- this folder is open: log it, close it
        if not seen[h] then
          local ids = {}
          for k = c + 1, n - 1 do if L[k] >= FOLDER_LO then break end; ids[#ids+1] = tostring(L[k]) end
          out:write(string.format("F %d %s\n", h, table.concat(ids, ","))); out:flush(); seen[h] = true
        end
        press(start, t, 0.12)
      elseif not seen[h] then press(start, t, 0.12)          -- open it
      else
        if h == FOLDER_LAST then m.video:snapshot(); done() end
        press(b3, t, 0.12)                                   -- next folder
      end
    else press(b3, t, 0.12) end
    nextact = t + 0.9; steps = steps + 1
    if steps > 200 then done() end
  end
  if t >= stopat then done() end
end, "versionwheel")
