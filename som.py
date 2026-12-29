"""Medidor do som que sai do PC (loopback WASAPI): 5 faixas do grave ao agudo, de 0 a 1.

Nada é gravado: cada bloco vira cinco números e é descartado. Só roda enquanto alguém pede."""
import threading
import time

import numpy as np

SR, BLOCO = 48000, 960          # 20 ms
FAIXAS = [(40, 130), (130, 400), (400, 1400), (1400, 4500), (4500, 14000)]
_JAN = 2048
_HANN = np.hanning(_JAN).astype(np.float32)
_F = np.fft.rfftfreq(_JAN, 1 / SR)
_IDX = [np.flatnonzero((_F >= a) & (_F < b)) for a, b in FAIXAS]
PISO_DB, TOPO_DB = -62.0, -7.0
CURVA = 2.2  # som médio fica baixo; só o alto enche a barra
REALCE = np.array([3.0, 2.0, 5.0, 10.0, 17.0])  # agudos têm menos energia: compensa para o olho


def faixas(janela):
    """Nível de cada faixa (0 a 1) de uma janela mono de 2048 amostras."""
    e = np.abs(np.fft.rfft(janela * _HANN)) / (_JAN / 4)
    db = np.array([20 * np.log10(np.sqrt(np.sum(e[i] ** 2)) + 1e-7) for i in _IDX])
    rms = 20 * np.log10(np.sqrt(np.mean(janela ** 2)) + 1e-7)
    if rms < -72:  # silêncio de verdade: não amplifica ruído
        return [0.0] * 5
    return (np.clip((db + REALCE - PISO_DB) / (TOPO_DB - PISO_DB), 0, 1) ** CURVA).round(3).tolist()


class Medidor:
    def __init__(self, log=print):
        self.log = log
        self.alvos = set()
        self.trava = threading.Lock()
        self.vivo = False

    def liga(self, ui):
        with self.trava:
            self.alvos.add(ui)
            if not self.vivo:
                self.vivo = True
                threading.Thread(target=self._laco, daemon=True).start()

    def desliga(self, ui):
        with self.trava:
            self.alvos.discard(ui)

    def _laco(self):
        import ctypes
        falhas = 0
        com = False
        try:
            import soundcard as sc  # antes do COM desta thread: ele reclama se já estiver ligado
            com = ctypes.windll.ole32.CoInitializeEx(None, 0) in (0, 1)
            while self.alvos:
                try:
                    nome = sc.default_speaker().id
                    mic = sc.get_microphone(nome, include_loopback=True)
                    buf = np.zeros(_JAN, dtype=np.float32)
                    prox = time.time() + 4
                    with mic.recorder(samplerate=SR, channels=2, blocksize=BLOCO) as r:
                        falhas, zeros = 0, 0
                        while self.alvos:
                            x = r.record(numframes=BLOCO).mean(axis=1).astype(np.float32)
                            buf = np.concatenate([buf[len(x):], x])
                            f = faixas(buf)
                            zeros = zeros + 1 if not any(f) else 0
                            if zeros < 3 or zeros % 25 == 0:
                                for ui in list(self.alvos):
                                    ui.send({"type": "som", "f": f})
                            if time.time() > prox:
                                prox = time.time() + 4
                                if sc.default_speaker().id != nome:
                                    break  # trocou de fone ou caixa
                except Exception as e:
                    falhas += 1
                    self.log(f"[som] {str(e)[:90]}")
                    if falhas > 5:
                        break
                    time.sleep(2)
        except Exception as e:
            self.log(f"[som] indisponível: {str(e)[:90]}")
        finally:
            with self.trava:
                self.vivo = False
            if com:
                ctypes.windll.ole32.CoUninitialize()


_unico = None


def medidor(log=print):
    global _unico
    _unico = _unico or Medidor(log)
    return _unico
