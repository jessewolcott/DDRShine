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
Checks from the Voice tab's Matrix live on the clip too: "ok": {role: date} approves the clip for a
role (lapses when the clip gets another role), and "flag" (with an optional note) takes the clip off
its role (role "unknown", the old one kept in "was_role") until the flag is cleared, so a swap never
uses a flagged clip. "same" links a clip to the identical recording in another mix (twins).
"reviews": {name: {...}} holds friends' answers from the voice survey (tools/voicesurvey.py,
merge-review); they never change the fields above.

Usage:
    python tools/announcer.py roles                      # role x clip count per mix
    python tools/announcer.py plan MIX|PACK.json         # what EXTREME's slots get
    python tools/announcer.py wav MIX|PACK.json OUTDIR   # the planned bank as WAVs, named by role
JSON for the app (tools/appdata.py style, one object on stdout):
    python tools/announcer.py json-clips MIX             # voice clips, labels, WAV paths
    python tools/announcer.py json-label MIX SLOT ROLE SAYS
    python tools/announcer.py json-fill MIX              # a pack filled by role from MIX
    python tools/announcer.py json-flag MIX SLOT 1|0 [NOTE]   # flag a clip for checking (Matrix)
    python tools/announcer.py json-approve ROLE 1|0 MIX:SLOT... # approve clips for a role (Matrix)
    python tools/announcer.py json-mixes                 # mixes with a voice source / a role table
    python tools/announcer.py merge-guesses MIX ROLES.json    # code-derived roles in as guesses
    python tools/announcer.py twins A B [--link]         # same recordings in two mixes (and link them)
    python tools/announcer.py merge-review FILE... [--dry-run]  # friends' voice-survey reviews (or the hosted bundle)
