"""The voice survey: a self-contained page for friends to help check the announcer clips.

One HTML file with every mix's voice clips (MP3, identical recordings stored once), what is known
about each (tools/mixes/announcer_roles.json: words, role, the guess from the game code) and the
same two views as the app's Voice tab: Label clips and the Matrix. A reviewer's work stays in their
browser; "Export my review" downloads it as JSON, which `announcer.py merge-review` records under
their name in the role table (it never replaces the owner's labels).

The page holds Konami's recordings, so it is written to Source/ (git-ignored), never to the repo.
The template, tools/voicesurvey.html, has no game data.

Usage:
    python tools/voicesurvey.py [--out Source/voicesurvey/voice-survey.html] [--kbps 48]
"""
import argparse
import base64
import hashlib
import json
import os
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import announcer as A  # noqa: E402

NAMES = {"extreme": "EXTREME", "max2": "MAX2", "max": "MAX", "5th": "5thMIX", "4thplus": "4th PLUS",
         "euromix2": "EuroMIX 2", "3rdplus": "3rd PLUS", "3rdkorea": "3rd KOREA", "euromix1": "EuroMIX",
         "solo2000": "Solo 2000", "dr": "Disney's Rave", "dct": "DREAMS COME TRUE", "tkd": "TRUE KiSS"}
SHORT = {"extreme": "EXT", "max2": "MAX2", "max": "MAX", "5th": "5th", "4thplus": "4th+", "euromix2": "EM2",
         "3rdplus": "3rd+", "3rdkorea": "3rdK", "euromix1": "EM1", "solo2000": "Solo", "dr": "Rave",
         "dct": "DCT", "tkd": "TKD"}
KEEP = ("role", "says", "by", "guess", "conf", "also")


def mp3(wav, kbps, cache):
    """The WAV as a mono MP3 (cached by content); returns (hash, path)."""
    data = open(wav, "rb").read()
    h = hashlib.sha1(data).hexdigest()[:16]
    out = os.path.join(cache, h + ".mp3")
    if not os.path.exists(out):
        tmp = f"{out}.{threading.get_ident()}.tmp.mp3"       # identical clips may be encoded at once
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", wav, "-ac", "1", "-b:a", f"{kbps}k", tmp], check=True)
        os.replace(tmp, out)
    return h, out


def build(out, kbps=48):
    data = A.table()
    cache = os.path.join(A.CACHE, f"mp3-{kbps}")
    os.makedirs(cache, exist_ok=True)
    mixes, jobs = [], []
    for mix in A.MIX_ORDER:
        if mix not in A.voice_mixes() or mix not in data["mixes"]:
            continue
        labels = data["mixes"][mix]
        paths = A.wavs(mix)
        src = A.source(mix)
        clips = []
        for slot in A.voice_slots(mix):
            e = dict(labels.get(str(slot), {}))
            if e.get("flag") and "was_role" in e:          # the owner's flags aren't shown: put the role back
                e["role"] = e["was_role"] or ""
            c = {"slot": slot, "secs": round(len(A._pcm(src[slot])) / src[slot]["rate"], 2)}
            c.update({k: e[k] for k in KEEP if e.get(k)})
            for m2, s2 in (e.get("same") or {}).items():
                twin = data["mixes"].get(m2, {}).get(str(s2), {})
                if twin.get("says"):
                    c["twin"] = [m2, s2, twin["says"]]
                    break
            clips.append(c)
            jobs.append((c, paths[slot]))
        mixes.append({"id": mix, "name": NAMES.get(mix, mix), "short": SHORT.get(mix, mix), "clips": clips})

    with ThreadPoolExecutor(8) as pool:
        done = list(pool.map(lambda j: mp3(j[1], kbps, cache), jobs))
    audio = {}
    for (c, _), (h, path) in zip(jobs, done):
        c["a"] = h
        if h not in audio:
            audio[h] = base64.b64encode(open(path, "rb").read()).decode()

    roles = sorted({A.role_of(v) for t in data["mixes"].values() for v in t.values()} - set(A.NO_ROLE))
    stamp = hashlib.sha1(json.dumps(mixes, sort_keys=True).encode()).hexdigest()[:10]
    payload = {"id": stamp, "mixes": mixes, "roles": roles}
    tpl = open(os.path.join(HERE, "voicesurvey.html"), encoding="utf-8").read()
    js = ("const DATA = " + json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + ";\n"
          "const AUDIO = " + json.dumps(audio, separators=(",", ":")) + ";\n").replace("</", "<\\/")
    html = tpl.replace("/*__DATA__*/", js)
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    open(out + ".tmp", "w", encoding="utf-8").write(html)
    os.replace(out + ".tmp", out)
    n = sum(len(m["clips"]) for m in mixes)
    print(f"{out}: {len(mixes)} mixes, {n} clips, {len(audio)} recordings, {os.path.getsize(out) / 1e6:.1f} MB")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", default=os.path.join(A.SOURCE, "voicesurvey", "voice-survey.html"))
    ap.add_argument("--kbps", type=int, default=48)
    a = ap.parse_args()
    build(a.out, a.kbps)
