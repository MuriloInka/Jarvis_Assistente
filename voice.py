"""Voz: Edge TTS (Antonio Neural), frase a frase, interrompível."""
import asyncio
import collections
import hashlib
import itertools
import queue
import re
import threading

import aiohttp
import edge_tts
import miniaudio
import numpy as np
import sounddevice as sd
from edge_tts import communicate as edge
from edge_tts.data_classes import TTSConfig

import config

SR = 24000
CACHE = config.DATA / "tts_cache"
CACHE.mkdir(exist_ok=True)


def clean_for_speech(text):
    text = re.sub(r"```.*?```", " (o código está no painel) ", text, flags=re.S)
    text = re.sub(r"`([^`]*)`", r"\1", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"https?://\S+", "o link", text)
    text = re.sub(r"[*_#>|~]+", "", text)
    text = re.sub(r"^\s*[-•]\s+", "", text, flags=re.M)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


# fim de frase: pontuação seguida de espaço, ou quebra de linha
_BOUNDARY = re.compile(r"[.!?]+[\"')\]]*\s+|\n+")  # "…" não encerra frase
_SOFT = re.compile(r"[,;:]\s+")


class SentenceSplitter:
    """Junta pedaços do stream e solta frases completas (o mais cedo possível)."""

    def __init__(self, min_len=8, max_len=220, first_soft=28, next_len=70):
        self.next_len = next_len  # depois da primeira fala, junta frases curtas: menos emendas, entonação mais natural
        self.buf = ""
        self.first_soft = first_soft  # a primeira fala pode sair na vírgula (resposta começa antes)
        self.emitted = False
        self.min_len = min_len
        self.max_len = max_len
        self.in_code = False

    def feed(self, chunk):
        self.buf += chunk
        out = []
        while True:
            if self.buf.count("```") % 2 == 1:
                break  # bloco de código aberto: espera fechar
            self.buf = re.sub(r"```.*?```", " (o código está no painel) ", self.buf, flags=re.S)
            cut = None
            minimo = self.next_len if self.emitted else self.min_len
            for m in _BOUNDARY.finditer(self.buf):
                if len(self.buf[: m.start()].strip()) >= minimo:
                    cut = m.end()
                    break
            if cut is None and not self.emitted and len(self.buf) > self.first_soft:
                soft = [m.end() for m in _SOFT.finditer(self.buf) if m.end() >= self.first_soft * 0.6]
                cut = soft[0] if soft else None
            if cut is None and len(self.buf) > self.max_len:
                soft = [m.end() for m in _SOFT.finditer(self.buf) if m.end() >= self.min_len]
                cut = soft[-1] if soft else None
            if cut is None:
                break
            out.append(self.buf[:cut])
            self.buf = self.buf[cut:]
            self.emitted = True
        return [s for s in (clean_for_speech(x) for x in out) if s]

    def flush(self):
        s, self.buf = clean_for_speech(self.buf), ""
        return [s] if s else []


# ---- conexões com o Edge ----
# Abrir a conexão custa ~0,6 s por frase. Aqui elas ficam abertas antes da hora (aquece) e são reaproveitadas.
CONEXOES, VALIDADE_S = 3, 20  # o Edge derruba conexão parada há mais de ~30 s


