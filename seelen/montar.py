"""Compila os widgets do Jarvis e instala no Seelen (precisa de Node)."""
import json, os, shutil, subprocess, sys
from pathlib import Path
R = Path(__file__).parent; sys.path.insert(0, str(R.parent))
from server import seelen_key
NPM = R  # node_modules fica em seelen/ (o TEMP é limpo pelo Windows)
DEST = Path(os.environ['APPDATA']) / 'com.seelen.seelen-ui'
k = seelen_key()
for w in ('nucleo', 'nervo', 'ilha', 'escritorio'):
    d = DEST / 'widgets' / f'jarvis-{w}'; d.mkdir(parents=True, exist_ok=True)
    subprocess.run(['node', str(NPM / 'node_modules/esbuild/bin/esbuild'), str(R / 'src' / w / 'index.js'), '--bundle', '--minify', '--format=iife', '--target=chrome120',
                    f'--define:__CHAVE__={json.dumps(k)}', f'--outfile={d / "index.js"}', '--log-level=warning'],
                   check=True, env={**os.environ, 'NODE_PATH': str(NPM / 'node_modules')})
    for f in ('index.html', 'index.css', 'metadata.yml'): shutil.copy2(R / 'src' / w / f, d / f)
shutil.copytree(R / 'src' / 'tema', DEST / 'themes' / 'jarvis-vidro', dirs_exist_ok=True)
p = DEST / 'plugins' / 'jarvis-barra'; p.mkdir(parents=True, exist_ok=True)
novo = (f'''id: "@jarvis/barra"
metadata:
  displayName: Jarvis
  description: Estado do Jarvis na barra.
icon: PiBrainFill
target: "@seelen/fancy-toolbar"
plugin:
  scopes: []
  template: 'return [icon("PiBrainFill"), " Jarvis"]'
  tooltip: 'return "Abrir o Jarvis"'
  onClickV2: trigger("@jarvis/nervo");
''')
# regravar o plugin com o Seelen aberto faz a barra perder itens: só grava se mudou
m = p / 'metadata.yml'
if not m.exists() or m.read_text(encoding='utf-8') != novo: m.write_text(novo, encoding='utf-8')
print('instalado em', DEST)
