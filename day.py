"""Your day: the open items of one section of a Markdown to-do file, and the next events of iCal calendars.

It only reads. A calendar's secret address stays in an environment variable: config.json holds just the variable's name.
"""
import os
import re
import sys
import threading
import time
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from lang import tr

DIAS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def quando(d, hoje):
    n = (d - hoje).days
    if n in (0, 1):
        return tr(("today", "tomorrow")[n])
    return f"{tr(DIAS[d.weekday()])} {d:%d/%m}"


# ---------- to-do file ----------
def limpa(t):
    t = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", t)
    return re.sub(r"[*`]", "", t).strip(" :·.")


def le_data(texto, hoje):
    """(day, is it a deadline) from "2026-01-19", "19/01" (day/month), "by …" or "até …"; None if it is not a date."""
    m = re.fullmatch(r"(by |até )?(?:(\d{4})-(\d\d)-(\d\d)|(\d\d)/(\d\d))", texto)
    if not m:
        return None
    try:
        if m[2]:
            return date(int(m[2]), int(m[3]), int(m[4])), bool(m[1])
        d = date(hoje.year, int(m[6]), int(m[5]))
        # no year in the text: in December, 19/01 is next year's; in January, 20/12 is last year's
        if (hoje - d).days > 180:
            d = d.replace(year=d.year + 1)
        elif (d - hoje).days > 180:
            d = d.replace(year=d.year - 1)
        return d, bool(m[1])
    except ValueError:
        return None


def le_pendencias(texto, hoje, secao="Today"):
    """Open items of the section, with the line number, so that a tap opens the right place."""
    saida, dentro = [], False
    for n, linha in enumerate(texto.splitlines(), 1):
        if linha.startswith("## "):
            dentro = linha[3:].strip().lower() == secao.lower()
            continue
        m = re.match(r"- \[ \] (.*)", linha) if dentro else None
        if not m:
            continue
        negrito = re.search(r"\*\*(.+?)\*\*", m[1])
        partes = [p.strip() for p in limpa(negrito[1] if negrito else m[1]).split(" · ")]
        prazo, atrasado = "", False
        data = le_data(partes[0], hoje) if len(partes) > 1 else None
        if data:
            atrasado = data[0] < hoje
            prazo = quando(data[0], hoje)
            prazo = tr("by {0}", prazo) if data[1] else prazo
            prazo = tr("late · {0}", prazo) if atrasado else prazo
            partes = partes[1:]
        projeto = partes.pop(0) if len(partes) > 1 else ""
        saida.append({"titulo": " · ".join(partes), "projeto": projeto, "quando": prazo,
                      "atrasado": atrasado, "linha": n})
    return saida


# ---------- iCal ----------
def ler_data(valor, params):
    """(local day, 'HH:MM' or None). A time with another zone's TZID is taken as local."""
    if "VALUE=DATE" in params.upper().split(";") or len(valor) == 8:
        return datetime.strptime(valor[:8], "%Y%m%d").date(), None
    t = datetime.strptime(valor.rstrip("Z"), "%Y%m%dT%H%M%S")
    if valor.endswith("Z"):
        t = t.replace(tzinfo=timezone.utc).astimezone()
    return t.date(), t.strftime("%H:%M")


def eventos(texto, hoje):
    linhas = []
    for bruta in re.split(r"\r?\n", texto):
        if bruta[:1] in (" ", "\t") and linhas:
            linhas[-1] += bruta[1:]
        elif bruta:
            linhas.append(bruta)
    itens, atual, dentro = [], None, 0
    for linha in linhas:
        if linha == "BEGIN:VEVENT":
            atual, dentro = {}, 0
        elif linha == "END:VEVENT":
            if atual and "DTSTART" in atual and atual.get("STATUS", ("", ""))[1] != "CANCELLED":
                itens.append(monta(atual))
            atual = None
        elif linha.startswith(("BEGIN:", "END:")):  # VALARM inside the event has fields with the same names
            dentro += 1 if linha.startswith("BEGIN:") else -1
        elif atual is not None and not dentro and ":" in linha:
            cabeca, valor = linha.split(":", 1)
            nome, _, params = cabeca.partition(";")
            nome = nome.upper()
            if nome == "EXDATE":  # may repeat
                valor = ",".join(filter(None, [atual.get(nome, ("", ""))[1], valor]))
            atual[nome] = (params, valor)
    return repete(itens, hoje)


def monta(ev):
    texto = lambda k: re.sub(r"\\([\\;,nN])", lambda m: " " if m[1] in "nN" else m[1], ev[k][1]).strip() if k in ev else ""
    dia, hora = ler_data(ev["DTSTART"][1], ev["DTSTART"][0])
    ate = dia
    if not hora and "DTEND" in ev:
        ate = max(dia, ler_data(ev["DTEND"][1], ev["DTEND"][0])[0] - timedelta(days=1))  # an all-day DTEND is exclusive
    dias = lambda k: {ler_data(v, ev[k][0])[0] for v in ev[k][1].split(",") if v} if k in ev else set()
    return {"uid": texto("UID"), "dia": dia, "ate": ate, "hora": hora, "titulo": texto("SUMMARY"),
            "camada": texto("CATEGORIES"), "url": texto("URL"), "fora": dias("EXDATE"), "recid": dias("RECURRENCE-ID"),
            "rrule": "" if "RECURRENCE-ID" in ev else texto("RRULE")}


