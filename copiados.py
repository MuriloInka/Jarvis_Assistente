"""Histórico do que foi copiado (só texto). Vive apenas na memória: nada vai para o disco nem para o Claude,
a não ser que o usuário toque em Explicar. Senhas e códigos de gerenciadores são ignorados."""
import ctypes
import re
import threading
import time
import uuid
from ctypes import wintypes

MAX, MAX_TXT = 15, 20000
_itens, _trava, _ligado = [], threading.Lock(), False

_u, _k = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)
_u.GetClipboardData.restype = _k.GlobalLock.restype = _k.GlobalAlloc.restype = ctypes.c_void_p
_u.GetClipboardData.argtypes = [wintypes.UINT]
_u.SetClipboardData.argtypes = [wintypes.UINT, ctypes.c_void_p]
_u.OpenClipboard.argtypes = [ctypes.c_void_p]
_k.GlobalLock.argtypes = _k.GlobalUnlock.argtypes = _k.GlobalFree.argtypes = [ctypes.c_void_p]
_k.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
TEXTO = 13  # CF_UNICODETEXT
# marcas que gerenciadores de senha põem para dizer "não guarde isto"
_PRIVADO = [_u.RegisterClipboardFormatW(n) for n in ("ExcludeClipboardContentFromMonitorProcessing", "Clipboard Viewer Ignore")]
_HISTORICO = _u.RegisterClipboardFormatW("CanIncludeInClipboardHistory")


def _abre():
    for _ in range(8):  # outro programa pode estar com a área de transferência aberta
        if _u.OpenClipboard(None):
            return True
        time.sleep(0.03)
    return False


def _le():
    if not _abre():
        return ""
    try:
        if any(_u.IsClipboardFormatAvailable(f) for f in _PRIVADO):
            return ""
        if _u.IsClipboardFormatAvailable(_HISTORICO):
            h = _u.GetClipboardData(_HISTORICO)
            p = h and _k.GlobalLock(h)
            if p:
                pode = ctypes.c_uint32.from_address(p).value
                _k.GlobalUnlock(h)
                if not pode:
                    return ""
        h = _u.GetClipboardData(TEXTO)
        p = h and _k.GlobalLock(h)
        if not p:
            return ""
        try:
            return ctypes.wstring_at(p)[:MAX_TXT]
        finally:
            _k.GlobalUnlock(h)
    finally:
        _u.CloseClipboard()


def parece_segredo(t):
    """Uma palavra só misturando letra, número e símbolo (ou bem comprida e aleatória): provável senha, chave ou token."""
    t = t.strip()
    if re.search(r"\s", t) or re.match(r"(https?://|www\.|[A-Za-z]:\\|[\w.+-]+@[\w-]+\.)", t) or len(t) < 8:
        return bool(re.search(r"-----BEGIN|(senha|password|token|api[_ -]?key)\s*[:=]", t, re.I))
    tipos = sum(bool(re.search(r, t)) for r in (r"[a-z]", r"[A-Z]", r"\d", r"[^\w]"))
    return tipos >= 3 or bool(re.fullmatch(r"[\w-]{24,}", t) and re.search(r"\d", t))


def guarda(t):
    if not t.strip() or parece_segredo(t):
        return False
    with _trava:
        _itens[:] = [{"id": uuid.uuid4().hex[:8], "t": t}] + [i for i in _itens if i["t"] != t][:MAX - 1]
    return True


def publico():
    with _trava:
        return [{"id": i["id"], "txt": re.sub(r"\s+", " ", i["t"]).strip()[:160]} for i in _itens]


def texto(pid=None):
    with _trava:
        return next((i["t"] for i in _itens if pid is None or i["id"] == pid), "")


def limpa():
    with _trava:
        _itens.clear()


def usa(pid):
    """Põe o item de volta na área de transferência."""
    t = texto(pid)
    if not t or not _abre():
        return False
    try:
        dados = (t + "\0").encode("utf-16-le")
        h = _k.GlobalAlloc(0x2, len(dados))
        ctypes.memmove(_k.GlobalLock(h), dados, len(dados))
        _k.GlobalUnlock(h)
        _u.EmptyClipboard()
        if not _u.SetClipboardData(TEXTO, h):
            _k.GlobalFree(h)
            return False
        return True
    finally:
        _u.CloseClipboard()


def liga(pausado=lambda: False, log=print):
    """Só olha um contador do Windows; lê a área de transferência apenas quando ele muda."""
    global _ligado
    if _ligado:
        return
    _ligado = True

    def laco():
        visto = _u.GetClipboardSequenceNumber()
        while True:
            time.sleep(0.6)
            n = _u.GetClipboardSequenceNumber()
            if n == visto or pausado():
                continue
            visto = n
            try:
                guarda(_le())
            except Exception as e:
                log(f"[copiados] {str(e)[:90]}")
    threading.Thread(target=laco, daemon=True).start()
