"""Finds which YouTube video is playing, from the title, channel and length that Windows reports."""
import json
import re
import urllib.parse
import urllib.request


def _texto(o):
    return (o or {}).get("simpleText") or "".join(r.get("text", "") for r in (o or {}).get("runs", []))


def _segundos(t):
    s = 0
    for p in t.split(":"):
        s = s * 60 + int(p) if p.isdigit() else 0
    return s


def _videos(o):
    if isinstance(o, dict):
        if "videoRenderer" in o:
            yield o["videoRenderer"]
        for v in o.values():
            yield from _videos(v)
    elif isinstance(o, list):
        for v in o:
            yield from _videos(v)


def _igual(a, b):
    n = lambda x: re.sub(r"\W+", "", x).casefold()
    return bool(n(a)) and n(a) == n(b)


def busca(titulo, canal, duracao):
    """The id, only if the title is the same and the channel or the length matches; in doubt, None."""
    url = "https://www.youtube.com/results?" + urllib.parse.urlencode({"search_query": f"{titulo} {canal}"})
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept-Language": "en",
                                               "Cookie": "SOCS=CAI"})
    html = urllib.request.urlopen(req, timeout=8).read().decode("utf-8", "replace")
    m = re.search(r"ytInitialData\s*=\s*(\{.*?\});</script>", html, re.S)
    if not m:
        return None
    melhor, nota = None, 0
    for v in _videos(json.loads(m[1])):
        d = _segundos(_texto(v.get("lengthText")))
        mesmo_canal = _igual(_texto(v.get("ownerText")), canal)
        mesma_dur = bool(d and duracao) and abs(d - duracao) <= 2
        if not _igual(_texto(v.get("title")), titulo):
            continue
        n = 2 * mesma_dur + mesmo_canal
        if n > nota and re.fullmatch(r"[\w-]{11}", v.get("videoId", "")):
            melhor, nota = v["videoId"], n
    return melhor
