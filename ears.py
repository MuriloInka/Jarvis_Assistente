"""Ouvido: microfone contínuo, wake word "Jarvis", gravação da frase e transcrição."""
import os
import collections
import queue
import re
import sys
import threading
import time
from pathlib import Path

import numpy as np
import sounddevice as sd

import config

SR = 16000
FRAME = 1280  # 80 ms, o que o openWakeWord espera


def _add_cuda_dlls():
    """Expõe as DLLs CUDA instaladas via pip (cublas/cudnn) para o ctranslate2."""
    base = Path(sys.prefix) / "Lib" / "site-packages" / "nvidia"
    if not base.exists():
        return
    for b in base.glob("*/bin"):
        try:
            os.add_dll_directory(str(b))
        except OSError:
            pass
        os.environ["PATH"] = str(b) + os.pathsep + os.environ["PATH"]


class Transcriber:
    def __init__(self, log=print):
        self.trava = threading.Lock()
        _add_cuda_dlls()
        from faster_whisper import WhisperModel
        self.log = log
        tries = []
        if config.WHISPER_DEVICE in ("auto", "cuda"):
            tries += [("cuda", "int8_float16"), ("cuda", "float32")]
        if config.WHISPER_DEVICE in ("auto", "cpu"):
            tries += [("cpu", "int8")]
        last = None
        for dev, ct in tries:
            try:
                self.model = WhisperModel(config.WHISPER_MODEL, device=dev, compute_type=ct)
                # aquece (e valida que a GPU funciona de verdade)
                list(self.model.transcribe(np.zeros(SR, dtype=np.float32), language="pt")[0])
                self.device = f"{dev}/{ct}"
                log(f"[ouvido] whisper {config.WHISPER_MODEL} em {self.device}")
                break
            except Exception as e:
                last = e
                log(f"[ouvido] {dev}/{ct} indisponível: {str(e)[:120]}")
        else:
            raise RuntimeError(f"whisper não carregou: {last}")
        self.speaker = None
        if config.SPEAKER_VERIFY:
            try:
                from speaker import Speaker
                self.speaker = Speaker(log=log)
            except Exception as e:  # sem o pacote: segue funcionando sem filtro
                log(f"[voz] verificação de locutor indisponível: {str(e)[:120]}")

    def descarrega(self):
        """Solta a memória da placa de vídeo; carrega de novo sozinho quando alguém falar."""
        with self.trava:
            self.model.model.unload_model()

    def __call__(self, audio):
        if len(audio) < SR * 0.3:
            return ""
        if self.speaker is not None and not self.speaker.is_owner(audio):
            return ""  # outra pessoa, TV ou vídeo
        with self.trava:
            if not self.model.model.model_is_loaded:
                self.model.model.load_model()
            return self._ouve(audio)

    def _ouve(self, audio):
        segs, _ = self.model.transcribe(
            audio, language="pt", beam_size=5, vad_filter=True, without_timestamps=True,
            initial_prompt="Jarvis, assistente pessoal. Engenharia da Computação, Seelen. "
                           "Abre o chat no Claude. Liga o Remote Control. Aplicativo desktop.",
            condition_on_previous_text=False,
        )
        segs = [s for s in segs if s.no_speech_prob < 0.6 and s.avg_logprob > config.MIN_CONFIDENCE]
        text = " ".join(s.text.strip() for s in segs).strip()
        # o texto de contexto "vazando" é sinal de áudio sem fala de verdade
        if "assistente pessoal" in text.lower() and "engenharia da computa" in text.lower():
            return ""
        # alucinações clássicas do whisper em silêncio
        junk = {"", "obrigado.", "obrigado", "legendas pela comunidade amara.org", "tchau.", "..."}
        return "" if text.lower() in junk else text


WAKE_RE = re.compile(r"\b(?:ei|hey|oi|ok|e a[ií])?[\s,]*(?:jarvis|jarvi|jarves|jarvas|jarbas|jarviz|djarvis|"
                     r"charvis|jervis|harvis|j\.?a\.?r\.?v\.?i\.?s)\b[\s,.!?]*", re.I)


def find_wake(text):
    """Procura 'Jarvis' no começo/meio de uma frase curta. Retorna (achou, resto_depois)."""
    m = WAKE_RE.search(text or "")
    if not m or m.start() > 25:
        return False, ""
    return True, text[m.end():].strip()


