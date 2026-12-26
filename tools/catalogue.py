#!/usr/bin/env python3
"""The full song catalogue: every song we have (stock EXTREME + every mix export) and every song
RemyWiki lists for releases up to EXTREME that we don't have, with artists.

    python tools/catalogue.py build      # writes Source/catalogue.csv
    python tools/catalogue.py stats

Inputs (all under Source/, git-ignored):
    exports/<mix>/<code>/meta.json         songs we can build (tools/mixes/*.py export)
    refs/ws-extreme/songs.csv              stock EXTREME (titles from docs/songlists)
    remywiki/songs.tsv, cs-songs.tsv       RemyWiki song tables (page, section, title, artist),
                                           scraped with Playwright; see docs/catalogue.md
    remywiki/hidden.csv                    songs found in the flash data with no song record
    remywiki/artists-extra.tsv             code (or mix/code), artist: artists RemyWiki only gives on song pages

catalogue.csv columns:
    pick       1 to put the song in `library select` (tools/mixes/picks.py); kept across rebuilds
    key        normalised title (one row per distinct song)
    code       our song code ("" for songs we don't have)
    title, artist
    status     stock | exported | hidden-no-audio | missing
    versions   mix/code for every exported copy (the importer picks one)
    games      RemyWiki pages the song appears on
"""
import argparse
import csv
import glob
import json
import os
import re
import sys
import unicodedata

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCE = os.environ.get("DDRSHINE_SOURCE") or os.path.join(REPO, "Source")
WIKI = os.path.join(SOURCE, "remywiki")
OUT = os.path.join(SOURCE, "catalogue.csv")

_KEEP = r"[^0-9A-Z\u3040-\u30ff\u4e00-\u9fff\uac00-\ud7af]"
_SUFFIX = re.compile(r"\s*/\s*(from|new KONAMI|new CS|Japan exclusive|America exclusive|Asia exclusive|"
                     r"Long Version|Licensed|Unlockable|Hidden|\(|\d+ songs).*$", re.I)

# RemyWiki title -> the romanised or re-spelt title in the game data (both normalised)
ALIAS = {
    "革命": "KAKUMEI", "祭JAPAN": "MATSURIJAPAN", "祭JAPANFROMNONSTOPMEGAMIX": "MATSURIJAPANFROMNONSTOPMEGAMIX",
    "BREKDOWN": "BREAKDOWN", "SWEETSWEETMAGIC": "SWEETSWEETLOVEMAGIC", "夜空ノムコウ": "YOZORANOMUKO",
    "サナモレッテネエンテ": "SANAMOLETTENEENTE", "サナ・モレッテ・ネ・エンテ": "SANAMOLETTENEENTE",
    "LOVE2シュガ": "LOVELOVESUGAR", "蒼い衝動FOREXTREME": "AOISHOUDOUFOREXTREME", "大見解": "DAIKENKAI",
    "魔法の扉スペースマコのテーマ": "MAHOUNOTOBIRA", "三毛猫ロック": "MIKENEKOROCK", "桜": "SAKURA",
    "LAMOURETLALIBERTDDRVER": "LAMOURETLALIBERTEDDRVER", "17才": "17SAI", "おどるポンポコリン": "ODORUPONPOKOLIN",
    "ロマンスの神様": "ROMANCENOKAMISAMA", "NINZABURO": "FURUHATASTHEME", "가까이": "GAGAAI", "호기심": "HOGISIM",
    "경고": "GYOUNGGO", "아름다운21C": "BEAUTIFUL21C", "가면의시간": "MASKTIME", "바꿔": "BAKKWO", "별": "BYUL",
    "부담": "BUDAM", "성숙": "SUNGSUK", "와": "WA", "CLUBTROPICANA": "CLUBTOROPICANA",
    "STRUTYOURFUNKYSTUFF": "STRUTYOURFANKYSTUFF", "OPENINGTHEMETHEMONSTERISCOMING": "THEMONSTERISCOMMING",
    "うれしいたのしい大好き": "URESHIITANOSHIIDAISUKI", "なんて恋したんだろ": "NANTEKOISHITANDARO",
    "晴れたらいいね": "HARETARAIINE", "朝がまた来る": "ASAGAMATAKURU", "決戦は金曜日": "KESSENHAKINYOUBI",
    "DDDHAPPY65THANNIVERSARYFORDONALDDUCK": "DDD", "JOHNNYBGOODE": "JOHNEYBGOODE", "そばかす": "FRECKLESKCPREEDIT",
    "SANAMORETTENEENTE": "SANAMOLETTENEENTE", "LOVESHINE": "LOVELOVESHINE", "CELEBRATENITE": "CELEBLATENITE", "DREAMADREAMMIAMIBOOTYMIX": "DEAMADREAM",
    "GETUPBEFORETHENIGHTISOVER": "GETUP",
    "CANDY☆": "CANDYDDRMAX", "CANDY": "CANDYDDRMAX", "CANDY♥": "CANDYDDRMAX2",
}
# rows that are not songs: medleys, course and modifier rows, unlock-condition rows
NOT_SONG = re.compile(r"^(NONSTOP [A-Z]|EASY|SSR|LEVEL \d+|SINGLE|STANDARD|DIFFICULT|3 PANELS|4 PANELS)$", re.I)


