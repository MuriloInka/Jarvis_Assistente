"""Gera o "Instalar Jarvis.exe" (precisa de Node e do csc do Windows). Não leva data/, chaves nem memória."""
import json, os, re, shutil, subprocess, sys, tempfile, zipfile
from pathlib import Path

I = Path(__file__).resolve().parent; R = I.parent
NPM = R / "seelen"  # node_modules fixo (o TEMP é limpo pelo Windows)
SAIDA = Path.home() / "Desktop" / "Instalar Jarvis.exe"
PY = ["atalho", "brain", "escritorio", "fundo", "calc", "claude_app", "computador", "config", "copiados", "dash", "desempenho", "ears", "hud", "ilha", "jarvis", "midia", "modos", "server", "som", "speaker", "vigia_whatsapp", "voice", "weather"]
SK = []  # skills do Claude Code (em ~/.claude/skills) que quiser levar junto
t = Path(tempfile.mkdtemp()); P = t / "p"; P.mkdir()


def generico(s, esc):
    b = r"\\\\" if esc else r"\\"
    s = s.replace(str(R).replace("\\", "\\\\") if esc else str(R), "@@RAIZ@@")
    s = re.sub(rf"F:{b}Jarvis", "@@CASA@@", s)
    return s


for m in PY: shutil.copy2(R / f"{m}.py", P)
for f in ("persona.md", "agents.json", "start.bat", "dormir.bat"): shutil.copy2(R / f, P)
for d in ("app",): shutil.copytree(R / d, P / d, ignore=shutil.ignore_patterns("__pycache__", "*.bak"))
for s in SK: shutil.copytree(Path.home() / ".claude/skills" / s, P / "skills" / s, ignore=shutil.ignore_patterns("*.bak", "__pycache__"))
(P / "instalador").mkdir()
for f in ("configurar.py", "requisitos.txt", "requisitos-nvidia.txt"): shutil.copy2(I / f, P / "instalador")
(P / "skills").mkdir(exist_ok=True)
for f in [P / "agents.json", P / "modos.py", P / "persona.md", *(P / "skills").rglob("*.md")]:
    f.write_text(generico(f.read_text(encoding="utf-8"), f.suffix != ".md"), encoding="utf-8", newline="\n")
pm = (P / "persona.md").read_text(encoding="utf-8")
pm = pm.replace(" Não salve em C:, que é um SSD pequeno.", "").replace("vai no HD: ", "vai em: ")
pm = re.sub(r"está em F:\\Adobe\\[^\n(]*AfterFX\.exe \(abra com open_app\)", "se estiver instalado, abra com open_app", pm)
(P / "persona.md").write_text(pm, encoding="utf-8", newline="\n")
ag = (P / "agents.json").read_text(encoding="utf-8")
ag = re.sub(r"abra: F:\\\\Adobe\\\\.*?AfterFX\.exe \(use", "abra o After Effects (use", ag); json.loads(ag)
(P / "agents.json").write_text(ag, encoding="utf-8", newline="\n")
c = (P / "config.py").read_text(encoding="utf-8")  # num computador novo começa no modo com checagem; dá para trocar depois
(P / "config.py").write_text(re.sub(r'PERMISSION_MODE = "bypassPermissions".*', 'PERMISSION_MODE = "auto"', c), encoding="utf-8", newline="\n")
pronto = P / "seelen" / "pronto"
for w in ("nucleo", "nervo", "ilha", "escritorio"):
    d = pronto / "widgets" / f"jarvis-{w}"; d.mkdir(parents=True)
    subprocess.run(["node", str(NPM / "node_modules/esbuild/bin/esbuild"), str(R / "seelen/src" / w / "index.js"), "--bundle", "--minify", "--format=iife", "--target=chrome120",
                    '--define:__CHAVE__="@@CHAVE_SEELEN@@"', f"--outfile={d / 'index.js'}", "--log-level=warning"], check=True, env={**os.environ, "NODE_PATH": str(NPM / "node_modules")})
    for f in ("index.html", "index.css", "metadata.yml"): shutil.copy2(R / "seelen/src" / w / f, d / f)
shutil.copytree(R / "seelen/src/tema", pronto / "tema")
(pronto / "plugin").mkdir()
m = (R / "seelen/montar.py").read_text(encoding="utf-8")
(pronto / "plugin/metadata.yml").write_text(re.search(r"novo = \(f'''(.*?)'''\)", m, re.S).group(1), encoding="utf-8", newline="\n")
shutil.copy2(R / "seelen/barra-padrao.yml", P / "seelen")
cfg = json.loads((Path(os.environ["APPDATA"]) / "com.seelen.seelen-ui/settings.json").read_text(encoding="utf-8-sig"))["byWidget"]
aj = {w: {k: v for k, v in cfg[w].items() if not k.startswith("$")} for w in ("@seelen/fancy-toolbar", "@seelen/weg")}
aj.update({w: {"enabled": True} for w in ("@jarvis/nervo", "@jarvis/ilha", "@jarvis/escritorio")})
aj["@jarvis/nucleo"] = {"enabled": False}
aj["@seelen/flyouts"] = {"enabled": True, "showMediaPlayerChange": False}  # a música já aparece na ilha  # só a ilha: a esfera solta na tela ficava repetida
(pronto / "ajustes.json").write_text(json.dumps(aj, indent=1), encoding="utf-8")
# trava: nada pessoal nem chave no pacote
app = json.loads((R / "data/app.json").read_text(encoding="utf-8")); seg = [v for v in app.values() if isinstance(v, str) and len(v) > 8]
for f in P.rglob("*"):
    if f.is_file():
        b = f.read_bytes()
        for s in seg + [Path.home().name, "F:\\Jarvis", "F:\\\\Jarvis"]:
            if s.encode() in b: sys.exit(f"PARADO: {f.relative_to(P)} contém dado deste PC")
z = t / "pacote.zip"
with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as q:
    for f in P.rglob("*"):
        if f.is_file(): q.write(f, f.relative_to(P).as_posix())
(t / "instalar.ps1").write_text((I / "instalar.ps1").read_text(encoding="utf-8"), encoding="utf-8-sig")
subprocess.run([r"C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe", "/nologo", "/target:exe", "/platform:anycpu", f"/win32icon:{R / 'app/jarvis.ico'}",
                f"/resource:{z},pacote.zip", f"/resource:{t / 'instalar.ps1'},instalar.ps1", f"/out:{SAIDA}", str(I / "Instalador.cs")], check=True)
print(SAIDA, SAIDA.stat().st_size // 1024, "KB"); shutil.rmtree(t)