class Ears:
    """Lê o microfone numa thread; oferece wake word e gravação de frase."""

    def __init__(self, on_level=None, log=print, device=None, kws=None, mic=True, silence_end=None):
        self.silence_end = silence_end or config.SILENCE_END_S
        self.log = log
        self.kws = kws  # função audio -> (achou_jarvis, resto)
        self.on_level = on_level or (lambda v: None)
        self.q = queue.Queue(maxsize=500)
        from openwakeword.model import Model
        self.wake = Model(wakeword_models=[config.WAKE_MODEL], inference_framework="onnx")
        self.noise = 0.004
        self.device = device
        self.stream = None
        self.last_frame = 0.0
        self.mic_ok = threading.Event()
        self._closed = False
        self._mic_paused = False
        self.pausado = False
        self._atento, self._anel = 0, collections.deque(maxlen=14)
        self._buf = np.zeros(0, dtype=np.int16)
        if mic:
            self._open_mic(first=True)
            threading.Thread(target=self._watchdog, daemon=True).start()
        else:
            self._mic_paused = True  # áudio chega por feed() (celular)

    # ---- microfone à prova de falha: espera aparecer e reconecta se cair ----
    def _open_mic(self, first=False):
        if self.stream is not None:
            try:
                self.stream.close()
            except Exception:
                pass
            self.stream = None
        try:
            if not first:  # recarrega a lista de dispositivos (ex.: WO Mic conectou agora)
                sd._terminate()
                sd._initialize()
            self.stream = sd.InputStream(samplerate=SR, channels=1, dtype="int16",
                                         blocksize=FRAME, device=self.device, callback=self._cb)
            self.stream.start()
            self.last_frame = time.time()
            name = sd.query_devices(self.stream.device)["name"]
            self.log(f"[ouvido] microfone: {name}")
            self.mic_ok.set()
            return True
        except Exception as e:
            self.mic_ok.clear()
            if first:
                self.log(f"[ouvido] sem microfone ({str(e)[:80]}); vou tentar de novo sozinho")
            return False

    def _watchdog(self):
        while not self._closed:
            time.sleep(3)
            if self._closed or self._mic_paused:
                continue
            dead = self.stream is None or not self.stream.active or time.time() - self.last_frame > 4
            if dead:
                if self.mic_ok.is_set():
                    self.log("[ouvido] microfone caiu; reconectando…")
                self.mic_ok.clear()
                self._open_mic()

    def feed(self, pcm16):
        """Recebe áudio de fora (int16 16 kHz mono, qualquer tamanho) e fatia em quadros de 80 ms."""
        self.last_frame = time.time()
        self._buf = np.concatenate([self._buf, np.asarray(pcm16, dtype=np.int16)])
        while len(self._buf) >= FRAME:
            frame, self._buf = self._buf[:FRAME].copy(), self._buf[FRAME:]
            self._cb(frame.reshape(-1, 1), FRAME, None, None)

    def pause_mic(self):
        """Para o microfone real (testes injetam áudio direto na fila)."""
        self._mic_paused = True
        if self.stream is not None:
            self.stream.stop()

    def resume_mic(self):
        """Volta a ouvir depois de pause_mic (modo jogo)."""
        if not self._mic_paused:
            return
        self._mic_paused = False
        self._open_mic()

    def _cb(self, indata, frames, t, status):
        self.last_frame = time.time()
        if self.pausado:  # modo jogo: não gasta processador ouvindo
            return
        frame = indata[:, 0].copy()
        try:
            self.q.put_nowait(frame)
        except queue.Full:
            try:
                self.q.get_nowait()
                self.q.put_nowait(frame)
            except queue.Empty:
                pass

    def close(self):
        self._closed = True
        if self.stream is not None:
            try:
                self.stream.stop()
                self.stream.close()
            except Exception:
                pass

    def flush(self):
        while not self.q.empty():
            try:
                self.q.get_nowait()
            except queue.Empty:
                break
        self.wake.reset()

    def _next(self, timeout=0.5):
        try:
            return self.q.get(timeout=timeout)
        except queue.Empty:
            return None

    @staticmethod
    def rms(frame):
        f = frame.astype(np.float32) / 32768.0
        return float(np.sqrt(np.mean(f * f)))

    def wake_score(self, frame):
        # em silêncio só guarda o último segundo; a rede roda quando há som (poupa quase todo o processador)
        if self.rms(frame) > max(0.004, self.noise * 1.8):
            self._atento = 25  # 2 s
        if self._atento <= 0:
            self._anel.append(frame)
            return 0.0
        self._atento -= 1
        while self._anel:
            self.wake.predict(self._anel.popleft())
        pred = self.wake.predict(frame)
        return max(pred.values()) if pred else 0.0

    def _scan(self, keep_going, oww_threshold_fn, track_noise):
        """Vigia o microfone por 'Jarvis' de dois jeitos:
        1) openWakeWord (instantâneo, ótimo pra pronúncia em inglês);
        2) frases curtas transcritas pelo whisper e procuradas por 'Jarvis' (pronúncia brasileira).
        Retorna (acordou, resto_da_frase)."""
        seg, pre, silent, speaking = [], [], 0.0, False
        dt = FRAME / SR
        while keep_going():
            frame = self._next(timeout=0.1)
            if frame is None:
                continue
            r = self.rms(frame)
            self.on_level(min(1.0, r * 8))
            if track_noise and not speaking:
                self.noise = 0.995 * self.noise + 0.005 * min(r, 0.05)
            sc = self.wake_score(frame)
            if sc >= oww_threshold_fn():
                self.wake.reset()
                self.log(f"[wake] openWakeWord {sc:.2f}")
                return True, ""
            if self.kws is None:
                continue
            thr = max(config.MIN_VOICE_LEVEL, self.noise * config.VOICE_OVER_NOISE)
            if not speaking:
                pre = (pre + [frame])[-6:]
                if r > thr:
                    speaking, seg, silent = True, list(pre), 0.0
                continue
            seg.append(frame)
            silent = silent + dt if r < thr * 0.8 else 0.0
            dur = len(seg) * dt
            if silent >= config.WAKE_SILENCE_S or dur >= 8.0:
                speaking = False
                if 0.35 <= dur - silent and dur < 8.0:
                    audio = np.concatenate(seg).astype(np.float32) / 32768.0
                    t0 = time.time()
                    hit, rest = self.kws(audio)
                    self.log(f"[wake] whisper {dur:.1f}s de fala -> {hit} ({time.time() - t0:.2f}s)")
                    if hit:
                        self.wake.reset()
                        return True, rest
                seg = []
        return False, ""

    def wait_wake(self, stop_event, threshold_fn):
        """Bloqueia até ouvir 'Jarvis'. Retorna (acordou, frase dita junto)."""
        return self._scan(lambda: not stop_event.is_set(), threshold_fn, True)

    def watch_while(self, busy_fn, threshold):
        """Enquanto busy_fn(), vigia o 'Jarvis' pra interromper. Retorna (chamado, frase)."""
        return self._scan(busy_fn, lambda: threshold, False)

    def record(self, no_speech_timeout=None, on_start=None):
        """Grava até o usuário parar de falar. Retorna float32 16 kHz (ou vazio)."""
        no_speech_timeout = no_speech_timeout or config.NO_SPEECH_TIMEOUT_S
        start_thr = max(config.MIN_VOICE_LEVEL, self.noise * config.VOICE_OVER_NOISE)
        frames, started, silent, t0 = [], False, 0.0, time.time()
        pre = []  # pré-roll pra não cortar o começo
        dt = FRAME / SR
        while True:
            frame = self._next(timeout=1.0)
            if frame is None:
                if time.time() - t0 > no_speech_timeout and not started:
                    break
                continue
            r = self.rms(frame)
            self.on_level(min(1.0, r * 8))
            if not started:
                pre = (pre + [frame])[-6:]
                if r > start_thr:
                    started = True
                    frames = list(pre)
                    if on_start:
                        on_start()
                elif time.time() - t0 > no_speech_timeout:
                    break
                continue
            frames.append(frame)
            silent = silent + dt if r < start_thr * 0.8 else 0.0
            if silent >= self.silence_end or len(frames) * dt >= config.MAX_UTTERANCE_S:
                break
        self.on_level(0.0)
        if not started:
            return np.zeros(0, dtype=np.float32)
        return np.concatenate(frames).astype(np.float32) / 32768.0
