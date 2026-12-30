-- Footage recorder: records the run to AVI (every frame, with the game's audio) around another
-- script, for trailers and README clips. `ddrshine.py test` loads it when DDRS_RECORD is set, and
-- tools/footage.py turns the chunks into one lossless master per pass.
-- Env: DDRS_RECORD_SCRIPT  the script to run inside (install.lua, play.lua, navigate.lua, ...)
--      DDRS_RECORD_NAME    file prefix in the snapshot folder (default "rec": rec_001.avi, ...)
--      DDRS_RECORD_FROM    emulated second to start at (default 0)
--      DDRS_RECORD_CHUNK   seconds per AVI file (default 60: raw 320x240 is ~14 MB/s, and one
--                          file stays well under the 4 GB AVI limit)
--      DDRS_RECORD_LOG     log of "<chunk> <start second>" lines (footage.py lines them up)
-- MAME's -sound none still mixes, so the AVI carries the audio.
local m = manager.machine
local name = os.getenv("DDRS_RECORD_NAME") or "rec"
local from = tonumber(os.getenv("DDRS_RECORD_FROM") or "0")
local chunk = tonumber(os.getenv("DDRS_RECORD_CHUNK") or "60")
local logp = os.getenv("DDRS_RECORD_LOG")
local log = logp and logp ~= "" and io.open(logp, "w") or nil
local n, started, recording = 0, 0, false

local function start(t)
  n = n + 1
  m.video:begin_recording(string.format("%s_%03d.avi", name, n), "avi")
  started, recording = t, true
  if log then log:write(string.format("%d %.6f\n", n, t)); log:flush() end
end

local function stop()
  if recording then m.video:end_recording(); recording = false end
end

emu.register_frame_done(function()
  local t = m.time:as_double()
  if not recording then
    if t >= from then start(t) end
  elseif t - started >= chunk then
    stop(); start(t)
  end
end, "record")

-- the inner script ends the run with machine:exit(); close the last AVI so its header is written
DDRS_RECORD_STOP = emu.add_machine_stop_notifier(function()
  stop()
  if log then log:close(); log = nil end
end)

local inner = os.getenv("DDRS_RECORD_SCRIPT")
if inner and inner ~= "" then dofile(inner) end
