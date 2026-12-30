"""Tests of the parts with no screen: python tests.py"""
from datetime import date, datetime

import day
import news
import server as s

day.tr.__globals__["LINGUA"] = "en"  # whatever config.json says

H = date(2026, 12, 25)
t = """## Today
- [ ] **2026-12-26 · Website · review the home page**: before noon.
- [ ] **by 19/01 · Newsletter · choose the cover (3 options)**: ask the team · `x.md`
- [x] **2026-12-26 · Done · does not show**
- [ ] **20/12 · Events · old thing**
- [ ] item with no bold
## Waiting
- [ ] **2026-12-26 · Other · outside**
"""
p = day.le_pendencias(t, H)
assert [i["titulo"] for i in p] == ["review the home page", "choose the cover (3 options)", "old thing", "item with no bold"]
assert [i["quando"] for i in p] == ["tomorrow", "by Tue 19/01", "late · Sun 20/12", ""]
assert [i["linha"] for i in p] == [2, 3, 5, 6] and p[2]["atrasado"] and not p[1]["atrasado"]
assert day.le_pendencias("## Today\n- [ ] **30/12 · A · b**", date(2027, 1, 2))[0]["atrasado"]

ics = """BEGIN:VEVENT
UID:1
DTSTART;VALUE=DATE:20261201
DTEND;VALUE=DATE:20270101
SUMMARY:Month-long\\, campaign
CATEGORIES:Quiet
END:VEVENT
BEGIN:VEVENT
UID:2
DTSTART;TZID=America/Sao_Paulo:20261204T100000
RRULE:FREQ=WEEKLY;BYDAY=FR,MO
EXDATE;TZID=America/Sao_Paulo:20261228T100000
SUMMARY:Weekly
BEGIN:VALARM
SUMMARY:not this
END:VALARM
END:VEVENT
BEGIN:VEVENT
UID:3
DTSTART;VALUE=DATE:20261226
STATUS:CANCELLED
SUMMARY:Cancelled
END:VEVENT"""
i = day.eventos(ics, H)
assert i[0]["titulo"] == "Month-long, campaign" and i[0]["ate"] == date(2026, 12, 31)
semanal = [e["dia"] for e in i if e["titulo"] == "Weekly"]
assert H in semanal and date(2026, 12, 28) not in semanal and date(2027, 1, 1) in semanal and len(i) == len(semanal) + 1

ev = lambda dd, hora=None, leve=False, ate=None, t="x": {"dia": dd, "ate": ate or dd, "hora": hora, "leve": leve, "titulo": t, "url": ""}
r = day.escolhe([ev(H, "09:00", t="gone"), ev(H, "15:00", t="soon"), ev(H, t="all day"), ev(H, leve=True, t="holiday"),
    ev(date(2026, 12, 1), leve=True, ate=date(2026, 12, 31), t="month"), ev(date(2026, 12, 26), "10:00", t="tomorrow"),
    ev(date(2027, 1, 20), t="far"), ev(H, "14:40", t="just started")], datetime(2026, 12, 25, 15, 0))
assert [e["titulo"] for e in r] == ["just started", "soon", "all day", "holiday", "tomorrow"] and r[1]["quando"].endswith(" 15:00")
assert [e["titulo"] for e in day.escolhe([ev(H, "00:05", t="a")], datetime(2026, 12, 25, 0, 10))] == ["a"]

a = {"nome": "x", "projeto": "p", "detalhe": "", "estado": "trabalhando", "desde": 100}
h = lambda e, d: {"estado": e, "detalhe": "d", "desde": d}
f = lambda ab, av: s.junta(ab, av)["estado"]
parada = {**a, "estado": "terminou"}
assert f(a, h("precisa", 50)) == "precisa" and f(parada, h("precisa", 50)) == "terminou"
assert f(parada, h("erro", 99)) == "erro" and f(a, h("erro", 50)) == "trabalhando"
assert f(a, h("terminou", 50)) == "trabalhando" and f(a, h("terminou", 101)) == "terminou"
assert s.nome_da_aba("● a - b - c - Visual Studio Code") == "a - b" and s.nome_da_aba("YouTube - Google Chrome") == ""
assert s.mesma_aba("Plan the news…", "Plan the newsletter") and not s.mesma_aba("Plan", "Plan the newsletter")

rss = b"""<rss><channel><title>Paper</title><item><title>Old &amp;amp; calm</title><link>https://a.org/1</link>
<pubDate>Thu, 24 Dec 2026 10:00:00 GMT</pubDate></item><item><title>New</title><link>javascript:alert(1)</link>
<pubDate>Fri, 25 Dec 2026 10:00:00 GMT</pubDate></item><item><title>Old again</title><link>https://a.org/1</link></item></channel></rss>"""
n = news.arruma(news.le_feed(rss))
assert [(i["titulo"], i["fonte"], i["url"]) for i in n] == [("New", "Paper", ""), ("Old & calm", "Paper", "https://a.org/1")]
atom = b"""<feed xmlns="http://www.w3.org/2005/Atom"><title>Blog</title><entry><title>Post</title><link rel="self" href="https://b.org/x"/>
<link href="https://b.org/p"/><updated>2026-12-25T10:00:00Z</updated></entry></feed>"""
n = news.arruma(news.le_feed(atom))
assert n[0]["url"] == "https://b.org/p" and n[0]["ts"] == news.segundos("Fri, 25 Dec 2026 10:00:00 GMT")
assert news.arruma([{"title": "No date"}])[0]["ts"] is None

import json, sys, tempfile
from pathlib import Path
with tempfile.TemporaryDirectory() as d:
    p, w = Path(d) / "p.html", Path(d) / "w.txt"
    p.write_text("file")
    w.write_text("one")
    s.PROTETOR = p
    s.CFG["screensaver"] = {"watch": [str(w)], "command": [sys.executable, "-c", f"print(open({str(w)!r}).read())"]}
    v = s.versao_protetor()
    assert s.pagina_protetor().strip() == "one" and s.versao_protetor() == v
    w.write_text("two, longer")
    s.os.utime(w, (1, 1))
    assert s.versao_protetor() != v and s.pagina_protetor().strip() == "two, longer"
    w.unlink()
    assert s.pagina_protetor() == "file"  # the command failed
    p.write_bytes("## Today\n- [ ] caf\u00e9".encode("cp1252"))  # a to-do file not saved as UTF-8
    assert day.Dia({"file": str(p)}, []).estado()["pendencias"] == []
with tempfile.TemporaryDirectory() as d:
    p = Path(d) / "alerts.json"
    assert news.avisos(p) == []  # no file yet
    p.write_text(json.dumps([{"id": 7, "source": "Weather", "title": "Heat <b>4</b>", "text": "Since noon"}, {"title": "Storm"}]))
    assert news.avisos(p) == [{"id": "7", "titulo": "Heat 4", "texto": "Since noon", "fonte": "Weather"},
                              {"id": "Storm", "titulo": "Storm", "texto": "", "fonte": ""}]
    for torto in ("[{", '{"a": 1}', "[1]", "null", '[{"id": "x"}]'):
        p.write_text(torto)
        assert news.avisos(p) == [], torto
s.MIDIA.estado = {"titulo": "t", "artista": "c", "dur": 60}
achados = iter([None, "abcdefghijk"])
s.youtube.busca = lambda *a: next(achados)
assert [s.video_atual() for _ in range(3)] == [None, "abcdefghijk", "abcdefghijk"]  # only an id is kept
print("ok")