class _Edge:
    def __init__(self):
        self.loop = asyncio.new_event_loop()
        self.livres = []  # [(conexão, hora em que ficou livre)]
        self.abrindo = 0
        self.sessao = None
        threading.Thread(target=self.loop.run_forever, daemon=True).start()

    async def _abre(self):
        if self.sessao is None:
            self.sessao = aiohttp.ClientSession(trust_env=True)
        url = (f"{edge.WSS_URL}&ConnectionId={edge.connect_id()}&Sec-MS-GEC={edge.DRM.generate_sec_ms_gec()}"
               f"&Sec-MS-GEC-Version={edge.SEC_MS_GEC_VERSION}")
        return await asyncio.wait_for(self.sessao.ws_connect(url, compress=15, headers=edge.DRM.headers_with_muid(edge.WSS_HEADERS),
                                                             ssl=edge._SSL_CTX), 6)

    async def _limpa(self):
        agora = self.loop.time()
        velhas = [w for w, t in self.livres if w.closed or agora - t > VALIDADE_S]
        self.livres = [(w, t) for w, t in self.livres if w not in velhas]
        for w in velhas:
            self.loop.create_task(w.close())

    async def aquece(self):
        await self._limpa()
        faltam = CONEXOES - len(self.livres) - self.abrindo

        async def uma():
            self.abrindo += 1
            try:
                self.livres.append((await self._abre(), self.loop.time()))
            except Exception:
                pass  # sem rede agora: a frase tenta de novo na hora dela
            finally:
                self.abrindo -= 1
        await asyncio.gather(*(uma() for _ in range(max(0, faltam))))

    async def pede(self, text, recebe=lambda b: None):
        await self._limpa()
        ws = self.livres.pop()[0] if self.livres else await self._abre()
        inteira = False
        try:
            await ws.send_str(f"X-Timestamp:{edge.date_to_string()}\r\nContent-Type:application/json; charset=utf-8\r\n"
                              "Path:speech.config\r\n\r\n"
                              '{"context":{"synthesis":{"audio":{"metadataoptions":{"sentenceBoundaryEnabled":"false",'
                              '"wordBoundaryEnabled":"false"},"outputFormat":"audio-24khz-48kbitrate-mono-mp3"}}}}\r\n')
            tc = TTSConfig(config.VOICE, config.VOICE_RATE, "+0%", config.VOICE_PITCH, "SentenceBoundary")
            ssml = edge.mkssml(tc, edge.escape(edge.remove_incompatible_characters(text)))
            await ws.send_str(edge.ssml_headers_plus_data(edge.connect_id(), edge.date_to_string(), ssml))
            data = bytearray()
            async for m in ws:
                if m.type == aiohttp.WSMsgType.BINARY:
                    n = int.from_bytes(m.data[:2], "big")
                    if b"Path:audio" in m.data[:n + 2]:
                        data += m.data[n + 2:]
                        recebe(data)
                elif m.type == aiohttp.WSMsgType.TEXT and "Path:turn.end" in m.data:
                    inteira = True
                    break
            if not inteira or not data:
                raise RuntimeError("o Edge não mandou áudio")
            return bytes(data)
        finally:
            if inteira and not ws.closed:
                self.livres.append((ws, self.loop.time()))
            else:  # cancelada ou com erro: não reaproveita
                self.loop.create_task(ws.close())


_edge = _Edge()
_ultimos = collections.deque(maxlen=12)  # True = o Edge mandou áudio; False = voltou vazio


def _quantos(primeira):
    """Pedidos iguais de saída: poucos com o Edge bem, mais quando ele anda devolvendo vazio."""
    ruim = _ultimos.count(False) >= 3
    return (5 if ruim else 2) if primeira else (2 if ruim else 1)


def aquece():
    """Deixa conexões prontas. Chamado quando o usuário começa a falar ou pergunta algo; não espera."""
    asyncio.run_coroutine_threadsafe(_edge.aquece(), _edge.loop)


async def _pede(text, recebe, direto=True):
    if direto and len(text) < 1000:
        return await _edge.pede(text, recebe)
    com = edge_tts.Communicate(text, config.VOICE, rate=config.VOICE_RATE, pitch=config.VOICE_PITCH)
    data = bytearray()
    async for ch in com.stream():
        if ch["type"] == "audio":
            data += ch["data"]
            recebe(data)
    return bytes(data)


