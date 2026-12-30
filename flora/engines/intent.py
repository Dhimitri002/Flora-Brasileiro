"""Motor de intenção: fica ENTRE o que o dono fala e o que a Flora pensa/faz.

Decide, antes do LLM "conversar", o que a frase é:
  - chat   -> só conversa (o LLM responde SEM acesso a ferramentas: não tem como quebrar)
  - direct -> comando claro (abrir app, volume, hora...): executa a ferramenta direto e o LLM só narra
  - agent  -> pedido que precisa de ferramentas e raciocínio (vários passos): usa o protocolo <tool>

Etapa 1: regras rápidas em português (sem custo de LLM, sem erro de formato).
Etapa 2: se parecer pedido mas as regras não pegaram, um classificador LLM curto devolve JSON validado.
Tudo que o classificador devolve é validado contra o catálogo de ferramentas; se algo não bate, vira chat/agent.
"""
from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass, field

from ..config import cfg


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.lower())
    return "".join(c for c in s if not unicodedata.combining(c)).strip()


WEATHER_RE = re.compile(r"\b(clima|previsao do tempo|temperatura|vai chover|chuva|chovendo|esta (?:frio|calor|quente)|ta (?:frio|calor|quente)|quantos graus)\b|\b(?:como esta|como ta|qual) o tempo\b")
NOT_WEATHER_RE = re.compile(r"\b(timer|cronometro|temporizador|alarme|quanto tempo|temperatura (?:da|do) (?:cpu|gpu|pc|processador|placa))\b")


@dataclass
class Intent:
    kind: str = "chat"                 # chat | direct | agent
    tool: str = ""
    args: dict = field(default_factory=dict)
    via: str = "default"               # rules | llm | default
    note: str = ""


_PRE = r"^(?:(?:ei |oi |ola |e ai )?flora[,!:]? ?)?(?:por favor |pf |pode |consegue |vc pode |voce pode )?"
_ART = r"(?:o |a |os |as |um |uma )?"

# (regex, tool, builder(match)->args)
RULES: list[tuple[re.Pattern, str, callable]] = []


def _name(n: str) -> dict:
    n = n.strip()
    if re.search(r"\b(e|depois|entao|tambem|e ai)\b", n) or len(n.split()) > 4:
        raise ValueError("pedido composto")
    return {"name": n}


def _wiki(m) -> dict:
    q = m["q"].strip()
    if q in ("voce", "vc", "tu", "isso", "eu", "ela", "ele", "aquilo", "esse", "essa"):
        raise ValueError("não é enciclopédico")
    return {"topic": q, "lang": "pt"}


def _img(m) -> dict:
    c = (m["c"] or "").strip()
    n = {"duas": 2, "dois": 2, "tres": 3, "quatro": 4, "cinco": 5}.get(c) or (int(c) if c.isdigit() else 1)
    return {"prompt": m["q"].strip(), "count": n}


def rule(pattern: str, tool: str, build=lambda m: {}):
    RULES.append((re.compile(_PRE + pattern + r"[.!?\s]*$"), tool, build))



# --- v1.6: corpo de VTuber
rule(r"(?:faz|fazer|faca|mostra|mostrar) (?:uma |a )?(?P<a>danca|dancinha|risada|surpresa)", "vtuber_animate", lambda m: {"name": {"dancinha": "dancar", "danca": "dancar", "risada": "rir"}.get(m["a"], m["a"])})
rule(r"(?:danca|dance|dancar)(?: pra mim| para mim)?", "vtuber_animate", lambda m: {"name": "dancar"})
rule(r"(?:da um |de um )?(?:aceno|tchauzinho)|acena(?: pra mim| para mim)?", "vtuber_animate", lambda m: {"name": "acenar"})
rule(r"(?:fica|ficar|fique|faz cara de|faca cara de|expressao de) (?P<e>feliz|brava|com raiva|triste|apaixonada|surpresa|curiosa|com sono|timida|normal)", "vtuber_expression",
     lambda m: {"name": {"com raiva": "raiva", "brava": "raiva", "com sono": "sono"}.get(m["e"], m["e"])})
rule(r"(?:vai|va|fica|ficar|fique|muda|mude|coloca|bota) (?:para|pra|no|ao) (?:o )?canto (?P<c>(?:superior |inferior )?(?:direito|esquerdo)|de baixo|de cima)", "vtuber_place",
     lambda m: {"corner": m["c"].replace("direito", "direita").replace("esquerdo", "esquerda").replace("inferior", "baixo").replace("superior", "cima")})
