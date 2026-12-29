"""Vigia de desempenho: modo jogo, modo criação e limpeza de RAM só quando falta.

Nunca fecha programas do usuário (no jogo o Seelen fica, só em modo leve) e nunca mexe
no processo do jogo. O que muda de prioridade volta ao normal ao sair."""
import ctypes
import json
import subprocess
import threading
import time
from ctypes import wintypes

import psutil

import config

JOGOS = {"cs2.exe"}
CRIACAO = {"afterfx.exe", "aerendercore.exe", "photoshop.exe", "adobe premiere pro.exe", "illustrator.exe", "adobe media encoder.exe", "blender.exe"}
# só estes cedem CPU; Discord, Steam, mouse (G HUB), áudio e Windows ficam como estão
CEDEM = {"brave.exe", "chrome.exe", "msedge.exe", "msedgewebview2.exe", "claude.exe", "node.exe", "whatsapp.exe", "whatsapp.root.exe", "fdm.exe",
         "creative cloud.exe", "creative cloud ui helper.exe", "adobe desktop service.exe", "coresync.exe", "ccxprocess.exe", "adobeipcbroker.exe",
         "seelen-ui.exe", "eadesktop.exe", "eabackgroundservice.exe", "spotify.exe", "steamwebhelper.exe", "lightshot.exe", "notepad.exe", "obsidian.exe", "code.exe"}
NUNCA_LIMPA = JOGOS | CRIACAO | {"dwm.exe", "explorer.exe", "csrss.exe", "winlogon.exe", "lsass.exe", "services.exe", "svchost.exe", "audiodg.exe", "system", "registry",
                                 "memory compression", "discord.exe", "spotify.exe", "pythonw.exe", "python.exe", "steam.exe", "lghub.exe", "lghub_agent.exe", "obs64.exe", "ffmpeg.exe"}
PASSO_S = 4
SAIDA_S = 8              # o jogo precisa sumir por este tempo para o modo acabar (evita piscar se ele reiniciar)
RAM_MIN = 0.10           # abaixo disto de RAM livre, limpa
RAM_PAUSA_S = 180        # no mínimo este intervalo entre limpezas automáticas
MIN_MB = 120             # só vale limpar processo maior que isto
ARQ = config.DATA / "modo_jogo.json"
SEELEN = "shell:AppsFolder\\Seelen.SeelenUI_p6yyn03m1894e!App"
SEM_JANELA = getattr(subprocess, "CREATE_NO_WINDOW", 0)

_u, _k = ctypes.windll.user32, ctypes.windll.kernel32
_k.OpenProcess.restype = wintypes.HANDLE
_k.K32EmptyWorkingSet.argtypes = [wintypes.HANDLE]
_k.CloseHandle.argtypes = [wintypes.HANDLE]
_u.GetForegroundWindow.restype = wintypes.HWND


def na_frente():
    pid = wintypes.DWORD()
    _u.GetWindowThreadProcessId(_u.GetForegroundWindow(), ctypes.byref(pid))
    return pid.value


def ativos():
    """Nomes dos programas que importam, abertos agora."""
    return {n for p in psutil.process_iter(["name"]) if (n := (p.info["name"] or "").lower()) in JOGOS or n in CRIACAO}


def limpa_ram():
    """Devolve ao Windows a memória parada de programas em segundo plano que não estão trabalhando.

    Não fecha nada: se o programa precisar, o Windows traz de volta. Retorna quantos MB ficaram livres."""
    antes = psutil.virtual_memory().available
    frente = na_frente()
    try:
        nome_frente = psutil.Process(frente).name().lower()
    except psutil.Error:
        nome_frente = ""
    alvos = []
    for p in psutil.process_iter(["name", "memory_info"]):
        n, m = (p.info["name"] or "").lower(), p.info["memory_info"]
        if not m or not n or n in NUNCA_LIMPA or n == nome_frente or m.rss < MIN_MB * 1e6:
            continue
        try:
            p.cpu_percent(None)
            alvos.append(p)
        except psutil.Error:
            pass
    time.sleep(1.2)
    for p in alvos:
        try:
            if p.cpu_percent(None) > 3:  # está trabalhando: não atrapalha
                continue
            h = _k.OpenProcess(0x0100 | 0x0400, False, p.pid)  # SET_QUOTA | QUERY_INFORMATION
            if h:
                _k.K32EmptyWorkingSet(h)
                _k.CloseHandle(h)
        except psutil.Error:
            pass
    time.sleep(0.4)
    return max(0, round((psutil.virtual_memory().available - antes) / 1e6))


