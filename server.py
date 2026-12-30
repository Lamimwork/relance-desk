"""Desk Companion: shows on the phone what Claude Code is doing and controls the media playing on Windows.

Settings, access key included, live in %LOCALAPPDATA%/DeskCompanion/config.json, outside this folder.
What is said in a conversation is never kept nor sent to the phone: only its title, folder, state and tool name.
"""
import asyncio
import ctypes
import hmac
import json
import os
import re
import secrets
import socket
import sys
import threading
import time
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlsplit

import segno

import day
import lang
import news
import youtube
from lang import tr
from winrt.windows.media.control import (
    GlobalSystemMediaTransportControlsSessionManager as Gerente,
    GlobalSystemMediaTransportControlsSessionPlaybackStatus as Status,
)
from winrt.windows.storage.streams import Buffer, InputStreamOptions

AQUI = Path(__file__).resolve().parent
DADOS = Path(os.environ["LOCALAPPDATA"]) / "DeskCompanion"
PADRAO = {"port": 8787, "lang": "en", "todo": {}, "calendars": [], "screensaver": {},
          "news": [], "side": {}, "alerts": ""}


def carrega_config():
    DADOS.mkdir(exist_ok=True)
    arq = DADOS / "config.json"
    cfg = dict(PADRAO)
    if arq.exists():
        cfg.update(json.loads(arq.read_text(encoding="utf-8-sig")))
    if "key" not in cfg:
        cfg["key"] = secrets.token_urlsafe(24)
        arq.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
    return cfg


CFG = carrega_config()
lang.LINGUA = CFG["lang"]
PROTETOR = Path(CFG["screensaver"].get("page") or "-")


# ---------- Claude Code ----------
ABERTAS = Path.home() / ".claude/sessions"


def pid_vivo(pid):
    k = ctypes.windll.kernel32
    h = k.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return False
    cod = ctypes.c_ulong()
    k.GetExitCodeProcess(h, ctypes.byref(cod))
    k.CloseHandle(h)
    return cod.value == 259  # STILL_ACTIVE


def sessoes_abertas():
    """Open conversations, from a record Claude Code keeps for itself (undocumented: if it changes, None)."""
    achou, saida = False, {}
    for arq in ABERTAS.glob("*.json"):
        try:
            d = json.loads(arq.read_text(encoding="utf-8"))
            sid, pid = d["sessionId"], int(d["pid"])
            situacao = d["status"]
        except (OSError, ValueError, KeyError, TypeError):
            continue
        achou = True
        if d.get("kind") != "interactive" or not pid_vivo(pid):
            continue
        quando = (d.get("statusUpdatedAt") or d.get("startedAt") or 0) / 1000
        if situacao == "busy":
            estado = "trabalhando"
        elif situacao == "idle":
            estado = "terminou" if d.get("promptedAt") else "aberta"
        else:
            estado = "precisa"
        nova = {"nome": d.get("name") or "", "projeto": Path(d.get("cwd") or "?").name,
                "estado": estado, "detalhe": "", "desde": quando}
        if sid not in saida or quando > saida[sid]["desde"]:
            saida[sid] = nova
    return saida if achou else None


class UltimaEntrada(ctypes.Structure):
    _fields_ = [("tam", ctypes.c_uint), ("quando", ctypes.c_uint)]


def aba_em_uso():
    """Name of the VS Code tab in front, or "" if it is another window or nobody has touched the computer."""
    u = ctypes.windll.user32
    e = UltimaEntrada(ctypes.sizeof(UltimaEntrada))
    u.GetLastInputInfo(ctypes.byref(e))
    if (ctypes.windll.kernel32.GetTickCount() - e.quando) & 0xFFFFFFFF > 120_000:
        return ""
    b = ctypes.create_unicode_buffer(512)
    u.GetWindowTextW(ctypes.c_void_p(u.GetForegroundWindow()), b, 512)
    return nome_da_aba(b.value)


