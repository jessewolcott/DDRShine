-- Try candidate inputs on the installer menu; snapshot after each.
local P = manager.machine.ioport.ports
local tries = {
  {"stage right 1.5s", P[":STAGE"].fields["P1 Right"]},
  {"stage left 1.5s",  P[":STAGE"].fields["P1 Left"]},
  {"P1 Button 2",      P[":IN2"].fields["P1 Button 2"]},
  {"P1 Button 3",      P[":IN2"].fields["P1 Button 3"]},
  {"P1 Button 1",      P[":IN2"].fields["P1 Button 1"]},
}
local log = io.open(os.getenv("DDRS_LOG") or "probe.txt", "w")
local t0, i, phase = 65, 1, "idle"
emu.register_frame_done(function()
  local t = manager.machine.time:as_double()
  local tr = tries[i]
  if not tr then manager.machine:exit() return end
  local base = t0 + (i-1)*4
  if phase == "idle" and t >= base then tr[2]:set_value(1); phase = "down"
  elseif phase == "down" and t >= base + 1.5 then tr[2]:set_value(0); phase = "up"
  elseif phase == "up" and t >= base + 3 then
    manager.machine.video:snapshot(); log:write(i, " ", tr[1], "\n"); log:flush()
    phase = "idle"; i = i + 1
  end
end, "probe")
