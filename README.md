# J.A.R.V.I.S. — assistente de voz para Windows

Projeto pessoal: um assistente de voz em português que roda no meu PC com Windows. Eu falo "Jarvis", ele escuta, entende, responde em voz e consegue agir no computador (abrir programas, mexer em arquivos, usar o navegador, ver a tela).

É um projeto de estudo e de uso próprio, não um produto. O código está aqui para quem quiser ler, aprender ou adaptar.

## Como funciona

```
microfone ──> palavra de ativação (openWakeWord) ──> transcrição local (faster-whisper)
          ──> verificação de locutor (só aceita a voz cadastrada)
          ──> cérebro: Claude Code rodando como processo contínuo (stream-json), com subagentes
          ──> resposta falada frase a frase (Edge TTS), enquanto o texto ainda está chegando
```

Partes principais:

| Arquivo / pasta | O que faz |
|---|---|
| `jarvis.py` | laço principal: canais (PC, celular, atalho), conversa, interrupção, modos |
| `ears.py`, `speaker.py` | ouvido: detecção de fala, transcrição e verificação de voz |
| `voice.py` | voz: síntese em paralelo, corte de silêncio e saída de áudio contínua |
| `brain.py` | mantém um processo do Claude Code aberto e distribui as respostas |
| `server.py`, `app/` | app do celular (PWA) por WebSocket, painel e atalho do iPhone |
| `ilha_app/` | "ilha" no topo da tela (Electron): estado, música, tarefas, agentes |
| `escritorio.py` | mostra os subagentes trabalhando num escritório em pixel art |
| `desempenho.py` | modo jogo: desliga microfone e cérebro e libera a placa de vídeo |
| `vigia_whatsapp.py` | recebe mensagens de contatos escolhidos e pede a um Claude restrito (só leitura + agenda) um resumo |
| `instalador/` | scripts para montar um instalador |

## Prints

A ilha no topo da tela, nas abas Jarvis, Escritório e Foco:

![Tela principal do Jarvis](docs/jarvis-ilha-principal.png)
![Ilha do Jarvis na aba Escritório](docs/jarvis-ilha-escritorio.png)
![Ilha do Jarvis na aba Foco](docs/jarvis-ilha-foco.png)

## Requisitos

- Windows 10/11, Python 3.11 ou mais novo
- [Claude Code](https://docs.anthropic.com/claude-code) instalado e logado (o cérebro usa o seu plano)
- Node.js (só para montar a ilha em Electron)
- Opcional: placa NVIDIA para transcrição mais rápida; Tailscale para usar pelo celular

## Como rodar

```powershell
python -m venv .venv
.venv\Scripts\pip install -r instalador\requisitos.txt
.venv\Scripts\pip install -r instalador\requisitos-nvidia.txt   # só com placa NVIDIA
.venv\Scripts\python instalador\configurar.py base 1   # 1 = tem NVIDIA, 0 = não tem; cria data\ e baixa os modelos
.venv\Scripts\python speaker.py                        # grava frases e cadastra a sua voz
start.bat
```

Ajuste `config.py` (nome, cidade, modelo, modo de permissão) e `persona.md` (personalidade e contexto). O app do celular abre em `http://127.0.0.1:8765` com o link gerado em `LINK-DO-CELULAR.txt`.

### Ilha (opcional, Electron)

A pasta `ilha_app/web` não vai para o Git porque o build embute a chave local do widget. Para gerar:

```powershell
cd ilha_app
npm install
..\.venv\Scripts\python montar.py   # cria data\app.json (se não existir) e compila src\ para web\
npx electron .
```

O mesmo vale para `escritorio_app` (hoje desligado por `MINI_ESCRITORIO = False`). A pasta `seelen/` é a versão antiga da ilha, para o Seelen UI, e fica só de referência.

Observação: o Resemblyzer instala o PyTorch, que é pesado. Se não quiser a verificação de voz, use `SPEAKER_VERIFY = False`.

## Segurança: leia antes de usar

Este programa dá a uma IA acesso ao seu computador. Pontos importantes:

- **Modo de permissão.** O padrão aqui é `auto`. Com `bypassPermissions` a IA executa qualquer comando sem perguntar; somado a navegador, e-mail e leitura de tela, um texto malicioso numa página pode virar comando no seu PC (prompt injection). Use por sua conta e risco.
- **Servidor local.** O servidor escuta só em `127.0.0.1:8765`. Para o celular, publique com `tailscale serve` (só a sua rede Tailscale). Não use `tailscale funnel` nem abra a porta no roteador.
- **Chave do app.** O link de pareamento (`LINK-DO-CELULAR.txt`) contém a chave de acesso: quem tiver o link controla o assistente. Não compartilhe e não faça commit dele.
- **Pasta `data/`.** Guarda memória, perfil, logs, áudios, cadastro de voz e chaves. Está no `.gitignore` e nunca deve ser publicada.
- **Builds da ilha** (`ilha_app/web`, `escritorio_app/web`) embutem a chave do widget: também ficam fora do Git.

## Como foi feito

Desenvolvi este projeto usando IA (Claude) como apoio: para discutir arquitetura, escrever e revisar partes do código e investigar bugs. As decisões, os testes no dia a dia e os ajustes finos (latência da voz, eco do alto-falante, consumo de CPU da ilha, modo jogo) foram feitos por mim, usando o assistente de verdade.

## Licença

Ainda não definida. Até lá, todos os direitos reservados ao autor.