rule(r"abre (?:o )?vtube studio", "vtuber_open")

# --- v1.3
rule(r"(?:qual a |como esta a )?fase da lua", "moon_phase")
rule(r"(?:quantos dias faltam|quanto falta) para (?:o |a )?(?P<d>\d{1,2}/\d{1,2}(?:/\d{2,4})?)", "countdown", lambda m: {"date": m["d"]})
rule(r"(?:gera|gerar|cria|criar|faz|fazer) (?:uma )?senha(?: forte)?(?: com (?P<n>\d{1,2}) (?:caracteres|digitos))?", "password_generate", lambda m: {"length": int(m["n"] or 16)})
rule(r"(?:qual o |qual e o |me diz o )?(?:meu )?ip(?: publico)?", "ip_info")
rule(r"(?:testa|testar|faz|fazer) (?:um )?(?:teste de )?(?:velocidade|speedtest)(?: da internet)?", "speedtest_lite")
rule(r"(?:proximos |quais os )?feriados(?: do brasil| nacionais)?", "holidays_br")
rule(r"(?:minimiza|minimizar) (?:tudo|todas as janelas)|mostra(?:r)? a area de trabalho", "minimize_all")
rule(r"(?:o que|quais programas) (?:esta|estao) (?:pesando|usando|consumindo)(?: o pc| a cpu| a memoria)?|programas pesados", "top_processes")
rule(r"(?:ativa|ativar|liga|ligar|poe|coloca) (?:o )?(?:tema|modo) escuro", "dark_mode", lambda m: {"on": True})
rule(r"(?:ativa|ativar|liga|ligar|poe|coloca) (?:o )?(?:tema|modo) claro", "dark_mode", lambda m: {"on": False})
rule(r"(?:inicia|iniciar|comeca|comecar|liga|ligar) (?:um )?pomodoro", "pomodoro")
rule(r"(?:como esta|qualidade d[oa]) ar(?: de| em)? ?(?P<p>[\w ]{2,30})?", "air_quality", lambda m: {"place": (m["p"] or "").strip()})
rule(r"(?:que horas e o |quando e o )?(?:nascer|por) do sol(?: em (?P<p>[\w ]{2,30}))?", "sun_times", lambda m: {"place": (m["p"] or "").strip()})
rule(r"(?:converte|converter|quanto (?:e|vale|eh)) (?P<a>\d+(?:[.,]\d+)?) (?P<f>dolares?|euros?|libras?) (?:em|para|pra) reais", "currency_convert", lambda m: {"amount": m["a"].replace(",", "."), "from_cur": {"d": "USD", "e": "EUR", "l": "GBP"}[m["f"][0]], "to_cur": "BRL"})

# --- casa inteligente (antes de "liga X" genérico, que abriria um app)
_DEV = r"(?P<d>(?:luz|luzes|lampada|abajur|ventilador|ar condicionado|ar|tv|televisao|tomada|fita de led|led|cortina|persiana|umidificador)(?: d[aeo]s? [\w ]{2,25}| [\w]{2,20})?)"
rule(r"(?P<a>liga|ligar|acende|acender|ativa|ativar) (?:a |o |as |os )?" + _DEV, "home_control", lambda m: {"device": m["d"].strip(), "action": "ligar"})
rule(r"(?P<a>desliga|desligar|apaga|apagar|desativa|desativar) (?:a |o |as |os )?" + _DEV, "home_control", lambda m: {"device": m["d"].strip(), "action": "desligar"})
rule(r"(?:coloca|poe|deixa|bota|muda) (?:a |o )?" + _DEV + r" (?:em|na|no|para|pra) (?P<v>\d{1,3}) ?(?:%|por cento)?", "home_control", lambda m: {"device": m["d"].strip(), "action": "brilho", "value": m["v"]})
rule(r"(?:coloca|poe|deixa|bota|muda) (?:a |o )?" + _DEV + r" (?:em|na|no|para|pra|de) (?:cor )?(?P<v>vermelh[ao]|azul|verde|rosa|roxo|amarel[ao]|laranja|branc[ao]|lilas)", "home_control", lambda m: {"device": m["d"].strip(), "action": "cor", "value": m["v"].replace("vermelha", "vermelho").replace("amarela", "amarelo").replace("branca", "branco").replace("branco", "branco")})
rule(r"(?:ativa|ativar|liga|ligar|poe|bota|coloca) (?:a )?cena (?P<n>[\w ]{2,30})", "home_scene", lambda m: {"name": m["n"].strip()})
rule(r"(?:qual a|como esta a|quanto esta a)? ?(?:temperatura|umidade) (?:de )?(?:casa|aqui|da sala|do quarto)", "home_sensors", lambda m: {"query": "temperatura"})

