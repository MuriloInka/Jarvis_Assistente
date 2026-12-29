"""Cérebro: processo persistente do Claude Code (stream-json), usa o plano do usuário.

Eventos do processo vão para a pergunta em andamento (ask). Turnos que o Claude inicia
sozinho (ex.: o subagente Opus terminou em segundo plano) vão para on_proactive(texto)."""
import json
import queue
import re
import shutil
import subprocess
import threading
from pathlib import Path

import config


def find_claude():
    exe = shutil.which("claude.exe")
    if exe:
        return exe
    shim = shutil.which("claude.cmd") or shutil.which("claude")
    if shim:
        native = Path(shim).parent / "node_modules/@anthropic-ai/claude-code/bin/claude.exe"
        if native.exists():
            return str(native)
        return shim
    raise FileNotFoundError("Claude Code não encontrado. Instale e faça login: npm i -g @anthropic-ai/claude-code")


# notas que vão inteiras no prompt; das outras vai só o resumo e ele abre o arquivo quando o assunto aparecer
ESSENCIAIS = set(getattr(config, "MEMORIA_ESSENCIAIS", ()))


def _resumo(f):
    txt = f.read_text(encoding="utf-8")
    m = re.search(r"^description:\s*(.+)$", txt, re.M)
    linha = m.group(1) if m else next((x for x in txt.splitlines() if x.strip() and not x.startswith("---")), "")
    return f"- {f.name}: {linha.strip().strip(chr(34))[:260]}"


def build_system_prompt():
    """Junta persona + memória do usuário num arquivo (relido a cada início do processo)."""
    persona = config.PERSONA_FILE.read_text(encoding="utf-8")
    try:
        perfil = config.PROFILE_FILE.read_text(encoding="utf-8")
    except OSError:
        perfil = "(vazio)"
    # o que o Claude Code aprendeu nas sessões com o usuário: o Jarvis sabe o mesmo
    pasta = Path(getattr(config, "MEMORIA_DIR", "") or (config.DATA / "memoria"))
    partes, outras = [], []
    for f in sorted(pasta.glob("*.md")):
        if f.name != "MEMORY.md":
            try:
                if f.name in ESSENCIAIS:
                    partes.append(f"--- {f.name} ---\n{f.read_text(encoding='utf-8').strip()}")
                else:
                    outras.append(_resumo(f))
            except OSError:
                pass
    claude = "\n\n".join(partes) or "(vazio)"
    out = config.DATA / "_sistema.md"
    out.write_text(f"{persona}\n\n=== MEMÓRIA SOBRE O USUÁRIO ===\nArquivo: {config.PROFILE_FILE}\n\n{perfil}\n"
                   f"\n=== O QUE O CLAUDE CODE SABE (memória compartilhada; para detalhes, leia os arquivos citados) ===\n"
                   f"Pasta: {pasta}\n\n{claude}\n\n"
                   "--- Outras notas (só o resumo). Quando o assunto aparecer, LEIA o arquivo antes de responder ---\n"
                   + "\n".join(outras) + "\n", encoding="utf-8")
    return out


def top_text(ev):
    """Texto de um delta do agente principal (ignora subagentes)."""
    if ev.get("type") != "stream_event" or ev.get("parent_tool_use_id"):
        return None
    d = ev.get("event", {}).get("delta", {})
    return d.get("text") if d.get("type") == "text_delta" else None


