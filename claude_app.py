"""Ver e usar os chats do aplicativo do Claude (aba Code) a pedido do usuário.

Abre pelo link interno do app e, quando precisa clicar, usa a acessibilidade do Windows.
Nunca aprova permissões, nunca muda o modo de permissão e nunca compartilha, arquiva ou apaga chats."""
import ctypes
import difflib
import glob
import json
import os
import re
import time
import unicodedata
from ctypes import wintypes
from pathlib import Path

u32 = ctypes.windll.user32
APP = Path(os.environ.get("LOCALAPPDATA", "")) / "Claude-Data"
TRANSCRIPTS = Path.home() / ".claude" / "projects"
VAZIAS = set("o a os as de do da dos das no na em um uma chat conversa sessao claude cloud aplicativo app sobre com para pra que".split())
ATUAL = {"esse", "este", "essa", "esta", "atual", "aberto", "aberta", "ultimo", "ultima", "aqui"}


def norm(s):
    s = unicodedata.normalize("NFD", (s or "").lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9 ]+", " ", s).strip()


def chats(arquivados=False):
    """Chats do app, do mais recente ao mais antigo."""
    out = []
    for f in glob.glob(str(APP / "*" / "claude-code-sessions" / "*" / "*" / "local_*.json")):
        try:
            d = json.loads(Path(f).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not d.get("sessionId") or (d.get("isArchived") and not arquivados):
            continue
        out.append({"id": d["sessionId"], "titulo": d.get("title") or "sem título", "cli": d.get("cliSessionId"),
                    "quando": d.get("lastActivityAt") or 0, "foco": d.get("lastFocusedAt") or 0,
                    "remoto": bool(d.get("remoteControlUserEnabled")), "arquivado": bool(d.get("isArchived"))})
    return sorted(out, key=lambda c: -c["quando"])


def achar(pedido, lista=None):
    """Melhor chat para o que foi pedido. Devolve (chat ou None, parecidos)."""
    lista = chats() if lista is None else lista
    if not lista:
        return None, []
    pal = [p for p in norm(pedido).split() if p not in VAZIAS]
    if not [p for p in pal if p not in ATUAL]:
        return max(lista, key=lambda c: c["foco"] or c["quando"]), []
    pal = [p for p in pal if p not in ATUAL]

    def nota(c):
        tit = norm(c["titulo"]).split()
        s = 0.0
        for p in pal:
            s += max((1.0 if p == t else 0.85 if len(p) > 3 and (t.startswith(p) or p.startswith(t)) and len(t) > 3
                      else difflib.SequenceMatcher(None, p, t).ratio() * 0.9 for t in tit), default=0)
        return s / len(pal)
    r = sorted(((nota(c), c) for c in lista), key=lambda x: (-x[0], -x[1]["quando"]))
    if r[0][0] < 0.62:
        return None, [c for _, c in r[:3]]
    empate = [c for n, c in r if r[0][0] - n < 0.04]
    if len(empate) > 1 and len({norm(c["titulo"]) for c in empate}) > 1:
        return None, empate[:3]
    return r[0][1], []


# ---- janela ----
def _janela():
    achadas = []

    def cb(h, _):
        b = ctypes.create_unicode_buffer(256)
        u32.GetClassNameW(h, b, 256)
        if b.value != "Chrome_WidgetWin_1" or not u32.IsWindowVisible(h):
            return True
        pid = wintypes.DWORD()
        u32.GetWindowThreadProcessId(h, ctypes.byref(pid))
        p = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid.value)
        if p:
            n = wintypes.DWORD(512)
            ctypes.windll.kernel32.QueryFullProcessImageNameW(p, 0, b2 := ctypes.create_unicode_buffer(512), ctypes.byref(n))
            ctypes.windll.kernel32.CloseHandle(p)
            if os.path.basename(b2.value).lower() == "claude.exe" and u32.GetWindowTextLengthW(h):
                achadas.append(h)
        return True
    u32.EnumWindows(ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)(cb), 0)
    return achadas[0] if achadas else None


