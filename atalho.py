"""Menu do Jarvis para o app Atalhos do iPhone (AssistiveTouch, Tocar Atrás, Siri)."""
import threading
import time

ESPERA_S = 40
_trava = threading.Lock()


def menu(j):
    m = j.server.midia
    l = []
    if m:
        t = (m["titulo"] or "o que está tocando")[:40]
        l += [("Pausar: " if m["tocando"] else "Continuar: ") + t, "Próxima", "Anterior", "Avançar 30 s", "Voltar 30 s"]
    return l + ["Volume mais", "Volume menos", "Timer 5 min", "Pomodoro", "Ver timers", "Ver tarefas", "Limpar RAM", "Dormir"]


def escolhe(j, o):
    """Faz o que foi escolhido no menu; o que não for do menu vai para o Jarvis como pedido."""
    o = (o or "").strip()[:500]
    m = j.server.midia
    if not o:
        return "Não entendi."
    if o.startswith(("Pausar: ", "Continuar: ")):
        j.server.comanda_midia("toggle")
        return "Pausado" if o[0] == "P" else "Tocando"
    if o in ("Próxima", "Anterior"):
        j.server.comanda_midia("next" if o == "Próxima" else "prev")
        return o
    if o in ("Avançar 30 s", "Voltar 30 s"):
        if not m or not m["dur"]:
            return "Nada para mover."
        p = m["pos"] + (time.time() - m["t"] if m["tocando"] else 0) + (30 if o[0] == "A" else -30)
        j.server.comanda_midia("seek", max(0.0, min(1.0, p / m["dur"])))
        return o
    if o in ("Volume mais", "Volume menos"):
        j.panel_action("media", "vol_up" if o.endswith("mais") else "vol_down")
        return o
    if o in ("Timer 5 min", "Pomodoro"):
        j.timers.add(300 if o[0] == "T" else 1500, "Pomodoro" if o[0] == "P" else "Timer")
        return o + " começou"
    if o == "Ver timers":
        return "\n".join(f"{t['label']}: {int(t['left']) // 60}:{int(t['left']) % 60:02d}" for t in j.timers.list()) or "Nenhum timer."
    if o == "Ver tarefas":
        import dash
        return "\n".join(f"• {t['text']}" for t in dash.tasks() if not t["done"]) or "Nada pendente."
    if o == "Limpar RAM":
        import desempenho
        return f"{desempenho.limpa_ram()} MB liberados"
    if o == "Dormir":
        j.panel_action("sleep")
        return "Boa noite."
    return pergunta(j, o)


class _Ouvinte:
    """Guarda a resposta em texto, sem tocar voz no PC."""

    def __init__(self):
        self.texto = ""

    def send(self, m):
        pass

    def set_state(self, s):
        pass

    def set_level(self, v):
        pass

    def add(self, who, text):
        if who == "jarvis":
            self.texto = (self.texto + "\n" + (text or "")).strip()

    def append(self, text):
        self.texto += text

    def play(self, mp3, text):
        pass

    def stop(self):
        pass


def pergunta(j, texto):
    from jarvis import Channel
    if j.busy() or not _trava.acquire(blocking=False):
        return "Estou ocupado agora. Tenta de novo já já."
    u = _Ouvinte()
    ch = Channel("atalho", j, ears=j.pc.ears, sink=u, send=lambda m: None, followup=False)
    j.remote_uis.append(u)
    try:
        j.submit_text(texto, ch)
        fim = time.time() + ESPERA_S
        time.sleep(0.3)
        while time.time() < fim and (j.pending > 0 or j.responding.is_set()):
            time.sleep(0.15)
        return u.texto.strip() or "Ainda estou fazendo. Te aviso quando terminar."
    finally:
        if u in j.remote_uis:
            j.remote_uis.remove(u)
        if j.channel is ch:
            j.use_channel(j.pc)
        _trava.release()