"""
import json
import os
import struct
import sys
import wave
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "disc"))
sys.path.insert(0, os.path.join(HERE, "..", "lib", "k573tools", "k573"))   # the shared k573 library (git submodule)
import spubank  # noqa: E402

ROLES_FILE = os.path.join(HERE, "mixes", "announcer_roles.json")
NO_ROLE = ("unknown", "unused", "sfx", "")
BANK_MIXES = ("extreme", "max2", "max")           # same driver and parameter layout (docs/sound.md)
# Every mix that may have a voice source, in mix order. A mix other than the three above is a source
# when a tools/disc/voice_<family>.py module lists it in MIXES and gives its clips (clips(mix):
# [{"slot", "pcm" (s16le mono), "rate", "kind": voice|sfx|music}]).
MIX_ORDER = ("extreme", "max2", "max", "5th", "4thplus", "euromix2", "3rdplus", "3rdkorea", "euromix1",
             "solo2000", "dr", "dct", "tkd")
SOURCE = spubank.SOURCE
CACHE = os.path.join(SOURCE, "cache", "announcer")
_MODULES = None
_SOURCES = {}


def modules():
    """{mix: module} from tools/disc/voice_*.py."""
    global _MODULES
    if _MODULES is None:
        import glob
        import importlib
        _MODULES = {}
        for path in sorted(glob.glob(os.path.join(HERE, "disc", "voice_*.py"))):
            name = os.path.basename(path)[:-3]
            try:
                mod = importlib.import_module(name)
            except Exception as e:  # noqa: BLE001  a broken extractor must not break the others
                print(f"announcer: {name}: {e}", file=sys.stderr)
                continue
            for m in getattr(mod, "MIXES", ()):
                if m not in BANK_MIXES:
                    _MODULES[m] = mod
    return _MODULES


def voice_mixes():
    """Mixes with a voice source, in mix order."""
    have = set(BANK_MIXES) | set(modules())
    return tuple(m for m in MIX_ORDER if m in have) + tuple(sorted(have - set(MIX_ORDER)))


VOICE_MIXES = BANK_MIXES                          # kept for callers; see voice_mixes()


def source(mix):
    """{slot: {"slot", "kind", "rate", "adpcm"?, "pcm"?}} for every clip of a mix."""
    if mix in _SOURCES:
        return _SOURCES[mix]
    if mix in BANK_MIXES:
        bank = spubank.load(mix)
        ext = spubank.load("extreme") if mix != "extreme" else bank
        sfx = {bytes(c["data"]) for c in ext if c["params"][5] != 0x39}
        out = {}
        for c in bank:
            voice = c["params"][5] == 0x39 if mix == "extreme" else bytes(c["data"]) not in sfx
            out[c["i"]] = {"slot": c["i"], "kind": "voice" if voice else "sfx", "rate": spubank.RATES[mix],
                           "adpcm": c["data"]}
    elif mix in modules():
        out = {}
        for c in modules()[mix].clips(mix):
            out[int(c["slot"])] = {"slot": int(c["slot"]), "kind": c.get("kind", "voice"), "rate": int(c["rate"]),
                                   "pcm": bytes(c["pcm"])}
    else:
        raise SystemExit(f"announcer: no voice source for {mix} (have {', '.join(voice_mixes())})")
    _SOURCES[mix] = out
    return out


def _pcm(c):
    """16-bit samples of a source clip (list of ints)."""
    if "pcm" in c:
        return list(struct.unpack(f"<{len(c['pcm']) // 2}h", c["pcm"][:len(c["pcm"]) // 2 * 2]))
    return spubank.decode(c["adpcm"])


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
    """Mixes the announcer can come from: a voice source and a role table."""
    have = set(roles())
    return tuple(m for m in voice_mixes() if m in have)


def voice_slots(mix):
    """Slot numbers of a mix's voice clips (not effects or music). EXTREME marks voices (params[5]
    0x39); in MAX2/MAX an effect is a clip whose samples are also one of EXTREME's effects; other mixes
    say so in their extractor."""
    return [s for s, c in sorted(source(mix).items()) if c["kind"] == "voice"]


def wavs(mix):
    """{slot: WAV path} for every voice clip of a mix at its own rate, written once to
    Source/cache/announcer/<mix>-<rate>/."""
    out = {}
    for slot in voice_slots(mix):
        c = source(mix)[slot]
        d = os.path.join(CACHE, f"{mix}-{c['rate']}")
        p = os.path.join(d, f"{slot:03}.wav")
        if not os.path.exists(p):
            os.makedirs(d, exist_ok=True)
            pcm = _pcm(c)
            w = wave.open(p + ".tmp", "wb")
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(c["rate"])
            w.writeframes(struct.pack(f"<{len(pcm)}h", *pcm))
            w.close()
            os.replace(p + ".tmp", p)
        out[slot] = p
    return out


def converted(src_mix, clip, engine):
    """A source clip as ADPCM at the engine's playback rate, cached in Source/cache/announcer/conv/ by
    content: a bank clip at the same rate is used as it is; anything else is decoded, resampled and
    re-encoded (spubank.resample/encode)."""
    c = source(src_mix)[clip]
    dst = spubank.RATES[engine]
    if "adpcm" in c and c["rate"] == dst:
        return c["adpcm"]
    import hashlib
    raw = c.get("adpcm") or c["pcm"]
    key = hashlib.sha1(raw).hexdigest()[:16]
    p = os.path.join(CACHE, "conv", f"{src_mix}_{clip:03}_{dst}_{key}.adpcm")
    if os.path.exists(p):
        return open(p, "rb").read()
    pcm = _pcm(c)
    if "adpcm" in c:
        pcm = pcm[28:]                          # the clip's own silent first block; encode() adds one
    out = spubank.encode(spubank.resample(pcm, c["rate"], dst) if c["rate"] != dst else pcm,
                         loop_start=engine == "extreme")
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p + ".tmp", "wb").write(out)
    os.replace(p + ".tmp", p)
    return out


def _save(data):
    tmp = ROLES_FILE + ".tmp"
    json.dump(data, open(tmp, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    os.replace(tmp, ROLES_FILE)


def role_clips(data=None):
    """{role: {mix: [slots]}} by effective role (and "also" roles), voice clips only."""
    data = data or table()
    out = defaultdict(lambda: defaultdict(list))
    for mix, t in data["mixes"].items():
        for k, e in t.items():
            r = role_of(e)
            for rr in [r] + (e.get("also", []) if not e.get("role") else []):
                if rr and not _no_role(rr):
                    out[rr][mix].append(int(k))
    return out


def set_approved(clips, role, on):
    """Approve clips for one role (the Voice tab's Matrix): each [mix, slot]'s sound fits the role.
    Stored on the clip as ok: {role: date}, so it lapses by itself if the clip later moves to another
    role. Flagged clips are skipped. on False withdraws. Returns {mix: {slot: ok}} for the clips changed."""
    import datetime
    data = table()
    today = datetime.date.today().isoformat()
    out = {}
    for mix, slot in clips:
        t = data["mixes"].setdefault(mix, {})
        e = t.setdefault(str(slot), {})
        if on and e.get("flag"):
            continue
        ok = e.get("ok", {})
        if on:
            ok[role] = today
        else:
            ok.pop(role, None)
        if ok:
            e["ok"] = dict(sorted(ok.items()))
        else:
            e.pop("ok", None)
        out.setdefault(mix, {})[slot] = e.get("ok", {})
    for mix in out:
        data["mixes"][mix] = dict(sorted(data["mixes"][mix].items(), key=lambda kv: int(kv[0])))
    _save(data)
    return out



def merge_guesses(mix, path):
    """Code-derived roles for a mix (an agent's roles_<mix>.json) into the table as guesses; labels made
    by ear are kept."""
    data = table()
    t = data["mixes"].setdefault(mix, {})
    g = json.load(open(path, encoding="utf-8"))
    for k, v in g.items():
        e = t.setdefault(str(int(k)), {})
        e["guess"] = v.get("role", "")
        for f in ("conf", "where"):
            if v.get(f):
                e[f] = v[f]
        if v.get("also"):
            e["also"] = v["also"]
        if v.get("same"):
            e["same"] = v["same"]           # {mix: slot}: the same recording in another mix
    data["mixes"][mix] = dict(sorted(t.items(), key=lambda kv: int(kv[0])))
    _save(data)
    return len(g)


def twins(mix_a, mix_b, threshold=0.85):
    """[(slot_a, slot_b, r)]: voice clips of two mixes that are the same recording (re-encoded or
    resampled): peak normalised cross-correlation at 8 kHz of the trimmed clips, lengths within 25 %."""
    import numpy as np
    sr = 8000

    def feats(mix):
        out = {}
        for s in voice_slots(mix):
            c = source(mix)[s]
            x = np.array(_pcm(c), dtype=np.float64)
            n = int(len(x) * sr / c["rate"])
            if n < 2:
                continue
            y = np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x)
            y = y - y.mean()
            nz = np.nonzero(np.abs(y) > np.abs(y).max() * 0.02)[0]
            if len(nz) < sr * 0.15:
                continue
            y = y[nz[0]:nz[-1] + 1]
            out[s] = y / (np.linalg.norm(y) + 1e-9)
        return out
    fa, fb = feats(mix_a), feats(mix_b)
    found = []
    for sa, ya in fa.items():
        best = (0.0, None)
        for sb, yb in fb.items():
            if not 0.8 < len(ya) / len(yb) < 1.25:
                continue
            N = 1 << int(np.ceil(np.log2(len(ya) + len(yb))))
            r = float(np.fft.irfft(np.fft.rfft(ya, N) * np.conj(np.fft.rfft(yb, N)), N).max())
            if r > best[0]:
                best = (r, sb)
        if best[0] >= threshold:
            found.append((sa, best[1], round(best[0], 2)))
    return found


def link_twins(mix_a, mix_b, pairs):
    """Record twins as "same" links both ways (existing links are kept)."""
    data = table()
    n = 0
    for sa, sb, _ in pairs:
        for m1, s1, m2, s2 in ((mix_a, sa, mix_b, sb), (mix_b, sb, mix_a, sa)):
            same = data["mixes"].setdefault(m1, {}).setdefault(str(s1), {}).setdefault("same", {})
            if m2 not in same:
                same[m2] = int(s2)
                n += 1
    for m, t in data["mixes"].items():
        data["mixes"][m] = dict(sorted(t.items(), key=lambda kv: int(kv[0])))
    _save(data)
    return n


def set_label(mix, slot, role, says):
    """Save a label made by ear (the Voice tab)."""
    data = table()
    t = data["mixes"].setdefault(mix, {})
    e = t.setdefault(str(slot), {})
    e.update({"role": role.strip(), "says": says.strip(), "by": "ear"})
    if not e["says"]:
        del e["says"]
    data["mixes"][mix] = dict(sorted(t.items(), key=lambda kv: int(kv[0])))
    _save(data)
    return e


def _flag(e, flag, note=""):
    """Flag a clip entry: it is taken off its role (role "unknown", approvals dropped) until the flag is
    cleared, which puts back the role it had ("was_role"), unless it was relabelled in between."""
    if flag:
        if "flag" not in e:
            e["was_role"] = e.get("role")
        e["flag"] = note.strip() or True
        e["role"] = "unknown"
        e.pop("ok", None)
    else:
        e.pop("flag", None)
        if "was_role" in e:
            was = e.pop("was_role")
            if e.get("role") == "unknown":
                if was is None:
                    e.pop("role")
                else:
                    e["role"] = was


def set_flag(mix, slot, flag, note=""):
    """Flag a clip for checking (the Voice tab's Matrix), with an optional note; flag False clears it.
    A flagged clip loses its role until the flag is cleared (_flag)."""
    data = table()
    t = data["mixes"].setdefault(mix, {})
    e = t.setdefault(str(slot), {})
    _flag(e, flag, note)
    data["mixes"][mix] = dict(sorted(t.items(), key=lambda kv: int(kv[0])))
    _save(data)
    return e


def merge_review(path, dry_run=False):
    """Record voice-survey reviews in the role table under each reviewer's name:
    entry["reviews"][name] = {says, role, flag, flagRole, ok}. PATH is one review exported from the
    survey page, or the hosted survey's bundle of every submitted review (admin page, "Download all").
    The owner's own fields (role, says, ok, flag) are never changed; the reviews sit beside them for
    the owner to adopt. Returns lines summarising what each reviewer said."""
    j = json.load(open(path, encoding="utf-8"))
    if j.get("survey") == "ddrshine-voice-bundle" and isinstance(j.get("reviews"), list):
        reviews = j["reviews"]
    elif j.get("survey") == "ddrshine-voice" and isinstance(j.get("changes"), list):
        reviews = [j]
    else:
        raise SystemExit(f"{path}: not a voice survey review")
    data = table()
    lines = []
    for r in reviews:
        lines += _merge_one(data, r)
    if not dry_run:
        _save(data)
    lines.append(f"{len(reviews)} review(s)" + (" (dry run, nothing saved)" if dry_run else ", recorded under reviews"))
    return lines


def _merge_one(data, j):
    import re
    name = re.sub(r"[^A-Za-z0-9 _.-]+", "", str(j.get("reviewer") or "anonymous")).strip()[:40] or "anonymous"
    lines, n = [], 0
    for c in j["changes"]:
        mix, slot = c.get("mix"), c.get("slot")
        if mix not in data["mixes"] or not isinstance(slot, int) or str(slot) not in data["mixes"][mix]:
            lines.append(f"  skipped {mix} {slot}: no such clip")
            continue
        e = data["mixes"][mix][str(slot)]
        rv = {k: c[k] for k in ("says", "role", "flag", "flagRole", "ok") if k in c}
        if not rv:
            continue
        e.setdefault("reviews", {})[name] = rv
        n += 1
        bits = []
        if "says" in rv and rv["says"] != e.get("says", ""):
            bits.append(f'says "{rv["says"]}"' + (f' (yours: "{e["says"]}")' if e.get("says") else ""))
        if "role" in rv and rv["role"] != role_of(e):
            bits.append(f"role {rv['role'] or '(none)'} (now {role_of(e) or 'none'})")
        if rv.get("flag"):
            bits.append(f"FLAG as {rv.get('flagRole', '?')}" + (f": {rv['flag']}" if isinstance(rv["flag"], str) else ""))
        if rv.get("ok"):
            bits.append("approves " + ", ".join(sorted(rv["ok"])))
        lines.append(f"  {mix} {slot}: " + "; ".join(bits))
    return [f"{name}: {n} clips reviewed"] + lines


def load_pack(path):
    pack = json.load(open(path, encoding="utf-8"))
    for slot, pick in pack.get("slots", {}).items():
        if not (isinstance(pick, list) and len(pick) == 2 and pick[0] in voice_mixes() and isinstance(pick[1], int)):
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
    clips = list(own)
    for slot, (mix, clip) in pack["slots"].items():
        slot = int(slot)
        if not 0 <= slot < len(own):
            raise SystemExit(f"{path}: no slot {slot} in {engine}")
        if clip not in source(mix):
            raise SystemExit(f"{path}: slot {slot}: {mix} has no clip {clip}")
        if mix == engine and clip == slot:
            continue
        clips[slot] = {**own[slot], "data": converted(mix, clip, engine), "from": clip, "mix": mix,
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
    source(mix)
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
        clips.append({**c, "data": converted(mix, pick, engine), "from": pick, "role": role})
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
            if mix not in voice_mixes():
                raise SystemExit(f"no voice source for {mix}")
            data = table()
            labels = data["mixes"].get(mix, {})
            paths = wavs(mix)
            src = source(mix)

            def secs(c):
                if "pcm" in c:
                    return len(c["pcm"]) / 2 / c["rate"]
                return len(c["adpcm"]) // 16 * 28 / c["rate"]
            out = [{"slot": i, "secs": round(secs(src[i]), 2), "rate": src[i]["rate"], "wav": paths[i],
                    **labels.get(str(i), {})} for i in voice_slots(mix)]
            for c in out:                       # what the same recording says in another mix
                for m2, s2 in (c.get("same") or {}).items():
                    twin = data["mixes"].get(m2, {}).get(str(s2), {})
                    if twin.get("says"):
                        c["twin"] = {"mix": m2, "slot": s2, "says": twin["says"]}
                        break
            rolenames = sorted({role_of(v) for t in data["mixes"].values() for v in t.values()} - set(NO_ROLE))
            print(json.dumps({"mix": mix, "clips": out, "roles": rolenames}))
        elif cmd == "json-mixes":
            print(json.dumps({"mixes": list(voice_mixes()), "roles": list(mixes())}))
        elif cmd == "json-approve":
            clips = [(m, int(k)) for m, k in (a.split(":") for a in argv[3:])]
            bad = sorted({m for m, _ in clips} - set(voice_mixes()))
            if bad:
                raise SystemExit(f"no voice source for {', '.join(bad)}")
            print(json.dumps(set_approved(clips, argv[1], argv[2] == "1")))
        elif cmd == "json-label":
            print(json.dumps(set_label(argv[1], int(argv[2]), argv[3], argv[4] if len(argv) > 4 else "")))
        elif cmd == "json-flag":
            print(json.dumps(set_flag(argv[1], int(argv[2]), argv[3] == "1", argv[4] if len(argv) > 4 else "")))
        elif cmd == "json-fill":
            print(json.dumps(fill("extreme", argv[1])))
        return
    if argv and argv[0] == "twins":
        pairs = twins(argv[1], argv[2])
        r = roles()
        for sa, sb, cor in pairs:
            ra, rb = r.get(argv[1], {}).get(sa, ""), r.get(argv[2], {}).get(sb, "")
            print(f"{argv[1]} {sa:3} = {argv[2]} {sb:3}  r {cor:.2f}  {ra}{'' if ra == rb else '  vs  ' + rb}")
        if "--link" in argv:
            print(f"{link_twins(argv[1], argv[2], pairs)} links added")
        return
    if argv and argv[0] == "merge-review":
        for path in [a for a in argv[1:] if not a.startswith("--")]:
            print("\n".join(merge_review(path, "--dry-run" in argv)))
        return
    if argv and argv[0] == "merge-guesses":
        print(f"{merge_guesses(argv[1], argv[2])} guesses merged for {argv[1]}")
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
