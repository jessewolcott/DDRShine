-- Navigation boot: like songselect.lua (coins, Start through the menus, snapshots), plus
-- menu-right presses between DDRS_RIGHT_FROM and DDRS_RIGHT_UNTIL every DDRS_RIGHT_EVERY s
-- (P1 Button 2 by default; DDRS_RIGHT_PORT/FIELD to change), and arrow mashing from DDRS_MASH_FROM.
-- Other env: DDRS_TEST_HOLD, DDRS_COIN_AT, DDRS_COINS, DDRS_START_EVERY, DDRS_START_UNTIL,
--            DDRS_SHOT_EVERY, DDRS_SHOT_FROM, DDRS_STOP
-- DDRS_TARGET_ID: scroll only until the highlighted song (u32 at 0x800ebf44, found by RAM
--   search) is this song id, then go back to pressing Start (selects it).
-- DDRS_DUMP_DIR: also write main RAM (4 MB) to <dir>/ram_NNNN.bin with each snapshot.
local P = manager.machine.ioport.ports
P[":IN1"].fields["Start Up Device"].user_value = 0
local test = P[":IN3"].fields["Service Mode"]
local coin = P[":IN1"].fields["Coin 1"]
local start = P[":IN2"].fields["1 Player Start"]
local right = P[os.getenv("DDRS_RIGHT_PORT") or ":IN2"].fields[os.getenv("DDRS_RIGHT_FIELD") or "P1 Button 2"]
local r_from = tonumber(os.getenv("DDRS_RIGHT_FROM") or "0")
local r_until = tonumber(os.getenv("DDRS_RIGHT_UNTIL") or "0")
local next_right = r_from
local mash_from = tonumber(os.getenv("DDRS_MASH_FROM") or "1e9")
local arrows = {P[":STAGE"].fields["P1 Left"], P[":STAGE"].fields["P1 Down"], P[":STAGE"].fields["P1 Up"], P[":STAGE"].fields["P1 Right"]}
local mash_frame = 0
local hold_until = tonumber(os.getenv("DDRS_TEST_HOLD") or "0")
local coin_at = tonumber(os.getenv("DDRS_COIN_AT") or "120")
local start_every = tonumber(os.getenv("DDRS_START_EVERY") or "4")
local shot_every = tonumber(os.getenv("DDRS_SHOT_EVERY") or "4")
local shot_from = tonumber(os.getenv("DDRS_SHOT_FROM") or tostring(coin_at))
local stopat = tonumber(os.getenv("DDRS_STOP") or "240")
local start_until = tonumber(os.getenv("DDRS_START_UNTIL") or "1e9")
local held, nextshot, next_start = false, shot_from, coin_at + 3
local pulses = {}  -- {field, release_time}
local function press(f, t, dur) f:set_value(1); table.insert(pulses, {f, t + (dur or 0.3)}) end
local coins_left = tonumber(os.getenv("DDRS_COINS") or "2")
local next_coin = coin_at
local coined = false
local dump_dir = os.getenv("DDRS_DUMP_DIR")
local target = tonumber(os.getenv("DDRS_TARGET_ID") or "0")
local SELECTED_SONG = 0x800ebf44
local dumps = 0
emu.register_frame_done(function()
  local t = manager.machine.time:as_double()
  if hold_until > 0 and t < hold_until and not held then test:set_value(1); held = true end
  if held and t >= hold_until then test:set_value(0); held = false end
  for i = #pulses, 1, -1 do
    if t >= pulses[i][2] then pulses[i][1]:set_value(0); table.remove(pulses, i) end
  end
  if coins_left > 0 and t >= next_coin then press(coin, t, 0.4); coins_left = coins_left - 1; next_coin = t + 1.0
    if coins_left == 0 then coined = true; next_start = t + 2 end end
  if coined and t >= next_start and t < start_until and not (t >= r_from - 1.5 and t < r_until + 0.5) then press(start, t, 0.3); next_start = next_start + start_every end
  if target > 0 and t >= r_from and t < r_until and
     manager.machine.devices[":maincpu"].spaces["program"]:read_u32(SELECTED_SONG) == target then
    print(string.format("ddrshine: song %d highlighted at %.1f s", target, t))
    r_until = t; next_start = t + 1.0; mash_from = t + 15; start_until = t + 40
  end
  if t >= r_from and t < r_until and t >= next_right then press(right, t, 0.12); next_right = t + tonumber(os.getenv("DDRS_RIGHT_EVERY") or "1.5") end
  if t >= mash_from then
    mash_frame = mash_frame + 1
    local v = (mash_frame % 4 < 2) and 1 or 0
    for _, a in ipairs(arrows) do a:set_value(v) end
  end
  if t >= nextshot and dump_dir then
    local mem = manager.machine.devices[":maincpu"].spaces["program"]
    local f = io.open(string.format("%s/ram_%04d.bin", dump_dir, dumps), "wb")
    f:write(mem:read_range(0x80000000, 0x803fffff, 8)); f:close(); dumps = dumps + 1
  end
  if t >= nextshot then manager.machine.video:snapshot(); nextshot = nextshot + shot_every end
  if t >= stopat then manager.machine:exit() end
end, "ddrshine_songselect")
