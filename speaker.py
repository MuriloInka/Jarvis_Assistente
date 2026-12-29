"""Verificação de locutor: só aceita a voz do usuário (Resemblyzer, roda local, sem API).

Cadastro: data/voz_usuario.npy (média das "impressões de voz" de frases dele).
Recadastrar:  .venv\\Scripts\\python speaker.py          (grava 20 s do microfone padrão)
              .venv\\Scripts\\python speaker.py arquivos  (usa os .wav de data/audios)
"""
import glob
import sys
import threading

import numpy as np

import config

REF_FILE = config.DATA / "voz_usuario.npy"
SR = 16000


class Speaker:
    def __init__(self, log=print):
        self.log = log
        self.ref = None
        self.enc = None
        self.trava = threading.Lock()
        if REF_FILE.exists():
            self.ref = np.load(REF_FILE)
            from resemblyzer import VoiceEncoder
            self.enc = VoiceEncoder("cpu", verbose=False)  # pequeno; deixa a GPU para o whisper
            log(f"[voz] verificação de locutor ligada (limiar {config.SPEAKER_MIN_SIM})")
        else:
            log("[voz] sem cadastro de voz (data/voz_usuario.npy); aceitando qualquer voz")

    def similarity(self, audio):
        with self.trava:
            e = self.enc.embed_utterance(np.asarray(audio, dtype=np.float32))
        return float(e @ self.ref)

    def is_owner(self, audio):
        """True se a voz é do dono (ou se não dá para verificar: sem cadastro / áudio curto)."""
        if self.enc is None or len(audio) < SR * config.SPEAKER_MIN_S:
            return True
        s = self.similarity(audio)
        if s < config.SPEAKER_MIN_SIM:
            self.log(f"[voz] ignorado: outra voz (semelhança {s:.2f})")
            return False
        return True


def enroll(clips):
    from resemblyzer import VoiceEncoder
    enc = VoiceEncoder("cpu", verbose=False)
    embs = [enc.embed_utterance(c) for c in clips if len(c) >= SR]
    if not embs:
        raise SystemExit("nenhum trecho de fala com 1 s ou mais")
    ref = np.mean(embs, 0)
    ref /= np.linalg.norm(ref)
    np.save(REF_FILE, ref)
    print(f"cadastro salvo em {REF_FILE} ({len(embs)} trechos)")
    for i, e in enumerate(embs):
        print(f"  trecho {i}: semelhança {float(e @ ref):.2f}")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "arquivos":
        import soundfile as sf
        clips = [sf.read(p, dtype="float32")[0] for p in sorted(glob.glob(str(config.DATA / "audios" / "*.wav")))]
        enroll([c.mean(1) if c.ndim > 1 else c for c in clips])
    else:
        import sounddevice as sd
        print("Fale normalmente por 20 segundos (leia qualquer texto em voz alta)...")
        a = sd.rec(SR * 20, samplerate=SR, channels=1, dtype="float32")
        sd.wait()
        a = a[:, 0]
        enroll([a[i:i + SR * 4] for i in range(0, len(a) - SR * 4 + 1, SR * 4)])