class Brain:
    """Mantém um `claude -p` vivo; ask() devolve um gerador de pedaços de texto."""

    def __init__(self, log=print, model=None, on_proactive=None):
        self.log = log
        self.model = model or config.MODEL
        self.on_proactive = on_proactive or (lambda text: None)
        self.proc = None
        self.lock = threading.Lock()   # uma pergunta por vez
        self.rlock = threading.Lock()  # roteamento de eventos
        self.active = None             # fila da pergunta em andamento
        self.discard = False           # descartando o resto de uma resposta interrompida
        self.cancelled = False
        self._proactive = []
        self._req = 0
        self.on_event = None           # gancho de depuração/testes
        self.escritorio = None         # acompanha os subagentes (widget do escritório)

    @property
    def busy(self):
        return self.active is not None

    @property
    def turn_open(self):
        return self.active is not None

    # ---- ciclo de vida ----
    def _agentes_foram(self):
        """Processo novo ou caído: os agentes que rodavam nele acabaram sem avisar."""
        if self.escritorio:
            self.escritorio({"type": "_cerebro_novo"})

    def start(self):
        self._agentes_foram()
        args = [
            find_claude(), "-p",
            "--input-format", "stream-json",
            "--output-format", "stream-json",
            "--verbose", "--include-partial-messages",
            "--model", config.MODELOS.get(self.model, self.model),
            "--permission-mode", config.PERMISSION_MODE,
            *(["--dangerously-skip-permissions"] if config.PERMISSION_MODE == "bypassPermissions" else []),
            *(["--chrome"] if config.BROWSER_CONTROL else []),  # Claude in Chrome: controlar o navegador
            *(["--mcp-config", str(config.DATA / "mcp_jarvis.json")] if config.COMPUTER_CONTROL else []),  # ver tela, mouse, teclado
            *[a for d in getattr(config, "EXTRA_DIRS", []) if Path(d).exists() for a in ("--add-dir", str(d))],  # pastas extras liberadas
            "--append-system-prompt-file", str(build_system_prompt()),
        ]
        if config.AUTO_OPUS and self.model != "opus":
            args += ["--agents", str(config.ROOT / "agents.json")]
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        self.proc = subprocess.Popen(
            args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            cwd=str(config.WORKDIR), encoding="utf-8", errors="replace", bufsize=1,
            creationflags=flags,
        )
        self.discard = False
        self._proactive = []
        threading.Thread(target=self._reader, args=(self.proc,), daemon=True).start()

    def alive(self):
        return self.proc is not None and self.proc.poll() is None

    def stop(self):
        proc, self.proc = self.proc, None
        if proc and proc.poll() is None:
            try:
                proc.stdin.close()
            except OSError:
                pass
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()

    def reset(self):
        """Nova conversa (esquece o contexto)."""
        with self.rlock:
            if self.active is not None:
                self.active.put({"type": "_eof"})
            self.active = None
        self.stop()
        self.start()

    def _reader(self, proc):
        for line in proc.stdout:
            line = line.strip()
            if not line.startswith("{"):
                continue
            try:
                ev = json.loads(line)
            except json.JSONDecodeError:
                continue
            if self.on_event:
                self.on_event(ev)
            if self.escritorio:
                self.escritorio(ev)
            self._route(ev)
        if proc is self.proc or self.proc is None:
            self._agentes_foram()
            self._route({"type": "_eof"})

    def _route(self, ev):
        t = ev.get("type")
        with self.rlock:
            if self.discard:
                if t in ("result", "_eof"):
                    self.discard = False
                return
            if self.active is not None:
                self.active.put(ev)  # quem solta o canal é o próprio ask(), ao terminar
                return
        # turno iniciado pelo próprio Claude (ex.: resultado do especialista)
        txt = top_text(ev)
        if txt:
            self._proactive.append(txt)
        elif t == "result":
            text, self._proactive = "".join(self._proactive).strip(), []
            if text:
                try:
                    self.on_proactive(text)
                except Exception as e:
                    self.log(f"[cérebro] on_proactive: {e}")

    # ---- conversa ----
    def _send(self, obj):
        self.proc.stdin.write(json.dumps(obj, ensure_ascii=False) + "\n")
        self.proc.stdin.flush()

    def cancel(self):
        """Interrompe a resposta atual mantendo o contexto (interrupt nativo do Claude Code)."""
        with self.rlock:
            if self.active is None:
                return
            self.cancelled = True
            self.active.put({"type": "_cancel"})
            self.active = None
            self.discard = True
        self._req += 1
        try:
            self._send({"type": "control_request", "request_id": f"int{self._req}",
                        "request": {"subtype": "interrupt"}})
        except (OSError, AttributeError):
            self.reset()

    def ask(self, text, timeout=180):
        """Gera pedaços de texto da resposta. Levanta TimeoutError/RuntimeError."""
        with self.lock:
            if not self.alive():
                self.start()
            q = queue.Queue()
            with self.rlock:
                self.active = q
                self.cancelled = False
            try:
                self._send({"type": "user", "message": {"role": "user", "content": text}})
            except OSError as e:
                with self.rlock:
                    self.active = None
                self.start()
                raise RuntimeError(f"cérebro caiu: {e}")
            try:
                yield from self._collect(q, timeout)
            finally:
                with self.rlock:
                    if self.active is q:
                        self.active = None

    def _collect(self, q, timeout):
        streamed_any = False
        open_block = False
        while True:
            try:
                ev = q.get(timeout=timeout)
            except queue.Empty:
                self.log("[cérebro] sem resposta; reiniciando")
                self.reset()
                raise TimeoutError("o Claude não respondeu a tempo")
            t = ev.get("type")
            if t == "_cancel":
                return
            if t == "_eof":
                if self.cancelled:
                    return
                raise RuntimeError("o processo do Claude encerrou")
            if t == "stream_event" and not ev.get("parent_tool_use_id"):
                e = ev.get("event", {})
                txt = top_text(ev)
                if txt:
                    streamed_any = open_block = True
                    yield txt
                elif e.get("type") == "content_block_stop" and open_block:
                    open_block = False
                    yield "\n"  # separa blocos de texto entre chamadas de ferramenta
            elif t == "assistant" and not streamed_any and not ev.get("parent_tool_use_id"):
                for c in ev.get("message", {}).get("content", []):
                    if c.get("type") == "text":
                        yield c["text"]
            elif t in ("stream_event", "assistant", "user", "system"):
                yield ""  # atividade (ferramentas/subagentes): mantém vivo
            elif t == "result":
                if ev.get("is_error") and not streamed_any:
                    raise RuntimeError(str(ev.get("result") or "erro no Claude"))
                if not streamed_any:
                    if (ev.get("result") or "").strip():
                        yield ev["result"]
                    else:
                        # "result" vazio (sobra de interrupção/turno em segundo plano): a resposta ainda vem
                        timeout = min(timeout, 60)
                        continue
                return