def nome_da_aba(titulo):
    partes = titulo.rsplit(" - ", 2)  # "tab - folder - Visual Studio Code"
    return partes[0].lstrip("● ") if len(partes) == 3 and partes[2] == "Visual Studio Code" else ""


def mesma_aba(aba, nome):
    curta = aba.removesuffix("…").removesuffix("...")
    return bool(curta and nome) and (aba == nome or (curta != aba and nome.startswith(curta)))


def abre_no_vscode(curto):
    """Opens the conversation through the extension's own link; if it already has a tab, that tab comes up."""
    abertas = sessoes_abertas() or {}
    sid = next((k for k in abertas if k[:8] == curto), None)
    if not sid or not re.fullmatch(r"[0-9a-f-]{36}", sid):
        return False
    os.startfile(f"vscode://anthropic.claude-code/open?session={sid}")
    threading.Thread(target=traz_para_frente, args=(abertas[sid]["nome"],), daemon=True).start()
    return True


def abre_do_dia(tipo, n):
    """Opens an item the panel itself listed; the phone sends only its position, never an address."""
    e = DIA.estado()
    if tipo == "todo" and n in [p["linha"] for p in e["pendencias"] or []]:
        os.startfile("vscode://file/" + quote(DIA.arquivo.as_posix(), safe="/:") + f":{n}")
        threading.Thread(target=traz_para_frente, args=(DIA.arquivo.name,), daemon=True).start()
        return True
    if tipo == "event" and 0 <= n < len(e["agenda"] or []) and e["agenda"][n]["url"]:
        os.startfile(e["agenda"][n]["url"])
        return True
    return False


def traz_para_frente(nome):
    """Windows tends to just flash the taskbar; this brings the window that shows the tab to the front."""
    u = ctypes.windll.user32
    achada = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def olha(h, _):
        b = ctypes.create_unicode_buffer(512)
        u.GetWindowTextW(ctypes.c_void_p(h), b, 512)
        if u.IsWindowVisible(ctypes.c_void_p(h)) and mesma_aba(nome_da_aba(b.value), nome):
            achada.append(h)
        return True

    for _ in range(12):
        time.sleep(0.4)
        achada.clear()
        u.EnumWindows(olha, None)
        if achada:
            h = ctypes.c_void_p(achada[0])
            if u.IsIconic(h):
                u.ShowWindow(h, 9)  # SW_RESTORE
            # Windows only lets the front window change right after a key press; this one (0xE8) does nothing.
            u.keybd_event(0xE8, 0, 0, 0)
            u.keybd_event(0xE8, 0, 2, 0)
            u.SetForegroundWindow(h)
            return


def junta(aberta, aviso):
    """The record says what is open; the hook knows more about requests, errors and background work."""
    if not aviso:
        return aberta
    mais_novo = aviso["desde"] >= aberta["desde"]
    vale = {"precisa": mais_novo or aberta["estado"] == "trabalhando",
            "erro": mais_novo or aberta["estado"] != "trabalhando",
            "fundo": mais_novo or aberta["estado"] != "trabalhando"}.get(aviso["estado"], mais_novo)
    return {**aberta, **{c: aviso[c] for c in ("estado", "detalhe", "desde")}} if vale else aberta


