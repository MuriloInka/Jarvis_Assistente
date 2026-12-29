"""Mini HUD: esfera de partículas num quadrado de vidro fosco branco, sem texto.
Clique = falar · duplo clique = digitar · arrastar = mover · botão direito = menu · Esc = parar."""
import math
import queue
import time
import tkinter as tk

KEY = "#010203"  # cor que vira transparente
GOLD = "#c9a24a"
CYAN = "#2f6bff"   # azul de destaque
DIM = "#8a7440"
TEXT = "#f3e8cc"

COLORS = {"boot": DIM, "idle": DIM, "listening": "#2f6bff", "thinking": "#e0a62c",
          "speaking": GOLD, "error": "#d94a5c"}
SIZE = 150
IDLE_DISSOLVE_S = 20.0  # sem falar por esse tempo: partículas se dissolvem e a mini HUD some
BOX = 168  # quadrado de vidro
GLASS_BG = "#0b0d12"  # vidro escuro


_GLASS_OVERLAY = {}


def _glass_overlay(w, h):
    """Camada de vidro (feita uma vez): brilho diagonal, borda clara e reflexos nos cantos."""
    from PIL import Image, ImageDraw, ImageFilter
    key = (w, h)
    if key in _GLASS_OVERLAY:
        return _GLASS_OVERLAY[key]
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    # brilho diagonal: mais claro em cima à esquerda, some embaixo à direita
    grad = Image.new("L", (w, h))
    gp = grad.load()
    for y in range(h):
        for x in range(w):
            t = 1 - (x / w * 0.55 + y / h * 0.75)
            gp[x, y] = int(max(0, t) * 38)
    ov.paste(Image.new("RGBA", (w, h), (255, 255, 255, 255)), (0, 0), grad)
    d = ImageDraw.Draw(ov)
    # borda fina e clara (mais forte em cima), cantos arredondados como a janela
    d.rounded_rectangle([0.5, 0.5, w - 1.5, h - 1.5], radius=8, outline=(255, 255, 255, 120), width=1)
    d.line([(10, 1), (w - 10, 1)], fill=(255, 255, 255, 200), width=1)
    # reflexos de luz nos cantos (em cima à direita e embaixo à esquerda)
    flare = Image.new("RGBA", (w, h), (255, 255, 255, 0))  # base branca: o desfoque não escurece a luz
    fd = ImageDraw.Draw(flare)
    # reflexos: traços de luz finos ao longo da borda (em cima à direita e embaixo à esquerda)
    for (x0, x1, y) in ((w - 58, w - 12, 1), (12, 50, h - 2)):
        fd.line([(x0, y), (x1, y)], fill=(255, 255, 255, 255), width=1)
    glow = flare.filter(ImageFilter.GaussianBlur(2.5))
    ov = Image.alpha_composite(ov, glow)
    ov = Image.alpha_composite(ov, glow)
    ov = Image.alpha_composite(ov, flare)
    _GLASS_OVERLAY[key] = ov
    return ov


_FEATHER = {}


def _feather_mask(w, h):
    """Máscara: 255 (desfoque) no centro, caindo suave até 0 (tela nítida) na borda."""
    from PIL import Image, ImageFilter
    if (w, h) not in _FEATHER:
        m = Image.new("L", (w, h), 0)
        inset = int(min(w, h) * 0.2)
        m.paste(255, (inset, inset, w - inset, h - inset))
        _FEATHER[(w, h)] = m.filter(ImageFilter.GaussianBlur(inset * 0.6))
    return _FEATHER[(w, h)]


def _glass(shot):
    """Só o desfoque da tela de trás (sem camada, borda ou brilho)."""
    return shot


def _win_glass(root):
    """Windows 11: vidro acrílico (desfoca o que está atrás) + cantos arredondados. Retorna True se deu."""
    import ctypes
    from ctypes import wintypes
    try:
        hwnd = ctypes.windll.user32.GetParent(root.winfo_id()) or root.winfo_id()

        class ACCENT(ctypes.Structure):
            _fields_ = [("state", ctypes.c_int), ("flags", ctypes.c_int), ("color", ctypes.c_uint), ("anim", ctypes.c_int)]

        class WCAD(ctypes.Structure):
            _fields_ = [("attr", ctypes.c_int), ("data", ctypes.c_void_p), ("size", ctypes.c_size_t)]
        pref = ctypes.c_int(1)  # cantos retos: a borda some na tela (desfoque em degradê)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(wintypes.HWND(hwnd), 33, ctypes.byref(pref), ctypes.sizeof(pref))
        border = ctypes.c_uint(0xFFFFFFFE)  # sem borda (DWMWA_COLOR_NONE)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(wintypes.HWND(hwnd), 34, ctypes.byref(border), ctypes.sizeof(border))
        return True
    except Exception:
        return False


