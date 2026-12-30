"""News for the panel, from RSS/Atom feeds or from any command of yours.

Each entry of "news" in config.json is one source, with a name and one of:
  "feeds": ["https://…"]          RSS or Atom addresses
  "command": ["python", "x.py"]   prints a JSON list: [{"title": …, "url": …, "source": …, "time": …}, …]
Only the title is required. "time" is ISO 8601 or seconds since 1970. "every" is the interval, in minutes.
"""
import hashlib
import html
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime
from email.utils import parsedate_to_datetime

from lang import tr

MAXIMO = 24  # per source


def segundos(v):
    """Seconds since 1970, from a number, an ISO 8601 text or an RSS date; None if it is not a date."""
    if isinstance(v, (int, float)):
        return int(v)
    for le in (datetime.fromisoformat, parsedate_to_datetime):
        try:
            return int(le(v.strip()).timestamp())
        except (ValueError, TypeError, AttributeError, OverflowError, OSError):
            continue
    return None


def texto(v, limite=300):
    v = html.unescape(re.sub(r"<[^>]+>", " ", str(v or "")))
    return " ".join(v.split())[:limite]


def arruma(itens):
    """Cleans the items, newest first. A link that is not http(s) is dropped: the item only shows."""
    saida, vistos = [], set()
    for i in itens:
        titulo = texto(i.get("title"))
        url = str(i.get("url") or "").strip()
        if not re.fullmatch(r"https?://[^\s\"<>]+", url):
            url = ""
        chave = hashlib.sha256((url or titulo).encode()).hexdigest()[:12]
        if titulo and chave not in vistos:
            vistos.add(chave)
            saida.append({"id": chave, "titulo": titulo, "fonte": texto(i.get("source"), 60),
                          "ts": segundos(i.get("time")), "url": url})
    return sorted(saida, key=lambda i: -(i["ts"] or 0))[:MAXIMO]


def avisos(arq):
    """Alerts another program of yours keeps in a JSON file; no file, or a broken one, means no alert."""
    try:
        with open(arq, encoding="utf-8-sig") as f:
            lista = json.load(f)
        return [{"id": texto(a.get("id") or a["title"], 80), "titulo": texto(a["title"], 80),
                 "texto": texto(a.get("text")), "fonte": texto(a.get("source"), 60)} for a in lista][:5]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return []


def le_feed(dados):
    raiz = ET.fromstring(dados)
    curto = lambda e: e.tag.rsplit("}", 1)[-1]
    nome, itens = "", []
    for e in raiz.iter():
        if curto(e) in ("channel", "feed"):
            nome = next((texto(f.text, 60) for f in e if curto(f) == "title"), "")
        elif curto(e) in ("item", "entry"):
            c = {}
            for f in e:
                if curto(f) == "link" and f.get("href"):  # Atom; the page itself is rel="alternate"
                    if f.get("rel", "alternate") == "alternate":
                        c.setdefault("link", f.get("href"))
                else:
                    c.setdefault(curto(f), "".join(f.itertext()))
            itens.append({"title": c.get("title"), "url": c.get("link"), "source": c.get("source") or nome,
                          "time": c.get("pubDate") or c.get("published") or c.get("updated") or c.get("date")})
    return itens


def baixa(url):
    req = urllib.request.Request(url, headers={"User-Agent": "desk-companion"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return le_feed(r.read(5_000_000))


def saida(comando):
    """What a command of yours prints, as text."""
    r = subprocess.run(comando, stdin=subprocess.DEVNULL, capture_output=True, timeout=120, check=True,
                       creationflags=subprocess.CREATE_NO_WINDOW, env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    return r.stdout.decode("utf-8")


def roda(comando):
    return json.loads(saida(comando))


class Noticias:
    def __init__(self, fontes):
        self.fontes = [{"nome": f.get("name", "?"), "itens": [], "falha": ""} for f in fontes]
        for f, saida in zip(fontes, self.fontes):
            threading.Thread(target=self._vigia, args=(f, saida), daemon=True).start()

    def _vigia(self, f, saida):
        while True:
            itens, falhou = [], False
            for busca, alvo in [(baixa, u) for u in f.get("feeds", [])] + ([(roda, f["command"])] if f.get("command") else []):
                try:
                    itens += busca(alvo)
                except Exception as e:  # one feed that fails does not take the others down
                    falhou = True
                    print("news:", saida["nome"], type(e).__name__, file=sys.stderr)
            try:
                novos = arruma(itens)
            except Exception as e:  # the command printed something else
                novos, falhou = [], True
                print("news:", saida["nome"], type(e).__name__, file=sys.stderr)
            if novos or not falhou:  # otherwise keeps the last ones read
                saida["itens"] = novos
            saida["falha"] = tr("{0} did not answer", saida["nome"]) if falhou and not saida["itens"] else ""
            time.sleep(120 if falhou else 60 * max(1, f.get("every", 30)))

    def estado(self):
        return [{**f, "itens": [{**{c: i[c] for c in ("id", "titulo", "fonte", "ts")}, "abre": bool(i["url"])}
                                for i in f["itens"]]} for f in self.fontes]

    def url(self, chave):
        return next((i["url"] for f in self.fontes for i in f["itens"] if i["id"] == chave), "")