rule(r"(?:liga|ligar|ativa|ativar|entra no|bora pro|vamos pro) (?:o )?modo (?:jogo|jogar|gamer|aventura|companheira)|vamos jogar|bora jogar", "game_mode", lambda m: {"on": True})
rule(r"(?:desliga|desligar|desativa|desativar|sai do) (?:o )?modo (?:jogo|jogar|gamer|aventura|companheira)", "game_mode", lambda m: {"on": False})
rule(r"(?:olha|ve|veja|le|leia) (?:o |a )?(?P<z>minimapa|mapa|vida|chat|inventario) ?(?:do jogo|agora)?", "game_look", lambda m: {"question": "Leia e explique isto: " + m["z"], "zoom": m["z"]})
rule(r"(?:me ajuda|ajuda eu|to perdido|estou perdido|o que (?:eu )?faco|pra onde (?:eu )?vou|qual o objetivo)(?: (?:aqui|agora|nesse jogo|nessa parte))?", "game_look", lambda m: {"question": "O jogador está pedindo ajuda neste ponto do jogo. Diga o que dá para fazer agora (objetivo, caminho, próximos passos) com base na tela."})
rule(r"(?:modo|ativa o modo|ativar o modo|liga o modo|rotina) (?P<n>[\w ]{2,30})", "routine_run", lambda m: {"name": m["n"].strip()})
rule(r"(?:abre|abrir|abra|inicia|iniciar|executa|executar|roda|rodar|liga|ligar) " + _ART + r"(?P<n>[\w .\-+]{2,40})", "open_app", lambda m: _name(m["n"]))
rule(r"(?:fecha|fechar|feche|encerra|encerrar|mata) " + _ART + r"(?P<n>[\w .\-+]{2,40})", "close_app", lambda m: _name(m["n"]))
rule(r"(?:que horas sao|que hora e|me diz as horas|qual a hora|que dia e hoje|qual a data|que dia e hoje)", "get_time")
rule(r"(?:pausa|pause|pausar|da play|play|continua|retoma|despausa)(?: a musica| o video| a midia)?", "media_control", lambda m: {"action": "play_pause"})
rule(r"(?:proxima|pula|passa)(?: a| essa)?(?: musica| faixa)?", "media_control", lambda m: {"action": "next"})
rule(r"(?:musica anterior|volta a musica|faixa anterior|anterior)", "media_control", lambda m: {"action": "prev"})
rule(r"(?:muta|mutar|silencia|silenciar)(?: o som| o volume| o pc)?", "media_control", lambda m: {"action": "mute"})
rule(r"(?:aumenta|sobe|aumentar|subir) (?:o )?volume", "media_control", lambda m: {"action": "volume_up"})
rule(r"(?:diminui|abaixa|diminuir|abaixar|baixa) (?:o )?volume", "media_control", lambda m: {"action": "volume_down"})
rule(r"(?:volume|coloca o volume|põe o volume|poe o volume|bota o volume|muda o volume)(?: em| para| pra| no)? (?P<v>\d{1,3}) ?%?", "set_volume", lambda m: {"percent": int(m["v"])})
rule(r"(?:como esta o pc|status do pc|status do sistema|uso de cpu|como ta meu pc|como esta meu pc)", "system_status")
rule(r"(?:olha|ve|veja|olhe|confere) (?:a |na |minha )*(?:minha )?tela(?: agora)?", "see_screen")
rule(r"(?:o que (?:voce )?(?:ta|esta) vendo na (?:minha )?tela|o que tem na minha tela)", "see_screen")
rule(r"(?:olha|ve|veja) (?:pela |na |a )?(?:minha )?(?:camera|webcam)", "see_camera")
rule(r"(?:tira|tire|faz|faca|salva|salvar) (?:um |uma )?(?:print|screenshot|captura)(?: da tela)?", "screenshot_save")
rule(r"(?:pesquisa|pesquisar|procura|procurar|busca|buscar) (?:na internet |na web |no google )?(?:sobre |por |pra mim )?(?P<q>.{3,120})", "web_search", lambda m: {"query": m["q"].strip()})
rule(r"(?:noticias|novidades)(?: sobre| de| do| da)? (?P<q>.{3,80})", "news_search", lambda m: {"query": m["q"].strip()})
rule(r"(?:quem e|quem foi|o que e|o que foi) (?P<q>.{3,60})", "wikipedia", _wiki)
rule(r"(?:toca|toque|tocar|coloca|poe|bota|reproduz|passa) (?P<q>.{2,80}?) (?:no|pelo) youtube", "youtube_play", lambda m: {"query": m["q"].strip()})
rule(r"(?:gera|gerar|cria|criar|desenha|desenhar|faz|fazer) (?P<c>uma |um |\d{1,2} |duas |dois |tres |quatro |cinco )?(?:imagens|imagem|fotos|foto|artes|arte|desenhos|desenho|ilustracao)(?: de| do| da| com)? (?P<q>.{3,200})", "generate_image", _img)
rule(r"(?:me )?(?:lembra|lembre|avisa|avise) (?:em|daqui a|daqui) (?P<n>\d{1,4}) ?(?P<u>minutos?|min|horas?|h|segundos?|s)(?: de| para| pra| que)? (?P<t>.{2,150})",
     "set_reminder", lambda m: {"minutes": int(m["n"]) * (60 if m["u"].startswith("h") else (1 / 60 if m["u"].startswith("s") else 1)), "text": m["t"].strip()})