class Sessoes:
    VALIDADE = 8 * 3600

    def __init__(self):
        self.trava = threading.Lock()
        self.s = {}
        self.vistas = {}  # last time each conversation was in front, on the computer

    def evento(self, d):
        sid, ev = d.get("session_id"), d.get("hook_event_name")
        if not sid or not ev:
            return
        with self.trava:
            if ev == "SessionEnd":
                self.s.pop(sid, None)
                return
            estado, detalhe = None, ""
            if ev == "UserPromptSubmit":
                estado = "trabalhando"
            elif ev == "PermissionRequest":
                estado, detalhe = "precisa", tr("permission: {0}", d.get("tool_name", ""))
            elif ev == "PreToolUse":  # only AskUserQuestion and ExitPlanMode, by the matcher
                estado = "precisa"
                detalhe = tr("plan to approve") if d.get("tool_name") == "ExitPlanMode" else tr("question for you")
            elif ev == "Notification" and d.get("notification_type") in (
                "permission_prompt", "elicitation_dialog", "elicitation_url_dialog", "agent_needs_input"):
                estado, detalhe = "precisa", tr("waiting for you")
            elif ev == "Stop":
                if d.get("background_tasks"):
                    estado, detalhe = "fundo", tr("background task")
                else:
                    estado = "terminou"
            elif ev == "StopFailure":
                estado, detalhe = "erro", str(d.get("error", ""))
            elif ev == "Interrupt":
                estado, detalhe = "terminou", tr("interrupted")
            if not estado:
                return
            ant = self.s.get(sid, {})
            # The generic notice comes seconds after the request: keep the more useful detail.
            if ev == "Notification" and ant.get("estado") == "precisa":
                return
            self.s[sid] = {
                "estado": estado, "detalhe": detalhe, "desde": time.time(), "base": None,
                "projeto": ant.get("projeto") or Path(d.get("cwd") or "?").name,
                "arquivo": d.get("transcript_path") or ant.get("arquivo"),
            }

    def lista(self):
        agora = time.time()
        with self.trava:
            for sid in [k for k, v in self.s.items() if agora - v["desde"] > self.VALIDADE]:
                del self.s[sid]
            for v in self.s.values():
                # An answered request has no event of its own; the conversation being written again is the sign.
                if v["estado"] == "precisa" and agora - v["desde"] > 3 and v["arquivo"]:
                    try:
                        m = os.stat(v["arquivo"]).st_mtime
                    except OSError:
                        continue
                    if v["base"] is None:
                        v["base"] = m
                    elif m > v["base"]:
                        v.update(estado="trabalhando", detalhe="", desde=agora, base=None)
            abertas = sessoes_abertas()
            if abertas is None:
                todas = self.s
            else:
                todas = {k: junta(v, self.s.get(k)) for k, v in abertas.items()}
            aba = aba_em_uso()
            for k, v in todas.items():
                if mesma_aba(aba, v.get("nome", "")):
                    self.vistas[k] = agora
            return [
                {"id": k[:8], "vista": self.vistas.get(k, 0) >= v["desde"], "nome": v.get("nome", ""),
                 "projeto": v["projeto"], "estado": v["estado"], "detalhe": v["detalhe"], "ha": max(0, int(agora - v["desde"]))}
                for k, v in sorted(todas.items(), key=lambda i: -i[1]["desde"])
            ]


SESSOES = Sessoes()


