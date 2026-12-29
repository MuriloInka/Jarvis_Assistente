"""Escritório dos agentes: acompanha, pelos eventos do Claude, qual subagente está trabalhando e no quê."""
import json
import re
import threading
import time

from pathlib import Path

import config

NOMES = {"jarvis": ("Jarvis", "Recepção"), "editor": ("Editor", "Edição e criação"), "especialista": ("Especialista", "Estudo e pesquisa"),
         "prospector": ("Prospector", "Clientes"), "mago": ("Mestre dos Magos", "Dinheiro"), "sexta-feira": ("Sexta-Feira", "Carreira e LinkedIn")}
ORIGINAIS = {"editor", "especialista", "prospector", "mago"}  # já existiam antes do escritório montar salas
NOVOS = config.DATA / "agentes_novos.json"  # quando cada agente chegou (para o escritório montar a sala)


SKILLS = Path.home() / ".claude" / "skills"
IGNORA = {"synced", "caveman", "anti-ui-slop", "video-lens", "video-use"}  # as 3 últimas moram no editor  # anti-ui-slop mora dentro do editor  # caveman é estilo de resposta, não vira agente


def skill_nova_vira_agente(log=print):
    """Toda skill nova em ~/.claude/skills que nenhum agente usa ganha um agente (e uma sala). Devolve os criados."""
    arq = config.ROOT / "agents.json"
    try:
        ag = json.loads(arq.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    usadas = " ".join(v.get("prompt", "") for v in ag.values())
    criados = []
    for d in sorted(SKILLS.iterdir()) if SKILLS.exists() else []:
        f = d / "SKILL.md"
        if d.name in IGNORA or not f.exists() or f"'{d.name}'" in usadas or d.name in ag:
            continue
        txt = f.read_text(encoding="utf-8", errors="replace")
        m = re.search(r"^description:\s*(.+)$", txt, re.M)
        desc = (m.group(1).strip() if m else d.name)[:600]
        k = re.sub(r"[^a-z0-9-]", "", d.name.lower())[:40] or "nova"
        nome = k.replace("-", " ").title()
        ag[k] = {"description": f"{nome} (Haiku): {desc}",
                 "prompt": f"Você é {nome}, um dos agentes do Jarvis. ANTES de tudo carregue e siga a skill '{d.name}' (ferramenta Skill). "
                           "Nunca envie mensagens, e-mails, posts ou compras em nome do usuário: rascunhe para ele aprovar. "
                           "Termine com um resumo falado em português (até 4 frases) do que fez e onde salvou.",
                 "model": "haiku"}
        criados.append(nome)
        log(f"[escritório] skill nova '{d.name}' virou o agente {nome}")
    if criados:
        arq.write_text(json.dumps(ag, ensure_ascii=False, indent=2), encoding="utf-8")
    return criados


def lista_agentes():
    """Jarvis + os subagentes do agents.json, na ordem em que foram criados."""
    try:
        ids = list(json.loads((config.ROOT / "agents.json").read_text(encoding="utf-8")))
    except (OSError, ValueError):
        ids = []
    try:
        novos = json.loads(NOVOS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        novos = {}
    mudou = False
    for k in ids:
        if k not in novos:
            novos[k] = 0 if k in ORIGINAIS else time.time()
            mudou = True
    if mudou:
        NOVOS.write_text(json.dumps(novos), encoding="utf-8")
    saida = [("jarvis", "Jarvis", "Recepção", 0)]
    for k in ids:
        nome, sala = NOMES.get(k, (k.replace("-", " ").title(), "Sala nova"))
        saida.append((k, nome, sala, novos.get(k, 0)))
    return saida


FERRAMENTAS = {"WebSearch": "pesquisando", "WebFetch": "lendo um site", "Read": "lendo arquivo", "Write": "escrevendo",
               "Edit": "editando", "Bash": "no terminal", "PowerShell": "no terminal", "Skill": "abrindo a skill",
               "Grep": "procurando", "Glob": "procurando"}
QUIETO_S = 150   # convidado de reunião sem sinal por este tempo: voltou para a mesa
MUDO_S = 1800    # agente sem sinal por este tempo: a tela mostra "Sem sinal há X min" (quem decide parar é o usuário)


class Escritorio:
    def __init__(self, avisa=lambda m: None):
        self.avisa = avisa
        self.trava = threading.Lock()
        self.chamadas = {}   # id da chamada -> nome do agente
        self.fundo = set()   # chamadas que seguem em segundo plano
        self.st = {}
        self.feitas = []     # últimas tarefas concluídas
        try:
            self.feitas = json.loads((config.DATA / "escritorio.json").read_text(encoding="utf-8"))[-8:]
        except (OSError, ValueError):
            pass
        self._ult = ""
        self._n_reuniao = 0
        self.conversas = {}  # id da chamada SendMessage -> id da reunião
        self.recarrega()
        threading.Thread(target=self._relogio, daemon=True).start()

    def recarrega(self):
        """Relê os agentes (um novo ganha sala no escritório)."""
        with self.trava:
            ag = lista_agentes()
            velho = self.st
            self.st = {k: velho.get(k) or {"id": k, "nome": n, "sala": s, "estado": "livre", "tarefa": "", "faz": "", "t": 0.0, "desde": 0.0, "mudo": 0.0, "reuniao": "", "com": ""} for k, n, s, _ in ag}
            for k, n, s, c in ag:
                self.st[k].update(nome=n, sala=s, chegou=c)
        self._manda()

    def jarvis(self, estado):
        a = self.st["jarvis"]
        a["estado"] = "trabalhando" if estado in ("thinking", "speaking", "listening") else "livre"
        a["faz"] = {"thinking": "pensando", "speaking": "falando", "listening": "ouvindo"}.get(estado, "")
        self._manda()

    def evento(self, ev):
        """Recebe cada evento do processo do Claude (stream-json)."""
        try:
            pai = ev.get("parent_tool_use_id")
            msg = ev.get("message") or {}
            blocos = msg.get("content") if isinstance(msg.get("content"), list) else []
            with self.trava:
                mudou = False
                if ev.get("type") == "_cerebro_novo":
                    self._cerebro_novo()
                    mudou = True
                # aviso do próprio Claude de que o agente acabou (vale também para os de segundo plano)
                if ev.get("type") == "system" and ev.get("subtype") == "task_notification" and ev.get("tool_use_id") in self.chamadas:
                    self.fundo.discard(ev["tool_use_id"])
                    self._termina(self.chamadas.pop(ev["tool_use_id"]), feita=ev.get("status") == "completed")
                    mudou = True
                for b in blocos:
                    quem = "jarvis" if not pai else self.chamadas.get(pai)
                    if b.get("type") == "tool_use" and quem and b.get("name") in ("Task", "Agent"):
                        ag = (b.get("input") or {}).get("subagent_type", "")
                        if ag in self.st:
                            self.chamadas[b.get("id")] = ag
                            self.st[ag].update(estado="trabalhando", tarefa=str((b.get("input") or {}).get("description", ""))[:80], faz="começando", t=time.time(), desde=time.time(), mudo=0.0)
                            # um agente chamou outro, ou o Jarvis foi consultar o conselheiro: reunião
                            if quem != "jarvis" or ag == "conselheiro":
                                self._reuniao(quem, ag)
                            mudou = True
                    elif b.get("type") == "tool_use" and quem and b.get("name") == "SendMessage":
                        alvo = str((b.get("input") or {}).get("to", "")).lower()
                        if alvo in self.st and alvo != quem:  # um conversou com o outro
                            self.conversas[b.get("id")] = self._reuniao(quem, alvo)
                            mudou = True
                    elif b.get("type") == "tool_result" and b.get("tool_use_id") in self.conversas:
                        self._fim_reuniao(self.conversas.pop(b["tool_use_id"]))
                        mudou = True
                    elif b.get("type") == "tool_use" and pai in self.chamadas:
                        a = self.st[self.chamadas[pai]]
                        a.update(faz=FERRAMENTAS.get(b.get("name"), "trabalhando"), t=time.time(), desde=time.time(), mudo=0.0, estado="trabalhando")
                        mudou = True
                    elif b.get("type") == "tool_result" and b.get("tool_use_id") in self.chamadas:
                        txt = json.dumps(b.get("content"), ensure_ascii=False)[:400].lower()
                        if "async" not in txt and "background" not in txt and "segundo plano" not in txt:
                            self._termina(self.chamadas.pop(b["tool_use_id"]))
                            mudou = True
                        else:
                            self.fundo.add(b["tool_use_id"])
                if pai in self.chamadas and not mudou:
                    a = self.st[self.chamadas[pai]]
                    a["t"] = time.time()
                    if a["mudo"]:  # deu sinal de vida
                        a.update(mudo=0.0, desde=time.time())
                        mudou = True
            if mudou:
                self._manda()
        except Exception:
            pass

    def fundo_terminou(self):
        """O Claude falou sozinho. Quem acabou já saiu pelo task_notification; quem está quieto pode só estar demorando."""
        self._manda()

    def _reuniao(self, a, b):
        """a e b vão para a sala de reunião."""
        rid = self.st[a].get("reuniao") or self.st[b].get("reuniao")
        if not rid:
            self._n_reuniao += 1
            rid = f"r{self._n_reuniao}"
        for x in (a, b):
            self.st[x]["reuniao"] = rid
            self.st[x]["t"] = time.time()
            if x != "jarvis":
                self.st[x]["estado"] = "trabalhando"
        self._com(rid)
        return rid

    def _com(self, rid):
        grupo = [k for k, v in self.st.items() if v.get("reuniao") == rid]
        if len(grupo) < 2:  # sobrou um só: a reunião acabou
            for k in grupo:
                self.st[k].update(reuniao="", com="")
            return
        for k in grupo:
            self.st[k]["com"] = ", ".join(self.st[o]["nome"] for o in grupo if o != k)

    def _fim_reuniao(self, rid):
        for v in self.st.values():
            if v.get("reuniao") == rid:
                v.update(reuniao="", com="")

    def _termina(self, ag, feita=True):
        a = self.st[ag]
        rid = a.get("reuniao")
        a.update(reuniao="", com="")
        if rid:
            self._com(rid)
        if a["tarefa"] and feita:
            self.feitas = (self.feitas + [{"ag": a["nome"], "tarefa": a["tarefa"], "hora": time.strftime("%H:%M")}])[-8:]
            try:
                (config.DATA / "escritorio.json").write_text(json.dumps(self.feitas, ensure_ascii=False), encoding="utf-8")
            except OSError:
                pass
        a.update(estado="livre", tarefa="", faz="", desde=0.0, mudo=0.0)

    def _relogio(self):
        while True:
            time.sleep(10)
            if self._confere_quietos():
                self._manda()

    def _confere_quietos(self):
        """Silêncio nunca encerra agente com chamada aberta (render e transcrição ficam mudos): só avisa na tela."""
        mudou = False
        with self.trava:
            abertas = set(self.chamadas.values())
            for k, a in self.st.items():
                quieto = time.time() - a["t"]
                if k == "jarvis" or a["estado"] != "trabalhando":
                    continue
                if k not in abertas and quieto > QUIETO_S:  # foi só convidado para uma reunião
                    self._termina(k)
                    mudou = True
                elif k in abertas and quieto > MUDO_S and not a["mudo"]:
                    a["mudo"] = a["t"]
                    mudou = True
        return mudou

    def _cerebro_novo(self):
        """O processo do Claude morreu ou recomeçou: os agentes foram junto, sem avisar. Ninguém conta como feito."""
        self.chamadas.clear()
        self.fundo.clear()
        self.conversas.clear()
        for k, v in self.st.items():
            v.update(reuniao="", com="")
            if k != "jarvis":
                v.update(estado="livre", tarefa="", faz="", desde=0.0, mudo=0.0)

    def foto(self):
        return {"type": "agentes", "v": [dict(a, t=None, novo=bool(a.get("chegou")) and time.time() - a["chegou"] < 600) for a in self.st.values()], "feitas": self.feitas}

    def _manda(self):
        f = self.foto()
        k = json.dumps(f, ensure_ascii=False)
        if k != self._ult:
            self._ult = k
            self.avisa(f)