rule(r"(?:me )?(?:acorda|avisa|lembra|lembre|alarme)(?: as| às| as| para as| pras)? (?P<h>\d{1,2})(?:[:h](?P<mi>\d{2}))?(?: de| para| pra| que)? ?(?P<t>.{0,100})",
     "set_alarm", lambda m: {"time": f"{int(m['h']):02d}:{m['mi'] or '00'}", "text": (m["t"] or "alarme").strip()})
rule(r"(?:quanto (?:ta|esta|custa|vale) (?:o )?(?P<a>dolar|euro|bitcoin|btc|ethereum|eth))", "market_price", lambda m: {"asset": m["a"]})
rule(r"(?:bloqueia|bloquear|trava|travar) (?:o |meu )?(?:pc|computador|tela)", "lock_pc")
rule(r"(?:meu resumo|resumo do dia|bom dia flora|briefing|me atualiza|o que tem pra hoje|o que tenho pra hoje)", "daily_briefing")
rule(r"(?:anota|anote|anotar|salva a nota|nota:) (?P<t>.{2,300})", "note_add", lambda m: {"text": m["t"].strip()})
rule(r"(?:adiciona|adicione|coloca|poe|bota) (?:na|a|em) (?:minha )?(?:lista de tarefas|lista de afazeres|todo)[: ]+(?P<t>.{2,200})", "todo_add", lambda m: {"text": m["t"].strip()})
rule(r"(?:minhas tarefas|lista de tarefas|o que falta fazer|tarefas)", "todo_list")
rule(r"(?:minhas notas|lista de notas|ler minhas notas)", "note_list")
rule(r"(?:o que (?:eu )?copiei|le a area de transferencia|le o que copiei|o que ta copiado)", "clipboard_read")
rule(r"(?:traduz|traduza|traduzir) (?:para|pra|em) (?P<l>\w+)[: ]+(?P<t>.{2,500})", "translate", lambda m: {"to": m["l"], "text": m["t"].strip()})
rule(r"(?:quanto e|calcula|calcule|quanto da|resultado de) (?P<e>[\d\s+\-*/().,%^x]{3,60})", "calculate", lambda m: {"expression": m["e"].strip()})
rule(r"(?:entra|entre|vem) (?:na|pra|para a|para) (?:call|chamada|ligacao)", "discord_join_voice")
rule(r"(?:sai|saia|desconecta|sair) (?:da )?(?:call|chamada|ligacao)", "discord_leave_voice")


_EXT = (("python", ".py"), ("html", ".html"), ("site", ".html"), ("pagina", ".html"), ("javascript", ".js"), ("node", ".js"), ("batch", ".bat"),
        ("powershell", ".ps1"), ("bash", ".sh"))


def _code(m) -> dict:
    full = norm(m.string)
    ext = next((e for k, e in _EXT if k in full), ".py")
    words = re.findall(r"[a-z0-9]+", norm(m["q"]))
    stop = {"que", "para", "de", "do", "da", "um", "uma", "o", "a", "em", "com", "e", "pra", "me", "python", "html", "javascript"}
    slug = "_".join([w for w in words if w not in stop][:3]) or "programa"
    return {"task": m.string.strip(), "filename": slug + ext}


