-- Interactive SuperDisc session (docs/mame-keys.md). Run with -autoboot_script; starts in the
-- disc installer (DIP 4 OFF). Hotkeys:
--   J: DIP 4 ON (boot from flash), reset, hold TEST for 8 s (RTC reset) -> play the installed mix
--   K: DIP 4 OFF, reset -> back to the disc installer
local m = manager.machine
local dip = m.ioport.ports[":IN1"].fields["Start Up Device"]
local test = m.ioport.ports[":IN3"].fields["Service Mode"]
local inp = m.input
local KJ = inp:code_from_token("KEYCODE_J")
local KK = inp:code_from_token("KEYCODE_K")
local CD = dip.defvalue                 -- default = CD-ROM (installer); 0 = Flash ROM
dip.user_value = CD
local hold_until, wasj, wask = nil, false, false
emu.register_frame_done(function()
  local t = m.time:as_double()
  local pj, pk = inp:code_pressed(KJ), inp:code_pressed(KK)
  if pj and not wasj then
    dip.user_value = 0
    m:soft_reset()
    hold_until = t + 8
    test:set_value(1)
  elseif pk and not wask then
    dip.user_value = CD
    m:soft_reset()
  end
  wasj, wask = pj, pk
  if hold_until and t >= hold_until then test:clear_value(); hold_until = nil end
end, "ddrshine_disc_play")