class Fluxo:
    """Áudio de uma frase que ainda está chegando: dá para tocar o começo sem esperar o fim."""

    def __init__(self):
        self.mp3, self.fim, self.erro = b"", False, None
        self.cond = threading.Condition()

    def poe(self, mp3, fim=False, erro=None):
        with self.cond:
            if len(mp3) > len(self.mp3):
                self.mp3 = bytes(mp3)
            self.fim, self.erro = fim or self.fim, erro
            self.cond.notify_all()

    def inteiro(self, prazo=30):
        with self.cond:
            self.cond.wait_for(lambda: self.fim, prazo)
            if self.erro or not self.mp3 or not self.fim:
                raise RuntimeError(f"TTS falhou: {self.erro or 'demorou demais'}")
            return self.mp3

    def pedacos(self, vale=lambda: True):
        """PCM em ordem, conforme chega, sem o silêncio do começo e do fim da frase."""
        lido = visto = 0
        while vale():
            with self.cond:
                self.cond.wait_for(lambda: self.fim or len(self.mp3) >= max(MINIMO, visto + 1200), 0.2)
                mp3, fim, erro = self.mp3, self.fim, self.erro
            if erro and not mp3:
                raise RuntimeError(f"TTS falhou: {erro}")
            if not fim and len(mp3) < max(MINIMO, visto + 1200):
                continue
            visto = len(mp3)
            pcm = _decodifica(mp3)
            if not fim:
                pcm = pcm[:-1152]  # os últimos quadros ainda podem mudar quando chegar o resto
            alto = np.flatnonzero(np.abs(pcm) > LIMIAR)
            if len(alto):
                if not lido:
                    lido = max(0, alto[0] - int(SR * 0.02))
                ate = min(len(pcm), alto[-1] + int(SR * 0.09)) if fim else alto[-1]  # silêncio só sai se vier fala depois
                if ate > lido:
                    yield pcm[lido:ate]
                    lido = ate
            if fim:
                return


LIMIAR = 0.006
MINIMO = 3600  # bytes para começar a tocar (~0,6 s de áudio)


def _decodifica(mp3):
    dec = miniaudio.decode(mp3, output_format=miniaudio.SampleFormat.FLOAT32, nchannels=1, sample_rate=SR)
    return np.frombuffer(dec.samples, dtype=np.float32).copy()


async def _corre(text, fluxo, juntos=1, teto=4, limite=25.0):
    """Só Edge, sempre (decisão do autor: sem voz reserva). O mesmo pedido leva de 1 a 6 s conforme a sorte: começa com
    `juntos` pedidos e, a cada VOICE_HEDGE_S sem áudio, mais um entra (até `teto` ao mesmo tempo). O primeiro que trouxer
    áudio fica com a frase. Em 29/12/2026 o Edge devolvia vazio em 7 de cada 10 pedidos do Antonio, sempre após ~3 s:
    por isso insiste até o `limite` em vez de contar tentativas. Um em cada três vai pela biblioteca edge_tts, que sabe
    se corrigir se o Edge recusar a conexão."""
    loop, teto = asyncio.get_running_loop(), max(teto, juntos)
    comecou, tarefas, feitas, erro, dono = loop.time(), set(), 0, None, [None]
    achou = asyncio.Event()

    def nova():
        nonlocal feitas
        eu, feitas = feitas, feitas + 1

        def recebe(data):
            if dono[0] is None and len(data) >= MINIMO:
                dono[0] = eu
                achou.set()
            if dono[0] == eu:
                fluxo.poe(data)
        t = asyncio.create_task(_pede(text, recebe, eu % 3 < 2))
        t.eu = eu
        tarefas.add(t)
    try:
        for _ in range(juntos):
            nova()
        while True:
            resta = comecou + limite - loop.time()
            if resta <= 0:
                raise erro or RuntimeError("o Edge não respondeu")
            if tarefas:
                aviso = asyncio.create_task(achou.wait()) if dono[0] is None else None
                espera = 4 if dono[0] is not None else config.VOICE_HEDGE_S if len(tarefas) < teto else resta
                await asyncio.wait(tarefas | ({aviso} if aviso else set()), timeout=min(resta, espera), return_when=asyncio.FIRST_COMPLETED)
                if aviso:
                    aviso.cancel()
            prontas = {t for t in tarefas if t.done()}
            tarefas -= prontas
            _ultimos.extend(t.exception() is None for t in prontas if not t.cancelled())
            for t in prontas:
                if not t.cancelled() and t.exception() is None:
                    if len(text) <= CURTA:
                        _arquivo(text).write_bytes(t.result())
                    return fluxo.poe(t.result(), fim=True)
                erro = (not t.cancelled() and t.exception()) or erro
                if t.eu == dono[0]:
                    dono[0] = None
                    achou.clear()
            if dono[0] is not None and any(t.eu == dono[0] for t in tarefas):
                perdedoras = {t for t in tarefas if t.eu != dono[0]}
                if perdedoras:
                    for t in perdedoras:
                        t.cancel()
                    tarefas -= perdedoras
                    continue
                if not achou.is_set():  # 4 s sem terminar depois de começar: chama outra
                    dono[0] = None
                achou.clear()
                continue
            if prontas:
                await asyncio.sleep(0.4)  # falhou na hora (rede caiu?): dá um respiro antes de insistir
            if len(tarefas) < teto:
                nova()
    except Exception as e:
        fluxo.poe(b"", fim=True, erro=e)
    finally:
        for t in tarefas:
            t.cancel()


