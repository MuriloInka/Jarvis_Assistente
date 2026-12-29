"""Ajusta o Jarvis a este computador: caminhos, widgets e configuração do Seelen."""
import json, os, shutil, sys
from pathlib import Path

R = Path(__file__).resolve().parent.parent
CASA = Path.home() / "Jarvis"
MARCA = "@@CHAVE_SEELEN@@"


def caminhos():
    for f in [R / "agents.json", R / "modos.py", R / "persona.md", *(R / "skills").rglob("*.md")]:
        s = f.read_text(encoding="utf-8")
        esc = f.suffix in (".json", ".py")
        v = lambda p: str(p).replace("\\", "\\\\") if esc else str(p)
        for a, b in (("@@RAIZ@@", v(R)), ("@@CASA@@", v(CASA))):
            s = s.replace(a, b)
        f.write_text(s, encoding="utf-8", newline="\n")
    for p in ("Videos", "Projetos", "Design", "Mashups"):
        (CASA / p).mkdir(parents=True, exist_ok=True)
    d = R / "data"
    d.mkdir(exist_ok=True)
    (d / "mcp_jarvis.json").write_text(json.dumps({"mcpServers": {"computador": {
        "command": str(R / ".venv/Scripts/python.exe"), "args": [str(R / "computador.py")]}}}, indent=1), encoding="utf-8")


def placa(nvidia):
    """Sem placa NVIDIA, usa um modelo de voz mais leve."""
    if nvidia:
        return
    c = R / "config.py"
    s = c.read_text(encoding="utf-8").replace('WHISPER_MODEL = "small"', 'WHISPER_MODEL = "base"').replace('WHISPER_DEVICE = "auto"', 'WHISPER_DEVICE = "cpu"')
    c.write_text(s, encoding="utf-8", newline="\n")


def skills():
    for s in (R / "skills").iterdir():
        alvo = Path.home() / ".claude" / "skills" / s.name
        if not alvo.exists():  # nunca troca uma skill que já existe
            shutil.copytree(s, alvo)


def seelen(dest):
    sys.path.insert(0, str(R))
    from server import seelen_key
    k = seelen_key()
    for w in (R / "seelen" / "pronto" / "widgets").iterdir():
        shutil.copytree(w, dest / "widgets" / w.name, dirs_exist_ok=True)
        j = dest / "widgets" / w.name / "index.js"
        s = j.read_text(encoding="utf-8")
        assert MARCA in s, f"{w.name} sem marcador"
        j.write_text(s.replace(MARCA, k), encoding="utf-8", newline="\n")
    shutil.copytree(R / "seelen" / "pronto" / "tema", dest / "themes" / "jarvis-vidro", dirs_exist_ok=True)
    shutil.copytree(R / "seelen" / "pronto" / "plugin", dest / "plugins" / "jarvis-barra", dirs_exist_ok=True)
    f = dest / "settings.json"
    s = json.loads(f.read_text(encoding="utf-8-sig")) if f.exists() else {}
    copia = dest / "settings-antes-do-jarvis.json"
    if f.exists() and not copia.exists():
        shutil.copy2(f, copia)
    t = s.setdefault("activeThemes", ["@default/theme"])
    if "@jarvis/vidro" not in t:
        t.append("@jarvis/vidro")
    b = s.setdefault("byWidget", {})
    for w, v in json.loads((R / "seelen" / "pronto" / "ajustes.json").read_text(encoding="utf-8")).items():
        b.setdefault(w, {}).update(v)
    f.write_text(json.dumps(s, ensure_ascii=False, indent=2), encoding="utf-8")
    for nome, pasta in (("barra-padrao.yml", "seelen-fancy-toolbar"),):
        a = dest / "data" / pasta / "state.yml"
        a.parent.mkdir(parents=True, exist_ok=True)
        if a.exists() and not a.with_suffix(".antes-do-jarvis").exists():
            shutil.copy2(a, a.with_suffix(".antes-do-jarvis"))
        shutil.copy2(R / "seelen" / nome, a)
    d = dest / "data" / "seelen-weg" / "state.yml"  # o player fica só na ilha
    if d.exists():
        import yaml
        y = yaml.safe_load(d.read_text(encoding="utf-8")) or {}
        for lado in ("left", "center", "right"):
            y[lado] = [i for i in y.get(lado) or [] if i.get("type") != "Media"]
        d.write_text(yaml.safe_dump(y, allow_unicode=True, sort_keys=False), encoding="utf-8")


def modelos():
    from openwakeword.utils import download_models
    download_models(["hey_jarvis_v0.1"])
    sys.path.insert(0, str(R))
    import config
    from faster_whisper import download_model
    download_model(config.WHISPER_MODEL)


if __name__ == "__main__":
    a = sys.argv[1]
    if a == "base":
        placa(sys.argv[2] == "1"); caminhos(); modelos()
    elif a == "skills":
        skills()
    elif a == "seelen":
        seelen(Path(sys.argv[2]) if len(sys.argv) > 2 else Path(os.environ["APPDATA"]) / "com.seelen.seelen-ui")
    print("ok:", a)
