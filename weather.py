"""Clima grátis e sem chave: localização pelo IP (ipapi) + previsão Open-Meteo."""
import json
import urllib.request

import config

WMO = {0: "céu limpo", 1: "predominantemente limpo", 2: "parcialmente nublado", 3: "nublado",
       45: "neblina", 48: "neblina", 51: "garoa fraca", 53: "garoa", 55: "garoa forte",
       61: "chuva fraca", 63: "chuva", 65: "chuva forte", 66: "chuva congelante", 67: "chuva congelante",
       71: "neve fraca", 73: "neve", 75: "neve forte", 80: "pancadas de chuva", 81: "pancadas de chuva",
       82: "pancadas fortes de chuva", 95: "trovoadas", 96: "trovoadas com granizo", 99: "trovoadas com granizo"}


def _get(url, timeout=6, tries=3):
    req = urllib.request.Request(url, headers={"User-Agent": "jarvis-assistente/1.0"})
    for i in range(tries):  # a internet às vezes oscila
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode())
        except Exception:
            if i == tries - 1:
                raise


PLACES = config.DATA / "locais.json"


_net_cache = (0.0, None)


def network_id():
    """Rede atual (cache de 5 min: detectar abre o PowerShell, que é lento)."""
    import time
    global _net_cache
    if time.time() - _net_cache[0] < 300 and _net_cache[1]:
        return _net_cache[1]
    nid = _network_id()
    _net_cache = (time.time(), nid)
    return nid


def _network_id():
    """Identifica a rede atual: nome do Wi-Fi, ou MAC do roteador (funciona no cabo também)."""
    import re
    import subprocess
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        out = subprocess.run(["netsh", "wlan", "show", "interfaces"], capture_output=True, text=True,
                             timeout=5, creationflags=flags).stdout
        m = re.search(r"^\s*SSID\s*:\s*(.+)$", out, re.M)
        if m and m.group(1).strip():
            return "wifi:" + m.group(1).strip()
    except Exception:
        pass
    try:
        ps = ("$g=(Get-NetRoute -DestinationPrefix 0.0.0.0/0 | Sort-Object RouteMetric | Select-Object -First 1).NextHop;"
              "(Get-NetNeighbor -IPAddress $g -ErrorAction SilentlyContinue | Select-Object -First 1).LinkLayerAddress")
        mac = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True,
                             timeout=10, creationflags=flags).stdout.strip()
        if mac:
            return "router:" + mac.upper()
    except Exception:
        pass
    return None


def _places():
    try:
        return json.loads(PLACES.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def remember_place(city):
    """Associa a rede atual a uma cidade ("estou em Porto Alegre")."""
    nid = network_id()
    if not nid:
        return False
    p = _places()
    p[nid] = city
    PLACES.write_text(json.dumps(p, ensure_ascii=False, indent=1), encoding="utf-8")
    return True


def current_city():
    return _places().get(network_id() or "", config.CITY)


def geocode(city):
    """'Cidade, Estado' -> (nome, lat, lon), preferindo o estado indicado (padrão RS)."""
    name, _, state = city.partition(",")
    state = (state.strip() or config.DEFAULT_STATE).lower()
    res = _get("https://geocoding-api.open-meteo.com/v1/search?count=10&language=pt&name="
               + urllib.parse.quote(name.strip())).get("results", [])
    if not res:
        raise RuntimeError(f"cidade não encontrada: {city}")
    br = [r for r in res if r.get("country_code") == "BR"] or res
    best = next((r for r in br if (r.get("admin1") or "").lower() == state), br[0])
    return best["name"], best["latitude"], best["longitude"]


def locate():
    return geocode(current_city())


def today():
    """Resumo do clima de hoje, em texto falável. None se falhar."""
    try:
        city, lat, lon = locate()
        d = _get(f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}"
                 "&current=temperature_2m,weather_code"
                 "&daily=temperature_2m_max,temperature_2m_min,precipitation_probability_max,weather_code"
                 "&timezone=auto&forecast_days=1")
        cur, day = d["current"], d["daily"]
        return (f"Em {city}: agora {round(cur['temperature_2m'])} graus, {WMO.get(cur['weather_code'], 'tempo variável')}. "
                f"Hoje mínima de {round(day['temperature_2m_min'][0])} e máxima de {round(day['temperature_2m_max'][0])} graus, "
                f"{WMO.get(day['weather_code'][0], 'tempo variável')}, "
                f"{day['precipitation_probability_max'][0]} por cento de chance de chuva.")
    except Exception:
        return None


import urllib.parse  # noqa: E402  (usado em locate)

if __name__ == "__main__":
    print(today())