def norm(title):
    t = _SUFFIX.sub("", title)
    t = unicodedata.normalize("NFKC", t).upper().replace("Ñ", "N").replace("Ø", "O").replace("Φ", "O")
    k = re.sub(_KEEP, "", t)
    return ALIAS.get(k, k)


def _wiki_rows():
    for fn in ("songs.tsv", "cs-songs.tsv"):
        p = os.path.join(WIKI, fn)
        if not os.path.exists(p):
            continue
        for line in open(p, encoding="utf-8"):
            f = line.rstrip("\n").split("\t")
            if f[0].startswith("#") or len(f) < 3:
                continue
            page, title, artist = f[0], f[2], f[3] if len(f) > 3 else ""
            if " mod on)" in title or NOT_SONG.match(_SUFFIX.sub("", title).strip()):
                continue
            yield page, _SUFFIX.sub("", title).strip(), artist.strip()


def _key(code, title):
    """Title key, except for songs that share a title with a different song (mix_import.DIFFERENT_SONGS)."""
    sys.path.insert(0, os.path.join(REPO, "tools", "mixes"))
    from mix_import import DIFFERENT_SONGS
    if any(code[:4] in pair for pair in DIFFERENT_SONGS):
        return "code:" + code[:4]
    return norm(title)


def _ours():
    """key -> {code, title, status, versions} for stock EXTREME and every export."""
    songs = {}
    sl = os.path.join(REPO, "docs", "songlists", "extreme-omnimix.csv")
    for r in csv.DictReader(open(sl, encoding="utf-8")):
        if r["origin"] == "stock EXTREME":
            songs[_key(r["code"], r["title"])] = dict(code=r["code"], title=r["title"], status="stock", versions=[])
    sys.path.insert(0, os.path.join(REPO, "tools", "mixes"))
    from mix_import import same_song
    by_code = {e["code"]: k for k, e in songs.items()}       # Konami keeps a song's code across mixes
    for f in sorted(glob.glob(os.path.join(SOURCE, "exports", "*", "*", "meta.json"))):
        m = json.load(open(f, encoding="utf-8"))
        k = by_code.get(m["code"])
        if k and not same_song(m["code"], m["title"], songs[k]["code"], songs[k]["title"]):
            k = None                             # a spin-off reusing a code (DCT's snow is not ever snow)
        k = k or _key(m["code"], m["title"])
        by_code.setdefault(m["code"], k)
        e = songs.setdefault(k, dict(code=m["code"], title=m["title"], status="exported", versions=[]))
        if m.get("artist") and not e.get("artist"):
            e["artist"] = m["artist"]              # used when RemyWiki gives none
        if len(m["title"]) > len(e["title"]) and e["status"] == "exported":
            e["title"] = m["title"]                # the fullest title (EuroMIX2 drops subtitles)
        e["versions"].append(f"{m['mix']}/{m['code']}")
    return songs