class HUD:
    def __init__(self, on_text, on_talk, on_stop, on_close):
        self.ui_q = queue.Queue()
        self.state = "boot"
        self.level = 0.0
        self.shown = 0.0
        self.t0 = time.time()
        self.caption_until = 0.0
        self._cap = ""
        self._click_pending = False
        self._moved = True
        self.on_text, self.on_talk, self.on_stop, self.on_close = on_text, on_talk, on_stop, on_close

        r = self.root = tk.Tk()
        r.title("J.A.R.V.I.S.")
        r.overrideredirect(True)
        r.attributes("-topmost", True)
        r.configure(bg=KEY)
        try:
            r.attributes("-transparentcolor", KEY)
        except tk.TclError:
            pass
        w = h = BOX
        self.box = (w, h)
        # canto direito, mais para cima
        r.geometry(f"{w}x{h}+{r.winfo_screenwidth() - w - 28}+{int(r.winfo_screenheight() * 0.42) - h // 2}")

        self.canvas = tk.Canvas(r, width=w, height=h, bg=KEY, highlightthickness=0)
        self.canvas.pack()
        self.caption = tk.Label(r, text="")  # legenda desativada (não é mostrada)
        r.update_idletasks()
        self.glass = _win_glass(r)
        r.attributes("-transparentcolor", "")
        r.configure(bg=GLASS_BG)
        self.canvas.configure(bg=GLASS_BG)
        # vidro fosco: a própria HUD fica fora das capturas de tela e o fundo é a tela de trás desfocada
        self._bg_img = None
        self._bg_item = self.canvas.create_image(0, 0, anchor="nw")
        self._bg_pending = None
        self._geo = None
        self.dorm = 0.0            # 0 = esfera formada, 1 = dissolvida (some)
        self.dorm_target = 0.0
        self.last_active = time.time()
        self.suppressed = False    # escondida de propósito (painel aberto, Jarvis dormindo)
        self.auto_hidden = False   # escondida porque dissolveu
        self.going_dark = 0.0      # momento em que começou a "desligar" (0 = não)
        self.gray = 0.0            # 0 = colorido, 1 = preto e branco
        self._exclude_from_capture()
        self._bg_thread()
        self.entry = tk.Entry(r, bg="#fbf8f1", fg="#1b2230", insertbackground=GOLD, relief="flat",
                              font=("Segoe UI", 10), justify="center")
        self.entry.bind("<Return>", self._submit)
        self.entry.bind("<Escape>", lambda e: self._hide_entry())

        c = self.canvas
        c.bind("<ButtonPress-1>", self._press)
        c.bind("<B1-Motion>", self._drag)
        c.bind("<ButtonRelease-1>", self._release)
        c.bind("<Double-Button-1>", lambda e: self._show_entry())
        c.bind("<Button-3>", self._menu)
        r.bind("<Escape>", lambda e: on_stop())

        self.menu = tk.Menu(r, tearoff=0)
        self.menu.add_command(label="Falar", command=on_talk)
        self.menu.add_command(label="Digitar", command=self._show_entry)
        self.menu.add_command(label="Parar", command=on_stop)
        self.menu.add_separator()
        self.menu.add_command(label="Desligar", command=on_close)
        self._tick()

    # ---- vidro fosco (desfoque da tela atrás) ----
    def _hwnd(self):
        import ctypes
        return ctypes.windll.user32.GetParent(self.root.winfo_id()) or self.root.winfo_id()

    def _exclude_from_capture(self):
        """Faz a própria HUD não aparecer em capturas: assim a "foto" pega só o que está atrás dela."""
        import ctypes
        try:
            self._capture_ok = bool(ctypes.windll.user32.SetWindowDisplayAffinity(self._hwnd(), 0x11))
        except Exception:
            self._capture_ok = False

    def _bg_thread(self):
        import threading

        def loop():
            from PIL import Image, ImageFilter
            try:
                import mss
                grabber = (getattr(mss, "MSS", None) or mss.mss)()  # captura rápida (~7 ms)
            except Exception:
                grabber = None
            from PIL import ImageGrab

            def grab(x0, y0, x1, y1):
                if grabber:
                    g = grabber.grab({"left": x0, "top": y0, "width": x1 - x0, "height": y1 - y0})
                    return Image.frombytes("RGB", g.size, g.bgra, "raw", "BGRX")
                return ImageGrab.grab((x0, y0, x1, y1), all_screens=True).convert("RGB")
            while True:
                time.sleep(0.012)  # o mais rápido possível (limitado pelo tempo da captura)
                try:
                    geo = self._geo  # posição vem do laço principal (Tk não pode ser lido desta thread)
                    if not self._capture_ok or not geo:
                        continue
                    x, y = geo
                    w, h = self.box
                    pad = 24  # captura um pouco além da borda: o desfoque não escurece os cantos
                    raw = grab(x - pad, y - pad, x + w + pad, y + h + pad)
                    blur = raw.resize((raw.width // 4, raw.height // 4)).filter(ImageFilter.GaussianBlur(5))
                    blur = blur.resize(raw.size, Image.BILINEAR).crop((pad, pad, pad + w, pad + h))
                    sharp = raw.crop((pad, pad, pad + w, pad + h))
                    # borda "derrete": no centro desfocado, na borda igual à tela de trás (sem corte visível)
                    self._bg_pending = Image.composite(blur, sharp, _feather_mask(w, h))
                except Exception:
                    pass
        threading.Thread(target=loop, daemon=True).start()

    def _apply_bg(self):
        img, self._bg_pending = self._bg_pending, None
        if img is None:
            return
        from PIL import ImageTk
        self._bg_img = ImageTk.PhotoImage(img)
        self.canvas.itemconfig(self._bg_item, image=self._bg_img)
        self.canvas.tag_lower(self._bg_item)

    # ---- interação ----
    def _press(self, e):
        self._drag_from = (e.x_root, e.y_root, self.root.winfo_x(), self.root.winfo_y())
        self._moved = False

    def _drag(self, e):
        x0, y0, wx, wy = self._drag_from
        dx, dy = e.x_root - x0, e.y_root - y0
        if abs(dx) + abs(dy) > 4:
            self._moved = True
        self.root.geometry(f"+{wx + dx}+{wy + dy}")

    def _release(self, e):
        if not self._moved:
            self._click_pending = True
            self.root.after(250, self._maybe_click)

    def _maybe_click(self):
        if self._click_pending and not self.entry.winfo_ismapped():
            self._click_pending = False
            self.on_talk()

    def _show_entry(self):
        self._click_pending = False
        w, h = self.box
        self.root.geometry(f"{w}x{h + 40}")
        self.entry.pack(fill="x", padx=10, pady=(4, 0), ipady=4)
        self.root.focus_force()
        self.entry.focus_set()

    def _hide_entry(self):
        self.entry.delete(0, "end")
        self.entry.pack_forget()
        w, h = self.box
        self.root.geometry(f"{w}x{h}")

    def _submit(self, e=None):
        t = self.entry.get().strip()
        self._hide_entry()
        if t:
            self.on_text(t)

    def _menu(self, e):
        self.menu.tk_popup(e.x_root, e.y_root)

    # ---- API thread-safe ----
    def set_state(self, s):
        self.ui_q.put(("state", s))

    def set_level(self, v):
        self.level = max(0.0, min(1.0, v))

    def add(self, who, text):
        self.ui_q.put(("add", (who, text)))

    def append(self, text):
        self.ui_q.put(("append", text))

    def hide_window(self):
        self.ui_q.put(("window", False))

    def sleep_out(self):
        """Desligar: perde a cor (preto e branco), dissolve e some."""
        self.ui_q.put(("sleep", True))

    def show_window(self):
        self.ui_q.put(("window", True))

    def run(self, hidden=False):
        if hidden:
            self.root.withdraw()
        self.root.mainloop()

    def close(self):
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    # ---- render ----
    def _wake_orb(self):
        """Volta a mostrar e (re)monta a esfera."""
        self.going_dark = 0.0
        self.last_active = time.time()
        self.dorm_target = 0.0
        if self.suppressed:
            return
        if self.auto_hidden or not self.root.winfo_viewable():
            self.auto_hidden = False
            self.root.deiconify()
            self.root.attributes("-topmost", True)

    def _set_caption(self, text, secs=6):
        return  # sem legenda na mini HUD
        text = " ".join(text.split())
        if len(text) > 140:
            text = "…" + text[-139:]
        self.caption.config(text=text)
        self.caption_until = time.time() + secs

    def _tick(self):
        try:
            while True:
                kind, val = self.ui_q.get_nowait()
                if kind == "window":
                    self.suppressed = not val
                    if val:
                        self._wake_orb()
                    else:
                        self.root.withdraw()
                elif kind == "sleep":
                    self.going_dark = time.time()
                elif kind == "state":
                    self.state = val
                    if val not in ("idle", "boot") and not self.going_dark:
                        self._wake_orb()
                elif kind == "add":
                    who, text = val
                    self._cap = f"“{text}”" if who == "you" else text
                    self._set_caption(self._cap)
                elif kind == "append":
                    self._cap += val
                    self._set_caption(self._cap)
        except queue.Empty:
            pass
        if self.caption_until and time.time() > self.caption_until and self.state in ("idle", "boot"):
            self.caption.config(text="")
            self.caption_until = 0.0
        try:
            self._geo = (self.root.winfo_rootx(), self.root.winfo_rooty()) if self.root.winfo_viewable() else None
        except tk.TclError:
            self._geo = None
        # desligando: 0,9 s perdendo a cor, depois dissolve e some (fica escondida até acordar)
        now = time.time()
        if self.going_dark:
            el = now - self.going_dark
            self.gray = min(1.0, el / 0.9)
            if el > 0.9:
                self.dorm_target = 1.0
            if self.dorm >= 0.999:
                self.going_dark = 0.0
                self.suppressed = True
                self.root.withdraw()
        elif self.gray > 0 and not self.suppressed:
            self.gray = max(0.0, self.gray - 0.05)
        # 20 s sem atividade: dissolve; qualquer fala/estado ativo: monta de novo
        if self.going_dark:
            pass
        elif self.state not in ("idle", "boot") or self.level > 0.08:
            self.last_active = now
            if self.dorm_target > 0:
                self._wake_orb()
        elif now - self.last_active > IDLE_DISSOLVE_S:
            self.dorm_target = 1.0
        step = 0.033 / (1.6 if self.dorm_target > self.dorm else 1.1)
        self.dorm = min(self.dorm_target, self.dorm + step) if self.dorm_target > self.dorm else max(self.dorm_target, self.dorm - step)
        fade = 1.0 - max(0.0, (self.dorm - 0.55) / 0.45)  # o vidro some no fim da dissolução
        try:
            self.root.attributes("-alpha", max(0.0, min(1.0, fade)))
        except tk.TclError:
            pass
        if self.dorm >= 0.999 and not self.auto_hidden and not self.suppressed:
            self.auto_hidden = True
            self.root.withdraw()
        if not self.root.winfo_viewable() and not self.going_dark:  # escondida: não desenha à toa
            self.root.after(120, self._tick)
            return
        self._apply_bg()
        self._draw()
        self.root.after(16, self._tick)  # ~60 quadros por segundo

    # ---- esfera de partículas (mesma ideia do painel, em versão leve) ----
    N = 220

    def _init_orb(self):
        import random
        golden = math.pi * (3 - math.sqrt(5))
        self.parts = []
        for i in range(self.N):
            y = 1 - (i / (self.N - 1)) * 2
            r = math.sqrt(1 - y * y)
            th = golden * i
            self.parts.append((math.cos(th) * r, y, math.sin(th) * r, i % 3, (i / self.N) * math.pi * 14,
                               random.random() * 100, random.random() < 0.1))
        self.items = [self.canvas.create_oval(0, 0, 0, 0, outline="", fill=GOLD) for _ in self.parts]
        self.core_items = [self.canvas.create_oval(0, 0, 0, 0, outline="", fill=GOLD) for _ in range(3)]
        self.rot = 0.0
        self.m_think = 0.0
        self.m_listen = 0.0
        self.tint = [201, 162, 74]
        self.last = time.time()

    def _hex(self, rgb):
        g = getattr(self, "gray", 0.0)
        if g > 0:
            lum = 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]
            rgb = [v + (lum - v) * g for v in rgb]
        return "#%02x%02x%02x" % tuple(max(0, min(255, int(v))) for v in rgb)

    def _draw(self):
        if not hasattr(self, "parts"):
            self._init_orb()
        c = self.canvas
        now = time.time()
        dt = min(0.1, now - self.last)
        self.last = now
        t = now - self.t0
        st = self.state
        self.shown += (self.level - self.shown) * 0.3
        lv = self.shown
        self.m_think += ((1 if st == "thinking" else 0) - self.m_think) * min(1, dt * 3)
        self.m_listen += ((1 if st == "listening" else 0) - self.m_listen) * min(1, dt * 4)
        want = {"listening": (77, 132, 255), "error": (217, 74, 92)}.get(st, (212, 174, 92))
        if st in ("idle", "boot"):
            want = (200, 162, 82)
        self.tint = [a + (b - a) * min(1, dt * 4) for a, b in zip(self.tint, want)]
        self.rot += dt * (0.25 + self.m_think * 1.2 + lv * 0.6)
        cx, cy = int(c["width"]) // 2, int(c["height"]) // 2
        R = 44 * (1 - self.m_listen * 0.12 + lv * 0.08)
        cy_, sy_ = math.cos(self.rot), math.sin(self.rot)
        tilt = 0.35
        cx_, sx_ = math.cos(tilt), math.sin(tilt)
        amp = 0.04 + lv * 0.3
        tr, tg, tb = self.tint
        for item, (px, py, pz, ring, ra, seed, blue) in zip(self.items, self.parts):
            n = math.sin(px * 3.1 + t * 1.3 + seed) * math.sin(py * 2.7 - t * 1.1)
            wave = math.sin(t * 9 - (py + 1) * 4) * lv * 0.2 if st == "speaking" else 0
            s = 1 + n * amp + wave
            x, y, z = px * s, py * s, pz * s
            if self.m_think > 0.01:  # pensando: vira três anéis em órbita
                a = ra + t * (1.2 + ring * 0.4)
                rr = 1.05 + ring * 0.12
                rx, ry, rz = math.cos(a) * rr, 0.0, math.sin(a) * rr
                ti = (0.35, 1.25, 2.2)[ring]
                ry, rz = ry * math.cos(ti) - rz * math.sin(ti), ry * math.sin(ti) + rz * math.cos(ti)
                k = self.m_think
                x, y, z = x + (rx - x) * k, y + (ry - y) * k, z + (rz - z) * k
            if self.dorm > 0.001:  # dissolvendo: cada partícula se afasta e sobe um pouco
                k = self.dorm * self.dorm
                spread = 1 + k * (1.2 + (seed % 1) * 1.6)
                x, y, z = x * spread, y * spread - k * (0.4 + (seed % 0.5)), z * spread
            x1, z1 = x * cy_ + z * sy_, -x * sy_ + z * cy_
            y2, z2 = y * cx_ - z1 * sx_, y * sx_ + z1 * cx_
            persp = 1 / max(0.7, 1.9 - z2 * 0.55)
            X, Y = cx + x1 * R * persp * 1.6, cy + y2 * R * persp * 1.6
            depth = max(0.0, min(1.0, (z2 + 1.2) / 2.4))
            r = (0.45 + depth * 1.15 + lv * 0.7) * max(0.0, 1 - self.dorm * (0.7 + (seed % 1) * 0.6))
            base = (77, 132, 255) if blue and st != "listening" else (tr, tg, tb)
            a = 0.45 + depth * 0.55  # partículas sólidas: as de trás só um pouco mais escuras
            bright = [min(255, v + 40) for v in base]
            c.coords(item, X - r, Y - r, X + r, Y + r)
            c.itemconfig(item, fill=self._hex([b * a for b in bright]))
        # núcleo brilhando
        core = (4.5 + lv * 7 + 1.0 * math.sin(t * (5 if st == "thinking" else 1.6))) * max(0.0, 1 - self.dorm * 1.6)
        for i, (k, mix) in enumerate(((2.2, 0.45), (1.4, 0.75), (0.7, 1.0))):
            rr = core * k
            col = [v * (0.35 + mix * 0.5) + 255 * (1 - (0.35 + mix * 0.5)) for v in (tr, tg, tb)] if i < 2 else (255, 250, 232)
            c.coords(self.core_items[i], cx - rr, cy - rr, cx + rr, cy + rr)
            c.itemconfig(self.core_items[i], fill=self._hex(col))
        for it in self.core_items:
            c.tag_raise(it)
