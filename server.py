"""Servidor do app do celular: serve o PWA e conversa com ele por WebSocket.

O celular vira mais um "canal" do Jarvis: manda áudio (PCM 16 kHz) ou texto, recebe o estado,
as legendas e a voz (mp3). Cérebro, memória e conversa são os mesmos do PC."""
import asyncio
import json
import secrets
import threading
import time
from pathlib import Path

import numpy as np
from aiohttp import WSMsgType, web

import config

APP_DIR = config.ROOT / "app"
STATE = config.DATA / "app.json"
VAPID_KEY = config.DATA / "vapid_private.pem"


def _load_state():
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save_state(st):
    STATE.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")


def app_token():
    """Chave do app (fica no link de pareamento e no celular)."""
    st = _load_state()
    if not st.get("token"):
        st["token"] = secrets.token_urlsafe(18)
        _save_state(st)
    return st["token"]


def vapid_public_key():
    """Chave pública das notificações push (gera o par na primeira vez)."""
    import base64

    from cryptography.hazmat.primitives import serialization
    from py_vapid import Vapid01
    if not VAPID_KEY.exists():
        v = Vapid01()
        v.generate_keys()
        v.save_key(str(VAPID_KEY))
    v = Vapid01.from_file(str(VAPID_KEY))
    raw = v.public_key.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def tailscale_host():
    """Nome HTTPS do PC na rede Tailscale (ex.: meu-pc.tail1234.ts.net), se estiver instalado."""
    import shutil
    import subprocess
    exe = shutil.which("tailscale") or r"C:\Program Files\Tailscale\tailscale.exe"
    if not Path(exe).exists():
        return None
    try:
        out = subprocess.run([exe, "status", "--json"], capture_output=True, text=True, timeout=8,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
        name = json.loads(out)["Self"]["DNSName"].rstrip(".")
        return name or None
    except Exception:
        return None


def pairing_url(port, token):
    host = tailscale_host()
    if host:
        return f"https://{host}/?k={token}"
    return f"http://localhost:{port}/?k={token}"


def _toma_foco(u, h):
    """Põe a janela em primeiro plano. O Windows só deixa quem recebeu a última entrada: um evento de mouse vazio
    (não move nem clica) dá esse direito ao Jarvis."""
    import ctypes
    u.mouse_event(1, 0, 0, 0, 0)
    return bool(u.SetForegroundWindow(ctypes.c_void_p(h)))


def seelen_key():
    """Chave própria do widget do Seelen: só vale para ver o estado e os botões dele."""
    st = _load_state()
    if not st.get("seelen"):
        st["seelen"] = secrets.token_urlsafe(24)
        _save_state(st)
    return st["seelen"]


class PhoneSession:
    """Um celular conectado. Implementa a mesma interface da HUD (estado, legendas, nível)
    e a de saída de voz (play/stop)."""

    def __init__(self, server, ws, loop):
        from jarvis import Channel
        from ears import Ears
        self.server, self.ws, self.loop = server, ws, loop
        j = server.j
        self.ears = Ears(log=j.log, kws=lambda a: j._kws(a, self.ch), mic=False, silence_end=config.SILENCE_END_PHONE_S)
        self.ch = Channel("celular", j, ears=self.ears, sink=self, send=self.send)
        self._last_level = 0.0

    # ---- envio (thread-safe) ----
    def send(self, obj):
        if self.ws.closed:
            return
        asyncio.run_coroutine_threadsafe(self._send_json(obj), self.loop)

    async def _send_json(self, obj):
        try:
            await self.ws.send_str(json.dumps(obj, ensure_ascii=False))
        except Exception:
            pass

    async def _send_audio(self, meta, mp3):
        try:
            await self.ws.send_str(json.dumps(meta, ensure_ascii=False))
            await self.ws.send_bytes(mp3)
        except Exception:
            pass

    # ---- interface da HUD ----
    def set_state(self, s):
        self.send({"type": "state", "state": s})

    def add(self, who, text):
        self.send({"type": "add", "who": who, "text": text})

    def append(self, text):
        self.send({"type": "append", "text": text})

    def set_level(self, v):
        now = time.time()
        if now - self._last_level > 0.06 or v == 0:
            self._last_level = now
            self.send({"type": "level", "v": round(float(v), 3)})

    # ---- saída de voz ----
    def play(self, mp3, text):
        if not self.ws.closed and mp3:
            asyncio.run_coroutine_threadsafe(self._send_audio({"type": "audio", "text": text}, mp3), self.loop)

    def stop(self):
        self.send({"type": "stop_audio"})


class PanelUI:
    """Interface de HUD para o painel de tela cheia (só exibe)."""

    def __init__(self, ws, loop):
        self.ws, self.loop = ws, loop
        self._last = 0.0

    def send(self, obj):
        if not self.ws.closed:
            asyncio.run_coroutine_threadsafe(self.ws.send_str(json.dumps(obj, ensure_ascii=False)), self.loop)

    def set_state(self, s):
        self.send({"type": "state", "state": s})

    def add(self, who, text):
        self.send({"type": "add", "who": who, "text": text})

    def append(self, text):
        self.send({"type": "append", "text": text})

    def sleep_fx(self):
        self.send({"type": "sleep"})

    def set_level(self, v):
        now = time.time()
        if now - self._last > 0.05 or v == 0:
            self._last = now
            self.send({"type": "level", "v": round(float(v), 3)})


class SeelenUI(PanelUI):
    """Widget do Jarvis na área de trabalho do Seelen: mostra o estado e tem poucos botões."""
    ACOES = {"talk", "stop", "sleep", "wake", "briefing", "area", "teclado", "som", "midia", "agentes", "sys"} | __import__("ilha").ACOES

    def set_modo(self, nome, cor):
        self.send({"type": "modo", "nome": nome, "cor": cor})

    sleep_fx = None  # não é painel: a animação de dormir do painel não se aplica


class Server:
    def __init__(self, jarvis, host="127.0.0.1", port=None):
        self.j = jarvis
        self.host = host
        self.port = port or config.APP_PORT
        self.sessions = set()
        self.loop = None
        self.ready = threading.Event()
        self.token = app_token()
        self.seelen_key = seelen_key()
        self.falas = []
        self.na_area = False
        self.coberto = None  # área de trabalho escondida atrás de janela maximizada
        self.midia = None  # o que toca no PC (contado pela ilha)

    # ---- ciclo de vida ----
    def start(self):
        threading.Thread(target=self._run, daemon=True).start()
        self.ready.wait(15)
        self.j.notify = self.notify
        try:
            url = pairing_url(self.port, self.token)
            (config.ROOT / "LINK-DO-CELULAR.txt").write_text(
                "Abra este link no celular (Chrome no Android, Safari no iPhone) e depois\n"
                "'Adicionar à tela inicial':\n\n" + url + "\n\nNão compartilhe: quem tiver o link fala com o seu Jarvis.\n",
                encoding="utf-8")
            self.j.log(f"[app] link do celular: {url.split('?')[0]}")
        except Exception as e:
            self.j.log(f"[app] link: {e}")

    def _run(self):
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)
        @web.middleware
        async def no_stale(request, handler):
            """Navegador sempre confere se há versão nova dos arquivos (evita interface antiga em cache)."""
            resp = await handler(request)
            if request.method == "GET" and not request.path.startswith("/api") and request.path != "/ws":
                resp.headers["Cache-Control"] = "no-cache"
            return resp

        app = web.Application(client_max_size=8 * 1024 * 1024, middlewares=[no_stale])
        app.router.add_get("/ws", self.ws_handler)
        app.router.add_get("/api/info", self.info)
        app.router.add_get("/api/atalho", self.api_atalho)
        app.router.add_post("/api/atalho", self.api_atalho)
        app.router.add_post("/api/push", self.push_subscribe)
        app.router.add_get("/api/dash", self.api_dash)
        app.router.add_get("/api/weather", self.api_weather)
        app.router.add_get("/api/news", self.api_news)
        app.router.add_post("/api/action", self.api_action)
        app.router.add_get("/api/seelen", self.api_seelen)
        app.router.add_get("/seelen/ws", self.seelen_ws)
        app.router.add_get("/", self.index)
        app.router.add_get("/manifest.webmanifest", self.manifest)
        app.router.add_static("/", APP_DIR, show_index=False)
        runner = web.AppRunner(app)
        self.loop.run_until_complete(runner.setup())
        site = web.TCPSite(runner, self.host, self.port)
        try:
            self.loop.run_until_complete(site.start())
            self.j.log(f"[app] servidor em http://{self.host}:{self.port}")
        except OSError as e:
            self.j.log(f"[app] não consegui abrir a porta {self.port}: {e}")
        self.ready.set()
        self.loop.run_forever()

    def _auth(self, request):
        k = request.query.get("k", "") or request.headers.get("X-Jarvis-Key", "")
        return secrets.compare_digest(k.strip().encode(), self.token.encode())

    # ---- HTTP ----
    async def index(self, request):
        html = (APP_DIR / "index.html").read_text(encoding="utf-8")
        if self._auth(request):
            # o manifesto já sai com a chave: o ícone da tela inicial abre pareado (iPhone/Chrome/Safari)
            html = html.replace('href="manifest.webmanifest"', f'href="manifest.webmanifest?k={self.token}"')
        return web.Response(text=html, content_type="text/html", headers={"Cache-Control": "no-store"})

    async def manifest(self, request):
        """Manifesto com a chave no start_url: o ícone da tela inicial já abre pareado."""
        m = json.loads((APP_DIR / "manifest.webmanifest").read_text(encoding="utf-8"))
        if self._auth(request):
            m["start_url"] = f"./?k={self.token}&listen=1"
            for sc in m.get("shortcuts", []):
                sc["url"] = f"./?k={self.token}&listen=1"
        return web.json_response(m, content_type="application/manifest+json", headers={"Cache-Control": "no-cache"})

    async def info(self, request):
        if not self._auth(request):
            return web.json_response({"ok": False}, status=401)
        try:
            pub = vapid_public_key()
        except Exception as e:
            self.j.log(f"[app] push indisponível: {e}")
            pub = None
        return web.json_response({"ok": True, "vapid": pub, "user": config.USER_NAME})

    async def api_atalho(self, request):
        """App Atalhos do iPhone: GET devolve o menu, POST faz o que foi escolhido (ou dito)."""
        if not self._auth(request):
            k = request.query.get("k", "") or request.headers.get("X-Jarvis-Key", "")  # só o tamanho vai para o log
            self.j.log(f"[atalho] chave recusada ({'veio vazia' if not k.strip() else f'{len(k.strip())} letras, o certo são {len(self.token)}'})")
            return web.Response(status=401, text="O atalho está sem a chave. No app do Jarvis, abra Botão flutuante, toque em Copiar endereço e cole de novo." if not k.strip()
                                else "A chave do atalho está errada. No app do Jarvis, abra Botão flutuante, toque em Copiar endereço e cole de novo.")
        import atalho
        if request.method == "GET":
            return web.json_response(atalho.menu(self.j))
        try:
            o = (await request.json()).get("o")
        except (ValueError, AttributeError):
            o = None
        if not isinstance(o, str):
            return web.Response(status=400, text="Faltou o campo o.")
        return web.Response(text=await self._blocking(atalho.escolhe, self.j, o))

    async def push_subscribe(self, request):
        if not self._auth(request):
            return web.json_response({"ok": False}, status=401)
        sub = await request.json()
        st = _load_state()
        subs = [x for x in st.get("push", []) if x.get("endpoint") != sub.get("endpoint")]
        subs.append(sub)
        st["push"] = subs[-5:]
        _save_state(st)
        self.j.log("[app] notificações ativadas no celular")
        return web.json_response({"ok": True})

    # ---- painel ----
    async def _blocking(self, fn, *a):
        return await asyncio.get_running_loop().run_in_executor(None, fn, *a)

    async def api_dash(self, request):
        if not self._auth(request):
            return web.json_response({"ok": False}, status=401)
        import dash
        return web.json_response(await self._blocking(dash.snapshot, self.j))

    async def api_weather(self, request):
        if not self._auth(request):
            return web.json_response({"ok": False}, status=401)
        import dash
        return web.json_response(await self._blocking(dash.weather_full) or {})

    async def api_news(self, request):
        if not self._auth(request):
            return web.json_response({"ok": False}, status=401)
        import dash
        return web.json_response(await self._blocking(dash.news))

    async def api_action(self, request):
        if not self._auth(request):
            return web.json_response({"ok": False}, status=401)
        data = await request.json()
        await self._blocking(self.j.panel_action, data.get("action"), data.get("arg"))
        return web.json_response({"ok": True})

    # ---- Seelen ----
    def _auth_seelen(self, request):
        """Só deste PC, só de dentro do Seelen e só com a chave do widget."""
        return (request.remote in ("127.0.0.1", "::1") and request.headers.get("Origin") in ("http://tauri.localhost", "file://")
                and not any(h.lower().startswith(("x-forwarded", "tailscale")) for h in request.headers)
                and secrets.compare_digest(request.query.get("s", ""), self.seelen_key))

    async def api_seelen(self, request):
        if not self._auth_seelen(request):
            return web.Response(status=401)
        import modos
        estado = "dormindo" if self.j.sleeping else getattr(self.j, "estado", "idle")
        return web.json_response({"estado": estado, "cor": modos.cor()},
                                 headers={"Access-Control-Allow-Origin": "http://tauri.localhost", "Cache-Control": "no-store"})

    async def seelen_ws(self, request):
        if not self._auth_seelen(request):
            return web.Response(status=401)
        import modos
        ws = web.WebSocketResponse(heartbeat=20, max_msg_size=16384)
        await ws.prepare(request)
        ui = SeelenUI(ws, asyncio.get_running_loop())
        self.j.remote_uis.append(ui)
        ui.send({"type": "hello", "state": "dormindo" if self.j.sleeping else getattr(self.j, "estado", "idle"),
                 "modo": modos.modos()[modos.atual["id"]]["nome"], "cor": modos.cor()})
        if getattr(self.j, "leve", False):
            ui.send({"type": "leve", "v": True})
        self.j.log("[seelen] widget conectado")
        papel = ui.papel = request.query.get("w")
        fundo = asyncio.ensure_future(self._ilha(ws, ui) if papel == "ilha" else self._escritorio_no_fundo(ws) if papel == "escritorio" else self._mini_no_fundo(ws, ui) if papel == "mini" else self._nucleo_no_fundo(ws))
        if papel == "ilha":  # a ilha faz o papel da mini HUD
            await self._blocking(self.j.panel_connected, 1)
        try:
            async for msg in ws:
                if msg.type != WSMsgType.TEXT:
                    continue
                try:
                    d = json.loads(msg.data)
                    acao, arg = d.get("action"), d.get("arg")
                except (ValueError, AttributeError):
                    continue
                if acao in SeelenUI.ACOES and not (acao == "talk" and self.j.sleeping):
                    threading.Thread(target=self.seelen_acao, args=(acao, arg, ui), daemon=True).start()
        finally:
            if ui in self.j.remote_uis:
                self.j.remote_uis.remove(ui)
            fundo.cancel()
            import som
            som.medidor(self.j.log).desliga(ui)
            if papel == "ilha":
                import midia
                midia.ponte(self.j.log).sai(ui)
                await self._blocking(self.j.panel_connected, -1)
            self.j.log("[seelen] widget desconectado")
        return ws

    async def _mini_no_fundo(self, ws, ui):
        try:
            await self._mini_vigia(ws, ui)
        except asyncio.CancelledError:
            raise
        except Exception:
            import traceback
            self.j.log("[escritório] vigia do mouse caiu: " + traceback.format_exc()[-400:])

    async def _mini_vigia(self, ws, ui):
        """Ilha do escritório: sempre por cima, sem roubar o foco, e avisa quando o mouse passa por cima
        (a janela deixa o clique passar, então quem vê o mouse é o servidor, igual à ilha do Jarvis)."""
        import ctypes
        from ctypes import wintypes
        u = ctypes.windll.user32
        u.FindWindowW.restype = ctypes.c_void_p
        try:
            u.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))
        except (AttributeError, OSError):
            pass
        dentro, prox, p, r = None, 0.0, wintypes.POINT(), wintypes.RECT()
        while not ws.closed:
            h = u.FindWindowW(None, "Jarvis Escritório Mini")
            if h:
                h = ctypes.c_void_p(h)
                if time.time() > prox:
                    prox = time.time() + 1
                    ex = u.GetWindowLongW(h, -20)
                    if not ex & 0x08000000:
                        u.SetWindowLongW(h, -20, ex | 0x08000000 | 0x80)  # WS_EX_NOACTIVATE + fora do Alt+Tab
                    if not getattr(self.j, "leve", False):  # no CS ela some e não briga pelo topo
                        u.SetWindowPos(h, ctypes.c_void_p(-1), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010 | 0x0200)
                u.GetCursorPos(ctypes.byref(p))
                u.GetWindowRect(h, ctypes.byref(r))
                esc = (r.right - r.left) / 620 or 1
                w, alt = getattr(ui, "area", (150, 40)) if ui else (150, 40)
                cy = (r.top + r.bottom) / 2
                novo = (not getattr(self.j, "leve", False) and r.right - (w + 6) * esc <= p.x <= r.right + 2
                        and cy - (alt / 2 + 6) * esc <= p.y <= cy + (alt / 2 + 6) * esc)
                if novo != dentro and ui:
                    dentro = novo
                    ui.send({"type": "mouse", "v": novo})
            await asyncio.sleep(0.06)

    async def _escritorio_no_fundo(self, ws):
        """Mantém o escritório dentro do fundo do Windows (abaixo dos ícones), inclusive no "Mostrar área de trabalho"."""
        import fundo
        await asyncio.sleep(3)
        while not ws.closed:
            try:
                fundo.ancora()
            except Exception as e:
                self.j.log(f"[escritório] {str(e)[:90]}")
            await asyncio.sleep(4)

    async def _nucleo_no_fundo(self, ws):
        """Mantém a esfera atrás das janelas e sem roubar o foco (o Seelen a deixa solta na pilha)."""
        import ctypes
        u = ctypes.windll.user32
        u.FindWindowW.restype = u.GetWindow.restype = ctypes.c_void_p
        await asyncio.sleep(6)
        try:  # o Seelen às vezes perde os itens da barra: devolve a barra guardada
            import os
            barra = Path(os.environ["APPDATA"]) / "com.seelen.seelen-ui" / "data" / "seelen-fancy-toolbar" / "state.yml"
            if "@seelen/tb-" not in barra.read_text(encoding="utf-8"):
                barra.write_text((config.ROOT / "seelen" / "barra-padrao.yml").read_text(encoding="utf-8"), encoding="utf-8")
                self.j.log("[seelen] barra restaurada")
        except OSError:
            pass
        while not ws.closed:
            h = u.FindWindowW(None, "Jarvis Núcleo")
            if h:
                h = ctypes.c_void_p(h)
                ex = u.GetWindowLongW(h, -20)
                if not ex & 0x08000000:
                    u.SetWindowLongW(h, -20, ex | 0x08000000)  # WS_EX_NOACTIVATE
                u.SetWindowPos(h, ctypes.c_void_p(1), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010 | 0x0200)
            await asyncio.sleep(1.5)

    async def _ilha(self, ws, ui):
        """Some com a ilha em jogos e vídeos de tela cheia e não deixa ela roubar o foco."""
        import ctypes
        from ctypes import wintypes
        u = ctypes.windll.user32
        u.FindWindowW.restype = u.GetForegroundWindow.restype = ctypes.c_void_p
        try:  # medidas reais da tela (com zoom de 125%/150% o Windows mentiria e a ilha sairia do topo)
            u.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))
        except (AttributeError, OSError):
            pass
        antes, dentro, prox, olho, topo = None, None, 0, (9, 9), 0
        tec_antes, voltar = False, None
        p = wintypes.POINT()
        while not ws.closed:
            h = u.FindWindowW(None, "Jarvis Ilha")
            if h:
                # a janela é fixa e maior que a ilha: fora dela o clique passa para o que está embaixo
                hw = ctypes.c_void_p(h)
                u.GetCursorPos(ctypes.byref(p))
                r = wintypes.RECT()
                u.GetWindowRect(hw, ctypes.byref(r))
                if r.top != 0:  # o Seelen empurra a janela para baixo da barra: volta para o topo
                    u.SetWindowPos(hw, None, r.left, 0, 0, 0, 0x0001 | 0x0004 | 0x0010)
                w, alt = getattr(ui, "area", (236, 36))
                esc = (r.right - r.left) / 860 or 1
                novo = not antes and abs(p.x - (r.left + r.right) / 2) < (w / 2 + 3) * esc and r.top <= p.y < r.top + (alt + 3) * esc
                # para onde a esfera olha: só a direção do mouse, quando ele está perto
                dx, dy = (p.x - (r.left + r.right) / 2) / 520, (p.y - 20) / 420
                novo_olho = (round(max(-1, min(1, dx)), 2), round(max(-1, min(1, dy)), 2)) if abs(dx) < 1.4 and dy < 1.2 else (0, 0)
                if abs(novo_olho[0] - olho[0]) + abs(novo_olho[1] - olho[1]) > 0.04 and not antes:
                    olho = novo_olho
                    ui.send({"type": "olho", "v": olho})
                ex = u.GetWindowLongW(hw, -20)
                tec = getattr(ui, "teclado", False)  # digitando: a janela pode receber o foco
                quer = (ex | 0x80000) & ~0x20 if novo or tec else ex | 0x80000 | 0x20
                quer = quer & ~0x08000000 if tec else quer | 0x08000000
                if quer != ex:
                    u.SetWindowLongW(hw, -20, quer)
                if tec != tec_antes:  # começou a digitar: traz o teclado; terminou: devolve ao programa de antes
                    tec_antes = tec
                    if tec:
                        voltar = u.GetForegroundWindow()
                        _toma_foco(u, h)
                    elif voltar and u.GetForegroundWindow() == h:
                        _toma_foco(u, voltar)
                if novo != dentro:
                    dentro = novo
                    ui.send({"type": "mouse", "v": novo})
            if time.time() > prox:
                prox = time.time() + 0.25
                f = ctypes.c_void_p(u.GetForegroundWindow())
                r, b = wintypes.RECT(), ctypes.create_unicode_buffer(80)
                u.GetWindowRect(f, ctypes.byref(r))
                u.GetClassNameW(f, b, 80)
                # a ilha só some no CS (modo jogo do desempenho.py); nos outros jogos e telas cheias ela fica por cima
                cheia = bool(getattr(self.j, "leve", False))
                if cheia != antes:
                    antes = cheia
                    ui.send({"type": "cheia", "v": cheia})
                if not cheia and time.time() > topo:  # às vezes o Windows tira a barra, a dock e a ilha do topo: devolve
                    topo = time.time() + 1
                    # só devolve o "sempre no topo" a quem perdeu: forçar sempre punha a ilha na frente do encaixe de janelas do Windows
                    jan = {t: u.FindWindowW(None, t) for t in ("Dock/Taskbar", "Fancy Toolbar", "Jarvis Ilha")}
                    for t, x in jan.items():
                        if x and u.IsWindowVisible(ctypes.c_void_p(x)) and not u.GetWindowLongW(ctypes.c_void_p(x), -20) & 0x8:
                            u.SetWindowPos(ctypes.c_void_p(x), ctypes.c_void_p(-1), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010 | 0x0200)
                    ilha_, barra_ = jan["Jarvis Ilha"], jan["Fancy Toolbar"]
                    # jogos se põem "sempre no topo" também e jogam a ilha para trás: ela volta para a frente
                    # a cada segundo (menos com o encaixe de janelas do Windows aberto, para não cobrir ele)
                    if ilha_ and b.value not in ("XamlExplorerHostIslandWindow", "Windows.UI.Core.CoreWindow") and f.value != ilha_:
                        u.SetWindowPos(ctypes.c_void_p(ilha_), ctypes.c_void_p(-1), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010 | 0x0200)
                    if ilha_ and barra_:  # a ilha tem de ficar acima da barra (senão o topo dela não recebe o mouse)
                        u.GetWindow.restype = ctypes.c_void_p
                        x = u.GetWindow(ctypes.c_void_p(ilha_), 3)  # GW_HWNDPREV: sobe na pilha a partir da ilha
                        while x and x != barra_:
                            x = u.GetWindow(ctypes.c_void_p(x), 3)
                        if x == barra_:
                            u.SetWindowPos(ctypes.c_void_p(ilha_), ctypes.c_void_p(-1), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010 | 0x0200)
                    if barra_ and u.IsWindowVisible(ctypes.c_void_p(barra_)):  # a barra precisa reservar o topo da tela
                        rb, ra = wintypes.RECT(), wintypes.RECT()
                        u.GetWindowRect(ctypes.c_void_p(barra_), ctypes.byref(rb))
                        u.SystemParametersInfoW(0x30, 0, ctypes.byref(ra), 0)  # SPI_GETWORKAREA
                        if rb.top <= 0 and 10 < rb.bottom < 120 and ra.top < rb.bottom:
                            ra.top = rb.bottom
                            u.SystemParametersInfoW(0x2F, 0, ctypes.byref(ra), 0x2)  # SPI_SETWORKAREA: janelas maximizadas param embaixo da barra
                            self.j.log("[seelen] área de trabalho reservada abaixo da barra")
                # janela maximizada ou tela cheia na frente: ninguém vê a área de trabalho, o escritório pausa
                leve = getattr(self.j, "leve", False)  # jogo aberto: o escritório pausa mesmo à vista
                coberto = leve or cheia or (bool(u.IsZoomed(f)) and b.value not in ("Progman", "WorkerW", "Shell_TrayWnd") and "Tauri" not in b.value)
                na_area = b.value in ("Progman", "WorkerW")
                if na_area and not self.na_area:  # "Mostrar área de trabalho" põe o fundo do Windows por cima: o escritório volta para frente dele
                    e = u.FindWindowW(None, "Jarvis Escritório")
                    if e:
                        e = ctypes.c_void_p(e)
                        if u.IsIconic(e) or not u.IsWindowVisible(e):
                            u.ShowWindow(e, 4)  # SW_SHOWNOACTIVATE
                        u.SetWindowPos(e, ctypes.c_void_p(0), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)  # topo, sem roubar o foco
                        coberto, self.coberto = leve, not leve  # força a TV ligar
                self.na_area = na_area
                if coberto != self.coberto:
                    self.coberto = coberto
                    for o in list(self.j.remote_uis):
                        if getattr(o, "papel", None) == "escritorio":
                            o.send({"type": "coberto", "v": coberto})
            await asyncio.sleep(0.2 if getattr(self.j, "leve", False) else 0.016 if p.y < 40 or dentro else 0.05)

    def seelen_acao(self, acao, arg=None, ui=None):
        j = self.j
        if acao == "area":
            if ui and isinstance(arg, list) and len(arg) == 2 and all(isinstance(v, (int, float)) and 0 < v < 900 for v in arg):
                ui.area = arg
            return
        if acao == "sys":  # mídia e volume da ilha (antes vinham do Seelen)
            if ui:
                import midia
                midia.ponte(j.log).pedido(arg, ui)
            return
        if acao == "agentes":
            if ui:
                ui.send(j.escritorio.foto())
                ui.send({"type": "coberto", "v": bool(self.coberto)})
            return
        if acao == "som":
            import som
            (som.medidor(j.log).liga if arg is True else som.medidor(j.log).desliga)(ui)
            return
        if acao == "midia":
            m = None
            if isinstance(arg, dict):
                try:
                    m = {"titulo": str(arg.get("titulo", ""))[:200], "autor": str(arg.get("autor", ""))[:120], "tocando": bool(arg.get("tocando")),
                         "pos": float(arg.get("pos") or 0), "dur": float(arg.get("dur") or 0)}
                except (TypeError, ValueError):
                    return
            self.midia = m and {**m, "t": time.time()}
            return
        if acao == "teclado":
            if ui:
                ui.teclado = bool(arg)
            return
        import ilha
        if acao in ilha.ACOES:
            if ui:
                ilha.acao(acao, arg, ui, j)
            return
        if acao == "talk":
            j.pc.talk_now.set()
        elif acao == "briefing":
            j.run_local("briefing", None)
        elif acao == "stop":
            j.interrupt()
        elif acao == "sleep":
            j.run_local("sleep", None)
        elif acao == "wake" and j.sleeping:
            j.wake_up()

    # ---- WebSocket ----
    async def ws_handler(self, request):
        if not self._auth(request):
            return web.Response(status=401, text="chave inválida")
        ws = web.WebSocketResponse(heartbeat=20, max_msg_size=8 * 1024 * 1024)
        await ws.prepare(request)
        sess = PhoneSession(self, ws, asyncio.get_running_loop())
        self.sessions.add(sess)
        self.j.remote_uis.append(sess)
        threading.Thread(target=self.j.ear_loop, args=(sess.ch,), daemon=True).start()
        self.j.log("[app] celular conectado")
        sess.send({"type": "hello", "state": "idle", "user": config.USER_NAME})
        try:
            async for msg in ws:
                if msg.type == WSMsgType.BINARY:
                    sess.ears.feed(np.frombuffer(msg.data, dtype=np.int16))
                elif msg.type == WSMsgType.TEXT:
                    try:
                        data = json.loads(msg.data)
                    except ValueError:
                        continue
                    await asyncio.get_running_loop().run_in_executor(None, self.on_message, sess, data)
        finally:
            sess.ch.closed.set()
            self.sessions.discard(sess)
            if sess in self.j.remote_uis:
                self.j.remote_uis.remove(sess)
            if self.j.channel is sess.ch:
                self.j.use_channel(self.j.pc)
            self.j.log("[app] celular desconectado")
        return ws

    def on_message(self, sess, data):
        t = data.get("type")
        j = self.j
        if t == "talk":  # tocou/segurou o botão: começa a escutar já
            sess.ears.flush()
            sess.ch.talk_now.set()
        elif t == "release":  # soltou o botão: encerra a frase na hora
            sess.ears.feed(np.zeros(int(16000 * (config.SILENCE_END_PHONE_S + 0.4)), dtype=np.int16))
        elif t == "text":
            text = (data.get("text") or "").strip()
            if text:
                j.submit_text(text, sess.ch)
        elif t == "stop":
            j.interrupt()
        elif t == "greet":
            j.use_channel(sess.ch)
            j.greet_phone()
        elif t == "handsfree":
            sess.ch.followup = bool(data.get("on", True))

    def comanda_midia(self, c, v=None):
        """Pede à ilha do PC para mexer no que está tocando."""
        for ui in list(self.j.remote_uis):
            if getattr(ui, "papel", None) == "ilha":
                ui.send({"type": "mctl", "c": c, "v": v})

    # ---- notificações ----
    def connected(self):
        return any(not s.ws.closed for s in self.sessions)  # só celulares (o painel não conta)

    def notify(self, title, body, force=False):
        """Push no celular (só quando o app não está aberto, salvo force)."""
        if self.connected() and not force:
            return
        subs = _load_state().get("push", [])
        if not subs:
            return

        def go():
            from pywebpush import WebPushException, webpush
            alive = []
            for sub in subs:
                try:
                    webpush(sub, json.dumps({"title": title, "body": body[:240]}, ensure_ascii=False),
                            vapid_private_key=str(VAPID_KEY),
                            vapid_claims={"sub": "mailto:jarvis@localhost"}, ttl=3600)
                    alive.append(sub)
                except WebPushException as e:
                    code = getattr(e.response, "status_code", 0)
                    if code not in (404, 410):
                        alive.append(sub)
                    self.j.log(f"[app] push falhou ({code})")
                except Exception as e:
                    alive.append(sub)
                    self.j.log(f"[app] push falhou: {e}")
            st = _load_state()
            st["push"] = alive
            _save_state(st)
        threading.Thread(target=go, daemon=True).start()
