-- SuperDisc installer: wait for the menu, select EXTREME PRO with the 1P menu-right
-- button (P1 Button 2; the dance pad is not read here), press Start, snapshot periodically.
local P = manager.machine.ioport.ports
local sel = P[":IN2"].fields["P1 Button 2"]
local start = P[":IN2"].fields["1 Player Start"]
local actions = {
  {t=65.0, f=sel, v=1}, {t=66.5, f=sel, v=0},
  {t=68.0, snap=true},
  {t=69.0, f=start, v=1}, {t=70.5, f=start, v=0},
}
local nextshot = 90
local stopat = tonumber(os.getenv("DDRS_STOP") or "900")
emu.register_frame_done(function()
  local t = manager.machine.time:as_double()
  while #actions > 0 and t >= actions[1].t do
    local a = table.remove(actions, 1)
    if a.snap then manager.machine.video:snapshot() else a.f:set_value(a.v) end
  end
  if t >= nextshot then manager.machine.video:snapshot(); nextshot = nextshot + 60 end
  if t >= stopat then manager.machine:exit() end
end, "ddrshine_install")
