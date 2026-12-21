-- Stage-cost probe (long versions, docs/mdb.md "Long versions"). Loaded by navigate.lua through
-- DDRS_EXTRA_LUA. Watches the engine's play-state block and prints, whenever the chosen song or the
-- stages-used count changes:
--   "ddrshine: stagecost t=<s> song=<code> flags=<hex> long=<0/1> stages=<n> used=<n> event=<n>"
-- Env: DDRS_STAGE_BASE  play-state block (hex): EXTREME 800f0028, MAX2 800e68d8, MAX 800d9758,
--                       5thMIX 800d8c88. +4 song record pointer, +8 stages per credit, +0xa stages
--                       used, +0x13 event mode.
--      DDRS_FLAGS_OFF   offset of the flags word in a song record (hex): 24 / 24 / 1c / 18
--      DDRS_LONG_BIT    the engine's long-version bit (hex): 10 / 20 / 20 / 1000
local base = tonumber(os.getenv("DDRS_STAGE_BASE") or "800f0028", 16)
local foff = tonumber(os.getenv("DDRS_FLAGS_OFF") or "24", 16)
local bit = tonumber(os.getenv("DDRS_LONG_BIT") or "10", 16)
local mem = manager.machine.devices[":maincpu"].spaces["program"]
local last = nil
emu.register_frame_done(function()
  local rec = mem:read_u32(base + 4)
  local used = mem:read_u8(base + 0xa)
  local key = rec .. ":" .. used
  if key == last then return end
  last = key
  local code, flags = "?", 0
  if rec >= 0x80000000 and rec < 0x80400000 then
    local s = ""
    for i = 0, 5 do
      local c = mem:read_u8(rec + i)
      if c < 32 or c > 126 then break end
      s = s .. string.char(c)
    end
    code = s ~= "" and s or "?"
    flags = mem:read_u32(rec + foff)
  end
  print(string.format("ddrshine: stagecost t=%.2f song=%s rec=%08x flags=%08x long=%d stages=%d used=%d event=%d",
    manager.machine.time:as_double(), code, rec, flags, (flags & bit) ~= 0 and 1 or 0,
    mem:read_u8(base + 8), used, mem:read_u8(base + 0x13)))
end)