rule(r"(?:cria|crie|criar|faz|faca|fazer|escreve|escreva|programa|programe|codifica|monta|desenvolve)(?: pra mim)? (?:um |uma )?(?:script|programa|codigo|site|pagina|bot|app|aplicativo|ferramenta|jogo|funcao)(?: em \w+| de \w+)?(?:,)? (?P<q>.{4,400})", "code_task", _code)
rule(r"(?:rola|rolar|joga|jogar|lanca) (?:um |o )?dado(?: de (?P<s>\d{1,3}))?", "roll_dice", lambda m: {"sides": int(m["s"] or 6), "count": 1})
rule(r"(?:cara ou coroa|joga a moeda|jogar a moeda)", "flip_coin")
rule(r"(?:gera|gerar|cria|criar|faz) (?:um )?qr ?code(?: de| do| para| pra)? (?P<t>.{2,300})", "qr_code", lambda m: {"text": m["t"].strip()})
rule(r"(?:timer|cronometro|temporizador)(?: de| por| para| pra)? (?P<n>\d{1,4}) ?(?P<u>minutos?|min|segundos?|s|horas?|h)", "start_timer",
     lambda m: {"seconds": int(m["n"]) * (3600 if m["u"].startswith("h") else 1 if m["u"].startswith("s") else 60), "label": "Tempo acabou!"})
rule(r"(?:manchetes|ultimas noticias|noticias de hoje|o que ta acontecendo|noticias)", "rss_news", lambda m: {"limit": 6})
rule(r"(?:brilho)(?: da tela)?(?: em| para| pra| no)? (?P<v>\d{1,3}) ?%?", "set_brightness", lambda m: {"percent": int(m["v"])})
rule(r"(?:que horas sao|que hora e|qual a hora)(?: agora)? (?:em|no|na|nos) (?P<p>[\w ]{2,30})", "timezone_now", lambda m: {"place": m["p"].strip()})
rule(r"(?:como esta a bateria|quanto de bateria|bateria|espaco no disco|espaco livre)", "battery_disks")
rule(r"(?:qual (?:o )?(?:meu )?ip|meu ip|ip do pc)", "network_info")
rule(r"(?:le|ler|leia|abre e le|resume|resuma) (?:o )?(?:arquivo|pdf|documento|doc) (?P<p>.{3,200})", "read_document", lambda m: {"path": m["p"].strip().strip('"')})

# palavras que sugerem pedido de ação (para decidir se vale gastar o classificador LLM)
ACTION_HINT = re.compile(
    r"\b(abr[ae]|fech[ae]|pesquis|procur|busc|toca|coloc|manda|envi|le |ler |leia|ve |olha|cria|gera|apag|salv|anot|lembr|agend|marc[ae]|"
    r"email|e-mail|agenda|calendario|discord|volume|musica|video|arquivo|pasta|tela|camera|baix[ae]|instal|desliga|reinicia|"
    r"verific|checa|mostra|lista|organiza|resume|traduz|converte|calcul|clima|tempo|noticia|cotacao|print)\w*", re.I)


def looks_like_request(text: str) -> bool:
    return bool(ACTION_HINT.search(norm(text)))


CLASSIFIER = """Você é um roteador. Decida o que o usuário quer. Responda SOMENTE um JSON, sem texto extra:
{"kind":"chat"|"tool"|"agent","tool":"<nome>","args":{...}}
- "chat": conversa, opinião, pergunta de conhecimento geral, desabafo, brincadeira. (Em dúvida, use chat.)
- "tool": UM comando claro que casa com UMA ferramenta da lista (preencha tool e args exatos).
- "agent": precisa de vários passos/ferramentas ou raciocínio (ex.: ler e-mails e criar evento).
Ferramentas:
%s
Frase: %s"""