# ---------- Windows media ----------
class Midia:
    def __init__(self):
        self.estado = None
        self.capa = b""
        self.chave_capa = None
        self.loop = asyncio.new_event_loop()
        threading.Thread(target=self._roda, daemon=True).start()

    def _roda(self):
        asyncio.set_event_loop(self.loop)
        self.loop.run_until_complete(self._vigia())

    async def _vigia(self):
        self.gerente = await Gerente.request_async()
        while True:
            try:
                await self._le()
            except Exception as e:
                print("media:", e, file=sys.stderr)
            await asyncio.sleep(0.8)

    def _sessao(self):
        todas = list(self.gerente.get_sessions())
        tocando = [s for s in todas if s.get_playback_info().playback_status == Status.PLAYING]
        return (tocando or [self.gerente.get_current_session()])[0]

    async def _le(self):
        s = self._sessao()
        if not s:
            self.estado = None
            return
        p = await s.try_get_media_properties_async()
        info, t = s.get_playback_info(), s.get_timeline_properties()
        tocando = info.playback_status == Status.PLAYING
        pos, dur = t.position.total_seconds(), t.end_time.total_seconds()
        if tocando and t.last_updated_time.year > 2000:
            pos += max(0, time.time() - t.last_updated_time.timestamp())
        chave = (p.title, p.artist, s.source_app_user_model_id)
        if chave != self.chave_capa or not self.capa:
            self.capa = await self._le_capa(p.thumbnail)
            self.chave_capa = chave
        c = info.controls
        self.estado = {
            "titulo": p.title, "artista": p.artist, "tocando": tocando,
            "pos": min(pos, dur) if dur else 0, "dur": dur,
            "capa": f"{abs(hash(chave))}-{len(self.capa)}" if self.capa else None,
            "lida": time.time(), "video": "spotify" not in s.source_app_user_model_id.lower(),
            "anterior": c.is_previous_enabled, "proxima": c.is_next_enabled,
        }

    async def _le_capa(self, ref):
        if not ref:
            return b""
        try:
            f = await ref.open_read_async()
            b = Buffer(f.size)
            await f.read_async(b, f.size, InputStreamOptions.READ_AHEAD)
            return bytes(b)
        except Exception:
            return b""

    def agora(self):
        """The state, with the position brought up to this instant."""
        e = self.estado
        if e and e["tocando"] and e["dur"]:
            e = {**e, "pos": min(e["pos"] + time.time() - e["lida"], e["dur"])}
        return e

    def comando(self, nome):
        teclas = {"mais": 0xAF, "menos": 0xAE}
        if nome in teclas:
            ctypes.windll.user32.keybd_event(teclas[nome], 0, 0, 0)
            ctypes.windll.user32.keybd_event(teclas[nome], 0, 2, 0)
            return True

        async def faz():
            s = self._sessao()
            if not s:
                return False
            ok = await {"alterna": s.try_toggle_play_pause_async, "proxima": s.try_skip_next_async,
                        "anterior": s.try_skip_previous_async}[nome]()
            await asyncio.sleep(0.15)
            await self._le()
            return ok

        return asyncio.run_coroutine_threadsafe(faz(), self.loop).result(5)


MIDIA = Midia()
DIA = day.Dia(CFG["todo"], CFG["calendars"])
NOTICIAS = news.Noticias(CFG["news"])
LADO = {"mostra": CFG["side"].get("show", ["news", "day"]), "troca": CFG["side"].get("rotate", 20)}
COMANDOS = {"alterna", "proxima", "anterior", "mais", "menos"}


# ---------- page as screensaver ----------
# The panorama of github.com/Lamimwork/relance was drawn for a computer screen. These replacements fit it
# to a phone, only in the copy served; the file does not change. On any other page none of them applies.
AJUSTES = [
    # smaller names in the overview
    ("(P.ativo ? 1.15 : 1)", "(P.ativo ? (cam.dist < distBase*.6 ? 1.05 : .9) : 1)"),
    # wider orbits, with the bodies the same size
    ("{a:252,", "{a:285,"), ("{a:306,", "{a:350,"), ("{a:362,", "{a:416,"),
    ("R_EQUIPE = 120", "R_EQUIPE = 142"),
    ("distBase = RAIO_MUNDO * 3.35", "distBase = RAIO_MUNDO * 3.35 / (W > H ? 1.1 : 1.02)"),
    # on its side the screen is wide and short: in the overview the system spreads sideways
    ("pr.sx = ox + x1*pr.f;",
     "pr.sx = ox + x1*pr.f*(W > H*1.5 ? 1 + .3*limita((c.dist/distBase - .4)/.5, 0, 1) : 1);"),
]


MONTADA = {"versao": None, "texto": ""}  # the last page the command printed
MONTA = threading.Lock()


def versao_protetor():
    """Changes when the page or a watched file changes, and when the day turns."""
    v = [time.strftime("%Y-%m-%d")]
    for arq in [PROTETOR, *CFG["screensaver"].get("watch", [])]:
        try:
            v.append(str(os.stat(arq).st_mtime_ns))
        except OSError:  # being replaced, or gone
            v.append("-")
    return " ".join(v)


