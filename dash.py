"""Dados do painel de tela cheia: sistema, clima por hora, notícias, tarefas, timers e mídia.
Tudo local ou de fontes grátis sem chave."""
import ctypes
import json
import re
import subprocess
import threading
import time
import urllib.request
import uuid
import xml.etree.ElementTree as ET
from html import unescape

import psutil

import config

TASKS = config.DATA / "tarefas.json"
NEWS_FEEDS = [("g1", "https://g1.globo.com/rss/g1/"),
              ("BBC Brasil", "https://feeds.bbci.co.uk/portuguese/rss.xml")]
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


# ---------------------------------------------------------------- sistema
_net_prev = None


def system():
    global _net_prev
    vm = psutil.virtual_memory()
    du = psutil.disk_usage("C:\\")
    net = psutil.net_io_counters()
    now = time.time()
    up = down = 0.0
    if _net_prev:
        dt = max(0.1, now - _net_prev[0])
        up = (net.bytes_sent - _net_prev[1]) / dt
        down = (net.bytes_recv - _net_prev[2]) / dt
    _net_prev = (now, net.bytes_sent, net.bytes_recv)
    out = {
        "cpu": psutil.cpu_percent(interval=None),
        "ram": vm.percent, "ram_used": round(vm.used / 2**30, 1), "ram_total": round(vm.total / 2**30, 1),
        "disk": du.percent, "disk_free": round(du.free / 2**30),
        "up": up, "down": down,
        "uptime": int(now - psutil.boot_time()),
        "gpu": gpu(),
    }
    try:
        b = psutil.sensors_battery()
        if b:
            out["battery"] = {"pct": b.percent, "plugged": b.power_plugged}
    except Exception:
        pass
    return out


_gpu_cache = (0.0, None)


def gpu():
    global _gpu_cache
    if time.time() - _gpu_cache[0] < 2:
        return _gpu_cache[1]
    try:
        r = subprocess.run(["nvidia-smi", "--query-gpu=name,utilization.gpu,memory.used,memory.total,temperature.gpu",
                            "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=3,
                           creationflags=_NO_WINDOW).stdout.strip().split(", ")
        g = {"name": r[0].replace("NVIDIA GeForce ", ""), "util": float(r[1]), "mem": float(r[2]),
             "mem_total": float(r[3]), "temp": float(r[4])}
    except Exception:
        g = None
    _gpu_cache = (time.time(), g)
    return g


# ---------------------------------------------------------------- clima por hora
_weather_cache = (0.0, None)


def weather_full():
    """Agora + próximas 12 horas + próximos 5 dias (cache de 15 min)."""
    global _weather_cache
    if time.time() - _weather_cache[0] < 900 and _weather_cache[1]:
        return _weather_cache[1]
    import weather as w
    try:
        city, lat, lon = w.locate()
        d = w._get(f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}"
                   "&current=temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,wind_speed_10m"
                   "&hourly=temperature_2m,precipitation_probability,weather_code"
                   "&daily=temperature_2m_max,temperature_2m_min,precipitation_probability_max,weather_code,sunrise,sunset"
                   "&timezone=auto&forecast_days=6")
        cur = d["current"]
        hrs = d["hourly"]
        now_h = cur["time"][:13]
        i0 = next((i for i, t in enumerate(hrs["time"]) if t[:13] >= now_h), 0)
        hourly = [{"t": hrs["time"][i][11:16], "temp": round(hrs["temperature_2m"][i]),
                   "rain": hrs["precipitation_probability"][i], "code": hrs["weather_code"][i]}
                  for i in range(i0, min(i0 + 12, len(hrs["time"])))]
        dd = d["daily"]
        days = [{"date": dd["time"][i], "max": round(dd["temperature_2m_max"][i]), "min": round(dd["temperature_2m_min"][i]),
                 "rain": dd["precipitation_probability_max"][i], "code": dd["weather_code"][i]}
                for i in range(len(dd["time"]))]
        res = {"city": city, "temp": round(cur["temperature_2m"]), "feels": round(cur["apparent_temperature"]),
               "humidity": cur["relative_humidity_2m"], "wind": round(cur["wind_speed_10m"]),
               "code": cur["weather_code"], "desc": w.WMO.get(cur["weather_code"], "—"),
               "sunrise": dd["sunrise"][0][11:16], "sunset": dd["sunset"][0][11:16],
               "hourly": hourly, "days": days}
        _weather_cache = (time.time(), res)
        return res
    except Exception:
        return _weather_cache[1]


