-- Navigation boot: like songselect.lua (coins, Start through the menus, snapshots), plus
-- menu-right presses between DDRS_RIGHT_FROM and DDRS_RIGHT_UNTIL every DDRS_RIGHT_EVERY s
-- (P1 Button 2 by default; DDRS_RIGHT_PORT/FIELD to change), and arrow mashing from DDRS_MASH_FROM.
-- Other env: DDRS_TEST_HOLD, DDRS_COIN_AT, DDRS_COINS, DDRS_START_EVERY, DDRS_START_UNTIL,
--            DDRS_SHOT_EVERY, DDRS_SHOT_FROM, DDRS_STOP
-- DDRS_TARGET_ID: scroll only until the highlighted song (u32 at 0x800ebf44, found by RAM
--   search) is this song id, then go back to pressing Start (selects it).
-- DDRS_SELECTED_ADDR / DDRS_SELECTED_BITS: the highlighted-song variable per mix (hex, 16 or 32;
--   default EXTREME's 800ebf44 / 32; tools/mixes/mixprofile.py has the others).
-- DDRS_WAIT_SELECT=1: instead of DDRS_START_UNTIL/DDRS_RIGHT_FROM, press Start until the
--   highlighted-song variable leaves 0xffff (song select is open), then scroll from 1 s later.
-- DDRS_PLAY_FILE: autoplay. Lines "seconds arrowmask hold_seconds" (single: 1 L, 2 D, 4 U, 8 R);
--   times count from DDRS_PLAY_DELAY seconds after the target song is found.
-- DDRS_HARDER: after the target song is highlighted, double-tap Down this many times (one
--   difficulty step each) before Start. Beginner shows no movie.
-- DDRS_WATCH: comma-separated hex addresses (u32); every change is printed as
--   "ddrshine: watch t=<s> shot=<next snapshot no.> <addr>=<old>-><new>".
-- DDRS_DUMP_DIR: also write main RAM (4 MB) to <dir>/ram_NNNN.bin with each snapshot.
-- DDRS_EXTRA_LUA: path of another Lua file to run at start (e.g. a memory tap); none by default.
-- DDRS_OPTIONS: after the target song is chosen, run these moves one every DDRS_OPT_EVERY s (0.8)
--   from DDRS_OPT_AT s (1.6) after it: S Start, H hold Start 2.5 s, U/D/L/R pad arrows, < / > the menu
--   buttons (P1 Button 1 / 2: EXTREME's Select Option changes the choice with these), W wait. A snapshot follows
--   each move; arrow mashing starts 12 s after the last move.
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
local SELECTED_SONG = tonumber(os.getenv("DDRS_SELECTED_ADDR") or "800ebf44", 16)  -- per mix: tools/mixes/mixprofile.py
local SELECTED_BITS = tonumber(os.getenv("DDRS_SELECTED_BITS") or "32")
local function selected()
  local mem = manager.machine.devices[":maincpu"].spaces["program"]
  if SELECTED_BITS == 16 then return mem:read_u16(SELECTED_SONG) end
  return mem:read_u32(SELECTED_SONG)
end
local wait_select = os.getenv("DDRS_WAIT_SELECT") == "1"
-- DDRS_SELECT_DELAY: seconds to wait after the wheel is noticed before moving on it (big libraries fill it late)
local select_delay = tonumber(os.getenv("DDRS_SELECT_DELAY") or "1.0")
-- DDRS_POKE: "ADDR=BYTE@TIME[,...]" (hex address and byte, seconds): write one RAM byte at that time (test shortcut)
local pokes = {}
for a, v, t in string.gmatch(os.getenv("DDRS_POKE") or "", "(%x+)=(%x+)@([%d%.]+)") do
  table.insert(pokes, {tonumber(a, 16), tonumber(v, 16), tonumber(t), false})
end
if wait_select then r_from = 1e9; next_right = 1e9 end
local watch, wvals, shots = {}, {}, 0
for a in (os.getenv("DDRS_WATCH") or ""):gmatch("[^,]+") do table.insert(watch, tonumber(a, 16)) end
local harder = tonumber(os.getenv("DDRS_HARDER") or "0")
local taps = {}
local opts, opt_i, opt_t = os.getenv("DDRS_OPTIONS"), 1, nil
local opt_every = tonumber(os.getenv("DDRS_OPT_EVERY") or "0.8")
local opt_keys = {L = 1, D = 2, U = 3, R = 4}
local menu_keys = {["<"] = P[":IN2"].fields["P1 Button 1"], [">"] = P[":IN2"].fields["P1 Button 2"]}
if os.getenv("DDRS_EXTRA_LUA") then dofile(os.getenv("DDRS_EXTRA_LUA")) end
local play_file = os.getenv("DDRS_PLAY_FILE")
local play_delay = tonumber(os.getenv("DDRS_PLAY_DELAY") or "0")
local notes, ni, play_base = {}, 1, nil
if play_file then
  for line in io.lines(play_file) do
    local a, b, c = line:match("([%d%.%-]+)%s+(%d+)%s+([%d%.]+)")
    if a then table.insert(notes, {tonumber(a), tonumber(b), tonumber(c)}) end
  end
end
-- DDRS_RIGHT_AT: comma list of times (s) for extra right presses before song select, e.g. to move a
-- genre cursor (4thMIX PLUS: four presses take SELECT GENRE to ALL MUSIC; docs/mix-4thplus.md)
local right_at = {}
for v in (os.getenv("DDRS_RIGHT_AT") or ""):gmatch("[^,]+") do table.insert(right_at, tonumber(v)) end
local dumps = 0
local nav_done, last_name = false, nil
-- DDRS_SCROLL_FOR: seconds of scrolling allowed after Select Music opens (default 240)
local scroll_for = tonumber(os.getenv("DDRS_SCROLL_FOR") or "240")
local lap_first, lap_recent, lap_ids, lap_n, lap_last = {}, {}, {}, 0, nil
-- DDRS_STATE_ADDR / DDRS_STATE_BITS / DDRS_STATES: the game's scene variable (hex address, 8/16/32 bits)
--   and "value=name,..." for the scenes to name (per mix in tools/mixes/mixprofile.py). Each change to a
--   named scene prints "ddrshine: state <name> at <t> s (0x<v>, highlighted <id>)", other values
--   "ddrshine: scene 0x<v> at <t> s"; entering "play" also prints "ddrshine: playing song <id> at <t> s".
--   With DDRS_WAIT_SELECT the wheel counts as open only in the "select" scene. tools/battery.py reads these.
local STATE = tonumber(os.getenv("DDRS_STATE_ADDR") or "", 16)
local STATE_BITS = tonumber(os.getenv("DDRS_STATE_BITS") or "16")
local state_names, last_state = {}, nil
for v, n in (os.getenv("DDRS_STATES") or ""):gmatch("(%x+)=(%w+)") do state_names[tonumber(v, 16)] = n end
-- DDRS_SCENE_POKE: "SCENE:ADDR=BYTE,..." (hex): write the byte every frame while the scene variable holds
--   SCENE. EXTREME uses "d:800f00b0=1": LIGHT on Select Difficulty, whose pad presses don't register in
--   MAME; on BEGINNER its wheel holds only the 84 beginner songs.
local scene_pokes = {}
for sc, a, v in (os.getenv("DDRS_SCENE_POKE") or ""):gmatch("(%x+):(%x+)=(%x+)") do
  table.insert(scene_pokes, {tonumber(sc, 16), tonumber(a, 16), tonumber(v, 16)})
end
local function scene()
  local mem = manager.machine.devices[":maincpu"].spaces["program"]
  if STATE_BITS == 8 then return mem:read_u8(STATE) elseif STATE_BITS == 32 then return mem:read_u32(STATE) end
  return mem:read_u16(STATE)
end
-- DDRS_FAST_NAV=1: press right every 0.25 s (DDRS_RIGHT_EVERY overrides) so `test --song` reaches songs
-- deep in a long wheel before the select timer ends; it stops on the frame the target is highlighted.
local right_every = tonumber(os.getenv("DDRS_RIGHT_EVERY") or (os.getenv("DDRS_FAST_NAV") == "1" and "0.25" or "1.5"))
emu.register_frame_done(function()
  local t = manager.machine.time:as_double()
  if hold_until > 0 and t < hold_until and not held then test:set_value(1); held = true end
  if held and t >= hold_until then test:set_value(0); held = false end
  for i = #pulses, 1, -1 do
    if t >= pulses[i][2] then pulses[i][1]:set_value(0); table.remove(pulses, i) end
  end
  if coins_left > 0 and t >= next_coin then press(coin, t, 0.4); coins_left = coins_left - 1; next_coin = t + 1.0
    if coins_left == 0 then coined = true; next_start = t + 2 end end
  -- with a scene variable, no Start on Select Music until the target is found or given up (Start there picks)
  local hold_start = STATE and last_name == "select" and target > 0 and not nav_done
  if coined and t >= next_start and t < start_until and not hold_start and not (t >= r_from - select_delay - 0.5 and t < r_until + 0.5) then press(start, t, 0.3); next_start = next_start + start_every end
  local in_select = nil
  if STATE then
    local s = scene()
    local name = state_names[s]
    last_name = name
    for _, k in ipairs(scene_pokes) do
      if s == k[1] then manager.machine.devices[":maincpu"].spaces["program"]:write_u8(k[2], k[3]) end
    end
    in_select = name == "select"
    if s ~= last_state then
      last_state = s
      if name then
        print(string.format("ddrshine: state %s at %.1f s (0x%x, highlighted %d)", name, t, s, selected()))
        if name == "play" then print(string.format("ddrshine: playing song %d at %.1f s", selected(), t)) end
      else
        print(string.format("ddrshine: scene 0x%x at %.1f s", s, t))
      end
    end
  end
  if wait_select and r_from > 1e8 and coined then
    local v = selected()
    if v ~= 0xffff and v ~= 0xffffffff and v ~= 0 and in_select ~= false then
      r_from = t + select_delay; next_right = r_from
      r_until = math.max(r_until, r_from + scroll_for)  -- a late Select Music (big library) still gets its scroll
      print(string.format("ddrshine: song select open at %.1f s (highlighted %d)", t, v))
    end
  end
  -- a full lap of the wheel without the target: it isn't on the wheel (locked, or filtered out). A lap
  -- is the first four ids seen coming round again in order (one id can sit in several folders).
  if target > 0 and t >= r_from and t < r_until then
    local v = selected()
    if v ~= lap_last and v ~= 0xffff and v ~= 0xffffffff then
      lap_last = v; lap_n = lap_n + 1; table.insert(lap_ids, v)
      table.insert(lap_recent, v); if #lap_recent > 4 then table.remove(lap_recent, 1) end
      if #lap_first < 4 then table.insert(lap_first, v)
      elseif lap_n > 8 and table.concat(lap_recent, ",") == table.concat(lap_first, ",") then
        print(string.format("ddrshine: song %d not on the wheel (a full lap of %d entries) at %.1f s", target, lap_n - 4, t))
        print("ddrshine: wheel ids " .. table.concat(lap_ids, ",", 1, lap_n - 4))
        r_until = t; next_start = t + 1.0; mash_from = t + 15; nav_done = true
      end
    end
  end
  if target > 0 and t >= r_from and t < r_until and selected() == target then
    -- 4 decimals: synctest.py adds its calibrated delay to this time, and autoplay starts from the
    -- exact t; rounding to 0.1 s put every press up to 50 ms off (docs/mixes-newer.md, "Sync")
    print(string.format("ddrshine: song %d highlighted at %.4f s", target, t))
    r_until = t; next_start = t + 1.0; mash_from = t + 15; start_until = t + 40; nav_done = true
    if play_file then play_base = t + play_delay; mash_from = 1e9 end
    for k = 0, harder - 1 do
      table.insert(taps, t + 0.4 + 0.8 * k); table.insert(taps, t + 0.55 + 0.8 * k)
    end
    if harder > 0 then next_start = t + 1.0 + 0.8 * harder end
    if opts then opt_t = next_start + tonumber(os.getenv("DDRS_OPT_AT") or "1.6"); start_until = next_start + 0.5
      if opts:sub(1, 1) == "H" then start_until = next_start - 0.5 end
      mash_from = opt_t + opt_every * #opts + 12 end
  end
  if t >= r_from and t < r_until and t >= next_right then press(right, t, 0.12); next_right = t + right_every end
  if t >= mash_from then
    mash_frame = mash_frame + 1
    local v = (mash_frame % 4 < 2) and 1 or 0
    for _, a in ipairs(arrows) do a:set_value(v) end
  end
  if opt_t and opt_i <= #opts and t >= opt_t then
    local k = opts:sub(opt_i, opt_i)
    if k == "S" then press(start, t, 0.2) elseif k == "H" then press(start, t, 2.5) elseif opt_keys[k] then press(arrows[opt_keys[k]], t, 0.12) elseif menu_keys[k] then press(menu_keys[k], t, 0.25) end
    print(string.format("ddrshine: option move %d %s at %.1f s", opt_i, k, t))
    opt_i = opt_i + 1; opt_t = t + opt_every; nextshot = math.min(nextshot, t + opt_every * 0.7)
  end
  while #right_at > 0 and t >= right_at[1] do press(right, t, 0.12); table.remove(right_at, 1) end
  for _, k in ipairs(pokes) do
    if not k[4] and t >= k[3] then manager.machine.devices[":maincpu"].spaces["program"]:write_u8(k[1], k[2]); k[4] = true
      print(string.format("ddrshine: poke %08x = %02x at %.1f s", k[1], k[2], t)) end
  end
  while #taps > 0 and t >= taps[1] do press(arrows[2], t, 0.06); table.remove(taps, 1) end
  if play_base then
    while ni <= #notes and t >= play_base + notes[ni][1] do
      for b = 0, 3 do
        if notes[ni][2] & (1 << b) ~= 0 then press(arrows[b + 1], t, math.max(0.05, notes[ni][3])) end
      end
      ni = ni + 1
    end
  end
  if t >= nextshot and dump_dir then
    local mem = manager.machine.devices[":maincpu"].spaces["program"]
    local f = io.open(string.format("%s/ram_%04d.bin", dump_dir, dumps), "wb")
    f:write(mem:read_range(0x80000000, 0x803fffff, 8)); f:close(); dumps = dumps + 1
  end
  if #watch > 0 then
    local mem = manager.machine.devices[":maincpu"].spaces["program"]
    for _, a in ipairs(watch) do
      local v = mem:read_u32(a)
      if wvals[a] ~= v then
        print(string.format("ddrshine: watch t=%.2f shot=%d %08x=%s->%d", t, shots, a, tostring(wvals[a]), v))
        wvals[a] = v
      end
    end
  end
  if t >= nextshot then manager.machine.video:snapshot(); nextshot = nextshot + shot_every; shots = shots + 1 end
  if t >= stopat then manager.machine:exit() end
end, "ddrshine_songselect")
