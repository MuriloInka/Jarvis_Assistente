"""Monta a ilha do escritório em escritorio_app/web (usa o esbuild da ilha). Rodar de novo depois de mexer em src."""
import json, shutil, subprocess, sys
from pathlib import Path
R = Path(__file__).parent; sys.path.insert(0, str(R.parent))
from server import seelen_key
W = R / 'web'; W.mkdir(exist_ok=True)
subprocess.run(['node', str(R.parent / 'ilha_app/node_modules/esbuild/bin/esbuild'), str(R / 'src' / 'escritorio.js'), '--bundle', '--minify', '--format=iife',
                '--target=chrome130', f'--define:__CHAVE__={json.dumps(seelen_key())}', f'--outfile={W / "index.js"}', '--log-level=warning'], check=True)
shutil.copy2(R / 'src' / 'index.css', W / 'index.css')
corpo = (R / 'src' / 'index.html').read_text(encoding='utf-8')
(W / 'index.html').write_text('<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><title>Jarvis Escritório Mini</title>'
                              '<meta http-equiv="Content-Security-Policy" content="default-src \'self\'; connect-src ws://127.0.0.1:8765; style-src \'self\'">'
                              '<link rel="stylesheet" href="index.css"></head><body>' + corpo + '<script src="index.js"></script></body></html>', encoding='utf-8')
(R / 'package.json').write_text('{"name":"jarvis-escritorio-mini","private":true,"main":"main.js"}', encoding='utf-8')
print('ilha do escritório montada em', W)
