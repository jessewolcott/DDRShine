-- Cabinet lamp logger. Load with DDRS_EXTRA_LUA=<this file> (navigate.lua) or as an autoboot script.
-- Writes one line per change of a DDR lamp output to DDRS_LAMP_LOG (default lamps.log):
--   <emulated seconds> <output name> <value>
-- Output names are the ones ksys573.cpp's ddr_output_callback sets (MAME 0.289):
--   body left high / body right high / body left low / body right low  (the four cabinet lamps)
--   speaker (the neon / bass lights), lamp0 / lamp1 (P1 / P2 start buttons),
--   foot 1p up ... foot 2p down (the pad lights).
local NAMES = {
  "body left high", "body right high", "body left low", "body right low", "speaker",
  "lamp0", "lamp1",
  "foot 1p up", "foot 1p left", "foot 1p right", "foot 1p down",
  "foot 2p up", "foot 2p left", "foot 2p right", "foot 2p down",
}
local path = os.getenv("DDRS_LAMP_LOG") or "lamps.log"
local f = assert(io.open(path, "w"))
local last = {}
local out = manager.machine.output
emu.register_frame_done(function()
  local t = manager.machine.time:as_double()
  for _, n in ipairs(NAMES) do
    local v = out:get_value(n)
    if v ~= last[n] then
      f:write(string.format("%.4f %s %d\n", t, n, v))
      last[n] = v
    end
  end
  f:flush()
end, "ddrshine_lamplog")
