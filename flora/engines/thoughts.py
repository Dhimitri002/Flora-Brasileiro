"""Motor de pensamentos: monólogo interno (reflexão pós-conversa), extração de fatos,
resumos de memória e iniciativa própria (puxar assunto)."""
from __future__ import annotations

import json
import random
import re
import time

from ..config import cfg
from . import persona


class ThoughtEngine:
    def __init__(self, app) -> None:
        self.app = app
        self.turns = 0
        self.last_initiative = time.time()
        self.last_user_activity = time.time()

    def touch(self) -> None:
        self.last_user_activity = time.time()

    # --------------------------------------------------------------- reflexão
    def after_turn(self, conv: str, user_text: str, reply: str) -> None:
        """Roda numa thread em segundo plano depois de cada resposta."""
        self.turns += 1
        time.sleep(1.5)
        mem, llm = self.app.memory, self.app.llm
        if self.app.brain.busy_flag:              # o dono já mandou outra coisa: não competir pelos provedores
            return
        try:
            if cfg.get("engines.thoughts") and self.turns % max(1, cfg.get("thoughts.every_n_turns", 4)) == 0:
                t = llm.chat([
                    {"role": "system", "content": persona.build_prompt() +
                     "\n\nEscreva UM pensamento íntimo curto (máx. 25 palavras), em primeira pessoa, sobre a conversa "
                     "que acabou de acontecer: o que você notou, sentiu ou quer fazer depois. Só o pensamento."},
                    {"role": "user", "content": f"Dono: {user_text}\nVocê: {reply}"}],
                    temperature=0.9, max_tokens=80)
                t = t.strip().strip('"')
                if t:
                    mem.add_note("thought", t)
                    self.app.bus.emit("thought", text=t)
            if cfg.get("engines.memory") and self.turns % max(1, cfg.get("memory.facts_every_n_turns", 6)) == 0:
                self._extract_facts(conv)
            self._maybe_summarize(conv)
        except Exception as e:  # noqa: BLE001
            self.app.bus.emit("log", level="warn", text=f"reflexão falhou: {e}")

    def _extract_facts(self, conv: str) -> None:
        recent = self.app.memory.recent(conv, 8)
        convo = "\n".join(f"{m['who']}: {m['text']}" for m in recent)
        out = self.app.llm.chat([
            {"role": "system", "content":
             "Extraia fatos DURÁVEIS e úteis sobre o dono (gostos, rotina, nomes de pessoas próximas, projetos, jogos "
             "favoritos, preferências de resposta). NÃO salve documentos, números de cartão, senhas, saúde, "
             "orientação sexual, política ou qualquer dado sensível. Responda só JSON: {\"fatos\": {\"chave\": \"valor\"}}. "
             "Se não houver nada, {\"fatos\": {}}."},
            {"role": "user", "content": convo}], temperature=0.1, max_tokens=250)
        m = re.search(r"\{.*\}", out, re.S)
        if not m:
            return
        try:
            for k, v in (json.loads(m.group(0)).get("fatos") or {}).items():
                if isinstance(v, str):
                    self.app.memory.set_fact(k, v)
        except ValueError:
            pass

    def _maybe_summarize(self, conv: str) -> None:
        mem = self.app.memory
        limit = cfg.get("memory.summarize_after", 30)
        if mem.count_unsummarized(conv) < limit:
            return
        rows = mem.oldest_unsummarized(conv, limit - 10)
        text = "\n".join(f"{r['who']}: {r['text']}" for r in rows)
        s = self.app.llm.chat([
            {"role": "system", "content": "Resuma em até 6 frases o que aconteceu nesta conversa, destacando fatos, "
             "decisões e o clima emocional. Português, sem enrolação."},
            {"role": "user", "content": text}], temperature=0.2, max_tokens=300)
        if s:
            mem.add_note("summary", s)
            mem.mark_summarized([r["id"] for r in rows])

    # -------------------------------------------------------------- iniciativa
    def initiative_due(self) -> bool:
        if not cfg.get("engines.initiative"):
            return False
        now = time.time()
        idle = (now - self.last_user_activity) / 60
        since = (now - self.last_initiative) / 60
        return idle >= cfg.get("initiative.min_idle_minutes", 20) and since >= cfg.get("initiative.min_interval_minutes", 30)

    def make_initiative(self) -> str:
        self.last_initiative = time.time()
        facts = self.app.memory.facts()
        thoughts = self.app.memory.notes("thought", 3)
        seed = random.choice(["perguntar como o dono está", "comentar algo que você lembra dele",
                              "sugerir uma pausa ou um jogo", "compartilhar uma curiosidade rápida"])
        ctx = "Fatos: " + json.dumps(facts, ensure_ascii=False)[:600] + "\nPensamentos recentes: " + " | ".join(thoughts)
        return self.app.llm.chat([
            {"role": "system", "content": persona.build_prompt() + "\n" + self.app.emotion.prompt_snippet() +
             f"\n\nO dono está quieto há um tempo. Puxe assunto de forma natural ({seed}). Máx. 2 frases."},
            {"role": "user", "content": ctx}], temperature=0.95, max_tokens=120)
