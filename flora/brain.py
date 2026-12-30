"""Cérebro: monta o contexto (persona + emoção + memória + ferramentas), conversa com o LLM
e executa ferramentas num protocolo de texto que funciona com QUALQUER modelo.

Protocolo: o modelo escreve  <tool>{"name": "...", "args": {...}}</tool>  ; o resultado volta
numa mensagem [RESULTADO]. A resposta final não pode conter tags.
"""
from __future__ import annotations

from .providers.llm import LLMError
import asyncio
import json
import re
import threading
from datetime import datetime

from .config import cfg
from .engines import persona
from .tools.registry import Ctx

TOOL_RE = re.compile(r"<tool>\s*(\{.*?\})\s*</tool>", re.S)
EMO_RE = re.compile(r"\[emo:[a-z]+\]", re.I)

PROTOCOL = """Você pode usar ferramentas. Para usar, escreva EXATAMENTE (uma por linha, nada antes além de uma frase curta se quiser):
<tool>{"name": "nome_da_ferramenta", "args": {"param": "valor"}}</tool>
Depois do [RESULTADO] você continua e dá a resposta final, SEM tags, sem citar nomes de ferramentas.
Use ferramentas só quando realmente ajudam (dados atuais, controlar o PC, e-mail, agenda, ver a tela, gerar imagem...).
Não invente resultados: se uma ferramenta falhar, diga isso com naturalidade.
Se for conversa normal, responda direto, sem ferramentas."""


def _llm_help(err: str) -> str:
    e = err.lower()
    if "sem conexão" in e or "connection" in e or "timeout" in e:
        tip = "Parece falta de internet, firewall/antivírus bloqueando ou o provedor fora do ar."
    elif "429" in e or "limit" in e or "quota" in e:
        tip = "Atingi o limite gratuito do provedor. Em IA e Voz, ative outro provedor (Gemini, NVIDIA, OpenRouter…) para eu alternar sozinha."
    elif "401" in e or "403" in e or "chave" in e or "key" in e:
        tip = "A chave de API parece ausente ou inválida. Confira em IA e Voz → Chaves."
    else:
        tip = "Confira os provedores em IA e Voz e rode a Varredura no Console."
    return f"Não consegui falar com nenhuma IA agora. {tip}\n\nDetalhe técnico: {err[:260]}"


