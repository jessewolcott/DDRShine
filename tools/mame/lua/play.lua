-- Play boot: DIPSW4 = Flash ROM, hold TEST during early boot to reset RTC, snapshot periodically.
local in1 = manager.machine.ioport.ports[":IN1"]
local test = manager.machine.ioport.ports[":IN3"].fields["Service Mode"]
in1.fields["Start Up Device"].user_value = 0  -- 0 = Flash ROM (DIPSW4 ON)
local hold_until = tonumber(os.getenv("DDRS_TEST_HOLD") or "0")
local every = tonumber(os.getenv("DDRS_SHOT_EVERY") or "15")
local stopat = tonumber(os.getenv("DDRS_STOP") or "180")
local nextshot = every
local held = false
if os.getenv("DDRS_EXTRA_LUA") then dofile(os.getenv("DDRS_EXTRA_LUA")) end   -- e.g. watchdog.lua
emu.register_frame_done(function()
  local t = manager.machine.time:as_double()
  if hold_until > 0 and t < hold_until and not held then test:set_value(1); held = true end
  if held and t >= hold_until then test:set_value(0); held = false end
  if t >= nextshot then manager.machine.video:snapshot(); nextshot = nextshot + every end
  if t >= stopat then manager.machine:exit() end
end, "ddrshine_play")
