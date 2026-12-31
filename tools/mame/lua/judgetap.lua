-- Judge tap: a debugger breakpoint at the engine's step judge logs every judged step.
-- Loaded through DDRS_EXTRA_LUA (navigate.lua); MAME must run with "-debug -debugger none"
-- (DDRS_MAME_ARGS). tools/synctest.py --judgments sets it up.
-- DDRS_JUDGE_BP: the bpset text; its action printf's "J <index> <note tick> <hit tick>" and goes on,
--   e.g. 800748fc,1,{printf "J %x %x %x",s0,w@(d@(sp+b8)+8),w@(d@(sp+b8)+a); g}
-- DDRS_JUDGE_OUT: every new debugger console line, after the emulated time.
local m = manager.machine
local out = io.open(os.getenv("DDRS_JUDGE_OUT"), "w")
local bp = os.getenv("DDRS_JUDGE_BP")
local armed, seen = false, 0
emu.register_frame_done(function()
  local dbg = m.debugger
  if not dbg then return end
  if not armed then
    dbg:command("bpset " .. bp)
    armed = true
  end
  local log = dbg.consolelog
  local n = #log
  if seen < n then
    while seen < n do
      seen = seen + 1
      out:write(string.format("%.4f %s\n", m.time:as_double(), log[seen]))
    end
    out:flush()
  end
end, "judgetap")