def texto_protetor():
    comando = CFG["screensaver"].get("command")
    if comando:
        with MONTA:
            v = versao_protetor()
            if v != MONTADA["versao"]:
                try:
                    texto = news.saida(comando)
                    if not texto.strip():
                        raise ValueError("printed nothing")
                    MONTADA.update(versao=v, texto=texto)
                except Exception as e:  # without the command, the page as it is in the file
                    print("screensaver:", type(e).__name__, file=sys.stderr)
                    return PROTETOR.read_text(encoding="utf-8")
            return MONTADA["texto"]
    return PROTETOR.read_text(encoding="utf-8")


def pagina_protetor():
    t = texto_protetor()
    if "PANORAMA_PROTETOR" not in t:
        return t
    for de, para in AJUSTES:
        if t.count(de) != 1:
            print("screensaver: adjustment did not fit:", de, file=sys.stderr)
            continue
        t = t.replace(de, para)
    return t


# ---------- YouTube video ----------
VIDEOS = {}  # (title, channel, length) -> id; the search happens only when you ask for the video


def video_atual():
    e = MIDIA.estado
    if not e or not e["titulo"]:
        return None
    chave = (e["titulo"], e["artista"], round(e["dur"]))
    if chave not in VIDEOS:
        achado = youtube.busca(*chave)
        if not achado:
            return None  # an odd page also gives None: search again next time
        VIDEOS[chave] = achado
    return VIDEOS[chave]


def ip_local():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("192.0.2.1", 9))  # UDP: picks the interface, sends nothing
            return s.getsockname()[0]
        except OSError:
            return "127.0.0.1"


