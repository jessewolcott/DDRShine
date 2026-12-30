-- BOOT INSTALLED (k573tools fancymenu/boot.c): on a machine with a mix already installed, wait
-- for the disc installer's graphical menu (its cursor starts on BOOT INSTALLED), press 1P Start
-- once, and snapshot every DDRS_SHOT_EVERY seconds (default 10) until DDRS_STOP (default 240).
-- DIP switch 4 is set to the CD (as on a cabinet left on the disc installer) and put back to
-- flash at the end, since MAME saves DIP settings in its cfg.
-- DDRS_EXTRA_LUA: another script to load first (e.g. watchdog.lua).
local P = manager.machine.ioport.ports
local dip4 = P[":IN1"].fields["Start Up Device"]
dip4.user_value = dip4.mask
if os.getenv("DDRS_EXTRA_LUA") then dofile(os.getenv("DDRS_EXTRA_LUA")) end
local start = P[":IN2"].fields["1 Player Start"]
local press_at = tonumber(os.getenv("DDRS_PRESS_AT") or "66")
local every = tonumber(os.getenv("DDRS_SHOT_EVERY") or "10")
local stop = tonumber(os.getenv("DDRS_STOP") or "240")
local nextshot, pressed, released = press_at - 1, false, false
emu.register_frame_done(function()
  local t = manager.machine.time:as_double()
  if not pressed and t >= press_at then start:set_value(1); pressed = true end
  if pressed and not released and t >= press_at + 0.4 then start:set_value(0); released = true end
  if t >= nextshot then manager.machine.video:snapshot(); nextshot = nextshot + every end
  if t >= stop then dip4.user_value = 0; manager.machine:exit() end
end, "ddrshine_bootinstalled")