CURTA = 45  # frases curtas se repetem ("Pronto.", "Vou olhar."): ficam guardadas e saem na hora


def _arquivo(text):
    chave = hashlib.md5(f"{config.VOICE}|{config.VOICE_RATE}|{config.VOICE_PITCH}|{text}".encode()).hexdigest()
    return CACHE / f"{chave}.mp3"


def pede_fluxo(text, juntos=1):
    f = Fluxo()
    asyncio.run_coroutine_threadsafe(_corre(text, f, juntos), _edge.loop)
    return f


def synth(text, use_cache=False):
    """Texto -> PCM float32 mono 24 kHz."""
    return synth2(text, use_cache)[0]


def synth2(text, use_cache=False):
    """Texto -> (PCM float32 mono 24 kHz, mp3). Seguro para várias frases ao mesmo tempo."""
    path = None
    if use_cache:
        path = _arquivo(text)
        if path.exists():
            mp3 = path.read_bytes()
        else:
            mp3 = None
    else:
        mp3 = None
    if mp3 is None:
        mp3 = pede_fluxo(text).inteiro()
        if path:
            path.write_bytes(mp3)
    synth.last_mp3 = mp3
    return _apara(_decodifica(mp3)), mp3


def _apara(pcm):
    """Tira o silêncio que o Edge põe no começo e no fim de cada frase (era o que fazia a fala soar picotada)."""
    alto = np.flatnonzero(np.abs(pcm) > LIMIAR)
    if not len(alto):
        return pcm
    ini = max(0, alto[0] - int(SR * 0.02))
    fim = min(len(pcm), alto[-1] + int(SR * 0.09))  # um respiro curto entre as frases
    return pcm[ini:fim]


