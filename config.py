"""Configurações do J.A.R.V.I.S. (exemplo). Copie, ajuste aqui e não publique a sua versão com dados pessoais."""
from pathlib import Path

ROOT = Path(__file__).parent
DATA = ROOT / "data"
DATA.mkdir(exist_ok=True)

USER_NAME = "Usuário"           # como você quer ser chamado

# --- Cérebro (Claude Code, usa o seu plano) ---
MODEL = "sonnet"                # principal; agentes no Haiku, Opus só pra pesquisa/advisor
MODELOS = {}                    # apelido -> versão exata, ex.: {"sonnet": "<id-do-modelo>"}
AUTO_OPUS = True                # tarefas pesadas vão automaticamente pro subagente Opus
# Modo de permissão do Claude Code: auto | acceptEdits | dontAsk | bypassPermissions
# CUIDADO: "bypassPermissions" deixa a IA executar qualquer comando sem perguntar. Se ela ler uma página,
# e-mail ou mensagem com instruções maliciosas (prompt injection), elas podem virar comandos no seu PC.
PERMISSION_MODE = "auto"
COMPUTER_CONTROL = True         # ver a tela e usar mouse/teclado (servidor computador.py)
BROWSER_CONTROL = True          # integração Claude in Chrome (abrir sites, clicar, preencher)
WORKDIR = Path.home()           # pasta onde o Claude trabalha
EXTRA_DIRS = []                 # outras pastas liberadas para o Claude, ex.: ["D:\\Projetos"]
PERSONA_FILE = ROOT / "persona.md"
MEMORIA_DIR = ""                # pasta com notas .md de memória (vazio = data/memoria)
MEMORIA_ESSENCIAIS = []         # notas que entram inteiras no prompt, ex.: ["perfil.md"]

# --- Voz ---
VOICE = "pt-BR-AntonioNeural"
VOICE_RATE = "+8%"
VOICE_PITCH = "-4Hz"
VOICE_HEDGE_S = 1.2             # se o Edge não entregar a frase nesse tempo, tenta de novo em paralelo

# --- Ouvido ---
WAKE_MODEL = "hey_jarvis"
WAKE_THRESHOLD = 0.5            # sobe se disparar sozinho, desce se não te ouvir
WAKE_THRESHOLD_SPEAKING = 0.75  # mais exigente enquanto ele fala (evita se ouvir)
WHISPER_MODEL = "small"         # tiny | base | small | medium
WHISPER_DEVICE = "auto"         # auto | cuda | cpu
SILENCE_END_S = 0.6             # silêncio que encerra sua frase (PC)
SILENCE_END_PHONE_S = 0.9       # no celular a rede adiciona atrasos: espera um pouco mais
SAVE_PHONE_AUDIO = 0            # guarda os últimos N áudios do celular em data/audios (diagnóstico; 0 = não guarda)
NO_SPEECH_TIMEOUT_S = 10.0
MAX_UTTERANCE_S = 25.0
VOICE_OVER_NOISE = 4.5          # quanto a voz precisa estar acima do barulho ambiente
MIN_VOICE_LEVEL = 0.02          # volume mínimo para contar como fala (depende do microfone)
SPEAKER_VERIFY = True           # só aceita a voz cadastrada (data/voz_usuario.npy; cadastre com: python speaker.py)
SPEAKER_MIN_SIM = 0.55          # semelhança mínima com a sua voz
SPEAKER_MIN_SIM_SPEAKING = 0.60 # enquanto ele fala (evita que ele se ouça no alto-falante)
SPEAKER_MIN_S = 1.0             # trechos mais curtos que isso não são verificados
MIN_CONFIDENCE = -0.9           # descarta o que foi entendido com baixa confiança (voz de fundo)
BEEP_FOLLOWUP = False
BEEP_LISTEN = False
BEEP_BOOT = False
REQUIRE_WAKE = False            # só age depois de ouvir "Jarvis" (sem conversa contínua)
FILLER_S = 2.2                  # se o cérebro demorar mais que isso, ele avisa que está vendo
WAKE_SILENCE_S = 0.35
FOLLOWUP_WINDOW_S = 10.0        # (só se REQUIRE_WAKE = False) escuta sem precisar dizer "Jarvis"

# --- App do celular ---
APP_ENABLED = True
APP_PORT = 8765                 # escuta só em 127.0.0.1; para o celular, publique com `tailscale serve` (nunca funnel)

# --- Desempenho ---
MODO_JOGO = True                # em jogo: para de ouvir e libera a placa de vídeo; volta tudo depois

# --- Proatividade ---
GREETING_ON_START = True
DAILY_BRIEFING = True           # no primeiro acesso do dia: clima, notícias, sugestões do dia
CITY = "Porto Alegre"           # cidade padrão (redes desconhecidas); "estou em X" ensina outra rede
DEFAULT_STATE = "Rio Grande do Sul"
PLACES_ALIASES = {"casa": CITY} # apelidos falados -> cidade, ex.: {"faculdade": "Santa Maria"}
PROFILE_FILE = DATA / "perfil.md"   # o que ele aprendeu sobre você (ele mesmo atualiza)
SEND_CONTEXT = True             # cada pergunta leva data/hora e a janela em foco
IDLE_RESET_MIN = 40             # conversa parada há mais que isso: começa do zero (0 = nunca)
CHECKIN_INTERVAL_MIN = 0        # 0 = desligado

MINI_ESCRITORIO = False         # janela separada do escritório (hoje é uma aba da ilha)

# --- Vigia do WhatsApp (vigia_whatsapp.py) ---
# Só mensagens privadas destes números acionam o Claude; o resto é descartado sem custo.
# O Claude do vigia só lê o WhatsApp e mexe na agenda: NUNCA envia mensagem.
VIGIA_WHATSAPP = False
VIGIAR = {
    # "5500000000000": {  # número com DDI e DDD, só dígitos (exemplo fictício)
    #     "nome": "Fulano",
    #     "instrucao": "Se ele confirmar a reunião, crie o evento na agenda. Fora isso, resuma e sugira resposta.",
    # },
}
