"""Announcer swap: another mix's voice clips in the engine's SPU sound bank (build --announcer).

The voice and the sound effects share one bank on the PC card (docs/sound.md). The program plays
clips by number, and the numbers differ between mixes, so the swap goes by role: every voice slot
of every engine has a role (tools/mixes/announcer_roles.json: "select.music.idle", "play.good",
"result.grade.aa", ...). Each engine voice slot gets a source clip of the same role; the k-th slot
of a role takes the source's k-th clip of that role, cycling when the source has fewer. A role the
source lacks falls back to a generic parent role the source has ("play.combo.600" -> "play.combo");
a slot with no match keeps the engine's own clip. Effects are never touched (EXTREME, MAX2 and MAX share them).
Each slot keeps the engine's parameters (volume, ADSR, resident flag), as in the MAME proof.

A voice pack (the app's Voice tab) names the clip for each slot outright: {"name", "engine",
"slots": {"<slot>": ["max2", 131], ...}}; slots it leaves out keep the engine's own. --announcer
takes a pack file as well as a mix id.

Labels: the table also holds what each clip says ("says") and who placed it ("by": "ear" for a
label made by listening in the Voice tab, which wins over the decompile-derived guesses).

Usage:
    python tools/announcer.py roles                      # role x clip count per mix
    python tools/announcer.py plan MIX|PACK.json         # what EXTREME's slots get
    python tools/announcer.py wav MIX|PACK.json OUTDIR   # the planned bank as WAVs, named by role
JSON for the app (tools/appdata.py style, one object on stdout):
    python tools/announcer.py json-clips MIX             # voice clips, labels, WAV paths
    python tools/announcer.py json-label MIX SLOT ROLE SAYS
    python tools/announcer.py json-fill MIX              # a pack filled by role from MIX
    python tools/announcer.py json-flag MIX SLOT 1|0 [NOTE]   # flag a clip for checking (Matrix)
"""
import json
import os
import struct
import sys
import wave
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "disc"))
import spubank  # noqa: E402

ROLES_FILE = os.path.join(HERE, "mixes", "announcer_roles.json")
NO_ROLE = ("unknown", "unused", "sfx", "")
VOICE_MIXES = ("extreme", "max2", "max")          # same driver and parameter layout (docs/sound.md)
SOURCE = spubank.SOURCE
CACHE = os.path.join(SOURCE, "cache", "announcer")


def table():
    """The whole role/label file: {"mixes": {mix: {slot: {"role", "says", "conf", "by", "where"}}}}."""
    if not os.path.exists(ROLES_FILE):
        return {"mixes": {}}
    data = json.load(open(ROLES_FILE, encoding="utf-8"))
    for t in data["mixes"].values():
        for k, v in list(t.items()):
            if not isinstance(v, dict):
                t[k] = {"role": v}
    return data


def role_of(entry):
    """A slot's role: the one set by ear, else the code-derived guess (tools/mixes/announcer_roles.json
    keeps both: "role"/"says"/"by" from the Voice tab, "guess"/"conf"/"where"/"also" from the decompiles)."""
    return entry.get("role") or entry.get("guess", "")


def roles():
    """{mix: {slot: role}} from the role table (only mixes it covers)."""
    return {mix: {int(k): role_of(v) for k, v in t.items()} for mix, t in table()["mixes"].items()}


def also():
    """{mix: {slot: [extra roles]}}: one clip serving several moments (e.g. MAX2's grade D/E line)."""
    return {mix: {int(k): v.get("also", []) for k, v in t.items() if v.get("also") and not v.get("role")}
            for mix, t in table()["mixes"].items()}


def mixes():
    return tuple(m for m in roles() if m in VOICE_MIXES)


def voice_slots(mix):
    """Slot numbers of a bank that are voice, not effects: EXTREME marks voices (params[5] 0x39); in
    the other banks an effect is a clip whose samples are also one of EXTREME's effects."""
    ext = spubank.load("extreme")
    sfx = {bytes(c["data"]) for c in ext if c["params"][5] != 0x39}
    return [c["i"] for c in spubank.load(mix) if (c["params"][5] == 0x39 if mix == "extreme" else bytes(c["data"]) not in sfx)]


def wavs(mix):
    """{slot: WAV path} for every clip of a mix, written once to Source/cache/announcer/<mix>/."""
    d = os.path.join(CACHE, f"{mix}-{spubank.RATES[mix]}")
    clips = spubank.load(mix)
    os.makedirs(d, exist_ok=True)
    out = {}
    for c in clips:
        p = os.path.join(d, f"{c['i']:03}.wav")
        if not os.path.exists(p):
            pcm = spubank.decode(c["data"])
            w = wave.open(p, "wb")
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(spubank.RATES[mix])
            w.writeframes(struct.pack(f"<{len(pcm)}h", *pcm))
            w.close()
        out[c["i"]] = p
    return out