def _frente(h):
    if u32.IsIconic(h):
        u32.ShowWindow(h, 9)
    u32.keybd_event(0x12, 0, 0, 0)
    u32.keybd_event(0x12, 0, 2, 0)
    u32.SetForegroundWindow(h)
    for _ in range(20):
        if u32.GetForegroundWindow() == h:
            return True
        time.sleep(0.05)
    return False


def _controles(h, tipos):
    import uiautomation as a
    filhos = []

    def cb(x, _):
        b = ctypes.create_unicode_buffer(80)
        u32.GetClassNameW(x, b, 80)
        if "RenderWidget" in b.value:
            filhos.append(x)
        return True
    u32.EnumChildWindows(h, ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)(cb), 0)
    out = []

    def desce(c, n):
        if n < 34:
            for y in c.GetChildren():
                if y.ControlTypeName[:-7] in tipos:
                    out.append(y)
                desce(y, n + 1)
    with a.UIAutomationInitializerInThread():
        for x in filhos:
            res = ctypes.c_size_t()
            u32.SendMessageTimeoutW(x, 0x3D, 0, 0xFFFFFFE7, 2, 800, ctypes.byref(res))  # acorda a acessibilidade
        for x in filhos:
            desce(a.ControlFromHandle(x), 0)
    return out


def titulo_aberto():
    h = _janela()
    if not h:
        return None
    for d in _controles(h, ("Document",)):
        if d.Name.endswith(" - Claude Code"):
            return d.Name[: -len(" - Claude Code")]
    return None


def abrir(pedido, espera=6.0):
    """Abre o chat no app. Devolve (chat ou None, frase para falar)."""
    c, outros = achar(pedido)
    if not c:
        if outros:
            return None, "Achei mais de um: " + "; ".join(o["titulo"] for o in outros) + ". Qual deles?"
        return None, "Não achei nenhum chat no aplicativo do Claude."
    os.startfile(f"claude://claude.ai/epitaxy/{c['id']}")
    t0 = time.time()
    while time.time() - t0 < espera:
        time.sleep(0.25)
        h = _janela()
        if h:
            _frente(h)
            if norm(titulo_aberto()) == norm(c["titulo"]):
                return c, f"Abri o chat {c['titulo']}."
    return c, f"Mandei abrir o chat {c['titulo']}, mas não consegui confirmar na tela."


def remoto(pedido):
    """Abre o chat e liga o Remote Control dele, se o botão estiver visível."""
    c, fala = abrir(pedido)
    if not c or "não consegui" in fala:
        return fala
    if c["remoto"]:
        return f"O Remote Control do chat {c['titulo']} já está ligado. Deixei ele aberto."
    h = _janela()
    for b in _controles(h, ("Button", "CheckBox", "MenuItem")):
        if re.search(r"remote control|controle remoto", b.Name, re.I):
            try:
                b.GetInvokePattern().Invoke()
            except Exception:
                b.GetTogglePattern().Toggle()
            for _ in range(16):
                time.sleep(0.5)
                if next((x["remoto"] for x in chats() if x["id"] == c["id"]), False):
                    return f"Remote Control ligado no chat {c['titulo']}."
            return f"Cliquei no Remote Control do chat {c['titulo']}, mas ainda não confirmou."
    return f"Abri o chat {c['titulo']}, mas o botão do Remote Control não está à vista. Liga ele aí na barra do chat."


def ultima_resposta(pedido="", limite=1500):
    """Última mensagem de texto do Claude nesse chat."""
    c, outros = achar(pedido)
    if not c:
        return None, ""
    arq = next(iter(glob.glob(str(TRANSCRIPTS / "*" / f"{c['cli']}.jsonl"))), None) if c["cli"] else None
    texto = ""
    if arq:
        with open(arq, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - 3_000_000))
            linhas = f.read().decode("utf-8", "replace").splitlines()
        for l in reversed(linhas):
            if '"assistant"' not in l:
                continue
            try:
                d = json.loads(l)
            except ValueError:
                continue
            if d.get("type") != "assistant" or d.get("isSidechain"):
                continue
            t = "\n".join(b.get("text", "") for b in d.get("message", {}).get("content", []) if b.get("type") == "text").strip()
            if t:
                texto = t
                break
    return c, texto[:limite]