class Voice:
    """Fila de frases -> síntese em paralelo -> reprodução em ordem."""

    def __init__(self, on_level=None, on_state=None, log=print):
        self.sink = None  # None = alto-falante do PC; senão objeto com play(mp3, texto) e stop() (celular)
        self.on_level = on_level or (lambda v: None)
        self.on_state = on_state or (lambda s: None)
        self.log = log
        self.text_q = queue.Queue()
        self.audio_q = queue.Queue()
        self.gen = 0
        self.speaking = threading.Event()
        self._pending = 0
        self._pending_lock = threading.Lock()
        self._idle = threading.Event()
        self._idle.set()
        threading.Thread(target=self._synth_loop, daemon=True).start()
        threading.Thread(target=self._play_loop, daemon=True).start()

    def token(self):
        """Marca da fala atual; frases com marca antiga (de antes de um stop) são descartadas."""
        return self.gen

    def say(self, text, cache=False, token=None):
        text = clean_for_speech(text)
        if not text:
            return
        import time as _t
        self.recentes = [(t, x) for t, x in getattr(self, "recentes", []) if _t.time() - t < 60][-12:] + [(_t.time(), text)]
        with self._pending_lock:
            if token is not None and token != self.gen:
                return  # resposta já interrompida
            self._pending += 1
            self._idle.clear()
            self.text_q.put((self.gen, text, cache))

    def _done_one(self, gen):
        with self._pending_lock:
            if gen != self.gen:
                return  # item de uma fala já cortada: stop() já zerou a contagem
            self._pending -= 1
            if self._pending <= 0:
                self._pending = 0
                self._idle.set()

    def stop(self):
        """Corta a fala imediatamente."""
        with self._pending_lock:
            self.gen += 1
            self._pending = 0  # o que estiver em síntese/fila vira lixo e é ignorado
            self._idle.set()
        for q in (self.text_q, self.audio_q):
            while True:
                try:
                    q.get_nowait()
                except queue.Empty:
                    break
        sd.stop()
        if self.sink is not None:
            try:
                self.sink.stop()
            except Exception:
                pass
        self.speaking.clear()

    def wait(self, timeout=None):
        return self._idle.wait(timeout)

    def busy(self):
        return not self._idle.is_set()

    def _synth_loop(self):
        """Várias frases sintetizam ao mesmo tempo (a próxima já está pronta quando a atual acaba), mas tocam em ordem."""
        from concurrent.futures import ThreadPoolExecutor
        pool = ThreadPoolExecutor(3)

        def um(text, cache):
            return synth2(text, use_cache=cache)

        while True:
            gen, text, cache = self.text_q.get()
            if gen != self.gen:
                continue
            if cache or (len(text) <= CURTA and _arquivo(text).exists()):
                self.audio_q.put((gen, text, pool.submit(um, text, cache)))
            else:  # a primeira frase é a que ele espera ouvir: vai com dois pedidos
                self.audio_q.put((gen, text, pede_fluxo(text, _quantos(not self.speaking.is_set() and self._pending <= 1))))

    def _saida(self):
        """Saída de áudio que fica aberta: sem o atraso de abrir o alto-falante a cada frase."""
        s = getattr(self, "_stream", None)
        if s is None or not s.active:
            s = self._stream = sd.OutputStream(samplerate=SR, channels=1, dtype="float32", latency="low")
            s.start()
        return s

    def _play_loop(self):
        while True:
            gen, text, fut = self.audio_q.get()
            if gen != self.gen:
                continue
            try:
                sink = self.sink
                if isinstance(fut, Fluxo):
                    if sink is not None:  # o celular recebe o arquivo pronto
                        mp3 = fut.inteiro()
                        partes = iter([_apara(_decodifica(mp3))])
                    else:
                        mp3, partes = None, fut.pedacos(lambda: gen == self.gen)
                else:
                    pcm, mp3 = fut.result()
                    partes = iter([pcm])
                primeira = next(partes, None)
            except Exception as e:
                self.log(f"[voz] erro: {e}")
                self._done_one(gen)
                continue
            if gen != self.gen:
                continue
            if primeira is None:
                self._done_one(gen)
                continue
            self.speaking.set()
            self.on_state("speaking")
            try:
                if sink is not None:
                    sink.play(mp3, text)  # toca no celular; aqui só acompanhamos o tempo
                out = None if sink is not None else self._saida()
                block = SR // 20
                for seg in (p[i: i + block] for p in itertools.chain([primeira], partes) for i in range(0, len(p), block)):
                    if gen != self.gen:
                        break
                    self.on_level(float(np.sqrt(np.mean(seg ** 2))) * 4 if len(seg) else 0.0)
                    if out is not None:
                        out.write(seg.reshape(-1, 1))  # bloqueia no ritmo do áudio
                    else:
                        sd.sleep(50)
            except Exception as e:
                self.log(f"[voz] reprodução: {e}")
                self._stream = None
            finally:
                self.on_level(0.0)
                self._done_one(gen)
                if self._idle.is_set():
                    self.speaking.clear()
                    self.on_state("idle")