class IntentRouter:
    def __init__(self, app) -> None:
        self.app = app
        self.last: dict = {}

    # ------------------------------------------------------------------ regras
    def by_rules(self, text: str) -> Intent | None:
        t = norm(text)
        t = re.sub(r"\s+", " ", t)
        question = t.endswith("?")
        t = t.rstrip(" ?!.,")
        # frases claramente conversacionais nunca viram comando
        if question and re.match(r"^(?:voce|vc|tu|por que|porque|como voce|o que voce)\b", t) and "tela" not in t:
            return None
        for pat, tool, build in RULES:
            m = pat.match(t)
            if m:
                if tool not in self.app.tools.tools:
                    continue
                try:
                    args = build(m)
                except (ValueError, KeyError):
                    continue
                return Intent("direct", tool, args, via="rules")
        return None

    # ------------------------------------------------------------- classificador
    def by_llm(self, text: str, ctx) -> Intent | None:
        reg = self.app.tools
        lines = []
        for t in reg.tools.values():
            if reg.permission(t) == "deny" or (t.owner_only and not ctx.is_owner):
                continue
            lines.append(f"- {t.name}({', '.join(t.params)}): {t.description}")
        prompt = CLASSIFIER % ("\n".join(lines)[:6000], text[:400])
        try:
            raw = self.app.llm.chat([{"role": "user", "content": prompt}], temperature=0.0, max_tokens=160)
        except Exception:  # noqa: BLE001
            return None
        m = re.search(r"\{.*\}", raw, re.S)
        if not m:
            return None
        try:
            data = json.loads(m.group(0))
        except ValueError:
            return None
        return self._validate(data)

    def _validate(self, data: dict) -> Intent | None:
        kind = str(data.get("kind", "chat")).lower()
        if kind == "chat":
            return Intent("chat", via="llm")
        if kind == "agent":
            return Intent("agent", via="llm")
        if kind == "tool":
            tool = str(data.get("tool", ""))
            t = self.app.tools.tools.get(tool)
            args = data.get("args")
            if not t or not isinstance(args, dict):
                return Intent("agent", via="llm", note="classificador sugeriu ferramenta inválida")
            args = {k: v for k, v in args.items() if k in t.params}
            missing = [k for k, d in t.params.items() if k not in args and not str(d).lower().startswith("(opcional")]
            if missing:
                return Intent("agent", via="llm", note=f"faltam argumentos: {missing}")
            return Intent("direct", tool, args, via="llm")
        return None

    def _mentions_mcp(self, text: str) -> bool:
        """O pedido cita um servidor MCP ou combina bem com uma ferramenta MCP: vai direto para o modo com ferramentas."""
        reg = self.app.tools
        q = reg._words(text)
        for t in reg.tools.values():
            if t.source != "mcp" or reg.permission(t) == "deny":
                continue
            server = t.group.split(":", 1)[-1].lower()
            if server and server in text.lower().replace("-", " ").replace("_", " ").split() or reg._score(t, q) >= 4:
                return True
        return False

    # ------------------------------------------------------------------- API
    def route(self, text: str, ctx) -> Intent:
        if not cfg.get("engines.intent", True):
            return Intent("agent", via="off")
        t = text.strip()
        # estranhos no Discord só conversam
        if not ctx.is_owner and not cfg.get("discord.stranger_tools"):
            return Intent("chat", via="rules", note="não é o dono")
        if WEATHER_RE.search(norm(t)) and not NOT_WEATHER_RE.search(norm(t)):
            # clima: em vez da ferramenta fixa, ela pesquisa no DuckDuckGo (MCP, ou a busca nativa como reserva)
            city = cfg.get("city", "")
            it = Intent("agent", via="clima", note=("Pergunta sobre clima/tempo: PESQUISE agora com a ferramenta de busca do DuckDuckGo "
                        "(MCP duckduckgo, ou web_search se ela falhar), por exemplo 'previsão do tempo <cidade> hoje'. "
                        "Responda curto com temperatura, condição e chance de chuva. "
                        + (f"Se o dono não disser a cidade, use {city}." if city else "Se o dono não disser a cidade, pergunte qual.")))
            self._rec(t, it)
            return it
        it = self.by_rules(t)
        if it:
            self._rec(t, it)
            return it
        if self._mentions_mcp(t):
            it = Intent("agent", via="mcp")
            self._rec(t, it)
            return it
        if looks_like_request(t) and cfg.get("intent.use_llm", True):
            it = self.by_llm(t, ctx)
            if it:
                self._rec(t, it)
                return it
            it = Intent("agent", via="default")
        else:
            it = Intent("chat", via="default")
        self._rec(t, it)
        return it

    def _rec(self, text: str, it: Intent) -> None:
        self.last = {"text": text[:80], "kind": it.kind, "tool": it.tool, "via": it.via}
        self.app.bus.emit("intent", **self.last)

