"""Compila a ilha (sem Seelen) para ilha_app/web. Rodar de novo depois de mexer em ilha_app/src."""
import json, os, shutil, subprocess, sys
from pathlib import Path
R = Path(__file__).parent; sys.path.insert(0, str(R.parent))
from server import seelen_key
W = R / 'web'; W.mkdir(exist_ok=True)
subprocess.run(['node', str(R / 'node_modules/esbuild/bin/esbuild'), str(R / 'src' / 'index.js'), '--bundle', '--minify', '--format=iife', '--target=chrome130',
                f'--define:__CHAVE__={json.dumps(seelen_key())}', f'--outfile={W / "index.js"}', '--log-level=warning'], check=True)
shutil.copy2(R / 'src' / 'index.css', W / 'index.css')
corpo = (R / 'src' / 'index.html').read_text(encoding='utf-8')
(W / 'index.html').write_text('<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><title>Jarvis Ilha</title>'
                              '<meta http-equiv="Content-Security-Policy" content="default-src \'self\'; img-src \'self\' data: https:; connect-src ws://127.0.0.1:8765 http://127.0.0.1:8765 https:; style-src \'self\' \'unsafe-inline\'; font-src \'self\' data:">'
                              '<link rel="stylesheet" href="index.css"></head><body>' + corpo + '<script src="index.js"></script></body></html>', encoding='utf-8')
print('ilha montada em', W)