def enviar(pedido, texto):
    """Escreve e envia uma mensagem no chat. Só chamar depois do "sim" do usuário."""
    texto = " ".join((texto or "").split())
    if not texto:
        return "Faltou o texto da mensagem."
    if texto.startswith(("/", "!", "#")):
        return "Não envio comandos do Claude por aqui, só mensagens."
    c, fala = abrir(pedido)
    if not c or "não consegui" in fala:
        return fala
    h = _janela()
    campo = next((e for e in _controles(h, ("Edit",)) if e.Name == "Prompt"), None)
    if campo is None:
        return "Abri o chat, mas não achei o campo de mensagem."
    try:
        atual = (campo.GetValuePattern().Value or "").strip()
    except Exception:
        atual = ""
    if atual and len(atual) < 4000 and not atual.lower().startswith(("ctrl+enter", "pergunte", "descreva", "responda", "/")):
        return "Já tem um texto escrito nesse chat. Não mexi para não misturar."
    campo.SetFocus()
    time.sleep(0.2)
    if u32.GetForegroundWindow() != h or norm(titulo_aberto()) != norm(c["titulo"]):
        return "A janela mudou antes de eu escrever, então não enviei nada."
    from computador import _type_unicode
    import pyautogui
    _type_unicode(texto)
    time.sleep(0.25)
    if u32.GetForegroundWindow() != h:
        return "A janela mudou no meio. Deixei o texto escrito, sem enviar."
    pyautogui.hotkey("ctrl", "enter") if any(b.Name == "Parar" for b in _controles(h, ("Button",))) else pyautogui.press("enter")
    return f"Mensagem enviada no chat {c['titulo']}."


# ---- comandos de voz ----
NOME = r"(?:claude|cloud|clode|claud|clald|cláudio|claudio|clod)"


def comando(n):
    """Reconhece pedidos sobre os chats do Claude num texto já normalizado. Devolve (ação, alvo) ou None."""
    if len(n) > 110:
        return None
    rc = re.search(r"\b(remote|remoto|remot|rimote)\b( control\w*| controle)?|controle remoto", n)
    tem_claude = re.search(rf"\b(?:{NOME})\b", n)
    tem_chat = re.search(r"\b(chat|chats|conversa|conversas|sessao|sessoes)\b", n)
    if not (tem_chat or tem_claude or rc):
        return None
    if rc and (tem_chat or tem_claude) and re.search(r"\b(abre|abrir|abra|liga|ligar|ligue|conecta|conectar|conecte|ativa|ativar|coloca|bota|poe)\b", n) and \
            not re.search(r"\b(desliga|desligar|desativa|fecha)\b", n):
        so_abrir = re.search(r"\b(so|apenas) abr", n)
        return ("claude_abrir" if so_abrir else "claude_remoto", _alvo(n))
    if not (tem_chat and tem_claude) and not (tem_chat and re.search(r"\bchats?\b", n)) and not re.search(rf"\b(abre|abrir|abra)\b.*\b(?:{NOME})\b", n):
        return None
    if re.search(r"\b(quais|lista|listar|mostra|que)\b.*\b(chats?|conversas|sessoes)\b", n) and not re.search(r"\b(respondeu|resposta|disse)\b", n):
        return ("claude_lista", "")
    if re.search(r"\b(le|leia|ler|resume|o que)\b.*\b(respondeu|resposta|disse|falou|ultima)\b", n):
        return ("claude_ler", _alvo(n))
    if re.search(r"\b(abre|abrir|abra|vai|entra|mostra)\b", n):
        return ("claude_abrir", _alvo(n))
    return None


def _alvo(n):
    n = re.sub(rf"\b(?:{NOME})\b", " ", n)
    n = re.sub(r"\b(remote|remoto|control\w*|controle|abre|abrir|abra|liga|ligar|ligue|conecta|conectar|conecte|ativa|ativar|coloca|bota|poe|"
               r"vai|entra|mostra|le|leia|ler|resume|respondeu|resposta|disse|falou|por favor|pra mim|para mim|por|jarvis|ai|ja|ta|so|apenas|e|"
               r"no|na|computador|pc|o que|chamado|chamada|nome)\b", " ", n)
    return " ".join(n.split())