def repete(itens, hoje):
    """Unfolds repeated events up to 30 days ahead. A rarer rule (such as "2nd Tuesday") shows only the first time."""
    trocados = {(i["uid"], d) for i in itens for d in i["recid"]}
    saida = []
    for i in itens:
        regra = dict(p.split("=", 1) for p in i["rrule"].split(";") if "=" in p)
        freq, passo = regra.get("FREQ"), max(1, int(regra.get("INTERVAL", 1)))
        rara = freq in ("MONTHLY", "YEARLY") and any(k in regra for k in ("BYDAY", "BYSETPOS"))
        if freq not in ("DAILY", "WEEKLY", "MONTHLY", "YEARLY") or rara:
            saida.append(i)
            continue
        fim = hoje + timedelta(days=30)
        if "UNTIL" in regra:
            fim = min(fim, ler_data(regra["UNTIL"], "")[0])
        semana = sorted({["MO", "TU", "WE", "TH", "FR", "SA", "SU"].index(d[-2:])
                         for d in regra.get("BYDAY", "").split(",") if d}) or [i["dia"].weekday()]
        conta, n = int(regra.get("COUNT", 10**6)), 0
        for k in range(20000):
            if freq == "DAILY":
                dias = [i["dia"] + timedelta(days=k * passo)]
            elif freq == "WEEKLY":
                base = i["dia"] - timedelta(days=i["dia"].weekday()) + timedelta(weeks=k * passo)
                dias = [base + timedelta(days=d) for d in semana]
            else:
                a, m = divmod(i["dia"].month - 1 + k * passo * (12 if freq == "YEARLY" else 1), 12)
                try:
                    dias = [i["dia"].replace(year=i["dia"].year + a, month=m + 1)]
                except ValueError:  # the 31st in a short month, 29 February
                    continue
            if dias[0] > fim or n >= conta:
                break
            for d in dias:
                if i["dia"] <= d <= fim and n < conta:
                    n += 1
                    if d not in i["fora"] and (i["uid"], d) not in trocados:
                        saida.append({**i, "dia": d, "ate": d + (i["ate"] - i["dia"])})
    return saida


def escolhe(itens, agora, maximo=6):
    """Next 7 days. Today, a timed event leaves half an hour after it starts."""
    hoje, saida = agora.date(), []
    for i in itens:
        if i["ate"] < hoje or i["dia"] > hoje + timedelta(days=6):
            continue
        if i["dia"] < hoje and i["leve"]:
            continue  # a month-long campaign is not an appointment
        dia, hora = max(i["dia"], hoje), i["hora"] or ""
        if hora and dia == hoje and datetime.combine(hoje, datetime.strptime(hora, "%H:%M").time()) < agora - timedelta(minutes=30):
            continue
        saida.append(((dia, i["leve"], not hora, hora), {
            "titulo": i["titulo"], "quando": quando(dia, hoje) + (f" {hora}" if hora else ""),
            "leve": i["leve"], "url": i["url"]}))
    return [d for _, d in sorted(saida, key=lambda s: s[0])[:maximo]]


class Dia:
    def __init__(self, todo, calendarios):
        self.arquivo = Path(todo["file"]) if todo.get("file") else None
        self.secao = todo.get("section", "Today")
        self.calendarios = calendarios
        self.itens, self.falhas = {}, []
        self._visto, self._lidas = None, []
        if calendarios:
            threading.Thread(target=self._vigia, daemon=True).start()

    def _vigia(self):
        while True:
            falhas = []
            for c in self.calendarios:
                try:
                    self.itens[c["name"]] = self._baixa(c)
                except Exception as e:  # keeps the last events read; the error's text could carry the secret address
                    falhas.append(tr("{0} calendar did not answer", c.get("name", "?")))
                    print("calendar:", c.get("name"), type(e).__name__, file=sys.stderr)
            self.falhas = falhas
            time.sleep(120 if falhas else 600)

    def _baixa(self, c):
        req = urllib.request.Request(os.environ[c["env"]].strip(), headers={"User-Agent": "desk-companion"})
        with urllib.request.urlopen(req, timeout=20) as r:
            itens = eventos(r.read().decode("utf-8"), date.today())
        prefixo = c.get("open_links")  # without it, the calendar's events are only shown
        return [{**i, "leve": i["camada"] in c.get("quiet", []),
                 "url": i["url"] if prefixo and prefixo.startswith("https://") and i["url"].startswith(prefixo) else ""}
                for i in itens]

    def estado(self):
        hoje = date.today()
        try:
            marca = self.arquivo and (self.arquivo.stat().st_mtime_ns, hoje)
            if marca != self._visto:
                self._lidas = le_pendencias(self.arquivo.read_text(encoding="utf-8"), hoje, self.secao)
                self._visto = marca
        except (OSError, UnicodeDecodeError):
            self._lidas, self._visto = [], None
        return {"pendencias": self._lidas if self.arquivo else None,
                "agenda": escolhe([i for l in list(self.itens.values()) for i in l], datetime.now()) if self.calendarios else None,
                "falhas": self.falhas}