# ---------------------------------------------------------------- notícias
_news_cache = (0.0, [])


def news(limit=12):
    """Manchetes de RSS grátis (cache de 10 min)."""
    global _news_cache
    if time.time() - _news_cache[0] < 600 and _news_cache[1]:
        return _news_cache[1]
    items = []
    for src, url in NEWS_FEEDS:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 jarvis"})
            root = ET.fromstring(urllib.request.urlopen(req, timeout=8).read())
            for it in root.iter("item"):
                title = unescape((it.findtext("title") or "").strip())
                if title:
                    items.append({"src": src, "title": re.sub(r"\s+", " ", title),
                                  "link": (it.findtext("link") or "").strip(),
                                  "date": (it.findtext("pubDate") or "")[:22]})
                if sum(1 for x in items if x["src"] == src) >= limit // len(NEWS_FEEDS) + 2:
                    break
        except Exception:
            continue
    # intercala as fontes
    by = {s: [x for x in items if x["src"] == s] for s, _ in NEWS_FEEDS}
    mixed = [x for pair in zip(*by.values()) for x in pair] or items
    _news_cache = (time.time(), mixed[:limit])
    return _news_cache[1]


# ---------------------------------------------------------------- tarefas
_tlock = threading.Lock()


def tasks():
    try:
        return json.loads(TASKS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def _save_tasks(ts):
    TASKS.write_text(json.dumps(ts, ensure_ascii=False, indent=1), encoding="utf-8")


def task_add(text):
    with _tlock:
        ts = tasks()
        ts.append({"id": uuid.uuid4().hex[:8], "text": text.strip(), "done": False, "at": time.strftime("%Y-%m-%d %H:%M")})
        _save_tasks(ts)
    return ts


def task_toggle(tid):
    with _tlock:
        ts = tasks()
        for t in ts:
            if t["id"] == tid:
                t["done"] = not t["done"]
        _save_tasks(ts)
    return ts


def task_remove(tid):
    with _tlock:
        ts = [t for t in tasks() if t["id"] != tid]
        _save_tasks(ts)
    return ts


def task_clear_done():
    with _tlock:
        ts = [t for t in tasks() if not t["done"]]
        _save_tasks(ts)
    return ts


# ---------------------------------------------------------------- timers
class Timers:
    """Timers e pomodoro. on_done(label) é chamado quando um acaba."""

    def __init__(self, on_done):
        self.on_done = on_done
        self.items = {}
        self.lock = threading.Lock()
        threading.Thread(target=self._loop, daemon=True).start()

    def add(self, seconds, label="Timer"):
        tid = uuid.uuid4().hex[:6]
        with self.lock:
            self.items[tid] = {"id": tid, "label": label, "end": time.time() + seconds, "total": seconds}
        return tid

    def cancel(self, tid=None):
        with self.lock:
            if tid:
                self.items.pop(tid, None)
            else:
                self.items.clear()

    def list(self):
        now = time.time()
        with self.lock:
            return [{"id": t["id"], "label": t["label"], "left": max(0, int(t["end"] - now)), "total": t["total"]}
                    for t in sorted(self.items.values(), key=lambda x: x["end"])]

    def _loop(self):
        while True:
            time.sleep(0.5)
            now = time.time()
            done = []
            with self.lock:
                for tid, t in list(self.items.items()):
                    if t["end"] <= now:
                        done.append(t)
                        del self.items[tid]
            for t in done:
                try:
                    self.on_done(t["label"])
                except Exception:
                    pass


def parse_duration(text):
    """'25 minutos', '1 hora e meia', '90 segundos', 'meia hora' -> segundos (ou None)."""
    n = text.lower()
    words = {"um": 1, "uma": 1, "dois": 2, "duas": 2, "tres": 3, "três": 3, "quatro": 4, "cinco": 5, "seis": 6,
             "sete": 7, "oito": 8, "nove": 9, "dez": 10, "quinze": 15, "vinte": 20, "trinta": 30, "quarenta": 40,
             "quarenta e cinco": 45, "cinquenta": 50, "sessenta": 60, "noventa": 90}
    for w_, v in sorted(words.items(), key=lambda x: -len(x[0])):
        n = re.sub(rf"\b{w_}\b", str(v), n)
    if "meia hora" in n:
        n = n.replace("meia hora", "30 minutos")
    total = 0
    for val, unit in re.findall(r"(\d+(?:[.,]\d+)?)\s*(h|hora|horas|min|minuto|minutos|s|seg|segundo|segundos)\b", n):
        v = float(val.replace(",", "."))
        total += v * (3600 if unit.startswith("h") else 60 if unit.startswith("min") else 1)
    if re.search(r"\bhoras?\b.*\be meia\b", n):
        total += 1800
    return int(total) or None


# ---------------------------------------------------------------- cotações (instantâneo, grátis)
COINS = {"dolar": ("USD", "dólar"), "euro": ("EUR", "euro"), "bitcoin": ("BTC", "bitcoin"),
         "libra": ("GBP", "libra"), "peso": ("ARS", "peso argentino")}


def quote(coin):
    """'dolar' -> frase falada com a cotação atual em reais."""
    code, name = COINS[coin]
    req = urllib.request.Request(f"https://economia.awesomeapi.com.br/json/last/{code}-BRL",
                                 headers={"User-Agent": "jarvis"})
    d = json.loads(urllib.request.urlopen(req, timeout=5).read())[f"{code}BRL"]
    v, pct = float(d["bid"]), float(d["pctChange"])
    if v >= 1000:
        valor = f"{v:,.0f}".replace(",", ".") + " reais"
    else:
        reais, cent = int(v), round((v - int(v)) * 100)
        valor = f"{reais} rea{'l' if reais == 1 else 'is'}" + (f" e {cent} centavos" if cent else "")
    p = f"{abs(pct):.1f}".replace(".", ",")
    tend = f"em alta de {p} por cento" if pct > 0.05 else f"em queda de {p} por cento" if pct < -0.05 else "estável"
    return f"O {name} está {valor}, {tend} hoje."


# ---------------------------------------------------------------- mídia (teclas multimídia do Windows)
_KEYS = {"playpause": 0xB3, "next": 0xB0, "prev": 0xB1, "vol_up": 0xAF, "vol_down": 0xAE, "mute": 0xAD}


def media(action, times=1):
    vk = _KEYS.get(action)
    if vk is None:
        return False
    for _ in range(times):
        ctypes.windll.user32.keybd_event(vk, 0, 0, 0)
        ctypes.windll.user32.keybd_event(vk, 0, 2, 0)
    return True


def panel_context(j=None):
    """Texto curto com o que o painel está mostrando agora (notícias, clima, tarefas, timers)."""
    linhas = []
    try:
        ns = news(12)
        if ns:
            linhas.append("Notícias na tela (na ordem):")
            linhas += [f"{i}. [{n['src']}] {n['title']}" for i, n in enumerate(ns, 1)]
    except Exception:
        pass
    try:
        w = weather_full()
        if w:
            prox = ", ".join(f"{h['t'][:2]}h {h['temp']}°{(' ' + str(h['rain']) + '% chuva') if h['rain'] >= 30 else ''}"
                             for h in w["hourly"][:8])
            dias = ", ".join(f"{d['date'][5:]} {d['max']}/{d['min']}° {d['rain']}% chuva" for d in w["days"][1:5])
            linhas.append(f"Clima em {w['city']}: agora {w['temp']}°, {w['desc']}, sensação {w['feels']}°, "
                          f"umidade {w['humidity']}%. Próximas horas: {prox}. Próximos dias: {dias}.")
    except Exception:
        pass
    ts = [t["text"] for t in tasks() if not t["done"]]
    linhas.append("Tarefas pendentes: " + ("; ".join(ts) if ts else "nenhuma") + ".")
    if j is not None and getattr(j, "timers", None):
        tl = j.timers.list()
        if tl:
            linhas.append("Timers: " + "; ".join(f"{t['label']} faltam {t['left'] // 60}min{t['left'] % 60:02d}s" for t in tl) + ".")
    return "\n".join(linhas)


def snapshot(j):
    """Tudo que o painel mostra, de uma vez."""
    return {"system": system(), "timers": j.timers.list() if getattr(j, "timers", None) else [],
            "tasks": tasks(), "model": j.brain.model, "sleeping": j.sleeping,
            "phones": len(j.server.sessions) if getattr(j, "server", None) else 0}