# ---------- HTTP ----------
class Pedido(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 30

    def log_message(self, *a):
        pass

    def responde(self, corpo=b"", tipo="application/json", codigo=200, **cab):
        if isinstance(corpo, (dict, list)):
            corpo = json.dumps(corpo, ensure_ascii=False).encode()
        elif isinstance(corpo, str):
            corpo = corpo.encode()
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(corpo)))
        self.send_header("Cache-Control", "no-store")
        # The YouTube player refuses a page with no origin; "origin" does not reveal the key in the address.
        self.send_header("Referrer-Policy", "origin")
        for k, v in cab.items():
            self.send_header(k.replace("_", "-"), v)
        self.end_headers()
        self.wfile.write(corpo)

    def do_proprio_pc(self):
        host = (self.headers.get("Host") or "").rsplit(":", 1)[0]
        return self.client_address[0] == "127.0.0.1" and host in ("127.0.0.1", "localhost")

    def autorizado(self):
        c = SimpleCookie(self.headers.get("Cookie", "")).get("dc")
        return bool(c) and hmac.compare_digest(c.value.encode(), CFG["key"].encode())

    def do_GET(self):
        u = urlsplit(self.path)
        if u.path == "/connect" and self.do_proprio_pc():
            url = f"http://{ip_local()}:{CFG['port']}/?k={CFG['key']}"
            qr = segno.make(url).svg_inline(scale=7, border=3, light="#fff")
            return self.responde(
                f"<!doctype html><meta charset=utf-8><title>{tr('Connect the phone')}</title>"
                "<body style='font:18px system-ui;background:#111;color:#eee;text-align:center;padding:5vh'>"
                f"<h1>{tr('Connect the phone')}</h1><p>{tr('Phone on the same Wi-Fi. Point the camera:')}</p>{qr}"
                f"<p style='user-select:all;font-size:14px'>{url}</p>"
                f"<p>{tr('This address gives access to the panel: do not share it.')}</p>", "text/html; charset=utf-8")
        k = parse_qs(u.query).get("k", [""])[0]
        if u.path == "/" and k and hmac.compare_digest(k.encode(), CFG["key"].encode()):
            # Served with no redirect: the address with the key becomes the start page of a kiosk app.
            return self.pagina(Set_Cookie=f"dc={k}; Path=/; Max-Age=31536000; HttpOnly; SameSite=Strict")
        if not self.autorizado():
            return self.responde(tr("Open /connect on the computer and scan the QR code."), "text/plain; charset=utf-8", 403)
        if u.path == "/":
            return self.pagina()
        if u.path == "/state":
            return self.responde({"claude": SESSOES.lista(), "midia": MIDIA.agora(), "dia": DIA.estado(),
                                  "noticias": NOTICIAS.estado(), "lado": LADO,
                                  "avisos": news.avisos(CFG["alerts"]) if CFG["alerts"] else [],
                                  "pagina": PROTETOR.is_file() and (CFG["screensaver"].get("name") or PROTETOR.stem),
                                  "protetor": versao_protetor(),
                                  "versao": (AQUI / "web/index.html").stat().st_mtime_ns // 10**6})
        if u.path == "/cover" and MIDIA.capa:
            tipo = "image/png" if MIDIA.capa[:4] == b"\x89PNG" else "image/jpeg"
            return self.responde(MIDIA.capa, tipo)
        if u.path == "/screensaver" and PROTETOR.is_file():
            return self.responde(pagina_protetor(), "text/html; charset=utf-8")
        self.responde(codigo=404)

    def pagina(self, **cab):
        t = (AQUI / "web/index.html").read_text(encoding="utf-8")
        if lang.LINGUA == "pt":
            t = t.replace('<html lang="en">', '<html lang="pt-BR">', 1)
        self.responde(t, "text/html; charset=utf-8", **cab)

    def do_POST(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = -1
        # This header keeps any site open in the browser from operating the panel.
        if not 0 <= n <= 20_000_000 or self.headers.get("X-Companion") != "1":
            self.close_connection = True
            return self.responde(codigo=400)
        if self.path == "/hook" and self.do_proprio_pc():
            corpo = self.rfile.read(n)
            try:
                SESSOES.evento(json.loads(corpo))
            except (ValueError, AttributeError):
                return self.responde(codigo=400)
            return self.responde({})
        nome = self.path.removeprefix("/media/")
        if self.autorizado() and nome in COMANDOS and n == 0:
            try:
                return self.responde({"ok": bool(MIDIA.comando(nome))})
            except Exception as e:
                print("command:", e, file=sys.stderr)
                return self.responde({"ok": False})
        if self.autorizado() and self.path == "/video" and n == 0:
            try:
                return self.responde({"id": video_atual()})
            except Exception as e:
                print("video:", e, file=sys.stderr)
                return self.responde({"id": None})
        m = re.fullmatch(r"/day/(event|todo)/(\d{1,5})", self.path)
        if m and self.autorizado() and n == 0:
            try:
                return self.responde({"ok": abre_do_dia(m[1], int(m[2]))})
            except OSError as e:
                print("day:", e, file=sys.stderr)
                return self.responde({"ok": False})
        if self.autorizado() and self.path.startswith("/news/") and n == 0:
            # The phone sends only the item's id; the address is the one the server read.
            url = NOTICIAS.url(self.path.removeprefix("/news/"))
            try:
                if url:
                    os.startfile(url)
                return self.responde({"ok": bool(url)})
            except OSError as e:
                print("news:", e, file=sys.stderr)
                return self.responde({"ok": False})
        if self.autorizado() and self.path.startswith("/open/") and n == 0:
            try:
                return self.responde({"ok": abre_no_vscode(self.path.removeprefix("/open/"))})
            except OSError as e:
                print("open:", e, file=sys.stderr)
                return self.responde({"ok": False})
        self.close_connection = True
        self.responde(codigo=403)


class Servidor(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False  # on Windows, True would let two copies share the port

    def handle_error(self, request, client_address):
        # A phone that leaves the network or closes the page drops the connection: not an error.
        if not isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):
            super().handle_error(request, client_address)


if __name__ == "__main__":
    if sys.stderr is None:  # pythonw has no console
        sys.stdout = sys.stderr = open(DADOS / "server.log", "w", encoding="utf-8", buffering=1)
    try:
        srv = Servidor(("0.0.0.0", CFG["port"]), Pedido)
    except OSError as e:
        sys.exit(f"Port {CFG['port']} is taken (already running?): {e}")
    print(f"Running. To connect the phone: http://127.0.0.1:{CFG['port']}/connect")
    srv.serve_forever()