class Vigia:
    def __init__(self, j):
        self.j = j
        self.modo = "normal"
        self.antigas = {}        # pid -> (hora de criação, prioridade de antes)
        self.sumiu = 0.0
        self.ult_limpeza = 0.0

    def liga(self):
        if not config.MODO_JOGO:
            return
        threading.Thread(target=self._laco, daemon=True).start()

    def _laco(self):
        try:
            if ARQ.exists() and not (ativos() & JOGOS):  # o Jarvis caiu durante um jogo: devolve o Seelen
                self._abre_seelen()
        except Exception as e:
            self.j.log(f"[desempenho] {str(e)[:90]}")
        while not self.j.stop_all.is_set():
            try:
                self.passo()
            except Exception as e:
                self.j.log(f"[desempenho] {str(e)[:90]}")
            time.sleep(PASSO_S)

    def passo(self):
        a = ativos()
        alvo = "jogo" if a & JOGOS else "criação" if a & CRIACAO else "normal"
        if alvo != self.modo:
            if alvo == "jogo" or self.modo != "jogo":
                self.muda(alvo)
            else:
                self.sumiu = self.sumiu or time.time()
                if time.time() - self.sumiu >= SAIDA_S:
                    self.muda(alvo)
        if alvo == "jogo":
            self.sumiu = 0.0
        else:
            self._vigia_seelen()
        if self.modo != "normal":
            self._baixa()  # programas abertos depois também cedem
        m = psutil.virtual_memory()
        if m.available / m.total < RAM_MIN and time.time() - self.ult_limpeza > RAM_PAUSA_S:
            self.ult_limpeza = time.time()
            self.j.log(f"[desempenho] RAM no fim: {limpa_ram()} MB liberados")

    def muda(self, novo):
        velho, self.modo, self.sumiu = self.modo, novo, 0.0
        self.j.log(f"[desempenho] modo {novo}")
        if velho == "jogo":
            self._sai_jogo()
        if novo == "normal":
            self._devolve()
        if novo == "jogo":
            self._entra_jogo()

    # ---- prioridade ----
    def _baixa(self):
        eu = psutil.Process().children(recursive=True)
        meus = {p.pid for p in eu}
        for p in psutil.process_iter(["name", "create_time"]):
            if (p.info["name"] or "").lower() not in CEDEM or p.pid in self.antigas or p.pid in meus:
                continue
            try:
                n = p.nice()
                if n == psutil.NORMAL_PRIORITY_CLASS:
                    p.nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
                    self.antigas[p.pid] = (p.info["create_time"], n)
                else:
                    self.antigas[p.pid] = (p.info["create_time"], None)
            except psutil.Error:
                self.antigas[p.pid] = (0, None)

    def _devolve(self):
        for pid, (criado, n) in self.antigas.items():
            try:
                p = psutil.Process(pid)
                if n is not None and p.create_time() == criado and p.nice() == psutil.BELOW_NORMAL_PRIORITY_CLASS:
                    p.nice(n)
            except psutil.Error:
                pass
        self.antigas = {}

    # ---- jogo ----
    def _leve(self, v):
        """Widgets ficam na tela, mas com poucas animações, e o escritório pausa."""
        self.j.leve = v
        for ui in list(getattr(self.j, "remote_uis", [])):
            try:
                ui.send({"type": "leve", "v": v})
            except Exception:
                pass

    def _entra_jogo(self):
        self._leve(True)
        # a ilha some sozinha em tela cheia e fica em 8 qps no modo leve: não precisa fechar nada
        if self.j.ears:
            self.j.ears.pausado = True
        if getattr(self.j, "stt", None):
            self.j.stt.descarrega()  # a placa de vídeo fica toda para o jogo
        # Jarvis desligado de verdade: sem microfone, sem cérebro e com o resto em prioridade mínima
        self._pausei_mic = bool(self.j.ears) and not self.j.ears._mic_paused
        if self._pausei_mic:
            self.j.ears.pause_mic()
        if getattr(self.j, "brain", None):
            self.j.brain.stop()  # religa sozinho na primeira pergunta
        self._prioridade(psutil.IDLE_PRIORITY_CLASS)
        m = psutil.virtual_memory()
        if m.available / m.total < 0.35:
            self.ult_limpeza = time.time()
            self.j.log(f"[desempenho] {limpa_ram()} MB liberados para o jogo")

    def _sai_jogo(self):
        self._prioridade(psutil.NORMAL_PRIORITY_CLASS)
        if self.j.ears:
            self.j.ears.flush()
            self.j.ears.pausado = False
            if getattr(self, "_pausei_mic", False):
                self.j.ears.resume_mic()
        if getattr(self.j, "brain", None) and not self.j.brain.alive():
            threading.Thread(target=self.j.brain.start, daemon=True).start()  # já deixa pronto
        self._leve(False)
        self._abre_seelen()  # devolve o Seelen que o jogo fechou

    def _prioridade(self, classe):
        """O próprio Jarvis e os ajudantes dele (computador.py) cedem a máquina ao jogo."""
        for p in [psutil.Process()] + psutil.Process().children(recursive=True):
            try:
                p.nice(classe)
            except psutil.Error:
                pass
        for p in psutil.process_iter(["name", "cmdline"]):
            try:
                if (p.info["name"] or "").lower().startswith("python") and "computador.py" in " ".join(p.info["cmdline"] or []):
                    p.nice(classe)
            except psutil.Error:
                pass

    def _vigia_seelen(self):
        """Se a ilha fechar (travou ou alguém fechou), abre de novo depois de 30 s (no máximo 3 vezes por sessão)."""
        if getattr(self, "_ilha_tentativas", 0) >= 3 or not getattr(self.j, "server", None):
            return
        if config.MINI_ESCRITORIO and not ctypes.windll.user32.FindWindowW(None, "Jarvis Escritório Mini"):
            import midia
            midia.abre_mini(self.j.log)  # fechou ou caiu: reabre
        if ctypes.windll.user32.FindWindowW(None, "Jarvis Ilha"):
            self._ilha_sumiu = 0.0
            return
        self._ilha_sumiu = getattr(self, "_ilha_sumiu", 0.0) or time.time()
        if time.time() - self._ilha_sumiu < 30:
            return
        self._ilha_tentativas = getattr(self, "_ilha_tentativas", 0) + 1
        self._ilha_sumiu = 0.0
        import midia
        midia.abre_ilha(self.j.log)

    def _abre_seelen(self):
        if ARQ.exists():  # sobra da época do Seelen
            ARQ.unlink()