def converted(src_mix, clip, engine, data):
    """A source clip at the engine's playback rate (spubank.convert), cached in
    Source/cache/announcer/conv/ by content."""
    if spubank.RATES[src_mix] == spubank.RATES[engine]:
        return data
    import hashlib
    key = hashlib.sha1(data).hexdigest()[:16]
    p = os.path.join(CACHE, "conv", f"{src_mix}_{clip:03}_{spubank.RATES[engine]}_{key}.adpcm")
    if os.path.exists(p):
        return open(p, "rb").read()
    out = spubank.convert(data, src_mix, engine)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p + ".tmp", "wb").write(out)
    os.replace(p + ".tmp", p)
    return out


def set_label(mix, slot, role, says):
    """Save a label made by ear (the Voice tab)."""
    data = table()
    t = data["mixes"].setdefault(mix, {})
    e = t.setdefault(str(slot), {})
    e.update({"role": role.strip(), "says": says.strip(), "by": "ear"})
    if not e["says"]:
        del e["says"]
    data["mixes"][mix] = dict(sorted(t.items(), key=lambda kv: int(kv[0])))
    tmp = ROLES_FILE + ".tmp"
    json.dump(data, open(tmp, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    os.replace(tmp, ROLES_FILE)
    return e


def set_flag(mix, slot, flag, note=""):
    """Flag a clip for checking (the Voice tab's Matrix), with an optional note; flag False clears it."""
    data = table()
    t = data["mixes"].setdefault(mix, {})
    e = t.setdefault(str(slot), {})
    if flag:
        e["flag"] = note.strip() or True
    else:
        e.pop("flag", None)
    data["mixes"][mix] = dict(sorted(t.items(), key=lambda kv: int(kv[0])))
    tmp = ROLES_FILE + ".tmp"
    json.dump(data, open(tmp, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    os.replace(tmp, ROLES_FILE)
    return e


def load_pack(path):
    pack = json.load(open(path, encoding="utf-8"))
    for slot, pick in pack.get("slots", {}).items():
        if not (isinstance(pick, list) and len(pick) == 2 and pick[0] in VOICE_MIXES and isinstance(pick[1], int)):
            raise SystemExit(f"{path}: slot {slot}: expected [mix, clip], got {pick!r}")
    return pack


def fill(engine, mix):
    """A pack by role: {"slots": {slot: [mix, clip]}} as plan() would pick (for the Voice tab)."""
    clips, lines = plan(engine, mix)
    return {"engine": engine, "slots": {str(c["i"]): [mix, c["from"]] for c in clips if "from" in c},
            "lines": lines}


def _no_role(role):
    return role in NO_ROLE or role.startswith("sfx")


def _pools(table, extra=None):
    pools = defaultdict(list)
    for slot, role in sorted(table.items()):
        if not _no_role(role):
            pools[role].append(slot)
    for slot, roles_ in sorted((extra or {}).items()):
        for r in roles_:
            if slot not in pools[r]:
                pools[r].append(slot)
    return pools


def _source_for(role, pools):
    """The source slots for a role: the role itself, else the nearest generic parent role that the
    source has as such ("play.combo.600" -> "play.combo"). Siblings are never used: a course result
    must not borrow a grade line, so such a slot keeps the engine's own clip."""
    if role in pools:
        return pools[role], role
    parts = role.split(".")
    while len(parts) > 1:
        parts.pop()
        prefix = ".".join(parts)
        if prefix in pools:
            return pools[prefix], prefix
    return [], None


def plan_pack(engine, path, card=None):
    """(clips, report lines) for a voice pack file: each listed slot gets the named clip."""
    pack = load_pack(path)
    own = spubank.load(engine, card)
    banks = {}
    clips = list(own)
    for slot, (mix, clip) in pack["slots"].items():
        slot = int(slot)
        if not 0 <= slot < len(own):
            raise SystemExit(f"{path}: no slot {slot} in {engine}")
        if mix not in banks:
            banks[mix] = spubank.load(mix)
        if mix == engine and clip == slot:
            continue
        clips[slot] = {**own[slot], "data": converted(mix, clip, engine, banks[mix][clip]["data"]), "from": clip, "mix": mix,
                       "role": f"{mix}{clip}"}
    swapped = sum(1 for c in clips if "from" in c)
    by = defaultdict(int)
    for c in clips:
        if "from" in c:
            by[c["mix"]] += 1
    lines = [f"announcer from pack {pack.get('name') or os.path.basename(path)}: {swapped} slots replaced "
             f"({', '.join(f'{n} from {m}' for m, n in sorted(by.items()))}); bank {len(spubank.pack(own)):,} -> "
             f"{len(spubank.pack(clips)):,} bytes"]
    errs = spubank.check(engine, clips)
    if errs:
        raise SystemExit("announcer: " + "; ".join(errs))
    return clips, lines


def plan(engine, mix, card=None, source_card=None):
    """(clips for the engine's bank, report lines). clips is the engine's own bank with voice slots
    replaced; card / source_card are card images (default: the stock reference workspaces).
    mix may also be a voice pack file (plan_pack)."""
    if mix.endswith(".json"):
        return plan_pack(engine, mix, card)
    tables = roles()
    for m in (engine, mix):
        if m not in tables:
            raise SystemExit(f"announcer: no role table for {m} (have {', '.join(tables)}; {ROLES_FILE})")
    own = spubank.load(engine, card)
    src = spubank.load(mix, source_card)
    pools = _pools(tables[mix], also().get(mix))
    used = defaultdict(int)
    clips, kept, fell_back = [], [], defaultdict(int)
    for c in own:
        role = tables[engine].get(c["i"])
        if role is None or _no_role(role):
            clips.append(c)
            if role in ("unknown",):
                kept.append(c["i"])
            continue
        slots, via = _source_for(role, pools)
        if not slots:
            clips.append(c)
            kept.append(c["i"])
            continue
        if via != role:
            fell_back[f"{role} <- {via}"] += 1
        pick = slots[used[role] % len(slots)]
        used[role] += 1
        clips.append({**c, "data": converted(mix, pick, engine, src[pick]["data"]), "from": pick, "role": role})
    swapped = sum(1 for c in clips if "from" in c)
    old = len(spubank.pack(own))
    new = len(spubank.pack(clips))
    lines = [f"announcer from {mix}: {swapped} of {sum(1 for r in tables[engine].values() if r not in ('sfx',))} "
             f"voice slots replaced; bank {old:,} -> {new:,} bytes"]
    if fell_back:
        lines.append("  by parent role: " + ", ".join(f"{k} ({n})" for k, n in sorted(fell_back.items())))
    if kept:
        lines.append(f"  kept the engine's own clip: {len(kept)} slots ({', '.join(map(str, kept))})")
    unused_src = [s for ss in pools.values() for s in ss if s not in {c.get('from') for c in clips}]
    if unused_src:
        lines.append(f"  {mix} clips not used: {len(unused_src)}")
    errs = spubank.check(engine, clips)
    if errs:
        raise SystemExit("announcer: " + "; ".join(errs))
    return clips, lines


def main(argv):
    if argv and argv[0].startswith("json-"):
        cmd = argv[0]
        if cmd == "json-clips":
            mix = argv[1]
            if mix not in VOICE_MIXES:
                raise SystemExit(f"no voice bank for {mix}")
            labels = table()["mixes"].get(mix, {})
            paths = wavs(mix)
            bank = spubank.load(mix)
            out = [{"slot": i, "secs": round(len(bank[i]["data"]) // 16 * 28 / spubank.RATES[mix], 2), "wav": paths[i],
                    **labels.get(str(i), {})} for i in voice_slots(mix)]
            rolenames = sorted({role_of(v) for t in table()["mixes"].values() for v in t.values()} - set(NO_ROLE))
            print(json.dumps({"mix": mix, "clips": out, "roles": rolenames}))
        elif cmd == "json-label":
            print(json.dumps(set_label(argv[1], int(argv[2]), argv[3], argv[4] if len(argv) > 4 else "")))
        elif cmd == "json-flag":
            print(json.dumps(set_flag(argv[1], int(argv[2]), argv[3] == "1", argv[4] if len(argv) > 4 else "")))
        elif cmd == "json-fill":
            print(json.dumps(fill("extreme", argv[1])))
        return
    if not argv or argv[0] not in ("roles", "plan", "wav"):
        raise SystemExit(__doc__)
    if argv[0] == "roles":
        tables = roles()
        names = sorted({r for t in tables.values() for r in t.values()})
        print(f"{'role':32}" + "".join(f"{m:>9}" for m in tables))
        for r in names:
            print(f"{r:32}" + "".join(f"{sum(1 for v in t.values() if v == r):9}" for t in tables.values()))
        return
    clips, lines = plan("extreme", argv[1])
    print("\n".join(lines))
    if argv[0] == "plan":
        for c in clips:
            if "from" in c:
                print(f"  {c['i']:3} {c['role']:28} <- {c.get('mix', argv[1])} {c['from']}")
        return
    out = argv[2]
    os.makedirs(out, exist_ok=True)
    for c in clips:
        if "from" not in c:
            continue
        pcm = spubank.decode(c["data"])
        w = wave.open(os.path.join(out, f"{c['i']:03}_{c['role']}_{c.get('mix', argv[1])}{c['from']}.wav"), "wb")
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(spubank.RATES["extreme"])
        w.writeframes(struct.pack(f"<{len(pcm)}h", *pcm))
        w.close()
    print(f"WAVs in {out}")


if __name__ == "__main__":
    main(sys.argv[1:])
