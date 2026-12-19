-- Play boot that goes past the attract loop: DIPSW4 = Flash ROM, hold TEST early to reset RTC,
-- insert a coin, then press 1P Start repeatedly to accept default menu choices, with snapshots.
-- Env: DDRS_TEST_HOLD (s), DDRS_COIN_AT (s, default 120), DDRS_COINS (default 2, the default coinage is 2 coins/credit), DDRS_START_EVERY (s, default 4),
--      DDRS_START_UNTIL (s, stop pressing Start after this), DDRS_SHOT_EVERY (s, default 4), DDRS_SHOT_FROM (s, default DDRS_COIN_AT), DDRS_STOP (s, default 240)
local P = manager.machine.ioport.ports
P[":IN1"].fields["Start Up Device"].user_value = 0
local test = P[":IN3"].fields["Service Mode"]
local coin = P[":IN1"].fields["Coin 1"]
local start = P[":IN2"].fields["1 Player Start"]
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
emu.register_frame_done(function()
  local t = manager.machine.time:as_double()
  if hold_until > 0 and t < hold_until and not held then test:set_value(1); held = true end
  if held and t >= hold_until then test:set_value(0); held = false end
  for i = #pulses, 1, -1 do
    if t >= pulses[i][2] then pulses[i][1]:set_value(0); table.remove(pulses, i) end
  end
  if coins_left > 0 and t >= next_coin then press(coin, t, 0.4); coins_left = coins_left - 1; next_coin = t + 1.0
    if coins_left == 0 then coined = true; next_start = t + 2 end end
  if coined and t >= next_start and t < start_until then press(start, t, 0.3); next_start = next_start + start_every end
  if t >= nextshot then manager.machine.video:snapshot(); nextshot = nextshot + shot_every end
  if t >= stopat then manager.machine:exit() end
end, "ddrshine_songselect")
