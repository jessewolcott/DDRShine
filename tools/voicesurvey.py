"""The voice survey: a self-contained page for friends to help check the announcer clips.

One HTML file with every mix's voice clips (MP3, identical recordings stored once), what is known
about each (tools/mixes/announcer_roles.json: words, role, the guess from the game code) and the
same two views as the app's Voice tab: Label clips and the Matrix. A reviewer's work stays in their
browser; "Export my review" downloads it as JSON, which `announcer.py merge-review` records under
their name in the role table (it never replaces the owner's labels).

It also writes the hosted version, a folder for a web server (Source/voicesurvey/site/): the same
page behind a passphrase, where friends press "Send my review" instead of exporting, and an admin
page (a second passphrase) with the votes and who helped. tools/voicesurvey-server.mjs serves it;
the folder's README.txt says how to put it behind nginx.

The page holds Konami's recordings, so it is written to Source/ (git-ignored), never to the repo.
The templates (tools/voicesurvey.html, tools/voicesurvey-admin.html) have no game data.

Usage:
    python tools/voicesurvey.py [--out Source/voicesurvey/voice-survey.html] [--site Source/voicesurvey/site] [--kbps 48]
"""
import argparse
import base64
import hashlib
import json
import os
import shutil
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


def build(out, kbps=48, site=None):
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
    audio, files = {}, {}
    for (c, _), (h, path) in zip(jobs, done):
        c["a"] = h
        if h not in audio:
            audio[h] = base64.b64encode(open(path, "rb").read()).decode()
            files[h] = path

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
    if site:
        write_site(site, out, payload, files)


SITE_FILES = {
    "nginx.conf": """# Put this inside the server { ... } block for your domain (the one with HTTPS), then
#   sudo nginx -t && sudo systemctl reload nginx
# The survey is then at https://YOUR-DOMAIN/voice/ and the admin page at https://YOUR-DOMAIN/voice/admin
location = /voice { return 301 /voice/; }
location /voice/ {
    proxy_pass http://127.0.0.1:5742/;
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_set_header X-Forwarded-Proto $scheme;
    client_max_body_size 4m;
}
""",
    "voice-survey.service": """# systemd unit: sudo cp voice-survey.service /etc/systemd/system/ && sudo systemctl enable --now voice-survey
[Unit]
Description=DDRShine voice survey
After=network.target

[Service]
WorkingDirectory=/srv/voice-survey
ExecStart=/usr/bin/env node /srv/voice-survey/server.mjs
Environment=PORT=5742
User=www-data
Restart=on-failure

[Install]
WantedBy=multi-user.target
""",
    "README.txt": """DDRShine voice survey, hosted
=============================

Friends open https://YOUR-DOMAIN/voice/, type the survey passphrase, review clips and press
"Send my review" (they can send again; each send replaces their last one). You open
https://YOUR-DOMAIN/voice/admin with the admin passphrase to see the votes and who helped, and
"Download all reviews" gives one file for:  python tools/announcer.py merge-review FILE

Needs Node 18 or newer on the server (node --version). No npm install: there are no dependencies.

1. Copy this whole folder to the server, e.g. to /srv/voice-survey:
     scp -r site/* you@server:/tmp/voice-survey/ && ssh you@server
     sudo mkdir -p /srv/voice-survey && sudo cp -r /tmp/voice-survey/* /srv/voice-survey/

2. Set the two passphrases (they must differ; leave the phrase out to get a made-up one):
     cd /srv/voice-survey
     sudo node server.mjs passphrase survey "the one you give friends"
     sudo node server.mjs passphrase admin  "the one only you know"
   Then let the service user own the folder (it writes reviews/ and reads config.json):
     sudo chown -R www-data:www-data /srv/voice-survey && sudo chmod 600 /srv/voice-survey/config.json

3. Run it as a service (edit the paths or User= in the file first if yours differ):
     sudo cp voice-survey.service /etc/systemd/system/
     sudo systemctl daemon-reload && sudo systemctl enable --now voice-survey
     systemctl status voice-survey        # should say "voice survey on http://127.0.0.1:5742/"
   (With pm2 instead: pm2 start server.mjs --name voice-survey && pm2 save)

4. Add nginx.conf's location blocks to your site's server { } block, then:
     sudo nginx -t && sudo systemctl reload nginx

Updating the page later: rebuild with  python tools/voicesurvey.py  and copy index.html, admin.html,
survey.json and audio/ over the old ones, then  sudo systemctl restart voice-survey. Leave
config.json and reviews/ alone: they hold the passphrases and everyone's reviews.

Back up reviews/ now and then. Change a passphrase the same way as step 2. To sign everybody out,
delete the "secret" line from config.json and restart the service.
""",
}


def write_site(site, page, payload, files):
    """The hosted survey: the page, the admin page, the clip list for the server, the audio as
    files (the admin page plays them), the server and the deployment notes."""
    os.makedirs(os.path.join(site, "audio"), exist_ok=True)
    shutil.copyfile(page, os.path.join(site, "index.html"))
    shutil.copyfile(os.path.join(HERE, "voicesurvey-admin.html"), os.path.join(site, "admin.html"))
    shutil.copyfile(os.path.join(HERE, "voicesurvey-server.mjs"), os.path.join(site, "server.mjs"))
    json.dump(payload, open(os.path.join(site, "survey.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    keep = {h + ".mp3" for h in files}
    for f in os.listdir(os.path.join(site, "audio")):
        if f.endswith(".mp3") and f not in keep:
            os.remove(os.path.join(site, "audio", f))
    for h, path in files.items():
        dst = os.path.join(site, "audio", h + ".mp3")
        if not os.path.exists(dst):
            shutil.copyfile(path, dst)
    for name, text in SITE_FILES.items():
        open(os.path.join(site, name), "w", encoding="utf-8", newline="\n").write(text)
    size = sum(os.path.getsize(os.path.join(dp, f)) for dp, _, fs in os.walk(site) for f in fs)
    print(f"{site}: hosted version, {size / 1e6:.1f} MB (see README.txt there)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", default=os.path.join(A.SOURCE, "voicesurvey", "voice-survey.html"))
    ap.add_argument("--site", default=os.path.join(A.SOURCE, "voicesurvey", "site"),
                    help="folder for the hosted version ('' to skip)")
    ap.add_argument("--kbps", type=int, default=48)
    a = ap.parse_args()
    build(a.out, a.kbps, a.site or None)
