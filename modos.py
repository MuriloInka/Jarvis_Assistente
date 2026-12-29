"""Modos de trabalho por voz: abrem o que a situação pede e mudam a cor do Jarvis no Seelen."""
import json
import os
import re
import webbrowser

import config

ARQ = config.DATA / "modos.json"
PADRAO = {
    "trabalho": {"nome": "trabalho", "cor": "#8a5cf0", "abrir": ["https://example.com/"]},
    "estudo": {"nome": "estudo", "cor": "#4aa3ff", "abrir": ["https://example.edu/"]},
    "design": {"nome": "design", "cor": "#ff8a3d", "abrir": ["https://www.behance.net/"]},
    "foco": {"nome": "foco", "cor": "#4fd1a5", "abrir": []},
    "normal": {"nome": "normal", "cor": "#d8b25a", "abrir": []},
}
ALIAS = {"serviço": "trabalho",
         "estudar": "estudo", "estudos": "estudo", "faculdade": "estudo", "padrao": "normal"}
atual = {"id": "normal"}


def modos():
    if not ARQ.exists():
        ARQ.write_text(json.dumps(PADRAO, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        return json.loads(ARQ.read_text(encoding="utf-8"))
    except ValueError:
        return PADRAO


def comando(n):
    m = re.search(r"\bmodo (?:de |do |da )?(\w+)$", n)
    if not m or len(n) > 45:
        return None
    k = ALIAS.get(m.group(1), m.group(1))
    return k if k in modos() else None


def cor():
    return modos().get(atual["id"], PADRAO["normal"]).get("cor", "#d8b25a")


def ativar(k, jarvis=None):
    m = modos()[k]
    atual["id"] = k
    for x in m.get("abrir", []):
        webbrowser.open(x) if x.startswith("https://") else os.path.exists(x) and os.startfile(x)
    for ui in list(getattr(jarvis, "remote_uis", [])):
        if hasattr(ui, "set_modo"):
            ui.set_modo(m["nome"], cor())
    return f"Modo {m['nome']} ativado."
