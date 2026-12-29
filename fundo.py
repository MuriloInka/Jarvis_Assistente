"""Põe a janela do escritório dentro do fundo do Windows (Progman): abaixo dos ícones, acima do papel de parede.

Assim ele aparece no "Mostrar área de trabalho" e os ícones ficam por cima, como num papel de parede animado."""
import ctypes

u = ctypes.windll.user32
for _f in (u.FindWindowW, u.FindWindowExW, u.GetParent, u.GetWindow):
    _f.restype = ctypes.c_void_p
u.GetWindowLongPtrW.restype = ctypes.c_ssize_t
u.SetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_ssize_t]
WS_CHILD, WS_POPUP = 0x40000000, 0x80000000
TITULO = "Jarvis Escritório"


def no_lugar(e, prog, icones, w, h):
    """Filha do fundo, logo abaixo dos ícones, visível e cobrindo a tela."""
    from ctypes import wintypes
    r = wintypes.RECT()
    u.GetWindowRect(e, ctypes.byref(r))
    abaixo = u.GetWindow(ctypes.c_void_p(icones), 2)  # GW_HWNDNEXT: a janela logo abaixo dos ícones
    return (u.GetParent(e) == prog.value and abaixo == e.value and u.IsWindowVisible(e)
            and (r.right - r.left, r.bottom - r.top) == (w, h))


def ancora():
    """Encaixa (ou confere) a janela. Devolve True se ela está no lugar."""
    prog = u.FindWindowW("Progman", None)
    e = u.FindWindowW(None, TITULO) or (prog and u.FindWindowExW(ctypes.c_void_p(prog), None, None, TITULO))  # já encaixada: é filha do fundo
    if not e or not prog:
        return False
    e, prog = ctypes.c_void_p(e), ctypes.c_void_p(prog)
    icones = u.FindWindowExW(prog, None, "SHELLDLL_DefView", None)
    if not icones:  # Windows antigo: os ícones ficam numa WorkerW à parte; aí não mexe
        return False
    if u.GetParent(e) != prog.value:
        r = ctypes.c_size_t()
        u.SendMessageTimeoutW(prog, 0x052C, 0xD, 1, 0, 1000, ctypes.byref(r))  # pede ao Windows para preparar o fundo
        estilo = u.GetWindowLongPtrW(e, -16)
        u.SetWindowLongPtrW(e, -16, (estilo | WS_CHILD) & ~WS_POPUP)
        u.SetParent(e, prog)
    w, h = u.GetSystemMetrics(0), u.GetSystemMetrics(1)
    if no_lugar(e, prog, icones, w, h):  # já está certo: não mexe (mexer à toa faz a tela piscar)
        return True
    # cobre a tela toda e sobe para o topo do fundo; depois os ícones voltam para cima dele (sem roubar o foco)
    u.SetWindowPos(e, ctypes.c_void_p(0), 0, 0, w, h, 0x0010 | 0x0040)
    u.SetWindowPos(ctypes.c_void_p(icones), ctypes.c_void_p(0), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)
    papel = u.FindWindowExW(prog, None, "WorkerW", None)  # o papel de parede do Windows fica no fundo de tudo
    if papel:
        u.SetWindowPos(ctypes.c_void_p(papel), ctypes.c_void_p(1), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)
    return u.GetParent(e) == prog.value