def build():
    ours = _ours()
    wiki_artist, wiki_games, wiki_title = {}, {}, {}
    for page, title, artist in _wiki_rows():
        k = norm(title)
        if not k:
            continue
        wiki_games.setdefault(k, set()).add(page)
        wiki_title.setdefault(k, title)
        if artist and not wiki_artist.get(k):
            wiki_artist[k] = artist
    long_keys = [k for k in wiki_artist if len(k) >= 6]

    def lookup(k):
        if k in wiki_artist or k in wiki_games:
            return k
        # a prefix match only when the shorter title is most of the longer one
        # ("MICKEY" is not "MICKEYMOUSEMARCH"; "LETTHEBEATHITEM" is "LETTHEBEATHITEMCLASSICRBSTYLE")
        hits = [w for w in long_keys if len(k) >= 6 and (k.startswith(w) or w.startswith(k))
                and min(len(k), len(w)) >= 0.5 * max(len(k), len(w))]
        if hits:
            return max(hits, key=len)
        # our title without its subtitle ("TURNMEON" for "TURNMEONHEAVENLYMIX"): only if one fits
        longer = [w for w in long_keys if len(k) >= 6 and w.startswith(k)]
        return longer[0] if len(longer) == 1 else None

    rows, used = [], set()
    for k, e in ours.items():
        w = lookup(k if not k.startswith("code:") else norm(e["title"]))
        if w:
            used.add(w)
        rows.append(dict(key=k, code=e["code"], title=e["title"],
                         artist=(wiki_artist.get(w, "") if w else "") or e.get("artist", ""),
                         status=e["status"], versions=" ".join(e["versions"]),
                         games=" ".join(sorted(wiki_games.get(w, ()))) if w else ""))
    extra = os.path.join(WIKI, "artists-extra.tsv")
    if os.path.exists(extra):
        fix = {r["code"]: r["artist"] for r in csv.DictReader(open(extra, encoding="utf-8"), delimiter="\t")}
        for r in rows:
            by_version = next((fix[v] for v in r["versions"].split() if v in fix), "")   # mix/code: a shared code
            r["artist"] = by_version or fix.get(r["code"]) or r["artist"]
    for r in rows:                                 # every Dancing Stage featuring DREAMS COME TRUE song
        if not r["artist"] and r["versions"] and all(v.startswith("dct/") for v in r["versions"].split()):
            r["artist"] = "DREAMS COME TRUE"
    hid = os.path.join(WIKI, "hidden.csv")
    if os.path.exists(hid):
        for r in csv.DictReader(open(hid, encoding="utf-8")):
            k = norm(r["title"])
            if k in ours:
                continue
            used.add(k)
            rows.append(dict(key=k, code="", title=r["title"], artist=r["artist"], status="hidden-no-audio",
                             versions=r["where"], games=""))
    for k, games in wiki_games.items():
        if k in used or k in ours:
            continue
        rows.append(dict(key=k, code="", title=wiki_title[k], artist=wiki_artist.get(k, ""), status="missing",
                         versions="", games=" ".join(sorted(games))))
    order = {"stock": 0, "exported": 1, "hidden-no-audio": 2, "missing": 3}
    rows.sort(key=lambda r: (order[r["status"]], r["title"].upper()))
    old = {r["key"]: r.get("pick", "") for r in globals()["rows"]()}    # the picks survive a rebuild
    for r in rows:
        r["pick"] = old.get(r["key"], "")
    write(rows)
    return rows


FIELDS = ["pick", "key", "code", "title", "artist", "status", "versions", "games"]


def write(rows):
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def rows():
    """Every catalogue row (Source/catalogue.csv), or [] before the first build."""
    if not os.path.exists(OUT):
        return []
    return list(csv.DictReader(open(OUT, encoding="utf-8")))


def load():
    """code -> row, for the songs we have (other tools read artists from here)."""
    if not os.path.exists(OUT):
        return {}
    return {r["code"]: r for r in csv.DictReader(open(OUT, encoding="utf-8")) if r["code"]}


def stats(rows):
    from collections import Counter
    c = Counter(r["status"] for r in rows)
    have = [r for r in rows if r["status"] in ("stock", "exported")]
    print(f"{len(rows)} songs: " + ", ".join(f"{n} {s}" for s, n in c.items()))
    print(f"artists: {sum(1 for r in have if r['artist'])} of {len(have)} songs we have")
    picked = sum(1 for r in rows if (r.get("pick") or "").strip().lower() in ("1", "y", "yes", "x", "true"))
    if picked:
        print(f"picked: {picked} (python tools/ddrshine.py library select --dry-run)")
    for r in have:
        if not r["artist"]:
            print("   no artist:", r["code"], r["title"])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["build", "stats"])
    a = ap.parse_args()
    rows = build() if a.cmd == "build" else list(csv.DictReader(open(OUT, encoding="utf-8")))
    if a.cmd == "build":
        print("wrote", OUT)
    stats(rows)


if __name__ == "__main__":
    main()