class Brain:
    def __init__(self, app) -> None:
        self.app = app
        self._lock = asyncio.Lock()
        self.screen_context = ""       # última descrição da tela, usada como contexto
        self.busy_flag = False

    # ----------------------------------------------------------- prompt
    def system_prompt(self, ctx: Ctx, tools: bool = True, query: str = "") -> str:
        app = self.app
        parts = [persona.build_prompt()]
        if cfg.get("engines.emotion"):
            parts.append(app.emotion.prompt_snippet())
        now = datetime.now().strftime("%A, %d/%m/%Y %H:%M")
        parts.append(f"Agora: {now}.")
        if cfg.get("engines.memory"):
            facts = app.memory.facts()
            if facts:
                parts.append("O que você sabe sobre o dono:\n" + "\n".join(f"- {k}: {v}" for k, v in list(facts.items())[:30]))
            summ = app.memory.notes("summary", 3)
            if summ:
                parts.append("Memórias de conversas passadas:\n" + "\n".join(f"- {s}" for s in summ))
            th = app.memory.notes("thought", 2)
            if th:
                parts.append("Seus pensamentos recentes (privados, não cite literalmente):\n" + "\n".join(f"- {t}" for t in th))
        if cfg.get("engines.memory"):
            from .engines import people
            did = ctx.extra.get("discord_id") if ctx.source == "discord" else None
            blk = people.prompt_block(query, did) if ctx.is_owner else people.speaker_block(did)
            if blk:
                parts.append(blk)
        if app.game.current:
            parts.append(f"O dono está jogando {app.game.current} agora.")
        if self.screen_context:
            parts.append(f"Última coisa que você viu na tela dele: {self.screen_context[:500]}")
        if ctx.source == "discord":
            where = ctx.extra.get("where", "")
            parts.append(f"Você está no Discord ({where}). " + ("Quem fala é o dono." if ctx.is_owner else
                         "Quem fala NÃO é o dono: seja simpática e educada, e não execute nada no PC do dono.") +
                         " As mensagens chegam no formato 'Nome: texto'. Responda SÓ à última mensagem, para a pessoa que escreveu, em 1 a 3 frases, "
                         "sem inventar acontecimentos, sem falar mal do dono e sem inventar que fez algo.")
        if ctx.source in ("voice", "game"):
            parts.append("A resposta será FALADA em voz alta: no máximo 2 frases curtas.")
        cat = app.tools.catalog_for(ctx, query) if tools else ""
        if not tools:
            parts.append("Neste momento é só conversa: responda com naturalidade, sem tags e sem fingir que executou algo no PC.")
        if cat:
            parts.append(PROTOCOL + "\n\nFerramentas disponíveis:\n" + cat)
        return "\n\n".join(parts)

    def _history(self, ctx: Ctx) -> list[dict]:
        name = persona.load()["name"]
        msgs = []
        for m in self.app.memory.recent(ctx.conv, cfg.get("memory.history_turns", 14)):
            if m["role"] == "assistant":
                msgs.append({"role": "assistant", "content": m["text"]})
            else:
                who = m["who"]
                msgs.append({"role": "user", "content": f"{who}: {m['text']}" if ctx.source == "discord" else m["text"]})
        # garante alternância válida p/ provedores exigentes
        out: list[dict] = []
        for m in msgs:
            if out and out[-1]["role"] == m["role"]:
                out[-1]["content"] += "\n" + m["content"]
            else:
                out.append(m)
        _ = name
        return out

    # ----------------------------------------------------------- resposta
    async def respond(self, text: str, ctx: Ctx | None = None, who: str | None = None) -> str:
        ctx = ctx or Ctx()
        who = who or cfg.get("owner_name", "Mestre")
        app = self.app
        async with self._lock:
            self.busy_flag = True
            try:
                app.thoughts.touch()
                if cfg.get("engines.emotion"):
                    app.emotion.on_user(text)
                app.memory.add(ctx.conv, "user", who, text)
                app.bus.emit("message", role="user", text=text, source=ctx.source, conv=ctx.conv, who=who)

                intent = app.intent.route(text, ctx)
                direct_note = ""
                if intent.kind == "direct":
                    res = await app.tools.call(intent.tool, intent.args, ctx)
                    direct_note = f"[RESULTADO] {intent.tool} -> {res}\n[FIM] Conte ao dono o que aconteceu em 1-2 frases naturais, sem tags nem nomes técnicos. Não invente nada além do resultado."
                use_tools = intent.kind == "agent"
                messages = [{"role": "system", "content": self.system_prompt(ctx, tools=use_tools, query=text + (" pesquisar buscar internet web search duckduckgo" if intent.via == "clima" else ""))
                                                    + (("\n\n" + intent.note) if use_tools and intent.note and intent.via == "clima" else "")}] + self._history(ctx)
                if direct_note:
                    messages.append({"role": "user", "content": direct_note})
                if cfg.get("engines.memory"):
                    rec = app.memory.recall(text)
                    if rec and messages:
                        messages[0]["content"] += "\n\nLembranças que podem ser relevantes:\n" + "\n".join(f"- {r}" for r in rec)

                reply = ""
                for _round in range(cfg.get("tools.max_rounds", 4) + 1):
                    mt = cfg.get("voice.voice_max_tokens", 160) if ctx.source in ("voice", "game") and not use_tools else None
                    try:
                        raw = await asyncio.to_thread(lambda: app.llm.chat(messages, max_tokens=mt))
                    except LLMError as e:
                        msg = _llm_help(str(e))
                        app.bus.emit("log", level="warn", text="LLM: " + str(e)[:300])
                        app.bus.emit("message", role="assistant", text=msg, source=ctx.source, conv=ctx.conv)
                        return msg
                    calls = TOOL_RE.findall(raw) if use_tools else []
                    if not calls or _round == cfg.get("tools.max_rounds", 4):
                        reply = raw
                        break
                    results = []
                    for blob in calls:
                        try:
                            call = json.loads(blob)
                            tname = str(call.get("name", ""))
                            res = await app.tools.call(tname, call.get("args") or {}, ctx)
                            results.append(f"{tname} -> {res}")
                        except (ValueError, AttributeError):
                            results.append("ERRO: JSON inválido na chamada da ferramenta.")
                    messages.append({"role": "assistant", "content": raw})
                    messages.append({"role": "user", "content": "[RESULTADO]\n" + "\n".join(results) +
                                     "\n[FIM] Agora responda ao dono de forma natural, sem tags."})
                reply = self._clean(reply)
                if not reply:
                    reply = "Feito."
                app.memory.add(ctx.conv, "assistant", persona.load()["name"], reply)
                if cfg.get("engines.emotion"):
                    app.emotion.on_self(reply)
                app.bus.emit("message", role="assistant", text=reply, source=ctx.source, conv=ctx.conv)
                threading.Thread(target=app.thoughts.after_turn, args=(ctx.conv, text, reply), daemon=True).start()
                return reply
            finally:
                self.busy_flag = False

    @staticmethod
    def _clean(text: str) -> str:
        t = TOOL_RE.sub("", text)
        t = re.sub(r"</?tool>", "", t)
        t = EMO_RE.sub("", t)
        t = re.sub(r"^\s*(Flora|\w+)\s*:\s*", "", t, count=1) if re.match(r"^\s*Flora\s*:", t) else t
        t = re.sub(r"\*[^*\n]{0,80}\*", "", t)
        return t.strip()
